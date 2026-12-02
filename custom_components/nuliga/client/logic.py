"""Derived values and change detection. Pure functions, no I/O."""

from __future__ import annotations

from datetime import datetime

from .models import Meeting, Result, StandingsRow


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
) -> list[dict]:
    """Added, rescheduled, cancelled matches and new results. Past matches are ignored."""
    changes: list[dict] = []
    before = {m.uid: m for m in old_meetings}
    for meeting in new_meetings:
        previous = before.get(meeting.uid)
        if meeting.end <= now and (previous is None or previous.end <= now):
            continue
        base = {"number": meeting.number, "home": meeting.home, "away": meeting.away}
        if previous is None:
            changes.append({**base, "change": "added", "start": meeting.start.isoformat()})
        elif meeting.cancelled and not previous.cancelled:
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
        if result.played and (
            previous is None
            or (previous.home_points, previous.away_points)
            != (result.home_points, result.away_points)
        ):
            changes.append(
                {
                    "number": result.number,
                    "home": result.home,
                    "away": result.away,
                    "change": "result",
                    "score": f"{result.home_points}:{result.away_points}",
                }
            )
    return changes
