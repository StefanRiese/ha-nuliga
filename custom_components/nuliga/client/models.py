"""Plain data models, independent of Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Meeting:
    """One match of the team, from the team's iCal feed."""

    uid: str
    number: int | None
    league: str
    home: str
    away: str
    start: datetime
    end: datetime
    venue: str = ""
    address: str = ""
    cancelled: bool = False

    def involves(self, team: str) -> bool:
        return team in (self.home, self.away)

    def is_home(self, team: str) -> bool:
        return self.home == team


@dataclass(frozen=True)
class Result:
    """A row of the league schedule page. Points are league points (e.g. 2:0)."""

    number: int
    start: datetime | None
    venue_code: str
    home: str
    away: str
    home_points: int | None
    away_points: int | None
    rescheduled: bool = False
    report_id: str | None = None

    @property
    def played(self) -> bool:
        return self.home_points is not None


@dataclass(frozen=True)
class StandingsRow:
    rank: int
    team: str
    played: int
    won: int
    drawn: int
    lost: int
    points_for: int
    points_against: int


@dataclass(frozen=True)
class ClubTeam:
    """A team of a club in a regular-season league (from the club page)."""

    label: str
    league: str
    championship: str
    group: str


@dataclass(frozen=True)
class GroupTeam:
    """A team listed on a league page; ``teamtable`` identifies it."""

    name: str
    teamtable: str


@dataclass(frozen=True)
class TeamPortrait:
    ics_url: str


@dataclass(frozen=True)
class Goals:
    """Final and half-time score of a played match (home:away), from its report."""

    home: int
    away: int
    half_home: int | None = None
    half_away: int | None = None


@dataclass(frozen=True)
class ClubHit:
    """A club found by name. ``club`` is the id used in portal URLs."""

    name: str
    club: str
    number: str | None = None  # the club's federation number, shown to tell clubs apart
