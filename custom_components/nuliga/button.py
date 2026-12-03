"""A button to refresh the data right now."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory

from .coordinator import NuLigaConfigEntry
from .entity import NuLigaEntity


async def async_setup_entry(hass, entry: NuLigaConfigEntry, async_add_entities):
    async_add_entities([RefreshButton(entry.runtime_data)])


class RefreshButton(NuLigaEntity, ButtonEntity):
    """Asks the portal now instead of at the next interval."""

    _attr_translation_key = "refresh"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_refresh"

    @property
    def available(self) -> bool:
        return True  # also useful to retry after a failed update

    async def async_press(self) -> None:
        await self.coordinator.async_request_refresh()
