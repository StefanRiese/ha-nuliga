"""nuLiga: league data for your team."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval

from .coordinator import (
    NuLigaConfigEntry,
    NuLigaCoordinator,
    delete_issues,
    goals_store,
    ranks_store,
)

PLATFORMS = ["binary_sensor", "button", "calendar", "event", "sensor"]


async def async_setup_entry(hass: HomeAssistant, entry: NuLigaConfigEntry) -> bool:
    coordinator = NuLigaCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Countdown and "match today" change with time, not with data: refresh them
    # every minute without another request.
    @callback
    def _tick(_now) -> None:
        coordinator.async_update_listeners()

    entry.async_on_unload(async_track_time_interval(hass, _tick, timedelta(minutes=1)))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NuLigaConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        entry.runtime_data.remove_repair_issue()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: NuLigaConfigEntry) -> None:
    """Leave nothing behind: the stored goals and ranks, and repairs of a failed setup."""
    await goals_store(hass, entry.entry_id).async_remove()
    await ranks_store(hass, entry.entry_id).async_remove()
    delete_issues(hass, entry)
