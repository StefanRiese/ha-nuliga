"""NuLigaApi parses pages off the event loop (HACS review: no blocking parse on the loop)."""

import asyncio
import threading
from pathlib import Path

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
