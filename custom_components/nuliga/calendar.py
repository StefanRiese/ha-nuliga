"""Every match of the team as calendar events."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .client import Meeting
from .client.logic import next_meeting
from .coordinator import NuLigaConfigEntry
from .entity import NuLigaEntity


def _event(meeting: Meeting) -> CalendarEvent:
    description = f"{meeting.league}\n{meeting.venue}".strip()
    if meeting.number is not None:
        description += f"\nMatch {meeting.number}"
    return CalendarEvent(
        start=meeting.start,
        end=meeting.end,
        summary=f"{meeting.home} – {meeting.away}",
        location=f"{meeting.venue}, {meeting.address}".strip(", ") or None,
        description=description,
        uid=meeting.uid,
    )


async def async_setup_entry(hass, entry: NuLigaConfigEntry, async_add_entities):
    async_add_entities([NuLigaCalendar(entry.runtime_data)])


class NuLigaCalendar(NuLigaEntity, CalendarEntity):
    _attr_translation_key = "matches"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_calendar"

    @property
    def event(self) -> CalendarEvent | None:
        meeting = next_meeting(self.coordinator.data.meetings, dt_util.now())
        return _event(meeting) if meeting else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        return [
            _event(m)
            for m in self.coordinator.data.meetings
            if not m.cancelled and m.end > start_date and m.start < end_date
        ]
