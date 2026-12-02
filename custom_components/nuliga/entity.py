from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_TEAM_NAME, DOMAIN
from .coordinator import NuLigaCoordinator


class NuLigaEntity(CoordinatorEntity[NuLigaCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: NuLigaCoordinator) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self.team = entry.data[CONF_TEAM_NAME]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="nuLiga",
        )
