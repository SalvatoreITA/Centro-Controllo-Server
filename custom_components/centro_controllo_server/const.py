"""Costanti per l'integrazione Centro Controllo Server (DomHouse.it).

Ex package "Statistiche Home Assistant 2.8".
UNA sola voce di configurazione con un'unica scheda impostazioni:
  - parte Home Assistant: report, backup, aggiornamenti, riavvio programmato HA,
    avvio HA, login errato, conteggio entità, costo energia (scritto a mano)
  - N server dentro la stessa voce (Proxmox, NAS, mini PC, Raspberry...):
    temperatura/CPU/RAM/disco con alert, ventola rack, SSL, energia e costi,
    riavvio programmato. Si aggiungono/modificano/rimuovono da "Configura".
"""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "centro_controllo_server"
VERSION = "3.3.1"
MANUFACTURER = "DomHouse.it"
MODEL_HUB = "Centro Controllo Server · Home Assistant"
MODEL_SERVER = "Centro Controllo Server · Server"

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TIME,
]

STORAGE_VERSION = 1

EVENT_SERVER = "centro_controllo_server_evento"
SERVICE_RESET = "reset_energia"
SERVICE_REPORT = "invia_report"

# ---------------------------------------------------------------- config
CONF_TYPE = "tipo"
TYPE_HUB = "hub"
TYPE_SERVER = "server"

CONF_NAME = "nome"
CONF_TEMP = "sensore_temperatura"
CONF_CPU = "sensore_cpu"
CONF_RAM = "sensore_ram"
CONF_DISK = "sensore_disco"
CONF_RAM_USED = "sensore_ram_usata"
CONF_RAM_FREE = "sensore_ram_libera"
CONF_DISK_USED = "sensore_disco_usato"
CONF_DISK_FREE = "sensore_disco_libero"
CONF_POWER = "sensore_potenza"
CONF_COST = "costo_energia"  # €/kWh scritto a mano (come Elettrodomestici)
DEFAULT_COST = 0.25
CONF_SERVERS = "server"
CONF_LAST_BOOT = "sensore_last_boot"
CONF_SSL = "sensore_ssl"
CONF_FAN = "ventola"
CONF_FAN_TEMP = "sensore_temperatura_rack"
CONF_REBOOT = "entita_riavvio"
CONF_HA_HOST = "host_home_assistant"

# ---------------------------------------------------------------- giorni
DAYS: list[tuple[str, str]] = [
    ("lun", "Lunedì"),
    ("mar", "Martedì"),
    ("mer", "Mercoledì"),
    ("gio", "Giovedì"),
    ("ven", "Venerdì"),
    ("sab", "Sabato"),
    ("dom", "Domenica"),
]

# Gruppi di giorni (prefisso chiave -> etichetta)
HUB_DAY_GROUPS: dict[str, str] = {
    "report": "Report",
    "backup": "Backup",
    "update": "Aggiornamenti",
    "riavvio": "Riavvio HA",
}
SERVER_DAY_GROUPS: dict[str, str] = {
    "riavvio": "Riavvio Server",
}


def day_key(group: str, day: str) -> str:
    return f"{group}_{day}"


# ---------------------------------------------------------------- impostazioni HUB
# switch: chiave -> (nome, icona, default)
HUB_SWITCHES: dict[str, tuple[str, str, bool]] = {
    "report": ("Report Home Assistant", "mdi:file-chart", False),
    "backup": ("Backup Programmato", "mdi:backup-restore", False),
    "riavvio": ("Riavvio Programmato HA", "mdi:restart", False),
    "notifica_avvio": ("Notifica Avvio HA", "mdi:power", True),
    "notifica_login": ("Notifica Login Errato", "mdi:account-alert", True),
    "aggiornamenti": ("Notifiche Aggiornamenti", "mdi:update", False),
    "upd_core": ("Aggiornamenti Core", "mdi:home-assistant", True),
    "upd_supervisor": ("Aggiornamenti Supervisor", "mdi:shield-home", True),
    "upd_os": ("Aggiornamenti OS", "mdi:harddisk", True),
    "upd_addon": ("Aggiornamenti Add-on", "mdi:puzzle", True),
    "upd_hacs": ("Aggiornamenti Marketplace", "mdi:store", True),
}
# time: chiave -> (nome, default "HH:MM:SS")
HUB_TIMES: dict[str, tuple[str, str]] = {
    "ora_report": ("Orario Report", "08:00:00"),
    "ora_backup": ("Orario Backup", "03:00:00"),
    "ora_update": ("Orario Notifiche Aggiornamenti", "19:00:00"),
    "ora_riavvio": ("Orario Riavvio HA", "04:00:00"),
}

# ---------------------------------------------------------------- impostazioni SERVER
SERVER_SWITCHES: dict[str, tuple[str, str, bool]] = {
    "alert": ("Alert Server", "mdi:alert", True),
    "alert_temp": ("Alert Temperatura", "mdi:thermometer-alert", True),
    "alert_cpu": ("Alert CPU", "mdi:cpu-64-bit", True),
    "alert_ram": ("Alert RAM", "mdi:memory", True),
    "alert_disco": ("Alert Disco", "mdi:harddisk", True),
    "alert_ssl": ("Notifica Certificato SSL", "mdi:certificate", True),
    "ventola_auto": ("Ventola Rack Automatica", "mdi:fan-auto", False),
    "riavvio": ("Riavvio Programmato Server", "mdi:restart", False),
}
# number: chiave -> (nome, icona, min, max, step, unità, default)
SERVER_NUMBERS: dict[str, tuple[str, str, float, float, float, str, float]] = {
    "soglia_temp": ("Soglia Temperatura", "mdi:thermometer-high", 0, 120, 1, "°C", 75),
    "soglia_cpu": ("Soglia CPU", "mdi:cpu-64-bit", 0, 100, 1, "%", 90),
    "soglia_ram": ("Soglia RAM", "mdi:memory", 0, 100, 1, "%", 90),
    "soglia_disco": ("Soglia Disco", "mdi:harddisk", 0, 100, 1, "%", 90),
    "ventola_on": ("Temperatura Rack ON", "mdi:fan-plus", 0, 120, 1, "°C", 55),
    "ventola_off": ("Temperatura Rack OFF", "mdi:fan-minus", 0, 120, 1, "°C", 45),
    "ssl_giorni": ("Preavviso Scadenza SSL", "mdi:calendar-alert", 0, 60, 1, "d", 7),
}
SERVER_TIMES: dict[str, tuple[str, str]] = {
    "ora_riavvio": ("Orario Riavvio Server", "04:30:00"),
}

TEMP_ALERT_DELAY = 120  # secondi, come il "for: 2 minuti" del pkg


def default_settings(entry_type: str) -> dict:
    """Impostazioni regolabili a runtime (persistite su Store)."""
    out: dict = {}
    if entry_type == TYPE_HUB:
        switches, times, groups, numbers = HUB_SWITCHES, HUB_TIMES, HUB_DAY_GROUPS, {}
    else:
        switches, times, groups, numbers = (
            SERVER_SWITCHES,
            SERVER_TIMES,
            SERVER_DAY_GROUPS,
            SERVER_NUMBERS,
        )
    for key, (_, _, default) in switches.items():
        out[key] = default
    for key, (_, default) in times.items():
        out[key] = default
    for key, spec in numbers.items():
        out[key] = spec[6]
    for group in groups:
        for day, _ in DAYS:
            out[day_key(group, day)] = True
    return out
