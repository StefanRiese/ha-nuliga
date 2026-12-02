"""Changes of the team's matches as a Home Assistant event entity."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import CHANGE_TYPES, SIGNAL_CHANGE
from .coordinator import NuLigaConfigEntry
from .entity import NuLigaEntity


async def async_setup_entry(hass, entry: NuLigaConfigEntry, async_add_entities):
    async_add_entities([MatchChangeEvent(entry.runtime_data)])


class MatchChangeEvent(NuLigaEntity, EventEntity):
    """Fires ``added``, ``rescheduled``, ``cancelled`` or ``result``.

    Shows up in the automation editor as a trigger. The attributes are the same
    as the ones of the ``nuliga_match_changed`` event on the event bus.
    """

    _attr_translation_key = "match_change"
    _attr_event_types = CHANGE_TYPES

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_match_change"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_CHANGE.format(self.coordinator.config_entry.entry_id), self._handle
            )
        )

    @callback
    def _handle(self, change: dict) -> None:
        attributes = {key: value for key, value in change.items() if key != "change"}
        self._trigger_event(change["change"], attributes)
        self.async_write_ha_state()
