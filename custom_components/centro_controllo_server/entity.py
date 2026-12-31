"""Entità base: un device per ogni voce (Home Assistant o server)."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL_HUB, MODEL_SERVER, TYPE_HUB, VERSION
from .coordinator import BaseCoordinator


def coordinators(hass, entry) -> list[BaseCoordinator]:
    """Home Assistant + tutti i server della voce."""
    return hass.data[DOMAIN][entry.entry_id].all


class CentroServerEntity(CoordinatorEntity[BaseCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: BaseCoordinator, key: str, name: str, icon: str | None = None) -> None:
        super().__init__(coordinator)
        self._key = key
        self._attr_unique_id = f"{coordinator.uid}_{key}"
        self._attr_name = name
        # chiave stabile letta dalla card (indipendente da lingua e entity_id)
        self._attr_translation_key = key
        if icon:
            self._attr_icon = icon
        is_hub = coordinator.entry_type == TYPE_HUB
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.uid)},
            name=coordinator.device_name,
            manufacturer=MANUFACTURER,
            model=MODEL_HUB if is_hub else MODEL_SERVER,
            sw_version=VERSION,
            configuration_url="https://www.domhouse.it",
        )
