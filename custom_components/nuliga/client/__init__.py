"""nuLiga client: no Home Assistant imports, so it can move to PyPI later."""

from .html import ParseError, parse_schedule, parse_standings
from .ics import parse_team_calendar
from .models import Meeting, Result, StandingsRow

__all__ = [
    "Meeting",
    "ParseError",
    "Result",
    "StandingsRow",
    "parse_schedule",
    "parse_standings",
    "parse_team_calendar",
]
