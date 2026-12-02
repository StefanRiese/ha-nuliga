"""Small HTTP layer. Only https portals under liga.nu, no redirects, bounded size."""

from __future__ import annotations

import re
from urllib.parse import quote, urlencode, urlparse

import aiohttp

from .html import (
    MAX_HTML_BYTES,
    parse_club_search,
    parse_club_teams,
    parse_federation,
    parse_group_teams,
    parse_report_score,
    parse_schedule,
    parse_standings,
    parse_team_portrait,
)
from .ics import MAX_ICS_BYTES, parse_team_calendar

APP_PATH = "/cgi-bin/WebObjects/nuLigaHBDE.woa/wa/"  # handball
_HOST = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)*\.liga\.nu$")
USER_AGENT = "ha-nuliga"


class NuLigaError(Exception):
    """Fetching failed. The message never contains URLs or tokens."""


def valid_host(host: str) -> bool:
    return bool(_HOST.fullmatch(host))


def normalize_host(value: str) -> str:
    """Accept 'hhv-handball.liga.nu' or a full URL of that portal."""
    value = value.strip().lower()
    if "//" in value:
        value = urlparse(value).netloc
    return value.rstrip("/")


class NuLigaApi:
    def __init__(self, session: aiohttp.ClientSession, host: str) -> None:
        if not valid_host(host):
            raise NuLigaError("invalid portal")
        self._session, self.host = session, host

    def _url(self, page: str, **params: str) -> str:
        return f"https://{self.host}{APP_PATH}{page}?{urlencode(params, quote_via=quote)}"

    async def _get(self, url: str, limit: int) -> bytes:
        if urlparse(url).netloc != self.host:
            raise NuLigaError("foreign host")
        try:
            async with self._session.get(
                url,
                timeout=aiohttp.ClientTimeout(total=20),
                allow_redirects=False,
                headers={"User-Agent": USER_AGENT},
            ) as response:
                if response.status != 200:
                    raise NuLigaError(f"HTTP {response.status}")
                chunks, total = [], 0
                async for chunk in response.content.iter_chunked(64 * 1024):
                    total += len(chunk)
                    if total > limit:
                        raise NuLigaError("response too large")
                    chunks.append(chunk)
                return b"".join(chunks)
        except (aiohttp.ClientError, TimeoutError):
            raise NuLigaError("cannot connect") from None

    async def _html(self, url: str) -> str:
        return (await self._get(url, MAX_HTML_BYTES)).decode("utf-8", errors="replace")

    async def search_clubs(self, term: str):
        """Clubs whose name contains ``term`` (the portal's own search)."""
        federation = parse_federation(await self._html(f"https://{self.host}/"))
        html = await self._html(
            self._url("clubSearch", federation=federation, federations=federation, searchFor=term)
        )
        return parse_club_search(html)

    async def club_teams(self, club: str):
        return parse_club_teams(await self._html(self._url("clubTeams", club=club)))

    async def group_teams(self, championship: str, group: str):
        html = await self._html(self._url("groupPage", championship=championship, group=group))
        return parse_group_teams(html)

    async def team_portrait(self, teamtable: str, championship: str, group: str):
        html = await self._html(
            self._url("teamPortrait", teamtable=teamtable, championship=championship, group=group)
        )
        return parse_team_portrait(html, self.host)

    async def standings(self, championship: str, group: str):
        html = await self._html(self._url("groupPage", championship=championship, group=group))
        return parse_standings(html)

    async def schedule(self, championship: str, group: str):
        html = await self._html(
            self._url(
                "groupPage",
                displayTyp="vorrunde",
                displayDetail="meetings",
                championship=championship,
                group=group,
            )
        )
        return parse_schedule(html)

    async def report_score(self, report_id: str, championship: str, group: str):
        if not report_id.isdigit():
            raise NuLigaError("invalid report")
        html = await self._html(
            self._url(
                "groupMeetingReport", meeting=report_id, championship=championship, group=group
            )
        )
        return parse_report_score(html)

    async def meetings(self, ics_url: str):
        return parse_team_calendar(await self._get(ics_url, MAX_ICS_BYTES))
