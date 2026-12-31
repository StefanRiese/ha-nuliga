"""Derived values and change detection. Pure functions, no I/O."""

from __future__ import annotations

from datetime import datetime, timedelta

from .models import Goals, Meeting, Result, StandingsRow


def next_meeting(meetings: list[Meeting], now: datetime) -> Meeting | None:
    upcoming = [m for m in meetings if m.end > now and not m.cancelled]
    return min(upcoming, key=lambda m: m.start, default=None)


def outcome(result: Result, team: str) -> str | None:
    """'win', 'draw' or 'loss' from the team's point of view, by league points."""
    if not result.played or team not in (result.home, result.away):
        return None
    mine, theirs = (
        (result.home_points, result.away_points)
        if result.home == team
        else (result.away_points, result.home_points)
    )
    return "win" if mine > theirs else "loss" if mine < theirs else "draw"


def last_result(results: list[Result], team: str) -> Result | None:
    played = [
        r for r in results if r.played and r.start is not None and team in (r.home, r.away)
    ]
    return max(played, key=lambda r: r.start, default=None)


def standing_of(standings: list[StandingsRow], team: str) -> StandingsRow | None:
    return next((row for row in standings if row.team == team), None)


def result_for(results: list[Result], number: int | None) -> Result | None:
    return next((r for r in results if number is not None and r.number == number), None)


def detect_changes(
    old_meetings: list[Meeting],
    new_meetings: list[Meeting],
    old_results: list[Result],
    new_results: list[Result],
    now: datetime,
    team: str | None = None,
) -> list[dict]:
    """Added, rescheduled, cancelled matches and new results. Past matches are ignored.

    A cancelled match that takes place after all counts as added.

    With ``team``, results of other teams in the league are left out.
    """
    changes: list[dict] = []
    before = {m.uid: m for m in old_meetings}
    for meeting in new_meetings:
        previous = before.get(meeting.uid)
        if meeting.end <= now and (previous is None or previous.end <= now):
            continue
        base = {"number": meeting.number, "home": meeting.home, "away": meeting.away}
        if meeting.cancelled and (previous is None or previous.cancelled):
            continue  # was never announced, or its cancellation already was
        if previous is None or (previous.cancelled and not meeting.cancelled):
            changes.append({**base, "change": "added", "start": meeting.start.isoformat()})
        elif meeting.cancelled:
            changes.append({**base, "change": "cancelled", "start": previous.start.isoformat()})
        elif previous.start != meeting.start or previous.venue != meeting.venue:
            changes.append(
                {
                    **base,
                    "change": "rescheduled",
                    "start": meeting.start.isoformat(),
                    "previous_start": previous.start.isoformat(),
                    "venue": meeting.venue,
                    "previous_venue": previous.venue,
                }
            )
    after = {m.uid for m in new_meetings}
    for uid, meeting in before.items():
        if uid not in after and meeting.end > now and not meeting.cancelled:
            changes.append(
                {
                    "number": meeting.number,
                    "home": meeting.home,
                    "away": meeting.away,
                    "change": "cancelled",
                    "start": meeting.start.isoformat(),
                }
            )
    earlier = {r.number: r for r in old_results}
    for result in new_results:
        previous = earlier.get(result.number)
        if team is not None and team not in (result.home, result.away):
            continue
        if result.played and (
            previous is None
            or (previous.home_points, previous.away_points)
            != (result.home_points, result.away_points)
        ):
            change = {
                "number": result.number,
                "home": result.home,
                "away": result.away,
                "change": "result",
                "score": f"{result.home_points}:{result.away_points}",
            }
            if result.walkover:
                change["walkover"] = True
            changes.append(change)
    return changes


def goals_of(result: Result, goals: dict[str, Goals], team: str) -> tuple[int, int] | None:
    """(scored, conceded) of ``team`` in a played match, if its report was read."""
    found = goals.get(result.report_id or "")
    if found is None or team not in (result.home, result.away):
        return None
    return (found.home, found.away) if result.home == team else (found.away, found.home)


def goal_totals(results: list[Result], goals: dict[str, Goals], team: str) -> dict | None:
    """Goals scored and conceded over all played matches, only if every report is known."""
    # a walkover has no match report and so no goals; it does not block the totals
    played = [r for r in results if r.played and not r.walkover and team in (r.home, r.away)]
    pairs = [goals_of(r, goals, team) for r in played]
    if not played or any(p is None for p in pairs):
        return None
    scored, conceded = sum(p[0] for p in pairs), sum(p[1] for p in pairs)
    return {"goals_for": scored, "goals_against": conceded, "goal_difference": scored - conceded}


def season_ended(meetings: list[Meeting], now: datetime, grace_days: int = 21) -> bool:
    """No upcoming match, and the last one ended more than ``grace_days`` ago."""
    live = [m for m in meetings if not m.cancelled]
    if not live or any(m.end > now for m in live):
        return False
    return now - max(m.end for m in live) > timedelta(days=grace_days)


def match_today(meetings: list[Meeting], now: datetime) -> Meeting | None:
    """Today's running or next match; the last one once all of today's are over."""
    today = [
        m
        for m in meetings
        if not m.cancelled
        and (m.start.astimezone(now.tzinfo).date() == now.date() or m.start <= now < m.end)
    ]
    return next_meeting(today, now) or max(today, key=lambda m: m.start, default=None)


def is_match_today(meetings: list[Meeting], now: datetime) -> bool:
    return match_today(meetings, now) is not None


