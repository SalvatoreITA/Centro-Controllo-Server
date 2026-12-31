"""Time: orari di report, backup, aggiornamenti e riavvii (ex input_datetime del pkg)."""

from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import HUB_TIMES, SERVER_TIMES
from .coordinator import HubCoordinator
from .entity import CentroServerEntity, coordinators


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([e for coord in coordinators(hass, entry) for e in _build(coord)])


def _build(coord) -> list:
    if isinstance(coord, HubCoordinator):
        specs = HUB_TIMES
    else:
        specs = SERVER_TIMES if coord.can_reboot else {}
    return [SettingTime(coord, key, name) for key, (name, _) in specs.items()]


class SettingTime(CentroServerEntity, TimeEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coord, key: str, name: str) -> None:
        super().__init__(coord, key, name, "mdi:clock-outline")

    @property
    def native_value(self) -> time:
        return self.coordinator.get_time(self._key)

    async def async_set_value(self, value: time) -> None:
        await self.coordinator.async_set_time(self._key, value)
