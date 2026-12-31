"""Coordinator del Centro Controllo Server (DomHouse.it).

Sulla falsariga di Batterie / Elettrodomestici / Ricarica: ogni voce di
configurazione ha un coordinator che tiene tutta la logica e PERSISTE su Store
le impostazioni regolabili a runtime (switch, soglie, orari, giorni) e le
statistiche, così tutto sopravvive ai riavvii.
Le entità sono CoordinatorEntity che leggono da qui e scrivono tramite i setter.

Le notifiche non stanno qui: il coordinator lancia l'evento
`centro_controllo_server_evento` con titolo e messaggio già pronti, e un unico
blueprint le smista sui telefoni (come il vecchio notify "Gruppo Centro Server").
"""

from __future__ import annotations

import calendar
from datetime import datetime, time, timedelta
import logging
import os
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EVENT_HOMEASSISTANT_STARTED,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    CoreState,
    Event,
    EventStateChangedData,
    HomeAssistant,
    callback,
)
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_change,
)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util, slugify

from .const import (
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
    CONF_COST,
    DEFAULT_COST,
    CONF_RAM,
    CONF_RAM_FREE,
    CONF_RAM_USED,
    CONF_REBOOT,
    CONF_SSL,
    CONF_TEMP,
    DAYS,
    DOMAIN,
    EVENT_SERVER,
    STORAGE_VERSION,
    TEMP_ALERT_DELAY,
    TYPE_HUB,
    TYPE_SERVER,
    day_key,
    default_settings,
)

_LOGGER = logging.getLogger(__name__)

BAD_STATES = (None, STATE_UNAVAILABLE, STATE_UNKNOWN, "")