def minutes_until(meeting: Meeting, now: datetime) -> int:
    """Whole minutes to the start; 0 while the match is running."""
    seconds = (meeting.start - now).total_seconds()
    return max(0, int(seconds // 60))


def form_results(results: list[Result], team: str, count: int | None = 5) -> list[Result]:
    """The last ``count`` played matches of ``team`` (all if None), oldest first."""
    played = sorted(
        (r for r in results if r.played and r.start is not None and team in (r.home, r.away)),
        key=lambda r: r.start,
    )
    return played if count is None else played[-count:]


def form(results: list[Result], team: str, count: int = 5) -> list[str]:
    """Outcomes of the last ``count`` played matches of ``team``, oldest first."""
    return [outcome(r, team) for r in form_results(results, team, count)]


def streak(outcomes: list[str]) -> tuple[str | None, int]:
    """The outcome of the latest match and how many in a row ended that way."""
    if not outcomes:
        return None, 0
    length = 0
    for item in reversed(outcomes):
        if item != outcomes[-1]:
            break
        length += 1
    return outcomes[-1], length


def previous_meeting(
    results: list[Result], team: str, opponent: str, before: datetime
) -> Result | None:
    """The latest played match of the two teams before ``before`` (the first round)."""
    pair = {team, opponent}
    earlier = [
        r
        for r in results
        if r.played and r.start is not None and r.start < before and {r.home, r.away} == pair
    ]
    return max(earlier, key=lambda r: r.start, default=None)


def standing_gaps(standings: list[StandingsRow], team: str) -> dict | None:
    """League points to the leader and to the teams directly above and below."""
    index = next((i for i, row in enumerate(standings) if row.team == team), None)
    if index is None:
        return None
    me = standings[index]
    gaps: dict = {"points_to_leader": max(0, standings[0].points_for - me.points_for)}
    if index > 0:
        above = standings[index - 1]
        gaps.update(team_above=above.team, points_to_above=above.points_for - me.points_for)
    if index < len(standings) - 1:
        below = standings[index + 1]
        gaps.update(team_below=below.team, points_to_below=me.points_for - below.points_for)
    return gaps


def rank_change(history: dict[int, int], played: int, rank: int) -> int | None:
    """Places gained (positive) or lost (negative) since the last recorded earlier matchday."""
    earlier = [p for p in history if p < played]
    return history[max(earlier)] - rank if earlier else None


def league_week(
    results: list[Result], reference: datetime | None
) -> list[Result]:
    """All league matches in the calendar week (Monday to Sunday) of ``reference``.

    Void matches of a withdrawn team are left out.
    """
    if reference is None:
        return []
    week = reference.isocalendar()[:2]
    found = [
        r
        for r in results
        if r.start is not None
        and not r.void
        and r.start.astimezone(reference.tzinfo).isocalendar()[:2] == week
    ]
    return sorted(found, key=lambda r: (r.start, r.number))


def league_match_end(result: Result, minutes: int) -> datetime:
    return result.start + timedelta(minutes=minutes)


def table_change(
    old: list[StandingsRow] | None, new: list[StandingsRow] | None, team: str
) -> dict | None:
    """The team's place or points changed between two readings of the table."""
    before = standing_of(old or [], team)
    after = standing_of(new or [], team)
    if before is None or after is None:
        return None
    if (before.rank, before.points_for, before.points_against) == (
        after.rank,
        after.points_for,
        after.points_against,
    ):
        return None
    return {
        "change": "table",
        "rank": after.rank,
        "previous_rank": before.rank,
        "places": before.rank - after.rank,  # positive: climbed
        "points": f"{after.points_for}:{after.points_against}",
        "previous_points": f"{before.points_for}:{before.points_against}",
        "played": after.played,
    }


def head_to_head(
    results: list[Result],
    goals: dict[str, Goals],
    standings: list[StandingsRow],
    team: str,
) -> list[dict]:
    """Per opponent, the first and the second match of the season, played or still open.

    Opponents are ordered by their place in the table. The earlier match of a pair is the
    first leg (Hinspiel), the later one the second leg (Rückspiel); a leg that is not in the
    schedule yet is ``None``. Void matches of a withdrawn team are left out.
    """
    rank = {row.team: row.rank for row in standings}
    pairs: dict[str, list[Result]] = {}
    for r in results:
        if team in (r.home, r.away) and not r.void:
            pairs.setdefault(r.away if r.home == team else r.home, []).append(r)

    def leg(r: Result) -> dict:
        home = r.home == team
        item = {
            "outcome": outcome(r, team) or "open",
            "home": home,
            "date": r.start.isoformat() if r.start else None,
            "walkover": r.walkover,
            "goals": False,
            "score": None,
        }
        if r.played:
            pair = goals_of(r, goals, team)
            item["goals"] = pair is not None
            scored, conceded = pair or (
                (r.home_points, r.away_points) if home else (r.away_points, r.home_points)
            )
            item["score"] = f"{scored}:{conceded}"
        return item

    rows = []
    for opponent, matches in pairs.items():
        matches.sort(key=lambda r: (r.start is None, r.start or datetime.min, r.number))
        legs = [leg(r) for r in matches[:2]] + [None, None]
        rows.append(
            {"opponent": opponent, "rank": rank.get(opponent), "first": legs[0], "second": legs[1]}
        )
    rows.sort(key=lambda row: (row["rank"] is None, row["rank"] or 0, row["opponent"]))
    return rows
