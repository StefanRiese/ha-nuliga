"""Is there a match today?"""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.util import dt as dt_util

from .client.logic import is_match_today, next_meeting
from .coordinator import NuLigaConfigEntry
from .entity import NuLigaEntity


async def async_setup_entry(hass, entry: NuLigaConfigEntry, async_add_entities):
    async_add_entities([MatchTodaySensor(entry.runtime_data)])


class MatchTodaySensor(NuLigaEntity, BinarySensorEntity):
    _attr_translation_key = "match_today"
    _attr_icon = "mdi:calendar-today"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_match_today"

    @property
    def is_on(self) -> bool:
        return is_match_today(self.coordinator.data.meetings, dt_util.now())

    @property
    def extra_state_attributes(self):
        meeting = next_meeting(self.coordinator.data.meetings, dt_util.now())
        if meeting is None or not self.is_on:
            return None
        return {
            "start": meeting.start.isoformat(),
            "opponent": meeting.away if meeting.is_home(self.team) else meeting.home,
            "home": meeting.is_home(self.team),
            "venue": meeting.venue,
        }
