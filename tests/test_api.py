"""NuLigaApi parses pages off the event loop (HACS review: no blocking parse on the loop)."""

import asyncio
import json
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from nuliga_client import ParseError
from nuliga_client import api as api_module

FIX = Path(__file__).parent / "fixtures"
HOST = "hhv-handball.liga.nu"


class FixtureApi(api_module.NuLigaApi):
    """Serves fixtures instead of the network."""

    pages = {
        "clubSearch": "club_search_one.html",
        "clubTeams": "club_teams.html",
        "teamPortrait": "team_portrait.html",
        "groupMeetingReport": "report_result.html",
        "displayDetail=meetings": "group_meetings.html",
        "groupPage": "group_page.html",
    }

    async def _get(self, url, limit):
        if url == f"https://{HOST}/":
            return (FIX / "portal_root.html").read_bytes()
        if url.endswith(".ics"):
            return (FIX / "team_meetings.ics").read_bytes()
        for key, name in self.pages.items():
            if key in url:
                return (FIX / name).read_bytes()
        raise AssertionError(url)


async def call_all(api):
    await api.search_clubs("Griesheim")
    await api.club_teams("1")
    await api.group_teams("C", "1")
    await api.team_portrait("1", "C", "1")
    await api.standings("C", "1")
    await api.schedule("C", "1")
    await api.report_score("1", "C", "1")
    await api.meetings(f"https://{HOST}/team.ics")


PARSERS = {
    "parse_federation",
    "parse_club_search",
    "parse_club_teams",
    "parse_group_teams",
    "parse_team_portrait",
    "parse_standings",
    "parse_schedule",
    "parse_report_score",
    "parse_team_calendar",
}


def test_every_parser_goes_through_run_job():
    seen = []

    async def run_job(func, *args):
        seen.append(func.__name__)
        return await asyncio.to_thread(func, *args)

    asyncio.run(call_all(FixtureApi(None, HOST, run_job)))
    assert set(seen) == PARSERS


def test_default_parses_in_a_worker_thread(monkeypatch):
    threads = {}

    def spy(name):
        real = getattr(api_module, name)

        def wrapper(*args):
            threads[name] = threading.get_ident()
            return real(*args)

        wrapper.__name__ = name
        return wrapper

    for name in PARSERS:
        monkeypatch.setattr(api_module, name, spy(name))

    async def main():
        await call_all(FixtureApi(None, HOST))
        return threading.get_ident()

    loop_thread = asyncio.run(main())
    assert set(threads) == PARSERS
    assert loop_thread not in threads.values()


def test_parse_errors_still_propagate():
    async def main():
        api = FixtureApi(None, HOST)
        api.pages = {"groupMeetingReport": "club_search_none.html"}
        await api.report_score("1", "C", "1")

    with pytest.raises(ParseError):
        asyncio.run(main())


class FakeResponse:
    def __init__(self, status, body=b""):
        self.status, self._body = status, body
        self.content = self

    async def iter_chunked(self, size):
        yield self._body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class FakeSession:
    def __init__(self, status, body=b""):
        self.status, self.body, self.headers = status, body, None

    def get(self, url, **kwargs):
        self.headers = kwargs["headers"]
        return FakeResponse(self.status, self.body)


def test_requests_name_the_integration_and_its_project():
    session = FakeSession(200, b"ok")
    asyncio.run(api_module.NuLigaApi(session, HOST)._get(f"https://{HOST}/", 10))
    agent = session.headers["User-Agent"]
    assert agent.startswith(f"ha-nuliga/{api_module.VERSION} ")
    assert "https://github.com/StefanRiese/ha-nuliga" in agent


def test_user_agent_version_matches_the_manifest():
    manifest = Path(__file__).parent.parent / "custom_components" / "nuliga" / "manifest.json"
    assert json.loads(manifest.read_text())["version"] == api_module.VERSION


def test_access_denied_is_its_own_error():
    api = api_module.NuLigaApi(FakeSession(403), HOST)
    with pytest.raises(api_module.NuLigaBlocked):
        asyncio.run(api._get(f"https://{HOST}/", 10))
    assert issubclass(api_module.NuLigaBlocked, api_module.NuLigaError)