# ====================================================================== utilità
def format_duration(seconds: float | None) -> str | None:
    """Come il pkg originale: '1d 2h 3m' / '2h 3m' / '3m'."""
    if seconds is None:
        return None
    total_min = max(0, int(seconds // 60))
    days, rem = divmod(total_min, 1440)
    hours, minutes = divmod(rem, 60)
    if days:
        return f"{days}d {hours}h {minutes}m"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def _process_age_seconds() -> float | None:
    """Da quanti secondi è vivo il processo di HA (Linux /proc). Gira in executor."""
    try:
        with open("/proc/self/stat", encoding="ascii") as f:
            fields = f.read().rsplit(")", 1)[1].split()
        start_ticks = int(fields[19])  # campo 22 "starttime"
        with open("/proc/uptime", encoding="ascii") as f:
            uptime = float(f.read().split()[0])
        return max(0.0, uptime - start_ticks / os.sysconf("SC_CLK_TCK"))
    except (OSError, ValueError, IndexError):
        return None


def _parse_dt(value: Any) -> datetime | None:
    if value in BAD_STATES:
        return None
    if isinstance(value, datetime):
        return dt_util.as_local(value)
    parsed = dt_util.parse_datetime(str(value))
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_util.get_default_time_zone())
    return dt_util.as_local(parsed)


# ====================================================================== base
class BaseCoordinator(DataUpdateCoordinator[None]):
    """Parte comune: Store, impostazioni, giorni/orari, eventi."""

    entry_type: str = ""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, key: str, conf: dict[str, Any]) -> None:
        super().__init__(hass, _LOGGER, name=f"{DOMAIN}_{entry.entry_id}_{key}")
        self.entry = entry
        self.entry_id = entry.entry_id
        self.key = key  # "hub" oppure l'id del server
        self.uid = f"{entry.entry_id}_{key}"  # prefisso unique_id entità / device
        self.config: dict[str, Any] = dict(conf)
        self.device_name: str = self.config.get(CONF_NAME) or entry.title
        self.slug = slugify(self.device_name)
        self.settings: dict[str, Any] = default_settings(self.entry_type)
        self._store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.{key}")
        self._unsubs: list[CALLBACK_TYPE] = []

    # ---------------------------------------------------------------- ciclo vita
    async def async_setup(self) -> None:
        data = await self._store.async_load() or {}
        saved = data.get("settings", {})
        for key in self.settings:
            if key in saved:
                self.settings[key] = saved[key]
        self._load_extra(data)
        await self._async_start()

    async def async_shutdown(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        await self._store.async_save(self._data_to_save())
        await super().async_shutdown()

    async def async_remove_store(self) -> None:
        await self._store.async_remove()

    def _load_extra(self, data: dict) -> None:
        """Override: ripristina statistiche."""

    def _extra_to_save(self) -> dict:
        return {}

    async def _async_start(self) -> None:
        """Override: listener e timer."""

    def _data_to_save(self) -> dict:
        return {"settings": self.settings, **self._extra_to_save()}

    @callback
    def _publish(self) -> None:
        self._store.async_delay_save(self._data_to_save, 15)
        self.async_set_updated_data(None)

    # ---------------------------------------------------------------- setter entità
    async def async_set_setting(self, key: str, value: Any) -> None:
        self.settings[key] = value
        self._publish()

    def get_time(self, key: str) -> time:
        return time.fromisoformat(self.settings[key])

    async def async_set_time(self, key: str, value: time) -> None:
        await self.async_set_setting(key, value.strftime("%H:%M:%S"))

    def _is_time(self, key: str, now: datetime) -> bool:
        t = self.get_time(key)
        return t.hour == now.hour and t.minute == now.minute

    def _day_ok(self, group: str, now: datetime) -> bool:
        return bool(self.settings[day_key(group, DAYS[now.weekday()][0])])

    def days_enabled(self, group: str) -> list[str]:
        return [d for d, _ in DAYS if self.settings[day_key(group, d)]]

    # ---------------------------------------------------------------- notifiche
    @callback
    def _fire(self, tipo: str, titolo: str, messaggio: str, **extra: Any) -> None:
        self.hass.bus.async_fire(
            EVENT_SERVER,
            {
                "entry_id": self.entry_id,
                "id": self.key,
                "sorgente": self.device_name,
                "slug": self.slug,
                "tipo": tipo,
                "titolo": titolo,
                "messaggio": messaggio,
                **extra,
            },
        )

    # ---------------------------------------------------------------- stati
    def _state(self, entity_id: str | None) -> Any:
        if not entity_id:
            return None
        st = self.hass.states.get(entity_id)
        return None if st is None or st.state in BAD_STATES else st

    def _num(self, entity_id: str | None) -> float | None:
        st = self._state(entity_id)
        if st is None:
            return None
        try:
            return float(st.state)
        except (TypeError, ValueError):
            return None

    @callback
    def _call_later(self, delay: float, action) -> None:
        """Timer annullato in automatico allo scaricamento della voce."""
        unsub: CALLBACK_TYPE | None = None

        @callback
        def _run(now: datetime) -> None:
            if unsub in self._unsubs:
                self._unsubs.remove(unsub)
            action(now)

        unsub = async_call_later(self.hass, delay, _run)
        self._unsubs.append(unsub)


# ====================================================================== HUB (Home Assistant)
class HubCoordinator(BaseCoordinator):
    """Report, backup, aggiornamenti, riavvio HA, avvio, login errato."""

    entry_type = TYPE_HUB

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, entry, "hub", entry.data)
        self.servers: dict[str, ServerCoordinator] = {}
        try:
            self.price = float(entry.data.get(CONF_COST, DEFAULT_COST))
        except (TypeError, ValueError):
            self.price = DEFAULT_COST
        self.ha_started: datetime | None = None
        self.startup_seconds: float | None = None
        self.login_falliti: int = 0
        self.ultimo_login_fallito: str | None = None
        self.ultimo_backup: str | None = None
        self.ultimo_report: str | None = None
        self.updates: dict[str, Any] = {}
        self.entity_count: dict[str, int] = {"totale": 0}

    def _load_extra(self, data: dict) -> None:
        extra = data.get("stato", {})
        self.login_falliti = int(extra.get("login_falliti", 0))
        self.ultimo_login_fallito = extra.get("ultimo_login_fallito")
        self.ultimo_backup = extra.get("ultimo_backup")
        self.ultimo_report = extra.get("ultimo_report")
        self.startup_seconds = extra.get("tempo_avvio")

    def _extra_to_save(self) -> dict:
        return {
            "stato": {
                "login_falliti": self.login_falliti,
                "ultimo_login_fallito": self.ultimo_login_fallito,
                "ultimo_backup": self.ultimo_backup,
                "ultimo_report": self.ultimo_report,
                "tempo_avvio": self.startup_seconds,
            }
        }

    async def _async_start(self) -> None:
        self._refresh_info()
        if self.hass.state is CoreState.running:
            self.hass.async_create_task(self._async_on_started(None, notify=False))
        else:
            self._unsubs.append(
                self.hass.bus.async_listen_once(
                    EVENT_HOMEASSISTANT_STARTED, self._async_on_started
                )
            )
        self._unsubs.append(async_track_time_change(self.hass, self._tick, second=0))
        self._register_login_listener()

    # ---------------------------------------------------------------- avvio HA
    async def _async_on_started(self, _event: Event | None, notify: bool = True) -> None:
        age = await self.hass.async_add_executor_job(_process_age_seconds)
        now = dt_util.now()
        self.startup_seconds = round(age, 1) if (age is not None and notify) else self.startup_seconds
        self.ha_started = now - timedelta(seconds=age) if age is not None else now
        self._refresh_info()
        self._publish()
        if not notify:
            return

        if self.settings["notifica_avvio"]:
            # una sola notifica: avvio + tempo impiegato a ripartire
            msg = "✅ Home Assistant Avviato ✅"
            if self.startup_seconds is not None:
                sec = float(self.startup_seconds)
                durata = (
                    f"{int(sec // 60)}m {int(sec % 60)}s" if sec >= 60 else f"{sec:.1f}".replace(".", ",") + " s"
                )
                msg += f"\n⏱ Ripartito in {durata}"
            self._call_later(5, lambda _now: self._fire("avvio", "🖥 Server 🖥", msg))

    @property
    def uptime_seconds(self) -> float | None:
        if self.ha_started is None:
            return None
        return (dt_util.now() - self.ha_started).total_seconds()

    # ---------------------------------------------------------------- login errato
    @callback
    def async_reset_login(self) -> None:
        self.login_falliti = 0
        self.ultimo_login_fallito = None
        self._publish()

    def _register_login_listener(self) -> None:
        try:
            from homeassistant.components import persistent_notification as pn

            unsub = pn.async_register_callback(self.hass, self._on_notification)
            self._unsubs.append(unsub)
        except (ImportError, AttributeError):  # HA troppo vecchio
            _LOGGER.debug("Listener login errato non disponibile")

    @callback
    def _on_notification(self, update_type: Any, notifications: dict) -> None:
        if str(update_type) not in ("added", "updated"):
            return
        if "http-login" not in notifications:
            return
        now = dt_util.now()
        self.login_falliti += 1
        self.ultimo_login_fallito = now.isoformat()
        self._publish()
        if self.settings["notifica_login"]:
            detail = notifications["http-login"].get("message", "")
            msg = f"Login Errato - {now.strftime('%d/%m/%Y - %H:%M')}"
            if detail:
                msg += f"\n{detail}"
            self._fire("login", "⛔️ Accesso Fallito ⛔️", msg)

    # ---------------------------------------------------------------- aggiornamenti / entità
    @callback
    def _refresh_info(self) -> None:
        reg = er.async_get(self.hass)
        core = supervisor = os_ = None
        addons: list[dict] = []
        hacs: list[dict] = []
        for ent in list(reg.entities.values()):
            if ent.domain != "update" or ent.disabled_by:
                continue
            st = self.hass.states.get(ent.entity_id)
            if st is None:
                continue
            info = {
                "nome": st.attributes.get("title") or st.name,
                "installata": st.attributes.get("installed_version"),
                "disponibile": st.attributes.get("latest_version"),
                "da_aggiornare": st.state == STATE_ON,
                "entity_id": ent.entity_id,
            }
            ident = f"{ent.entity_id} {ent.unique_id}".lower()
            if ent.platform in ("hacs", "marketplace"):  # HA 2026.11: HACS -> Marketplace
                if st.state == STATE_ON:
                    hacs.append(info)
            elif ent.platform == "hassio":
                if "home_assistant_core" in ident:
                    core = info
                elif "supervisor" in ident:
                    supervisor = info
                elif "operating_system" in ident or "home_assistant_os" in ident:
                    os_ = info
                elif st.state == STATE_ON:
                    addons.append(info)
        self.updates = {
            "core": core,
            "supervisor": supervisor,
            "os": os_,
            "addon": addons,
            "hacs": hacs,
        }

        counts: dict[str, int] = {"totale": 0}
        for st in self.hass.states.async_all():
            counts[st.domain] = counts.get(st.domain, 0) + 1
            counts["totale"] += 1
        counts["automation_on"] = sum(
            1 for st in self.hass.states.async_all("automation") if st.state == STATE_ON
        )
        self.entity_count = counts

    @property
    def updates_pending(self) -> int:
        n = len(self.updates.get("addon", [])) + len(self.updates.get("hacs", []))
        for key in ("core", "supervisor", "os"):
            info = self.updates.get(key)
            if info and info["da_aggiornare"]:
                n += 1
        return n

    # ---------------------------------------------------------------- scheduler (ogni minuto)
    @callback
    def _tick(self, now: datetime) -> None:
        self._refresh_info()
        s = self.settings

        if s["report"] and self._is_time("ora_report", now) and self._day_ok("report", now):
            self.async_send_report()

        if s["backup"] and self._is_time("ora_backup", now) and self._day_ok("backup", now):
            self.hass.async_create_task(self.async_backup())

        if s["aggiornamenti"] and self._is_time("ora_update", now) and self._day_ok("update", now):
            self._notify_updates()

        if s["riavvio"] and self._is_time("ora_riavvio", now) and self._day_ok("riavvio", now):
            self.async_restart_ha()

        self._publish()

    # ---------------------------------------------------------------- report
    @staticmethod
    def _version_line(label: str, info: dict | None) -> str:
        if not info:
            return f"{label}: non disponibile"
        if not info["da_aggiornare"]:
            return f"✅ {label} {info['installata']} aggiornato"
        return f"📌 {label} da aggiornare: {info['installata']} → {info['disponibile']}"

    def build_report(self) -> str:
        now = dt_util.now()
        u = self.updates
        lines = [
            "DATA E ORA:",
            f"{now.strftime('%d/%m/%Y')} ore {now.strftime('%H:%M')}",
            "",
            "ULTIMO GIORNO DEL MESE:",
            str(calendar.monthrange(now.year, now.month)[1]),
            "",
        ]
        servers = list(self.servers.values())
        if servers:
            lines.append("SERVER:")
            for srv in servers:
                bits = [f"{srv.device_name}:"]
                if (up := format_duration(srv.uptime_seconds)) is not None:
                    bits.append(f"attivo da {up}")
                if srv.temperature is not None:
                    bits.append(f"🌡 {srv.temperature:.0f}°C")
                if srv.cpu is not None:
                    bits.append(f"CPU {srv.cpu:.0f}%")
                if srv.ram is not None:
                    bits.append(f"RAM {srv.ram:.0f}%")
                if srv.disk is not None:
                    bits.append(f"Disco {srv.disk:.0f}%")
                lines.append(" ".join(bits))
            lines.append("")
        lines += [
            "HOME ASSISTANT:",
            f"Avviato da: {format_duration(self.uptime_seconds) or '-'}",
            "",
            "VERSIONI:",
            self._version_line("Core", u.get("core")),
            self._version_line("Supervisor", u.get("supervisor")),
            self._version_line("OS", u.get("os")),
            "",
            "ADD-ON:",
        ]
        if u.get("addon"):
            lines.append(f"**Ci sono {len(u['addon'])} add-on da aggiornare:**")
            lines += [f"> 📌 {a['nome']} ({a['installata']} → {a['disponibile']})" for a in u["addon"]]
        else:
            lines.append("✅ Tutti gli add-on sono aggiornati!")
        lines += ["", "MARKETPLACE (HACS):"]
        if u.get("hacs"):
            lines.append(f"**Ci sono {len(u['hacs'])} aggiornamenti Marketplace disponibili:**")
            lines += [f"> 📌 {h['nome']} ({h['installata']} → {h['disponibile']})" for h in u["hacs"]]
        else:
            lines.append("✅ Tutti i custom sono aggiornati!")
        lines += [
            "",
            "TEMPO DI AVVIO:",
            f"{self.startup_seconds} s" if self.startup_seconds is not None else "-",
            "",
            "ENTITÀ:",
            f"Utilizzate: {self.entity_count.get('totale', 0)}",
        ]
        return "\n".join(lines)

    @callback
    def async_send_report(self) -> None:
        self._refresh_info()
        msg = self.build_report()
        title = "📥 Report Home Assistant 📥"
        self.hass.async_create_task(
            self.hass.services.async_call(
                "persistent_notification",
                "create",
                {"title": title, "message": msg, "notification_id": f"{DOMAIN}_report"},
            )
        )
        self.ultimo_report = dt_util.now().isoformat()
        self._fire("report", title, msg)
        self._publish()

    # ---------------------------------------------------------------- backup
    async def async_backup(self) -> None:
        name = f"Backup del {dt_util.now().strftime('%d-%m-%Y')}"
        self._fire("backup", "📌 Backup Home Assistant 📌", "💾 Backup in corso 💾")
        services = self.hass.services
        try:
            if services.has_service("hassio", "backup_full"):
                await services.async_call("hassio", "backup_full", {"name": name})
            elif services.has_service("backup", "create_automatic"):
                await services.async_call("backup", "create_automatic", {})
            elif services.has_service("backup", "create"):
                await services.async_call("backup", "create", {})
            else:
                _LOGGER.warning("Nessun servizio di backup disponibile")
                return
        except Exception as err:  # noqa: BLE001
            _LOGGER.error("Backup fallito: %s", err)
            self._fire("backup", "⚠️ Backup Home Assistant ⚠️", f"Backup fallito: {err}")
            return
        self.ultimo_backup = dt_util.now().isoformat()
        self._publish()

    # ---------------------------------------------------------------- aggiornamenti
    def _notify_updates(self) -> None:
        s, u = self.settings, self.updates
        for key, label, tipo in (
            ("core", "Core", "aggiornamento_core"),
            ("supervisor", "Supervisor", "aggiornamento_supervisor"),
            ("os", "OS", "aggiornamento_os"),
        ):
            info = u.get(key)
            if s[f"upd_{key}"] and info and info["da_aggiornare"]:
                self._fire(
                    tipo,
                    f"📥 Aggiornamento {label} 📥",
                    f"Nuova versione {info['disponibile']}\nInstallata {info['installata']}",
                )
        if s["upd_addon"] and u.get("addon"):
            msg = f"**Ci sono {len(u['addon'])} add-on da aggiornare:**\n" + "\n".join(
                f"> 📌 {a['nome']} ({a['installata']} → {a['disponibile']})" for a in u["addon"]
            )
            self._fire("aggiornamento_addon", "📥 Aggiornamento ADD-ON 📥", msg)
        if s["upd_hacs"] and u.get("hacs"):
            msg = f"**Ci sono {len(u['hacs'])} aggiornamenti Marketplace disponibili:**\n" + "\n".join(
                f"> 📌 {h['nome']} ({h['installata']} → {h['disponibile']})" for h in u["hacs"]
            )
            self._fire("aggiornamento_hacs", "📥 Aggiornamento Marketplace 📥", msg)

    # ---------------------------------------------------------------- riavvio HA
    @callback
    def async_restart_ha(self) -> None:
        now = dt_util.now()
        self._fire(
            "riavvio_ha",
            "🕐 Riavvio Home Assistant 🕐",
            f"Riavvio Programmato HA - {now.strftime('%d/%m/%Y - %H:%M')}",
        )
        self._call_later(
            5,
            lambda _now: self.hass.async_create_task(
                self.hass.services.async_call("homeassistant", "restart", {})
            ),
        )


