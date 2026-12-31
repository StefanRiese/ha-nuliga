"""Diagnostics for bug reports, without the private calendar link."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from homeassistant.util import dt as dt_util

from .client.logic import next_meeting
from .const import CONF_ICS_URL
from .coordinator import NuLigaConfigEntry

TO_REDACT = {CONF_ICS_URL}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: NuLigaConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    data = coordinator.data
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "update_interval_minutes": (
            coordinator.update_interval.total_seconds() / 60
            if coordinator.update_interval
            else None
        ),
        "last_update_success": coordinator.last_update_success,
        "portal_blocked_until": coordinator.blocked_until,
        "reports_blocked_until": coordinator.reports_blocked_until,
        "errors": data.errors,
        "counts": {
            "meetings": len(data.meetings),
            "results": None if data.results is None else len(data.results),
            "standings": None if data.standings is None else len(data.standings),
            "goals_known": len(data.goals),
        },
        "rank_history": {str(k): v for k, v in coordinator.rank_history.items()},
        "next_meeting_start": (m.start if (m := next_meeting(data.meetings, dt_util.now())) else None),
        "recent_changes": coordinator.changes,
    }
