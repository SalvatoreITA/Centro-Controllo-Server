"""Config flow: UNA voce, un'unica scheda impostazioni, server gestiti da "Configura"."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector
from homeassistant.helpers.storage import Store

from .const import (
    CONF_COST,
    CONF_CPU,
    CONF_DISK,
    CONF_DISK_FREE,
    CONF_DISK_USED,
    CONF_FAN,
    CONF_FAN_TEMP,
    CONF_HA_HOST,
    CONF_LAST_BOOT,
    CONF_NAME,
    CONF_POWER,
    CONF_RAM,
    CONF_RAM_FREE,
    CONF_RAM_USED,
    CONF_REBOOT,
    CONF_SERVERS,
    CONF_SSL,
    CONF_TEMP,
    DEFAULT_COST,
    DOMAIN,
    STORAGE_VERSION,
)

CONF_ADD_SERVER = "aggiungi_server"
REQUIRED_ONE = (CONF_TEMP, CONF_CPU, CONF_RAM, CONF_DISK, CONF_POWER)

SENSOR = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))
COST = selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=0, max=5, step="any", unit_of_measurement="€/kWh", mode=selector.NumberSelectorMode.BOX
    )
)


# ---------------------------------------------------------------- schemi
def _general_schema(cur: dict[str, Any], with_add: bool) -> vol.Schema:
    fields: dict = {
        vol.Required(CONF_NAME, default=cur.get(CONF_NAME, "Centro Server")): selector.TextSelector(),
        vol.Required(CONF_COST, default=cur.get(CONF_COST, DEFAULT_COST)): COST,
    }
    if with_add:
        fields[vol.Required(CONF_ADD_SERVER, default=True)] = selector.BooleanSelector()
    return vol.Schema(fields)


def _server_schema(cur: dict[str, Any]) -> vol.Schema:
    def opt(key: str) -> vol.Optional:
        # suggested_value: il campo si può anche svuotare
        return vol.Optional(key, description={"suggested_value": cur.get(key)})

    fields: dict = {vol.Required(CONF_NAME, default=cur.get(CONF_NAME, "")): selector.TextSelector()}
    for key in (CONF_TEMP, CONF_CPU, CONF_RAM, CONF_RAM_USED, CONF_RAM_FREE, CONF_DISK, CONF_DISK_USED, CONF_DISK_FREE,
                CONF_POWER, CONF_LAST_BOOT, CONF_SSL):
        fields[opt(key)] = SENSOR
    fields[opt(CONF_FAN)] = selector.EntitySelector(
        selector.EntitySelectorConfig(domain=["switch", "fan", "light", "input_boolean"])
    )
    fields[opt(CONF_FAN_TEMP)] = SENSOR
    fields[opt(CONF_REBOOT)] = selector.EntitySelector(
        selector.EntitySelectorConfig(domain=["button", "script", "switch"])
    )
    fields[vol.Optional(CONF_HA_HOST, default=cur.get(CONF_HA_HOST, False))] = selector.BooleanSelector()
    return vol.Schema(fields)


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in user_input.items() if v not in (None, "")}
    out[CONF_NAME] = str(out.get(CONF_NAME, "")).strip()
    return out


def _validate_server(data: dict[str, Any], servers: dict[str, dict], skip_id: str | None = None) -> dict[str, str]:
    if not data.get(CONF_NAME):
        return {CONF_NAME: "nome_vuoto"}
    for sid, conf in servers.items():
        if sid != skip_id and conf.get(CONF_NAME, "").lower() == data[CONF_NAME].lower():
            return {CONF_NAME: "nome_doppio"}
    if not any(data.get(k) for k in REQUIRED_ONE):
        return {"base": "nessun_sensore"}
    return {}


# ---------------------------------------------------------------- config flow
class CentroServerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 2

    def __init__(self) -> None:
        super().__init__()
        self._general: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            add = user_input.pop(CONF_ADD_SERVER, False)
            self._general = {CONF_NAME: user_input[CONF_NAME].strip(), CONF_COST: float(user_input[CONF_COST])}
            if add:
                return await self.async_step_server()
            return self._create({})
        return self.async_show_form(step_id="user", data_schema=_general_schema({}, with_add=True))

    async def async_step_server(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = _clean(user_input)
            errors = _validate_server(data, {})
            if not errors:
                return self._create({uuid4().hex[:8]: data})
        return self.async_show_form(
            step_id="server", data_schema=_server_schema(user_input or {}), errors=errors
        )

    def _create(self, servers: dict[str, dict]) -> FlowResult:
        return self.async_create_entry(
            title=self._general[CONF_NAME], data={**self._general, CONF_SERVERS: servers}
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> config_entries.OptionsFlow:
        return CentroServerOptionsFlow()


# ---------------------------------------------------------------- Configura
class CentroServerOptionsFlow(config_entries.OptionsFlow):
    """Menu: impostazioni generali + aggiungi / modifica / rimuovi server."""

    def __init__(self) -> None:
        super().__init__()
        self._edit_id: str | None = None

    @property
    def _servers(self) -> dict[str, dict]:
        return dict(self.config_entry.data.get(CONF_SERVERS) or {})

    def _save(self, **changes: Any) -> FlowResult:
        data = {**self.config_entry.data, **changes}
        self.hass.config_entries.async_update_entry(
            self.config_entry, data=data, title=data.get(CONF_NAME, self.config_entry.title)
        )
        return self.async_create_entry(title="", data={})

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        options = ["impostazioni", "aggiungi_server"]
        if self._servers:
            options += ["modifica_server", "rimuovi_server"]
        return self.async_show_menu(step_id="init", menu_options=options)

    async def async_step_impostazioni(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if user_input is not None:
            return self._save(**{CONF_NAME: user_input[CONF_NAME].strip(), CONF_COST: float(user_input[CONF_COST])})
        return self.async_show_form(
            step_id="impostazioni", data_schema=_general_schema(dict(self.config_entry.data), with_add=False)
        )

    async def async_step_aggiungi_server(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = _clean(user_input)
            errors = _validate_server(data, self._servers)
            if not errors:
                servers = self._servers
                servers[uuid4().hex[:8]] = data
                return self._save(**{CONF_SERVERS: servers})
        return self.async_show_form(
            step_id="aggiungi_server", data_schema=_server_schema(user_input or {}), errors=errors
        )

    def _server_picker(self, multiple: bool) -> selector.SelectSelector:
        return selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[
                    selector.SelectOptionDict(value=sid, label=conf.get(CONF_NAME, sid))
                    for sid, conf in self._servers.items()
                ],
                multiple=multiple,
                mode=selector.SelectSelectorMode.LIST,
            )
        )

    async def async_step_modifica_server(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if user_input is not None:
            self._edit_id = user_input["server_id"]
            return await self.async_step_dati_server()
        return self.async_show_form(
            step_id="modifica_server",
            data_schema=vol.Schema({vol.Required("server_id"): self._server_picker(False)}),
        )

    async def async_step_dati_server(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        servers = self._servers
        errors: dict[str, str] = {}
        if user_input is not None:
            data = _clean(user_input)
            errors = _validate_server(data, servers, skip_id=self._edit_id)
            if not errors:
                servers[self._edit_id] = data
                return self._save(**{CONF_SERVERS: servers})
        current = user_input or servers.get(self._edit_id, {})
        return self.async_show_form(
            step_id="dati_server",
            data_schema=_server_schema(current),
            errors=errors,
            description_placeholders={"server": servers.get(self._edit_id, {}).get(CONF_NAME, "")},
        )

    async def async_step_rimuovi_server(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if user_input is not None:
            servers = self._servers
            for sid in user_input.get("server_ids", []):
                servers.pop(sid, None)
                await Store(
                    self.hass, STORAGE_VERSION, f"{DOMAIN}.{self.config_entry.entry_id}.{sid}"
                ).async_remove()
            return self._save(**{CONF_SERVERS: servers})
        return self.async_show_form(
            step_id="rimuovi_server",
            data_schema=vol.Schema({vol.Required("server_ids"): self._server_picker(True)}),
        )
