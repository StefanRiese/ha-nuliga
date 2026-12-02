"""nuLiga client: no Home Assistant imports, so it can move to PyPI later."""

from .html import (
    ParseError,
    parse_club_teams,
    parse_group_teams,
    parse_schedule,
    parse_standings,
    parse_team_portrait,
)
from .ics import parse_team_calendar
from .models import ClubTeam, GroupTeam, Meeting, Result, StandingsRow, TeamPortrait

__all__ = [
    "ClubTeam",
    "GroupTeam",
    "TeamPortrait",
    "parse_club_teams",
    "parse_group_teams",
    "parse_team_portrait",
    "Meeting",
    "ParseError",
    "Result",
    "StandingsRow",
    "parse_schedule",
    "parse_standings",
    "parse_team_calendar",
]
