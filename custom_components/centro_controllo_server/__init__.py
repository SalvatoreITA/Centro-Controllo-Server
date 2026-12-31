"""Centro Controllo Server — DomHouse.it (ex pkg "Statistiche Home Assistant 2.8").

Una sola voce di configurazione con un'unica scheda impostazioni:
- parte Home Assistant: report, backup, aggiornamenti, riavvio HA, avvio,
  login errato, costo energia
- i server (Proxmox, NAS, mini PC...) aggiunti dentro la stessa voce da "Configura"
"""

from __future__ import annotations

from dataclasses import dataclass, field

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.storage import Store

from .const import (
    CONF_SERVERS,
    DOMAIN,
    PLATFORMS,
    SERVICE_REPORT,
    SERVICE_RESET,
    STORAGE_VERSION,
)
from .coordinator import HubCoordinator, ServerCoordinator

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

RESET_SCHEMA = vol.Schema({vol.Optional("server"): cv.string})


@dataclass
class RuntimeData:
    hub: HubCoordinator
    servers: dict[str, ServerCoordinator] = field(default_factory=dict)

    @property
    def all(self) -> list:
        return [self.hub, *self.servers.values()]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Servizi registrati una volta sola."""
    hass.data.setdefault(DOMAIN, {})

    async def _reset(call: ServiceCall) -> None:
        wanted = (call.data.get("server") or "").strip().lower()
        for rt in hass.data[DOMAIN].values():
            for srv in rt.servers.values():
                if not wanted or wanted in (srv.device_name.lower(), srv.slug, srv.key):
                    await srv.async_reset_energy()

    async def _report(call: ServiceCall) -> None:
        for rt in hass.data[DOMAIN].values():
            rt.hub.async_send_report()

    hass.services.async_register(DOMAIN, SERVICE_RESET, _reset, schema=RESET_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_REPORT, _report)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hub = HubCoordinator(hass, entry)
    rt = RuntimeData(hub=hub)
    for sid, conf in (entry.data.get(CONF_SERVERS) or {}).items():
        rt.servers[sid] = ServerCoordinator(hass, entry, sid, conf, hub)
    hub.servers = rt.servers

    await hub.async_setup()
    for srv in rt.servers.values():
        await srv.async_setup()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = rt

    _cleanup_removed_servers(hass, entry, rt)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _link_servers(hass, entry, rt)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


def _link_servers(hass: HomeAssistant, entry: ConfigEntry, rt: RuntimeData) -> None:
    """Collega i device dei server al device principale."""
    reg = dr.async_get(hass)
    devices = {
        ident: device
        for device in dr.async_entries_for_config_entry(reg, entry.entry_id)
        for ident in device.identifiers
    }
    hub = devices.get((DOMAIN, rt.hub.uid))
    if hub is None:
        return
    for srv in rt.servers.values():
        device = devices.get((DOMAIN, srv.uid))
        if device and device.via_device_id != hub.id:
            reg.async_update_device(device.id, via_device_id=hub.id)


def _cleanup_removed_servers(hass: HomeAssistant, entry: ConfigEntry, rt: RuntimeData) -> None:
    """Server tolto da Configura: via il suo device (e le sue entità)."""
    keep = {(DOMAIN, c.uid) for c in rt.all}
    reg = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(reg, entry.entry_id):
        if not device.identifiers & keep:
            reg.async_remove_device(device.id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        rt: RuntimeData = hass.data[DOMAIN].pop(entry.entry_id)
        for coord in rt.all:
            await coord.async_shutdown()
    return ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Integrazione eliminata: via anche i dati salvati."""
    keys = ["hub", *(entry.data.get(CONF_SERVERS) or {}).keys()]
    for key in keys:
        await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.{key}").async_remove()


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