# ====================================================================== SERVER
DEFAULT_ENERGY: dict[str, Any] = {
    "oggi": 0.0,
    "ieri": 0.0,
    "mese": 0.0,
    "mese_prec": 0.0,
    "anno": 0.0,
    "anno_prec": 0.0,
    "totale": 0.0,
    "giorno": None,
    "mese_rif": None,
    "anno_rif": None,
    "data_reset": None,
}

ALERTS: dict[str, tuple[str, str]] = {
    # chiave alert -> (chiave soglia, attributo valore)
    "alert_temp": ("soglia_temp", "temperature"),
    "alert_cpu": ("soglia_cpu", "cpu"),
    "alert_ram": ("soglia_ram", "ram"),
    "alert_disco": ("soglia_disco", "disk"),
}


class ServerCoordinator(BaseCoordinator):
    """Una macchina: soglie e alert, ventola rack, SSL, energia, riavvio."""

    entry_type = TYPE_SERVER

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, sid: str, conf: dict[str, Any], hub: HubCoordinator) -> None:
        super().__init__(hass, entry, sid, conf)
        self.hub = hub
        c = self.config
        self.e_temp = c.get(CONF_TEMP)
        self.e_cpu = c.get(CONF_CPU)
        self.e_ram = c.get(CONF_RAM)
        self.e_disk = c.get(CONF_DISK)
        self.e_ram_used = c.get(CONF_RAM_USED)
        self.e_ram_free = c.get(CONF_RAM_FREE)
        self.e_disk_used = c.get(CONF_DISK_USED)
        self.e_disk_free = c.get(CONF_DISK_FREE)
        self.e_power = c.get(CONF_POWER)
        self.e_boot = c.get(CONF_LAST_BOOT)
        self.e_ssl = c.get(CONF_SSL)
        self.e_fan = c.get(CONF_FAN)
        self.e_fan_temp = c.get(CONF_FAN_TEMP) or self.e_temp
        self.e_reboot = c.get(CONF_REBOOT)
        self.ha_host: bool = bool(c.get(CONF_HA_HOST, False))

        self.energy: dict[str, Any] = dict(DEFAULT_ENERGY)
        self._last_power: float | None = None
        self._last_ts: datetime | None = None

        self.alert_active: dict[str, bool] = {k: False for k in ALERTS}
        self.ssl_alert_active = False
        self._temp_timer: CALLBACK_TYPE | None = None
        self.ultimo_riavvio: str | None = None

    async def async_shutdown(self) -> None:
        if self._temp_timer:
            self._temp_timer()
            self._temp_timer = None
        await super().async_shutdown()

    # ---------------------------------------------------------------- store
    def _load_extra(self, data: dict) -> None:
        for key, val in data.get("energia", {}).items():
            if key in self.energy:
                self.energy[key] = val
        self.ultimo_riavvio = data.get("ultimo_riavvio")

    def _extra_to_save(self) -> dict:
        return {"energia": self.energy, "ultimo_riavvio": self.ultimo_riavvio}

    # ---------------------------------------------------------------- avvio
    async def _async_start(self) -> None:
        tracked = [
            e
            for e in (
                self.e_temp,
                self.e_cpu,
                self.e_ram,
                self.e_disk,
                self.e_ram_used,
                self.e_ram_free,
                self.e_disk_used,
                self.e_disk_free,
                self.e_power,
                self.e_ssl,
                self.e_fan_temp,
                self.e_boot,
                self.e_fan,
            )
            if e
        ]
        if tracked:
            self._unsubs.append(
                async_track_state_change_event(self.hass, list(set(tracked)), self._on_state)
            )
        self._unsubs.append(async_track_time_change(self.hass, self._tick, second=0))

        now = dt_util.now()
        self._last_power = self.power
        self._last_ts = now
        self._rollover(now)
        # stato iniziale senza notifiche (come i trigger template del pkg)
        self._check_alerts(notify=False)
        self._check_ssl(notify=False)

    # ---------------------------------------------------------------- valori
    @property
    def temperature(self) -> float | None:
        return self._num(self.e_temp)

    @property
    def fan_temperature(self) -> float | None:
        return self._num(self.e_fan_temp)

    @property
    def cpu(self) -> float | None:
        return self._num(self.e_cpu)

    @property
    def ram(self) -> float | None:
        return self._num(self.e_ram)

    # ---------------------------------------------------------------- GB (RAM / disco)
    _UNIT_TO_GB = {
        "b": 1 / 1024**3, "kb": 1 / 1024**2, "kib": 1 / 1024**2, "mb": 1 / 1024, "mib": 1 / 1024,
        "gb": 1.0, "gib": 1.0, "tb": 1024.0, "tib": 1024.0,
    }

    def _gb(self, entity_id: str | None) -> float | None:
        """Valore in GB qualunque sia l'unità del sensore (System Monitor: MiB / GiB)."""
        st = self._state(entity_id)
        if st is None:
            return None
        try:
            val = float(st.state)
        except (TypeError, ValueError):
            return None
        unit = str(st.attributes.get("unit_of_measurement", "GB")).strip().lower()
        return round(val * self._UNIT_TO_GB.get(unit, 1.0), 2)

    def _space(self, used_id: str | None, free_id: str | None) -> dict[str, float]:
        used, free = self._gb(used_id), self._gb(free_id)
        out: dict[str, float] = {}
        if used is not None:
            out["usata_gb"] = used
        if free is not None:
            out["libera_gb"] = free
        if used is not None and free is not None:
            out["totale_gb"] = round(used + free, 2)
        return out

    @property
    def ram_space(self) -> dict[str, float]:
        return self._space(self.e_ram_used, self.e_ram_free)

    @property
    def disk_space(self) -> dict[str, float]:
        return self._space(self.e_disk_used, self.e_disk_free)

    @property
    def disk(self) -> float | None:
        return self._num(self.e_disk)

    @property
    def power(self) -> float | None:
        st = self._state(self.e_power)
        if st is None:
            return None
        try:
            val = float(st.state)
        except (TypeError, ValueError):
            return None
        if str(st.attributes.get("unit_of_measurement", "W")).lower() == "kw":
            val *= 1000
        return val

    @property
    def price(self) -> float:
        """Costo energia €/kWh scritto a mano nelle impostazioni."""
        return self.hub.price

    @property
    def last_boot(self) -> datetime | None:
        st = self._state(self.e_boot)
        return _parse_dt(st.state) if st is not None else None

    @property
    def uptime_seconds(self) -> float | None:
        if self.e_boot:
            boot = self.last_boot
            return (dt_util.now() - boot).total_seconds() if boot else None
        return None

    @property
    def fan_on(self) -> bool | None:
        st = self._state(self.e_fan)
        return None if st is None else st.state == STATE_ON

    # ---------------------------------------------------------------- SSL
    @property
    def ssl_info(self) -> dict[str, Any]:
        """valido / scadenza / giorni rimanenti, da qualsiasi tipo di sensore SSL."""
        out: dict[str, Any] = {"valido": None, "scadenza": None, "giorni": None}
        st = self._state(self.e_ssl)
        if st is None:
            return out
        if "is_valid" in st.attributes:
            out["valido"] = bool(st.attributes["is_valid"])
        expiry = _parse_dt(st.state) if st.attributes.get("device_class") == "timestamp" else None
        if expiry is None:
            try:  # sensore "giorni rimanenti"
                out["giorni"] = int(float(st.state))
            except (TypeError, ValueError):
                expiry = _parse_dt(st.state)
        if expiry is not None:
            out["scadenza"] = expiry
            out["giorni"] = (expiry - dt_util.now()).days
        if out["valido"] is None and out["giorni"] is not None:
            out["valido"] = out["giorni"] >= 0
        return out

    def _ssl_problem(self) -> bool:
        info = self.ssl_info
        if info["valido"] is False:
            return True
        return info["giorni"] is not None and info["giorni"] <= self.settings["ssl_giorni"]

    @callback
    def _check_ssl(self, notify: bool = True) -> None:
        if not self.e_ssl:
            return
        problem = self._ssl_problem()
        if problem and not self.ssl_alert_active:
            self.ssl_alert_active = True
            if notify and self.settings["alert_ssl"]:
                info = self.ssl_info
                if info["valido"] is False or (info["giorni"] is not None and info["giorni"] < 0):
                    msg = f"🔐 Certificato SSL di {self.device_name} Scaduto 🔐"
                else:
                    msg = f"🔐 Certificato SSL di {self.device_name} in scadenza tra {info['giorni']} giorni 🔐"
                self._fire("ssl", "⚠️ Certificato SSL ⚠️", msg)
        elif not problem:
            self.ssl_alert_active = False

    # ---------------------------------------------------------------- alert soglie
    def _alert_message(self, key: str, value: float) -> tuple[str, str, str]:
        n = self.device_name
        if key == "alert_temp":
            return ("alert_temperatura", f"⚠️ {n} TEMPERATURA ⚠️",
                    f"🌡 Temperatura elevata. Sono stati raggiunti {value:.0f} °C 🌡")
        if key == "alert_cpu":
            return ("alert_cpu", f"⚠️ {n} CPU ⚠️", f"Stai utilizzando il {value:.0f} % di CPU disponibile")
        if key == "alert_ram":
            return ("alert_ram", f"⚠️ {n} RAM ⚠️", f"Stai utilizzando il {value:.0f} % di RAM disponibile")
        return ("alert_disco", f"⚠️ {n} DISCO ⚠️", f"Stai utilizzando il {value:.0f} % di DISCO disponibile")

    @callback
    def _raise_alert(self, key: str, notify: bool) -> None:
        self.alert_active[key] = True
        value = getattr(self, ALERTS[key][1])
        if notify and value is not None and self.settings["alert"] and self.settings[key]:
            self._fire(*self._alert_message(key, value))

    @callback
    def _check_alerts(self, notify: bool = True) -> None:
        for key, (th_key, attr) in ALERTS.items():
            value = getattr(self, attr)
            over = value is not None and value > float(self.settings[th_key])
            if not over:
                self.alert_active[key] = False
                if key == "alert_temp" and self._temp_timer:
                    self._temp_timer()
                    self._temp_timer = None
                continue
            if self.alert_active[key]:
                continue
            if key == "alert_temp" and notify:
                if self._temp_timer is None:
                    self._temp_timer = async_call_later(self.hass, TEMP_ALERT_DELAY, self._temp_confirm)
                continue
            self._raise_alert(key, notify)

    @callback
    def _temp_confirm(self, _now: datetime) -> None:
        self._temp_timer = None
        value = self.temperature
        if value is not None and value > float(self.settings["soglia_temp"]):
            self._raise_alert("alert_temp", True)
            self._publish()

    # ---------------------------------------------------------------- ventola rack
    @callback
    def _check_fan(self) -> None:
        if not (self.e_fan and self.settings["ventola_auto"]):
            return
        temp, state = self.fan_temperature, self.fan_on
        if temp is None or state is None:
            return
        if temp > float(self.settings["ventola_on"]) and not state:
            self._fire("ventola_on", "⚠️ Temperatura Rack Alta ⚠️",
                       f"Avvio Ventola Rack {self.device_name} ({temp:.0f} °C)")
            self._switch_entity(self.e_fan, True)
        elif temp < float(self.settings["ventola_off"]) and state:
            self._fire("ventola_off", "✅ Temperatura Rack OK ✅",
                       f"Temperatura OK, Ventola Rack {self.device_name} spenta ({temp:.0f} °C)")
            self._switch_entity(self.e_fan, False)

    @callback
    def _switch_entity(self, entity_id: str, on: bool) -> None:
        self.hass.async_create_task(
            self.hass.services.async_call(
                "homeassistant", "turn_on" if on else "turn_off", {"entity_id": entity_id}
            )
        )

    async def async_set_fan(self, on: bool) -> None:
        if self.e_fan:
            self._switch_entity(self.e_fan, on)

    # ---------------------------------------------------------------- energia
    def _rollover(self, now: datetime) -> None:
        e = self.energy
        day, month, year = now.date().isoformat(), now.strftime("%Y-%m"), str(now.year)
        if e["giorno"] != day:
            if e["giorno"] is not None:
                e["ieri"] = e["oggi"]
            e["oggi"], e["giorno"] = 0.0, day
        if e["mese_rif"] != month:
            if e["mese_rif"] is not None:
                e["mese_prec"] = e["mese"]
            e["mese"], e["mese_rif"] = 0.0, month
        if e["anno_rif"] != year:
            if e["anno_rif"] is not None:
                e["anno_prec"] = e["anno"]
            e["anno"], e["anno_rif"] = 0.0, year

    def _integrate(self, now: datetime) -> None:
        """Riemann 'left' come il sensore integration del pkg."""
        if self._last_power is not None and self._last_ts is not None:
            hours = (now - self._last_ts).total_seconds() / 3600
            if 0 < hours < 1:  # salto > 1h = HA fermo/sensore perso: non stimo
                kwh = max(0.0, self._last_power) * hours / 1000
                for key in ("oggi", "mese", "anno", "totale"):
                    self.energy[key] = round(self.energy[key] + kwh, 5)
        self._last_ts = now

    def cost(self, period: str) -> float:
        return round(float(self.energy[period]) * self.price, 2)

    async def async_reset_energy(self) -> None:
        for key in ("oggi", "ieri", "mese", "mese_prec", "anno", "anno_prec", "totale"):
            self.energy[key] = 0.0
        self.energy["data_reset"] = dt_util.now().isoformat()
        self._publish()

    # ---------------------------------------------------------------- riavvio
    @property
    def can_reboot(self) -> bool:
        return bool(self.e_reboot) or self.ha_host

    @callback
    def async_reboot(self) -> None:
        if not self.can_reboot:
            _LOGGER.warning("%s: nessuna azione di riavvio configurata", self.device_name)
            return
        now = dt_util.now()
        self._fire(
            "riavvio_server",
            "🕐 Riavvio Server 🕐",
            f"Riavvio Programmato {self.device_name} - {now.strftime('%d/%m/%Y - %H:%M')}",
        )
        self.ultimo_riavvio = now.isoformat()
        self._publish()
        self._call_later(5, self._do_reboot)

    @callback
    def _do_reboot(self, _now: datetime) -> None:
        if self.e_reboot:
            domain = self.e_reboot.split(".")[0]
            if domain == "button":
                svc = ("button", "press")
            elif domain == "script":
                svc = ("script", "turn_on")
            else:
                svc = ("homeassistant", "turn_on")
            call = self.hass.services.async_call(*svc, {"entity_id": self.e_reboot})
        else:
            call = self.hass.services.async_call("hassio", "host_reboot", {})
        self.hass.async_create_task(call)

    # ---------------------------------------------------------------- eventi
    @callback
    def _on_state(self, event: Event[EventStateChangedData]) -> None:
        now = dt_util.now()
        if event.data["entity_id"] == self.e_power:
            self._integrate(now)
            self._rollover(now)
            self._last_power = self.power
        self._check_alerts()
        self._check_fan()
        self._check_ssl()
        self.async_set_updated_data(None)

    @callback
    def _tick(self, now: datetime) -> None:
        self._integrate(now)
        self._rollover(now)
        self._last_power = self.power
        self._check_ssl()
        if (
            self.settings["riavvio"]
            and self._is_time("ora_riavvio", now)
            and self._day_ok("riavvio", now)
        ):
            self.async_reboot()
        self._publish()

    async def async_set_setting(self, key: str, value: Any) -> None:
        await super().async_set_setting(key, value)
        # soglie/automatismi cambiati: rivaluto subito
        if key.startswith(("soglia_", "alert", "ventola", "ssl")):
            self._check_alerts()
            self._check_fan()
            self._check_ssl()
            self.async_set_updated_data(None)
