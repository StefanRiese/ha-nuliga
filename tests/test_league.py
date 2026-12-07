from datetime import datetime
from pathlib import Path

from nuliga_client import parse_schedule, parse_standings
from nuliga_client.ics import TZ
from dataclasses import replace

from nuliga_client.logic import league_week, rank_change, standing_gaps, table_change

FIX = Path(__file__).parent / "fixtures"


def standings():
    return parse_standings((FIX / "group_page.html").read_text(encoding="utf-8"))


def test_gaps_to_leader_above_and_below() -> None:
    gaps = standing_gaps(standings(), "TuS Griesheim")
    assert gaps == {
        "points_to_leader": 6,
        "team_above": "TG Biblis",
        "points_to_above": 0,  # level on points with the team above
        "team_below": "JSG Groß-Rohrheim/Gernsheim",
        "points_to_below": 1,
    }


def test_gaps_of_leader_and_last_team() -> None:
    rows = standings()
    leader = standing_gaps(rows, "JSG Lorsch/Einhausen")
    assert leader["points_to_leader"] == 0 and "team_above" not in leader
    last = standing_gaps(rows, "SV Erbach")
    assert "team_below" not in last and last["team_above"] == "JSGmE Zwingenberg/Alsbach"
    assert standing_gaps(rows, "unknown") is None


def test_rank_change_compares_with_the_last_earlier_matchday() -> None:
    history = {3: 6, 4: 5, 5: 5}
    assert rank_change(history, 6, 4) == 1  # up from 5 to 4
    assert rank_change(history, 6, 7) == -2  # down from 5 to 7
    assert rank_change(history, 3, 6) is None  # nothing earlier
    assert rank_change({}, 1, 1) is None
    assert rank_change({2: 3, 5: 4}, 7, 4) == 0  # skips matchdays that were never seen


def test_league_week_holds_all_matches_of_that_week() -> None:
    results = parse_schedule((FIX / "group_meetings.html").read_text(encoding="utf-8"))
    week = league_week(results, datetime(2026, 12, 6, 10, tzinfo=TZ))  # a Sunday
    assert [r.number for r in week] == [25, 28, 27, 26]
    assert week == sorted(week, key=lambda r: (r.start, r.number))
    # a week without matches is empty, not an error
    assert league_week(results, datetime(2026, 12, 21, tzinfo=TZ)) == []
    assert league_week(results, None) == []
    # Saturday and Sunday of one weekend belong together
    saturday = league_week(results, datetime(2026, 11, 14, 12, tzinfo=TZ))
    assert {r.start.date().isoformat() for r in saturday} == {"2026-11-14", "2026-11-15"}


def test_table_change_reports_place_and_points() -> None:
    old = standings()
    assert table_change(old, old, "TuS Griesheim") is None
    new = [replace(r, points_for=r.points_for + 2) if r.team == "SV Erbach" else r for r in old]
    assert table_change(old, new, "TuS Griesheim") is None  # not our place or points
    up = [
        replace(r, points_for=8, rank=4) if r.team == "TuS Griesheim"
        else replace(r, rank=5) if r.team == "TG Biblis" else r
        for r in old
    ]
    change = table_change(old, up, "TuS Griesheim")
    assert change["places"] == 1 and change["rank"] == 4 and change["previous_rank"] == 5
    assert change["points"].startswith("8:") and change["previous_points"].startswith("6:")
    points_only = [replace(r, points_for=8) if r.team == "TuS Griesheim" else r for r in old]
    assert table_change(old, points_only, "TuS Griesheim")["places"] == 0
    assert table_change(None, old, "TuS Griesheim") is None
    assert table_change(old, old, "unknown team") is None


def test_head_to_head_lists_both_rounds_per_opponent() -> None:
    from nuliga_client.logic import head_to_head

    results = parse_schedule((FIX / "group_meetings.html").read_text(encoding="utf-8"))
    rows = head_to_head(results, {}, standings(), "TuS Griesheim")
    mine = [r for r in results if "TuS Griesheim" in (r.home, r.away)]
    legs = [leg for row in rows for leg in (row["first"], row["second"]) if leg]
    assert len(legs) == len(mine)
    assert [row["rank"] for row in rows] == sorted(row["rank"] for row in rows)
    assert sum(1 for leg in legs if leg["outcome"] != "open") == sum(r.played for r in mine)
    for row in rows:
        if row["first"] and row["second"]:
            assert row["first"]["date"] <= row["second"]["date"]
