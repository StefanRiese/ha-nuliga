"""Parse public league pages (`groupPage`). Read-only; no personal data is kept."""

from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup

from .ics import TZ
from .models import (
    WALKOVER_POINTS,
    WITHDRAWN,
    ClubHit,
    ClubTeam,
    Goals,
    GroupTeam,
    Result,
    StandingsRow,
    TeamPortrait,
)

MAX_HTML_BYTES = 3_000_000
SCHEDULE_VIEWS = ("vorrunde", "rueckrunde")
_SCORE = re.compile(r"^(\d+):(\d+)$")


class ParseError(ValueError):
    """The page did not have the expected structure."""


def _tables(html: str):
    if len(html) > MAX_HTML_BYTES:
        raise ParseError("page too large")
    return BeautifulSoup(html, "html.parser").select("table.result-set")


def _text(node) -> str:
    return " ".join(node.get_text(" ", strip=True).split())


def parse_full_schedule_view(html: str) -> str | None:
    """The ``displayTyp`` that the page's own "Spielplan (Gesamt)" link points to."""
    if len(html) > MAX_HTML_BYTES:
        raise ParseError("page too large")
    for link in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        if _text(link).lower() == "spielplan (gesamt)":
            view = parse_qs(urlparse(link["href"]).query).get("displayTyp", [None])[0]
            if view in SCHEDULE_VIEWS:
                return view
    return None


def parse_schedule(html: str) -> list[Result]:
    """Rows of the 'Tag/Datum/Zeit/Ort/Nr./Heim/Gast' table.

    Date and weekday cells are blank for the 2nd+ match of a day, so the last
    seen date carries over. A trailing ``v`` after the time marks a rescheduled
    match (verlegt).
    """
    table = next(
        (t for t in _tables(html) if "Heimmannschaft" in _text(t.find("tr"))), None
    )
    if table is None:
        raise ParseError("schedule table not found")
    results, day = [], None
    for row in table.find_all("tr")[1:]:
        cells = row.find_all("td")
        if len(cells) < 8:
            continue
        date_text = _text(cells[1])
        if re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", date_text):
            day = date_text
        time_text = _text(cells[2])
        time_match = re.match(r"(\d{1,2}:\d{2})(\s*v)?", time_text)
        start = None
        if day and time_match:
            start = datetime.strptime(f"{day} {time_match[1]}", "%d.%m.%Y %H:%M").replace(
                tzinfo=TZ
            )
        number = _text(cells[4])
        if not number.isdigit():
            continue
        score_link = row.find("a", href=re.compile(r"groupMeetingReport"))
        score = _SCORE.match(_text(score_link)) if score_link else None
        report_id = None
        if score_link:
            report_id = parse_qs(urlparse(score_link["href"]).query).get(
                "meeting", [None]
            )[0]
        home_points = int(score[1]) if score else None
        away_points = int(score[2]) if score else None
        status = None
        if score is None:
            code = _text(cells[7])
            if code in WALKOVER_POINTS or code in WITHDRAWN:
                status = code
                home_points, away_points = WALKOVER_POINTS.get(code, (None, None))
        results.append(
            Result(
                number=int(number),
                start=start,
                venue_code=_text(cells[3]),
                home=_text(cells[5]),
                away=_text(cells[6]),
                home_points=home_points,
                away_points=away_points,
                rescheduled=bool(time_match and time_match[2]),
                report_id=report_id,
                status=status,
            )
        )
    return results


def parse_standings(html: str) -> list[StandingsRow]:
    table = next((t for t in _tables(html) if "Rang" in _text(t.find("tr"))), None)
    if table is None:
        raise ParseError("standings table not found")
    # Leagues that count goals have "Tore" and "+/-" columns before "Punkte", so the
    # points are found by their header. Counted from the end, where they stand.
    headers = [_text(c) for c in table.find("tr").find_all(["th", "td"])]
    if "Punkte" not in headers:
        raise ParseError("points column not found")
    points_column = headers.index("Punkte") - len(headers)
    rows = []
    for row in table.find_all("tr")[1:]:
        cells = [_text(c) for c in row.find_all("td")]
        values = [v for v in cells if v]
        # rank, team, played, won, drawn, lost, then goals (not in every league) and points
        if len(values) < 7 or not values[0].isdigit():
            continue
        points = _SCORE.match(cells[points_column])
        if not points or not all(v.isdigit() for v in values[2:6]):
            continue
        rows.append(
            StandingsRow(
                rank=int(values[0]),
                team=values[1],
                played=int(values[2]),
                won=int(values[3]),
                drawn=int(values[4]),
                lost=int(values[5]),
                points_for=int(points[1]),
                points_against=int(points[2]),
            )
        )
    if not rows:
        raise ParseError("no standings rows")
    return rows


