from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from nuliga_client import (  # noqa: E402
    ParseError,
    parse_club_teams,
    parse_group_teams,
    parse_schedule,
    parse_standings,
    parse_team_calendar,
    parse_team_portrait,
)
from nuliga_client.ics import TZ  # noqa: E402
from nuliga_client.logic import (  # noqa: E402
    detect_changes,
    last_result,
    league_week,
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


def test_club_teams_with_short_season_as_on_the_bhv_portal():
    # BHV (Bavaria) writes "BHV 2026/27" where HHV writes "HHV 2026/2027" (issue #1).
    html = read("club_teams.html").replace("2026/2027", "2026/27")
    assert parse_club_teams(html) == parse_club_teams(read("club_teams.html"))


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


def test_report_score_reads_only_the_result():
    from nuliga_client import Goals, parse_report_score

    assert parse_report_score(read("report_result.html")) == Goals(22, 18, 8, 6)
    assert parse_report_score("<table><tr><td>Ergebnis</td><td>3:1</td></tr></table>") == Goals(3, 1)
    with pytest.raises(ParseError):
        parse_report_score("<html><body>kein Ergebnis</body></html>")
    with pytest.raises(ParseError):
        parse_report_score("<table><tr><td>Ergebnis</td><td>noch nicht</td></tr></table>")


def test_goal_totals_season_end_and_today():
    from dataclasses import replace

    from nuliga_client import Goals
    from nuliga_client.logic import goal_totals, goals_of, is_match_today, minutes_until, season_ended

    results = parse_schedule(read("group_meetings.html"))
    mine = [r for r in results if r.played and TEAM in (r.home, r.away)]
    goals = {r.report_id: Goals(20, 10) for r in mine}
    home = next(r for r in mine if r.home == TEAM)
    away = next(r for r in mine if r.away == TEAM)
    assert goals_of(home, goals, TEAM) == (20, 10)
    assert goals_of(away, goals, TEAM) == (10, 20)
    assert goals_of(home, {}, TEAM) is None
    totals = goal_totals(results, goals, TEAM)
    assert totals["goal_difference"] == totals["goals_for"] - totals["goals_against"]
    assert goal_totals(results, {}, TEAM) is None  # incomplete reports: no partial totals

    meetings = parse_team_calendar((FIX / "team_meetings.ics").read_bytes())
    assert season_ended(meetings, meetings[-1].end + timedelta(days=22))
    assert not season_ended(meetings, meetings[-1].end + timedelta(days=5))
    assert not season_ended(meetings, meetings[0].start)
    assert not season_ended([], datetime(2027, 1, 1, tzinfo=TZ))
    assert not season_ended([replace(m, cancelled=True) for m in meetings], datetime(2030, 1, 1, tzinfo=TZ))

    first = meetings[0]
    assert is_match_today(meetings, first.start - timedelta(hours=3))
    assert is_match_today(meetings, first.start + timedelta(minutes=10))
    assert not is_match_today(meetings, first.start + timedelta(days=2))
    assert minutes_until(first, first.start - timedelta(minutes=90, seconds=30)) == 90
    assert minutes_until(first, first.start + timedelta(minutes=5)) == 0


def test_results_of_other_teams_are_left_out():
    from dataclasses import replace

    meetings = parse_team_calendar((FIX / "team_meetings.ics").read_bytes())
    results = parse_schedule(read("group_meetings.html"))
    now = datetime(2026, 12, 2, tzinfo=TZ)
    foreign = next(r for r in results if not r.played and TEAM not in (r.home, r.away))
    updated = [replace(r, home_points=2, away_points=0) if r is foreign else r for r in results]
    assert detect_changes(meetings, meetings, results, updated, now)[0]["change"] == "result"
    assert detect_changes(meetings, meetings, results, updated, now, TEAM) == []


def test_club_search_results():
    from nuliga_client import ClubHit, parse_club_search, parse_federation

    one = parse_club_search(read("club_search_one.html"))
    assert one == [ClubHit("TuS Griesheim", "69708", "18130")]

    many = parse_club_search(read("club_search_many.html"))
    assert len(many) == 24
    assert len({h.club for h in many}) == 24  # distinct clubs
    biblis = next(h for h in many if h.name == "TG Biblis")
    assert (biblis.club.isdigit(), biblis.number) == (True, "18107")

    assert parse_club_search(read("club_search_none.html")) == []
    assert parse_federation(read("portal_root.html")) == "HHV"
    with pytest.raises(ParseError):
        parse_federation("<html><body>no links</body></html>")


def test_club_search_keeps_no_contact_data():
    html = read("club_search_many.html")
    assert "@" not in html and "encodeEmail" not in html


def test_form_and_streak():
    from nuliga_client.logic import form, streak

    results = parse_schedule(read("group_meetings.html"))
    outcomes = form(results, TEAM)
    played = [r for r in results if r.played and TEAM in (r.home, r.away)]
    assert 0 < len(outcomes) <= 5 and set(outcomes) <= {"win", "draw", "loss"}
    assert form(results, TEAM, count=2) == outcomes[-2:]  # newest results are kept
    assert len(form(results, TEAM, count=99)) == len(played)
    assert form(results, "Nobody") == []

    assert streak([]) == (None, 0)
    assert streak(["win", "loss", "loss", "loss"]) == ("loss", 3)
    assert streak(["loss", "win"]) == ("win", 1)
    assert streak(["win", "win", "win"]) == ("win", 3)


def test_previous_meeting_is_the_first_round():
    from nuliga_client.logic import previous_meeting

    results = parse_schedule(read("group_meetings.html"))
    opponent = "JSGmE Zwingenberg/Alsbach"
    pair = sorted(
        (r for r in results if {r.home, r.away} == {TEAM, opponent}), key=lambda r: r.start
    )
    first, second = pair
    assert first.played and not second.played  # round one is done, the return game is not
    found = previous_meeting(results, TEAM, opponent, second.start)
    assert found == first
    # for the first game itself there is nothing earlier
    assert previous_meeting(results, TEAM, opponent, first.start) is None
    # a pair that has not played yet has no previous meeting
    assert previous_meeting(results, TEAM, "TG Eberstadt II", datetime(2030, 1, 1, tzinfo=TZ)) is None
    assert previous_meeting(results, TEAM, "Somebody else", datetime(2030, 1, 1, tzinfo=TZ)) is None


def test_walkover_results_count_like_the_table():
    from nuliga_client.logic import goal_totals, outcome

    results = parse_schedule(read("group_meetings.html"))
    by_number = {r.number: r for r in results}
    erbach = by_number[40]  # SV Erbach did not show up (NH): TuS Griesheim wins 2:0
    assert (erbach.status, erbach.walkover, erbach.played) == ("NH", True, True)
    assert (erbach.home_points, erbach.away_points) == (0, 2)
    assert outcome(erbach, TEAM) == "win"
    assert by_number[4].status is None and not by_number[4].walkover

    # our record from the results agrees with the table: 7 played, 3 wins, 4 losses
    mine = [r for r in results if r.played and TEAM in (r.home, r.away)]
    counts = [outcome(r, TEAM) for r in mine]
    row = standing_of(parse_standings(read("group_page.html")), TEAM)
    assert (len(mine), counts.count("win"), counts.count("draw"), counts.count("loss")) == (
        row.played,
        row.won,
        row.drawn,
        row.lost,
    )
    # no match report exists for a walkover, and that must not block the goal totals
    from nuliga_client import Goals

    goals = {r.report_id: Goals(20, 10) for r in mine if r.report_id}
    assert goal_totals(results, goals, TEAM) is not None


def test_status_codes():
    from nuliga_client.models import WALKOVER_POINTS, WITHDRAWN

    html = """<table class="result-set"><tr><td>Tag</td><td>Datum</td><td>Zeit</td><td>Ort</td>
    <td>Nr.</td><td>Heimmannschaft</td><td>Gastmannschaft</td><td></td></tr>{rows}</table>"""
    row = ("<tr><td>Sa</td><td>01.11.2026</td><td>10:00</td><td>1</td><td>{n}</td><td>A</td><td>B</td>"
           "<td title='x'>{code}</td></tr>")
    rows = "".join(row.format(n=i, code=c) for i, c in enumerate(["NH", "NG", "WH", "WG", "ZH", "ZG", "??"], 1))
    parsed = {r.number: r for r in parse_schedule(html.format(rows=rows))}
    assert [(parsed[i].home_points, parsed[i].away_points) for i in (1, 2, 3, 4)] == [(0, 2), (2, 0), (0, 2), (2, 0)]
    for number in (5, 6):  # withdrawn team: void, no points
        assert parsed[number].status in WITHDRAWN and not parsed[number].played
    assert parsed[7].status is None and not parsed[7].played  # unknown code: left alone
    assert set(WALKOVER_POINTS) == {"NH", "NG", "WH", "WG"}


def test_cancelled_and_reinstated_matches():
    meetings = parse_team_calendar((FIX / "team_meetings.ics").read_bytes())
    now = datetime(2026, 12, 2, tzinfo=TZ)
    match = next(m for m in meetings if m.start > now)
    off = replace(match, cancelled=True)
    moved_off = replace(off, start=off.start + timedelta(hours=1))

    def kinds(old, new):
        return [c["change"] for c in detect_changes(old, new, [], [], now)]

    assert kinds([], [off]) == []  # never announced, so its cancellation is no news
    assert kinds([off], [match]) == ["added"]  # takes place after all
    assert kinds([off], [moved_off]) == []
    assert kinds([match], [moved_off]) == ["cancelled"]


def test_void_matches_are_not_in_the_league_week():
    match = next(r for r in parse_schedule(read("group_meetings.html")) if r.start)
    void = replace(match, home_points=None, away_points=None, status="ZH")
    assert void.void and not match.void
    assert league_week([match, void], match.start) == [match]


def test_standings_skip_a_row_without_numbers():
    page = read("group_page_goals.html")
    broken = page.replace('<td align="center">4</td>', '<td align="center">-</td>', 1)
    assert broken != page
    assert len(parse_standings(broken)) == len(parse_standings(page)) - 1
