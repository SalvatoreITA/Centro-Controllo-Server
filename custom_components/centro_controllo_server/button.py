"""Button: azioni manuali (report, backup, riavvii, reset energia)."""

from __future__ import annotations

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback


from .coordinator import HubCoordinator, ServerCoordinator
from .entity import CentroServerEntity, coordinators


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([e for coord in coordinators(hass, entry) for e in _build(coord)])


def _build(coord) -> list:
    entities: list[ButtonEntity] = []
    if isinstance(coord, HubCoordinator):
        entities += [
            ActionButton(coord, "btn_report", "Invia Report", "mdi:file-send", coord.async_send_report),
            ActionButton(coord, "btn_backup", "Backup Ora", "mdi:content-save", coord.async_backup),
            ActionButton(coord, "btn_riavvio", "Riavvia Home Assistant", "mdi:restart",
                         coord.async_restart_ha, ButtonDeviceClass.RESTART),
            ActionButton(coord, "btn_reset_login", "Azzera Login Falliti", "mdi:account-check",
                         coord.async_reset_login, config=True),
        ]
    elif isinstance(coord, ServerCoordinator):
        if coord.can_reboot:
            entities.append(
                ActionButton(coord, "btn_riavvio", "Riavvia Server", "mdi:restart",
                             coord.async_reboot, ButtonDeviceClass.RESTART)
            )
        if coord.e_power:
            entities.append(
                ActionButton(coord, "btn_reset", "Reset Energia", "mdi:counter",
                             coord.async_reset_energy, config=True)
            )
    return entities


class ActionButton(CentroServerEntity, ButtonEntity):
    def __init__(self, coord, key, name, icon, action, device_class=None, config: bool = False) -> None:
        super().__init__(coord, key, name, icon)
        self._action = action
        self._attr_device_class = device_class
        if config:
            self._attr_entity_category = EntityCategory.CONFIG

    async def async_press(self) -> None:
        result = self._action()
        if hasattr(result, "__await__"):
            await result
