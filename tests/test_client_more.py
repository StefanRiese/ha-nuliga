import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "custom_components" / "nuliga"))
from client import (  # noqa: E402
    ParseError,
    parse_club_teams,
    parse_group_teams,
    parse_schedule,
    parse_standings,
    parse_team_calendar,
    parse_team_portrait,
)
from client.ics import TZ  # noqa: E402
from client.logic import (  # noqa: E402
    detect_changes,
    last_result,
    next_meeting,
    outcome,
    result_for,
    standing_of,
)

FIX = Path(__file__).parent / "fixtures"
TEAM = "TuS Griesheim"


def read(name):
    return (FIX / name).read_text(encoding="utf-8")


def test_club_teams_only_regular_season():
    club, teams = parse_club_teams(read("club_teams.html"))
    assert club == TEAM
    labels = {t.label for t in teams}
    assert "männliche Jugend E" in labels and "männliche Jugend E II" in labels
    assert not any("Freundschaftsspiel" in t.league or "Quali" in t.league for t in teams)
    assert not any(t.league[:2].isdigit() for t in teams)  # tournament days
    e1 = next(t for t in teams if t.label == "männliche Jugend E")
    assert (e1.group, e1.championship) == ("492433", "Darmstadt 26/27")


def test_group_teams_and_portrait():
    teams = parse_group_teams(read("group_page.html"))
    assert next(t for t in teams if t.name == TEAM).teamtable == "2237065"
    portrait = parse_team_portrait(read("team_portrait.html"), "hhv-handball.liga.nu")
    assert portrait.ics_url.startswith("https://hhv-handball.liga.nu/")
    with pytest.raises(ParseError):
        parse_team_portrait(read("team_portrait.html"), "evil.example")


def test_outcome_and_last_result():
    results = parse_schedule(read("group_meetings.html"))
    last = last_result(results, TEAM)
    assert last is not None and last.played
    assert outcome(last, TEAM) in {"win", "draw", "loss"}
    game4 = result_for(results, 4)
    assert outcome(game4, TEAM) == "win"          # 2:0 at home
    assert outcome(game4, "JSGmE Zwingenberg/Alsbach") == "loss"
    assert outcome(game4, "Somebody else") is None
    assert outcome(result_for(results, 53), TEAM) is None  # not played


def test_standing_of():
    row = standing_of(parse_standings(read("group_page.html")), TEAM)
    assert row is not None and row.rank == 5


def test_next_meeting_skips_past_and_cancelled():
    meetings = parse_team_calendar((FIX / "team_meetings.ics").read_bytes())
    now = meetings[2].start - timedelta(hours=1)
    assert next_meeting(meetings, now) == meetings[2]
    assert next_meeting(meetings, meetings[-1].end + timedelta(days=1)) is None


def test_detect_changes():
    meetings = parse_team_calendar((FIX / "team_meetings.ics").read_bytes())
    results = parse_schedule(read("group_meetings.html"))
    now = datetime(2026, 12, 2, tzinfo=TZ)
    assert detect_changes(meetings, meetings, results, results, now) == []
    from dataclasses import replace

    upcoming = next(m for m in meetings if m.start > now)
    moved = [replace(m, start=m.start + timedelta(days=1), end=m.end + timedelta(days=1)) if m is upcoming else m for m in meetings]
    cancelled = [replace(m, cancelled=True) if m is upcoming else m for m in meetings]
    changes = detect_changes(meetings, moved, results, results, now)
    assert [c["change"] for c in changes] == ["rescheduled"]
    assert [c["change"] for c in detect_changes(meetings, cancelled, results, results, now)] == ["cancelled"]
    assert [c["change"] for c in detect_changes(meetings[:-1], meetings, results, results, now)] == ["added"]
    assert [c["change"] for c in detect_changes(meetings, meetings[:-1], results, results, now)] == ["cancelled"]
    new_result = replace(next(r for r in results if not r.played), home_points=2, away_points=0)
    updated = [new_result if r.number == new_result.number else r for r in results]
    assert detect_changes(meetings, meetings, results, updated, now)[0]["change"] == "result"