# A regular season section ends in the season: "2026/2027" (HHV) or "2026/27" (BHV).
# Friendly, tournament and qualification sections are told apart by name, not by this.
_REGULAR_SEASON = re.compile(r"\d{4}/(?:\d{4}|\d{2})$")
_SKIP_SECTIONS = ("Freundschaft", "Turnier", "Qualifikation")
_DATE_PREFIX = re.compile(r"^\d{2}\.\d{2}\.\d{4}")


def _query(href: str) -> dict[str, list[str]]:
    return parse_qs(urlparse(href).query)


def parse_club_teams(html: str) -> tuple[str, list[ClubTeam]]:
    """Club name and its teams in regular-season leagues.

    Friendly matches, tournaments, qualification rounds and tournament-day
    groups (league name starting with a date) are skipped. The coach column
    is never read.
    """
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1")
    club = _text(heading).split("Mannschaften und Ligeneinteilung")[0].strip() if heading else ""
    table = soup.select_one("table.result-set")
    if table is None or not club:
        raise ParseError("club team table not found")
    teams, section = [], ""
    for row in table.find_all("tr"):
        cells = row.find_all("td")
        if len(cells) == 1:
            section = _text(cells[0])
            continue
        if len(cells) < 2 or not _REGULAR_SEASON.search(section):
            continue
        if any(word in section for word in _SKIP_SECTIONS):
            continue
        link = cells[1].find("a", href=re.compile(r"groupPage"))
        label, league = _text(cells[0]), _text(cells[1])
        if link is None or label == "Mannschaft" or _DATE_PREFIX.match(league):
            continue
        query = _query(link["href"])
        championship, group = query.get("championship", [""])[0], query.get("group", [""])[0]
        if championship and group.isdigit():
            teams.append(ClubTeam(label, league, championship, group))
    if not teams:
        raise ParseError("no teams found")
    return club, teams


def parse_group_teams(html: str) -> list[GroupTeam]:
    soup = BeautifulSoup(html, "html.parser")
    seen, teams = set(), []
    for link in soup.find_all("a", href=re.compile(r"teamPortrait")):
        teamtable = _query(link["href"]).get("teamtable", [""])[0]
        if teamtable.isdigit() and teamtable not in seen:
            seen.add(teamtable)
            teams.append(GroupTeam(_text(link), teamtable))
    if not teams:
        raise ParseError("no teams on league page")
    return teams


def parse_team_portrait(html: str, host: str) -> TeamPortrait:
    """The public calendar link of a team. It must stay on the same portal."""
    soup = BeautifulSoup(html, "html.parser")
    for link in soup.find_all("a", href=re.compile(r"getTeamMeetingsWebcal")):
        url = urlparse(link["href"])
        if url.scheme == "https" and url.netloc == host:
            return TeamPortrait(link["href"])
    raise ParseError("calendar link not found")


_FINAL = re.compile(r"(\d+):(\d+)(?:\s*\((\d+):(\d+)\))?")


def parse_report_score(html: str) -> Goals:
    """Final and half-time score from a match report.

    Only the ``Ergebnis`` row is read. The report also lists referees,
    timekeepers and every scorer; none of that is touched or kept.
    """
    if len(html) > MAX_HTML_BYTES:
        raise ParseError("page too large")
    soup = BeautifulSoup(html, "html.parser")
    for label in soup.find_all("td"):
        if _text(label) != "Ergebnis":
            continue
        value = label.find_next_sibling("td")
        match = _FINAL.fullmatch(_text(value)) if value else None
        if match:
            home, away, half_home, half_away = match.groups()
            return Goals(
                int(home),
                int(away),
                int(half_home) if half_home else None,
                int(half_away) if half_away else None,
            )
    raise ParseError("result not found")


_FEDERATION = re.compile(r"[?&]federation=([A-Za-z0-9]+)")


def parse_federation(html: str) -> str:
    """The federation code of a portal (e.g. ``HHV``), needed for club searches."""
    match = _FEDERATION.search(html)
    if match is None:
        raise ParseError("federation not found")
    return match.group(1)


def parse_club_search(html: str) -> list[ClubHit]:
    """Clubs of a search result. Contact details in the result are never read."""
    if len(html) > MAX_HTML_BYTES:
        raise ParseError("page too large")
    soup = BeautifulSoup(html, "html.parser")
    hits, seen = [], set()
    for link in soup.find_all("a", href=re.compile(r"clubInfoDisplay")):
        club = _query(link["href"]).get("club", [""])[0]
        name = _text(link)
        if not club.isdigit() or not name or club in seen:
            continue
        seen.add(club)
        cell = link.find_parent("td")
        number = re.search(r"\((\d+)\)", _text(cell).replace(name, "", 1)) if cell else None
        hits.append(ClubHit(name, club, number.group(1) if number else None))
    return hits
