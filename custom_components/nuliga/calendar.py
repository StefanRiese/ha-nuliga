"""Every match of the team as calendar events."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .client import Meeting, Result
from .client.logic import league_match_end, next_meeting
from .const import LEAGUE_MATCH_MINUTES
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
    async_add_entities([NuLigaCalendar(entry.runtime_data), LeagueCalendar(entry.runtime_data)])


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


def _league_event(result: Result, goals) -> CalendarEvent:
    lines = [f"Match {result.number}"]
    if result.rescheduled:
        lines.append("Rescheduled")
    if result.played:
        known = goals.get(result.report_id or "")
        if known is not None:
            lines.append(f"Result {known.home}:{known.away}")
        else:
            label = "Result" if result.score_is_goals else "League points"
            lines.append(f"{label} {result.home_points}:{result.away_points}")
    return CalendarEvent(
        start=result.start,
        end=league_match_end(result, LEAGUE_MATCH_MINUTES),
        summary=f"{result.home} – {result.away}",
        description="\n".join(lines),
        uid=f"league-{result.number}",
    )


class LeagueCalendar(NuLigaEntity, CalendarEntity):
    """Every match of the league, including the other teams."""

    _attr_translation_key = "league"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_league_calendar"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.results is not None

    @property
    def event(self) -> CalendarEvent | None:
        now = dt_util.now()
        upcoming = [
            r
            for r in self.coordinator.data.results or []
            if r.start is not None
            and not r.played
            and not r.void
            and league_match_end(r, LEAGUE_MATCH_MINUTES) > now
        ]
        first = min(upcoming, key=lambda r: (r.start, r.number), default=None)
        return _league_event(first, self.coordinator.data.goals) if first else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        return [
            _league_event(r, self.coordinator.data.goals)
            for r in self.coordinator.data.results or []
            if r.start is not None
            and not r.void
            and league_match_end(r, LEAGUE_MATCH_MINUTES) > start_date
            and r.start < end_date
        ]
