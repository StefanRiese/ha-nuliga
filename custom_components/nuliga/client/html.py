"""Parse public league pages (`groupPage`). Read-only; no personal data is kept."""

from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup

from .ics import TZ
from .models import Result, StandingsRow

MAX_HTML_BYTES = 3_000_000
_SCORE = re.compile(r"^(\d+):(\d+)$")


class ParseError(ValueError):
    """The page did not have the expected structure."""


def _tables(html: str):
    if len(html) > MAX_HTML_BYTES:
        raise ParseError("page too large")
    return BeautifulSoup(html, "html.parser").select("table.result-set")


def _text(node) -> str:
    return " ".join(node.get_text(" ", strip=True).split())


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
        results.append(
            Result(
                number=int(number),
                start=start,
                venue_code=_text(cells[3]),
                home=_text(cells[5]),
                away=_text(cells[6]),
                home_points=int(score[1]) if score else None,
                away_points=int(score[2]) if score else None,
                rescheduled=bool(time_match and time_match[2]),
                report_id=report_id,
            )
        )
    return results


def parse_standings(html: str) -> list[StandingsRow]:
    table = next((t for t in _tables(html) if "Rang" in _text(t.find("tr"))), None)
    if table is None:
        raise ParseError("standings table not found")
    rows = []
    for row in table.find_all("tr")[1:]:
        values = [_text(c) for c in row.find_all("td")]
        values = [v for v in values if v]
        # rank, team, played, won, drawn, lost, "for:against"
        if len(values) < 7 or not values[0].isdigit():
            continue
        points = _SCORE.match(values[6])
        if not points:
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
