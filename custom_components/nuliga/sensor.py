"""Next match, countdown, last result and table position."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfTime
from homeassistant.util import dt as dt_util

from .client.logic import (
    form,
    form_results,
    goal_totals,
    goals_of,
    head_to_head,
    last_result,
    minutes_until,
    next_meeting,
    outcome,
    league_week,
    previous_meeting,
    rank_change,
    standing_gaps,
    standing_of,
    streak,
)
from .coordinator import NuLigaConfigEntry
from .entity import NuLigaEntity


async def async_setup_entry(hass, entry: NuLigaConfigEntry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities(
        [
            NextMatchSensor(coordinator),
            CountdownSensor(coordinator),
            LastResultSensor(coordinator),
            FormSensor(coordinator),
            TableRankSensor(coordinator),
            LeagueWeekSensor(coordinator),
            OpponentsSensor(coordinator),
        ]
    )


class _Base(NuLigaEntity, SensorEntity):
    key = ""

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = self.key
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{self.key}"


class NextMatchSensor(_Base):
    key = "next_match"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:handball"

    def _meeting(self):
        return next_meeting(self.coordinator.data.meetings, dt_util.now())

    @property
    def native_value(self):
        meeting = self._meeting()
        return meeting.start if meeting else None

    @property
    def extra_state_attributes(self):
        meeting = self._meeting()
        if meeting is None:
            return None
        home = meeting.is_home(self.team)
        opponent = meeting.away if home else meeting.home
        attributes = {
            "opponent": opponent,
            "home": home,
            "home_team": meeting.home,
            "away_team": meeting.away,
            "venue": meeting.venue,
            "address": meeting.address,
            "match_number": meeting.number,
            "league": meeting.league,
            "end": meeting.end.isoformat(),
        }
        data = self.coordinator.data
        earlier = (
            previous_meeting(data.results, self.team, opponent, meeting.start)
            if data.results
            else None
        )
        if earlier is not None:
            attributes.update(
                {
                    "previous_outcome": outcome(earlier, self.team),
                    "previous_score": f"{earlier.home_points}:{earlier.away_points}",
                    "previous_home": earlier.home == self.team,
                    "previous_date": earlier.start.isoformat(),
                }
            )
            goals = data.goals.get(earlier.report_id or "")
            if goals is not None:
                attributes["previous_goals"] = f"{goals.home}:{goals.away}"
        return attributes


class CountdownSensor(_Base):
    """Minutes to the next match; 0 while it is running."""

    key = "countdown"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_suggested_display_precision = 0

    @property
    def native_value(self):
        now = dt_util.now()
        meeting = next_meeting(self.coordinator.data.meetings, now)
        return minutes_until(meeting, now) if meeting else None


class LastResultSensor(_Base):
    key = "last_result"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["win", "draw", "loss"]

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.results is not None

    def _result(self):
        return last_result(self.coordinator.data.results or [], self.team)

    @property
    def native_value(self):
        result = self._result()
        return outcome(result, self.team) if result else None

    @property
    def extra_state_attributes(self):
        result = self._result()
        if result is None:
            return None
        home = result.home == self.team
        attributes = {
            "score": f"{result.home_points}:{result.away_points}",
            "opponent": result.away if home else result.home,
            "home": home,
            "home_team": result.home,
            "away_team": result.away,
            "date": result.start.isoformat() if result.start else None,
            "match_number": result.number,
            "walkover": result.walkover,
            "scored_points": result.home_points if home else result.away_points,
            "conceded_points": result.away_points if home else result.home_points,
        }
        goals = self.coordinator.data.goals.get(result.report_id or "")
        if goals is not None:
            scored, conceded = goals_of(result, self.coordinator.data.goals, self.team)
            attributes.update(
                {
                    "goals": f"{goals.home}:{goals.away}",
                    "half_time": (
                        f"{goals.half_home}:{goals.half_away}"
                        if goals.half_home is not None
                        else None
                    ),
                    "goals_scored": scored,
                    "goals_conceded": conceded,
                }
            )
        return attributes


_LETTER = {"win": "W", "draw": "D", "loss": "L"}


class FormSensor(_Base):
    """The last five results, oldest first, e.g. ``WWLDW``."""

    key = "form"
    _attr_icon = "mdi:chart-timeline-variant"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.results is not None

    def _outcomes(self) -> list[str]:
        return form(self.coordinator.data.results or [], self.team)

    @property
    def native_value(self):
        outcomes = self._outcomes()
        return "".join(_LETTER[o] for o in outcomes) if outcomes else None

    @property
    def extra_state_attributes(self):
        outcomes = self._outcomes()
        if not outcomes:
            return None
        kind, length = streak(outcomes)
        data = self.coordinator.data
        matches = []
        for result in form_results(data.results or [], self.team, None):
            home = result.home == self.team
            pair = goals_of(result, data.goals, self.team)
            scored, conceded = pair or (
                (result.home_points, result.away_points)
                if home
                else (result.away_points, result.home_points)
            )
            matches.append(
                {
                    "outcome": outcome(result, self.team),
                    "opponent": result.away if home else result.home,
                    "home": home,
                    "score": f"{scored}:{conceded}",
                    "goals": pair is not None,
                    "walkover": result.walkover,
                    "date": result.start.isoformat() if result.start else None,
                }
            )
        return {
            "matches": matches,
            "results": outcomes,
            "wins": outcomes.count("win"),
            "draws": outcomes.count("draw"),
            "losses": outcomes.count("loss"),
            "streak_type": kind,
            "streak_length": length,
        }


class TableRankSensor(_Base):
    key = "table_rank"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:format-list-numbered"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.standings is not None

    def _row(self):
        return standing_of(self.coordinator.data.standings or [], self.team)

    @property
    def native_value(self):
        row = self._row()
        return row.rank if row else None

    @property
    def extra_state_attributes(self):
        row = self._row()
        if row is None:
            return None
        data = self.coordinator.data
        attributes = {
            "played": row.played,
            "won": row.won,
            "drawn": row.drawn,
            "lost": row.lost,
            "points": f"{row.points_for}:{row.points_against}",
            "teams": len(data.standings),
            "table": [
                {
                    "rank": r.rank,
                    "team": r.team,
                    "played": r.played,
                    "won": r.won,
                    "drawn": r.drawn,
                    "lost": r.lost,
                    "points": f"{r.points_for}:{r.points_against}",
                }
                for r in data.standings
            ],
        }
        attributes.update(standing_gaps(data.standings, self.team) or {})
        history = self.coordinator.rank_history
        attributes["rank_history"] = [
            {"played": played, "rank": history[played]} for played in sorted(history)
        ]
        change = rank_change(history, row.played, row.rank)
        if change is not None:
            attributes["rank_change"] = change
        totals = goal_totals(data.results or [], data.goals, self.team)
        if totals:
            attributes.update(totals)
        return attributes


class LeagueWeekSensor(_Base):
    """The league's matches in the week of the team's next (or last) match."""

    key = "league_week"
    _attr_icon = "mdi:calendar-week"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.results is not None

    def _reference(self):
        data = self.coordinator.data
        meeting = next_meeting(data.meetings, dt_util.now())
        if meeting is not None:
            return meeting.start
        last = last_result(data.results or [], self.team)
        return last.start if last else None

    def _matches(self):
        return league_week(self.coordinator.data.results or [], self._reference())

    @property
    def native_value(self):
        return len(self._matches())

    @property
    def extra_state_attributes(self):
        matches = self._matches()
        if not matches:
            return None
        goals = self.coordinator.data.goals
        return {
            "week_start": (
                matches[0].start.date() - timedelta(days=matches[0].start.weekday())
            ).isoformat(),
            "matches": [
                {
                    "home": r.home,
                    "away": r.away,
                    "start": r.start.isoformat(),
                    "ours": self.team in (r.home, r.away),
                    "played": r.played,
                    "points": f"{r.home_points}:{r.away_points}" if r.played else None,
                    "goals": (
                        f"{goals[r.report_id].home}:{goals[r.report_id].away}"
                        if r.report_id in goals
                        else None
                    ),
                    "rescheduled": r.rescheduled,
                }
                for r in matches
            ],
        }


class OpponentsSensor(_Base):
    """Every opponent with the first and second match of the season, played or open."""

    key = "opponents"
    _attr_icon = "mdi:account-switch"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.results is not None

    def _rows(self):
        data = self.coordinator.data
        return head_to_head(data.results or [], data.goals, data.standings or [], self.team)

    @property
    def native_value(self):
        """The number of matches still to play."""
        rows = self._rows()
        return sum(
            1
            for row in rows
            for leg in (row["first"], row["second"])
            if leg is not None and leg["outcome"] == "open"
        )

    @property
    def extra_state_attributes(self):
        rows = self._rows()
        return {"opponents": rows} if rows else None
