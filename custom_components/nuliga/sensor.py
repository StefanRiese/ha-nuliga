"""Next match, last result and table position."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.util import dt as dt_util

from .client.logic import last_result, next_meeting, outcome, result_for, standing_of
from .coordinator import NuLigaConfigEntry
from .entity import NuLigaEntity


async def async_setup_entry(hass, entry: NuLigaConfigEntry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities(
        [
            NextMatchSensor(coordinator),
            LastResultSensor(coordinator),
            TableRankSensor(coordinator),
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
        return {
            "opponent": meeting.away if home else meeting.home,
            "home": home,
            "home_team": meeting.home,
            "away_team": meeting.away,
            "venue": meeting.venue,
            "address": meeting.address,
            "match_number": meeting.number,
            "league": meeting.league,
            "end": meeting.end.isoformat(),
        }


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
        return {
            "score": f"{result.home_points}:{result.away_points}",
            "opponent": result.away if home else result.home,
            "home": home,
            "home_team": result.home,
            "away_team": result.away,
            "date": result.start.isoformat() if result.start else None,
            "match_number": result.number,
            "scored_points": result.home_points if home else result.away_points,
            "conceded_points": result.away_points if home else result.home_points,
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
        return {
            "played": row.played,
            "won": row.won,
            "drawn": row.drawn,
            "lost": row.lost,
            "points": f"{row.points_for}:{row.points_against}",
            "teams": len(self.coordinator.data.standings),
        }
