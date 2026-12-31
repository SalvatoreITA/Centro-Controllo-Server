"""Sensori: stato Home Assistant (aggiornamenti, avvio, entità) e server (risorse, energia, costi)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util


from .coordinator import HubCoordinator, ServerCoordinator, format_duration
from .entity import CentroServerEntity, coordinators


@dataclass(frozen=True, kw_only=True)
class Spec:
    key: str
    name: str
    icon: str | None = None
    value: Callable[[Any], Any]
    attrs: Callable[[Any], dict] | None = None
    unit: str | None = None
    device_class: SensorDeviceClass | None = None
    state_class: SensorStateClass | None = None
    precision: int | None = None
    category: EntityCategory | None = None
    extra: dict = field(default_factory=dict)


def _ts(value: str | None):
    return dt_util.parse_datetime(value) if value else None


def _version_state(info: dict | None) -> str | None:
    if not info:
        return None
    return "Non Aggiornato" if info["da_aggiornare"] else "Aggiornato"


def _version_attrs(info: dict | None) -> dict:
    return {"installata": info["installata"], "disponibile": info["disponibile"]} if info else {}


# ---------------------------------------------------------------- HUB
def _hub_specs() -> list[Spec]:
    specs = [
        Spec(
            key="aggiornamenti",
            name="Aggiornamenti Disponibili",
            icon="mdi:update",
            value=lambda c: c.updates_pending,
            attrs=lambda c: {
                "core": c.updates.get("core"),
                "supervisor": c.updates.get("supervisor"),
                "os": c.updates.get("os"),
                "addon": c.updates.get("addon", []),
                "hacs": c.updates.get("hacs", []),
            },
            state_class=SensorStateClass.MEASUREMENT,
        ),
        Spec(
            key="addon",
            name="Add-on da Aggiornare",
            icon="mdi:puzzle",
            value=lambda c: len(c.updates.get("addon", [])),
            attrs=lambda c: {"lista": c.updates.get("addon", [])},
        ),
        Spec(
            key="hacs",
            name="Marketplace da Aggiornare",
            icon="mdi:store",
            value=lambda c: len(c.updates.get("hacs", [])),
            attrs=lambda c: {"lista": c.updates.get("hacs", [])},
        ),
        Spec(
            key="entita",
            name="Entità",
            icon="mdi:counter",
            value=lambda c: c.entity_count.get("totale", 0),
            attrs=lambda c: {k: v for k, v in sorted(c.entity_count.items()) if k != "totale"},
            state_class=SensorStateClass.MEASUREMENT,
        ),
        Spec(
            key="avvio",
            name="Avvio Home Assistant",
            icon="mdi:restart",
            value=lambda c: c.ha_started,
            device_class=SensorDeviceClass.TIMESTAMP,
        ),
        Spec(
            key="attivo_da",
            name="Attivo Da",
            icon="mdi:timer-sand",
            value=lambda c: format_duration(c.uptime_seconds),
        ),
        Spec(
            key="tempo_avvio",
            name="Tempo di Avvio",
            icon="mdi:timer-outline",
            value=lambda c: c.startup_seconds,
            unit=UnitOfTime.SECONDS,
            device_class=SensorDeviceClass.DURATION,
            precision=1,
        ),
        Spec(
            key="login_falliti",
            name="Login Falliti",
            icon="mdi:account-alert",
            value=lambda c: c.login_falliti,
            attrs=lambda c: {"ultimo": c.ultimo_login_fallito},
            state_class=SensorStateClass.TOTAL_INCREASING,
        ),
        Spec(
            key="ultimo_backup",
            name="Ultimo Backup",
            icon="mdi:backup-restore",
            value=lambda c: _ts(c.ultimo_backup),
            device_class=SensorDeviceClass.TIMESTAMP,
        ),
        Spec(
            key="ultimo_report",
            name="Ultimo Report",
            icon="mdi:file-chart",
            value=lambda c: _ts(c.ultimo_report),
            device_class=SensorDeviceClass.TIMESTAMP,
            category=EntityCategory.DIAGNOSTIC,
        ),
    ]
    for key, label, icon in (
        ("core", "Core", "mdi:home-assistant"),
        ("supervisor", "Supervisor", "mdi:shield-home"),
        ("os", "OS", "mdi:harddisk"),
    ):
        specs.append(
            Spec(
                key=f"versione_{key}",
                name=label,
                icon=icon,
                value=lambda c, k=key: _version_state(c.updates.get(k)),
                attrs=lambda c, k=key: _version_attrs(c.updates.get(k)),
                device_class=SensorDeviceClass.ENUM,
                extra={"options": ["Aggiornato", "Non Aggiornato"]},
            )
        )
    return specs


# ---------------------------------------------------------------- SERVER
def _server_specs(c: ServerCoordinator) -> list[Spec]:
    specs: list[Spec] = []
    if c.e_temp:
        specs.append(Spec(key="temperatura", name="Temperatura", value=lambda c: c.temperature,
                          attrs=lambda c: {"soglia": c.settings["soglia_temp"]},
                          unit=UnitOfTemperature.CELSIUS, device_class=SensorDeviceClass.TEMPERATURE,
                          state_class=SensorStateClass.MEASUREMENT, precision=1))
    for key, name, icon, attr, th in (
        ("cpu", "CPU", "mdi:cpu-64-bit", "cpu", "soglia_cpu"),
        ("ram", "RAM", "mdi:memory", "ram", "soglia_ram"),
        ("disco", "Disco", "mdi:harddisk", "disk", "soglia_disco"),
    ):
        if getattr(c, f"e_{attr}"):
            space = {"ram": "ram_space", "disk": "disk_space"}.get(attr)
            specs.append(Spec(key=key, name=name, icon=icon, value=lambda c, a=attr: getattr(c, a),
                              attrs=lambda c, t=th, sp=space: {"soglia": c.settings[t], **(getattr(c, sp) if sp else {})}, unit=PERCENTAGE,
                              state_class=SensorStateClass.MEASUREMENT, precision=1))
    if c.e_boot:
        specs += [
            Spec(key="ultimo_avvio", name="Ultimo Avvio", icon="mdi:restart",
                 value=lambda c: c.last_boot, device_class=SensorDeviceClass.TIMESTAMP),
            Spec(key="attivo_da", name="Attivo Da", icon="mdi:timer-sand",
                 value=lambda c: format_duration(c.uptime_seconds)),
        ]
    if c.e_ssl:
        specs.append(Spec(key="ssl", name="Certificato SSL Scadenza", icon="mdi:certificate",
                          value=lambda c: c.ssl_info["scadenza"],
                          attrs=lambda c: {"giorni_rimanenti": c.ssl_info["giorni"], "valido": c.ssl_info["valido"]},
                          device_class=SensorDeviceClass.TIMESTAMP))
    if c.e_power:
        specs.append(Spec(key="potenza", name="Potenza", icon="mdi:flash", value=lambda c: c.power,
                          unit=UnitOfPower.WATT, device_class=SensorDeviceClass.POWER,
                          state_class=SensorStateClass.MEASUREMENT, precision=0))
        for key, name, sc in (
            ("oggi", "Energia Oggi", SensorStateClass.TOTAL_INCREASING),
            ("ieri", "Energia Ieri", None),
            ("mese", "Energia Mese", SensorStateClass.TOTAL_INCREASING),
            ("mese_prec", "Energia Mese Precedente", None),
            ("anno", "Energia Anno", SensorStateClass.TOTAL_INCREASING),
            ("anno_prec", "Energia Anno Precedente", None),
            ("totale", "Energia Totale", SensorStateClass.TOTAL_INCREASING),
        ):
            specs.append(Spec(key=f"energia_{key}", name=name, icon="mdi:lightning-bolt",
                              value=lambda c, k=key: round(c.energy[k], 3),
                              attrs=(lambda c: {"data_reset": c.energy["data_reset"]}) if key == "totale" else None,
                              unit=UnitOfEnergy.KILO_WATT_HOUR, device_class=SensorDeviceClass.ENERGY,
                              state_class=sc, precision=2))
        for key, name in (
            ("oggi", "Costo Oggi"),
            ("ieri", "Costo Ieri"),
            ("mese", "Costo Mese"),
            ("mese_prec", "Costo Mese Precedente"),
            ("anno", "Costo Anno"),
            ("anno_prec", "Costo Anno Precedente"),
        ):
            specs.append(Spec(key=f"costo_{key}", name=name, icon="mdi:currency-eur",
                              value=lambda c, k=key: c.cost(k),
                              attrs=lambda c: {"prezzo_kwh": c.price},
                              unit="€", device_class=SensorDeviceClass.MONETARY, precision=2))
    return specs


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([e for coord in coordinators(hass, entry) for e in _build(coord)])


def _build(coord) -> list:
    specs = _hub_specs() if isinstance(coord, HubCoordinator) else _server_specs(coord)
    return [ValueSensor(coord, s) for s in specs]


class ValueSensor(CentroServerEntity, SensorEntity):
    def __init__(self, coord, spec: Spec) -> None:
        super().__init__(coord, spec.key, spec.name, spec.icon)
        self._spec = spec
        self._attr_native_unit_of_measurement = spec.unit
        self._attr_device_class = spec.device_class
        self._attr_state_class = spec.state_class
        self._attr_suggested_display_precision = spec.precision
        self._attr_entity_category = spec.category
        if "options" in spec.extra:
            self._attr_options = spec.extra["options"]

    @property
    def native_value(self) -> Any:
        return self._spec.value(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict | None:
        return self._spec.attrs(self.coordinator) if self._spec.attrs else None
