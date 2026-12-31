"""Number: soglie del server (ex input_number del pkg)."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import SERVER_NUMBERS
from .coordinator import ServerCoordinator
from .entity import CentroServerEntity, coordinators


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([e for coord in coordinators(hass, entry) for e in _build(coord)])


def _build(coord) -> list:
    if not isinstance(coord, ServerCoordinator):
        return []

    needs = {
        "soglia_temp": coord.e_temp,
        "soglia_cpu": coord.e_cpu,
        "soglia_ram": coord.e_ram,
        "soglia_disco": coord.e_disk,
        "ventola_on": coord.e_fan and coord.e_fan_temp,
        "ventola_off": coord.e_fan and coord.e_fan_temp,
        "ssl_giorni": coord.e_ssl,
    }
    return [SettingNumber(coord, key, spec) for key, spec in SERVER_NUMBERS.items() if needs.get(key)]


class SettingNumber(CentroServerEntity, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coord: ServerCoordinator, key: str, spec: tuple) -> None:
        name, icon, vmin, vmax, step, unit, _ = spec
        super().__init__(coord, key, name, icon)
        self._attr_native_min_value = vmin
        self._attr_native_max_value = vmax
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = unit
        self._attr_mode = NumberMode.SLIDER

    @property
    def native_value(self) -> float:
        return float(self.coordinator.settings[self._key])

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_setting(self._key, value)
