"""Binary sensor: alert attivi del server, SSL, aggiornamenti HA."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback


from .coordinator import HubCoordinator, ServerCoordinator
from .entity import CentroServerEntity, coordinators

ALERT_NAMES = {
    "alert_temp": ("Allarme Temperatura", "mdi:thermometer-alert", "e_temp"),
    "alert_cpu": ("Allarme CPU", "mdi:cpu-64-bit", "e_cpu"),
    "alert_ram": ("Allarme RAM", "mdi:memory", "e_ram"),
    "alert_disco": ("Allarme Disco", "mdi:harddisk", "e_disk"),
}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([e for coord in coordinators(hass, entry) for e in _build(coord)])


def _build(coord) -> list:
    entities: list[BinarySensorEntity] = []

    if isinstance(coord, HubCoordinator):
        entities.append(
            FlagSensor(coord, "update", "Aggiornamenti", "mdi:update",
                       lambda c: c.updates_pending > 0, BinarySensorDeviceClass.UPDATE)
        )
    elif isinstance(coord, ServerCoordinator):
        for key, (name, icon, attr) in ALERT_NAMES.items():
            if getattr(coord, attr):
                entities.append(
                    FlagSensor(coord, f"stato_{key}", name, icon,
                               lambda c, k=key: c.alert_active[k], BinarySensorDeviceClass.PROBLEM)
                )
        if coord.e_ssl:
            entities.append(
                FlagSensor(coord, "stato_ssl", "Allarme Certificato SSL", "mdi:certificate",
                           lambda c: c.ssl_alert_active, BinarySensorDeviceClass.PROBLEM)
            )
        if coord.e_fan:
            entities.append(
                FlagSensor(coord, "stato_ventola", "Ventola Rack", "mdi:fan",
                           lambda c: c.fan_on, BinarySensorDeviceClass.RUNNING)
            )
        entities.append(
            FlagSensor(
                coord, "stato_server", "Stato Server", "mdi:server",
                lambda c: any(c.alert_active.values()) or c.ssl_alert_active,
                BinarySensorDeviceClass.PROBLEM,
                attrs=lambda c: {
                    "allarmi": [k.replace("alert_", "") for k, v in c.alert_active.items() if v]
                    + (["ssl"] if c.ssl_alert_active else [])
                },
            )
        )
    return entities


class FlagSensor(CentroServerEntity, BinarySensorEntity):
    def __init__(self, coord, key: str, name: str, icon: str, fn: Callable[[Any], bool | None],
                 device_class: BinarySensorDeviceClass, attrs: Callable[[Any], dict] | None = None) -> None:
        super().__init__(coord, key, name, icon)
        self._fn = fn
        self._attrs = attrs
        self._attr_device_class = device_class

    @property
    def is_on(self) -> bool | None:
        return self._fn(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict | None:
        return self._attrs(self.coordinator) if self._attrs else None
