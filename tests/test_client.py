import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "custom_components" / "nuliga"))
from client import ParseError, parse_schedule, parse_standings, parse_team_calendar  # noqa: E402

FIX = Path(__file__).parent / "fixtures"
TEAM = "TuS Griesheim"


def test_calendar_meetings():
    meetings = parse_team_calendar((FIX / "team_meetings.ics").read_bytes())
    assert len(meetings) == 14
    assert meetings == sorted(meetings, key=lambda m: m.start)
    assert all(m.involves(TEAM) for m in meetings)
    first = meetings[0]
    assert first.league.startswith("Männliche E-Jugend")
    assert first.number == 4 and first.home == TEAM
    assert first.venue.startswith("Gerhart-Hauptmann-Schule")
    assert first.start.tzinfo is not None and first.start.hour == 10


def test_calendar_rejects_truncated_feed():
    raw = (FIX / "team_meetings.ics").read_bytes()
    with pytest.raises(ValueError):
        parse_team_calendar(raw[:-30])


def test_schedule_results_and_carry_over_dates():
    rows = parse_schedule((FIX / "group_meetings.html").read_text())
    assert len(rows) >= 50
    by_number = {r.number: r for r in rows}
    played = by_number[4]
    assert (played.home, played.home_points, played.away_points) == (TEAM, 2, 0)
    assert played.start.day == 13 and played.start.hour == 10
    second_same_day = by_number[3]  # date cell blank in HTML
    assert second_same_day.start.day == 13 and second_same_day.start.hour == 12
    assert by_number[53].played is False and by_number[53].home_points is None


def test_schedule_marks_rescheduled():
    rows = parse_schedule((FIX / "group_page.html").read_text())
    assert any(r.rescheduled for r in rows)


def test_standings():
    rows = parse_standings((FIX / "group_page.html").read_text())
    assert [r.rank for r in rows] == list(range(1, len(rows) + 1))
    griesheim = next(r for r in rows if r.team == TEAM)
    assert (griesheim.rank, griesheim.won, griesheim.lost) == (5, 3, 4)
    assert all(r.won + r.drawn + r.lost == r.played for r in rows)


def test_wrong_page_raises():
    with pytest.raises(ParseError):
        parse_standings("<html><body>nothing</body></html>")
    with pytest.raises(ParseError):
        parse_schedule("<html><body>nothing</body></html>")
