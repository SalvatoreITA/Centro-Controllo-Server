"""Switch: abilitazioni funzioni e giorni della settimana (ex input_boolean del pkg)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DAYS,
    HUB_DAY_GROUPS,
    HUB_SWITCHES,
    SERVER_DAY_GROUPS,
    SERVER_SWITCHES,
    day_key,
)
from .coordinator import HubCoordinator, ServerCoordinator
from .entity import CentroServerEntity, coordinators

# switch "master" restano in primo piano, gli altri vanno tra le configurazioni
MAIN_SWITCHES = {"report", "backup", "riavvio", "aggiornamenti", "alert", "ventola_auto"}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([e for coord in coordinators(hass, entry) for e in _build(coord)])


def _build(coord) -> list:
    entities: list[SwitchEntity] = []

    if isinstance(coord, HubCoordinator):
        specs, groups = HUB_SWITCHES, HUB_DAY_GROUPS
        skip: set[str] = set()
    else:
        specs, groups = SERVER_SWITCHES, SERVER_DAY_GROUPS
        skip = _server_skip(coord)

    for key, (name, icon, _) in specs.items():
        if key not in skip:
            entities.append(SettingSwitch(coord, key, name, icon, key not in MAIN_SWITCHES))
    for group, label in groups.items():
        if group in skip:
            continue
        for day, day_label in DAYS:
            key = day_key(group, day)
            entities.append(SettingSwitch(coord, key, f"{label} {day_label}", "mdi:calendar-check", True))

    return entities


def _server_skip(coord: ServerCoordinator) -> set[str]:
    skip: set[str] = set()
    if not coord.e_temp:
        skip.add("alert_temp")
    if not coord.e_cpu:
        skip.add("alert_cpu")
    if not coord.e_ram:
        skip.add("alert_ram")
    if not coord.e_disk:
        skip.add("alert_disco")
    if not coord.e_ssl:
        skip.add("alert_ssl")
    if not (coord.e_fan and coord.e_fan_temp):
        skip.add("ventola_auto")
    if not coord.can_reboot:
        skip.add("riavvio")
    return skip


class SettingSwitch(CentroServerEntity, SwitchEntity):
    def __init__(self, coord, key: str, name: str, icon: str, config: bool) -> None:
        super().__init__(coord, key, name, icon)
        if config:
            self._attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.settings[self._key])

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_setting(self._key, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_setting(self._key, False)
