"""Plain data models, independent of Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


# Result codes of the schedule page for a match that was not played to a score.
# NH/NG: home/guest did not show up; WH/WG: ruling against home/guest.
WALKOVER_POINTS = {"NH": (0, 2), "WH": (0, 2), "NG": (2, 0), "WG": (2, 0)}
# ZH/ZG: home/guest team withdrawn. These matches are void and get no points.
WITHDRAWN = {"ZH", "ZG"}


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
    """A row of the league schedule page.

    ``home_points`` and ``away_points`` hold the page's score: league points (e.g. 2:0) in
    leagues that do not publish goals, else the goals (e.g. 32:30).
    """

    number: int
    start: datetime | None
    venue_code: str
    home: str
    away: str
    home_points: int | None
    away_points: int | None
    rescheduled: bool = False
    report_id: str | None = None
    status: str | None = None  # NH, NG, WH, WG, ZH or ZG when no score was played

    @property
    def played(self) -> bool:
        return self.home_points is not None

    @property
    def void(self) -> bool:
        """A match of a withdrawn team: it does not take place and does not count."""
        return self.status in WITHDRAWN

    @property
    def score_is_goals(self) -> bool:
        """The score is in goals: league points of a match always add up to 2."""
        return self.played and self.home_points + self.away_points != 2

    @property
    def walkover(self) -> bool:
        """Decided without playing (no-show or a ruling): 2:0 points, no match report."""
        return self.status in WALKOVER_POINTS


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
