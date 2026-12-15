"""Is there a match today? Does the portal answer?"""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.util import dt as dt_util

from .client.logic import is_match_today, next_meeting
from .coordinator import NuLigaConfigEntry
from .entity import NuLigaEntity


async def async_setup_entry(hass, entry: NuLigaConfigEntry, async_add_entities):
    async_add_entities([MatchTodaySensor(entry.runtime_data), PortalProblemSensor(entry.runtime_data)])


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


# What went wrong, from the class name of the error: the portal said no, could not be
# reached, or sent a page that could not be read (its layout may have changed).
_REASONS = {"NuLigaBlocked": "refused", "NuLigaError": "unreachable"}
# The parts of the data, in the order they are listed, and their error keys.
_PARTS = (("results", "results"), ("table", "standings"))


def _reason(error: str) -> str:
    return _REASONS.get(error, "unreadable")


class PortalProblemSensor(NuLigaEntity, BinarySensorEntity):
    """On while a request to the portal fails: the calendar, the results or the table.

    It stays available when the update fails, because that is when it matters.
    Match reports that cannot be read do not count: a single missing report is not
    worth an alarm, and a refusal of reports turns this on through the backoff.
    """

    _attr_translation_key = "portal_problem"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_portal_problem"

    @property
    def available(self) -> bool:
        return True

    def _failures(self) -> dict[str, str]:
        """Failed part -> reason."""
        coordinator = self.coordinator
        if coordinator.calendar_error is not None:
            # The update stopped there: the other parts were not read this time.
            return {"calendar": _reason(coordinator.calendar_error)}
        if not coordinator.last_update_success:
            return {"calendar": "unreadable"}
        errors = coordinator.data.errors
        failures = {part: _reason(errors[key]) for part, key in _PARTS if key in errors}
        if coordinator.blocked_until is not None and not failures:
            failures["reports"] = "refused"
        return failures

    @property
    def is_on(self) -> bool:
        return bool(self._failures())

    @property
    def extra_state_attributes(self):
        failures = self._failures()
        if not failures:
            return {"failed": [], "reason": None, "next_attempt": None}
        reasons = set(failures.values())
        blocked = self.coordinator.blocked_until
        return {
            "failed": list(failures),
            # One word for a notification; a refusal says the most, so it wins.
            "reason": next(r for r in ("refused", "unreachable", "unreadable") if r in reasons),
            "next_attempt": blocked.isoformat() if blocked is not None else None,
        }