def test_other_http_errors_are_not_a_refusal():
    api = api_module.NuLigaApi(FakeSession(500), HOST)
    with pytest.raises(api_module.NuLigaError) as error:
        asyncio.run(api._get(f"https://{HOST}/", 10))
    assert not isinstance(error.value, api_module.NuLigaBlocked)


def empty_schedule(linked):
    return (
        "<h1>Spielplan (gesamt)</h1>"
        f'<a href="/wa/groupPage?displayTyp={linked}&amp;displayDetail=meetings&amp;group=1">'
        "Spielplan (Gesamt)</a>"
    ).encode()


class ViewApi(api_module.NuLigaApi):
    """Serves one page per displayTyp and records which were asked for."""

    def __init__(self, **pages):
        super().__init__(None, HOST)
        self.pages, self.asked = pages, []

    async def _get(self, url, limit):
        view = parse_qs(urlparse(url).query)["displayTyp"][0]
        self.asked.append(view)
        return self.pages[view]


SCHEDULE = (FIX / "group_meetings.html").read_bytes()


def test_regular_group_needs_one_schedule_request():
    api = ViewApi(vorrunde=SCHEDULE)
    assert asyncio.run(api.schedule("C", "1"))
    assert api.asked == ["vorrunde"]


def test_main_round_schedule_is_found_and_remembered_per_group():
    api = ViewApi(vorrunde=empty_schedule("rueckrunde"), rueckrunde=SCHEDULE)
    assert asyncio.run(api.schedule("C", "1"))
    assert api.asked == ["vorrunde", "rueckrunde"]
    api.asked.clear()
    assert asyncio.run(api.schedule("C", "1"))
    assert api.asked == ["rueckrunde"]
    api.asked.clear()
    assert asyncio.run(api.schedule("C", "2"))
    assert api.asked == ["vorrunde", "rueckrunde"]


def test_remembered_view_is_given_up_when_the_schedule_moves():
    api = ViewApi(vorrunde=empty_schedule("rueckrunde"), rueckrunde=SCHEDULE)
    asyncio.run(api.schedule("C", "1"))
    api.pages = {"vorrunde": SCHEDULE, "rueckrunde": empty_schedule("vorrunde")}
    api.asked.clear()
    assert asyncio.run(api.schedule("C", "1"))
    assert asyncio.run(api.schedule("C", "1"))
    assert api.asked == ["rueckrunde", "vorrunde", "vorrunde"]


@pytest.mark.parametrize(
    "page", [b"<h1>Wartung</h1>", empty_schedule("vorrunde"), empty_schedule("other")]
)
def test_unreadable_schedule_without_another_view_is_not_asked_twice(page):
    api = ViewApi(vorrunde=page)
    with pytest.raises(ParseError):
        asyncio.run(api.schedule("C", "1"))
    assert api.asked == ["vorrunde"]


def test_view_that_is_empty_too_is_not_remembered():
    api = ViewApi(vorrunde=empty_schedule("rueckrunde"), rueckrunde=empty_schedule("rueckrunde"))
    for _ in range(2):
        with pytest.raises(ParseError):
            asyncio.run(api.schedule("C", "1"))
    assert api.asked == ["vorrunde", "rueckrunde"] * 2


@pytest.mark.parametrize(
    "old, new",
    [(b"DTSTART", b"X-START"), (b":2026", b":abcd")],
    ids=["no start", "unreadable times"],
)
def test_unexpected_calendar_content_is_a_parse_error(old, new):
    raw = (FIX / "team_meetings.ics").read_bytes().replace(old, new)

    class Broken(FixtureApi):
        async def _get(self, url, limit):
            return raw

    with pytest.raises(ParseError):
        asyncio.run(Broken(None, HOST).meetings(f"https://{HOST}/team.ics"))


def test_impossible_time_in_the_schedule_is_a_parse_error():
    page = (FIX / "group_meetings_goals.html").read_bytes().replace(b"10:00", b"25:00")

    class Broken(FixtureApi):
        async def _get(self, url, limit):
            return page

    with pytest.raises(ParseError):
        asyncio.run(Broken(None, HOST).schedule("C", "1"))
