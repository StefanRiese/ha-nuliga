"""nuLiga client: no Home Assistant imports, so it can move to PyPI later."""

from .html import (
    ParseError,
    parse_club_search,
    parse_club_teams,
    parse_federation,
    parse_group_teams,
    parse_report_score,
    parse_schedule,
    parse_standings,
    parse_team_portrait,
)
from .ics import parse_team_calendar
from .models import ClubHit, ClubTeam, Goals, GroupTeam, Meeting, Result, StandingsRow, TeamPortrait

__all__ = [
    "ClubHit",
    "ClubTeam",
    "parse_club_search",
    "parse_federation",
    "Goals",
    "parse_report_score",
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
