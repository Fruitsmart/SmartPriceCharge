"""Findet die Sensoren eines Geräts (E-Auto, Hausakku, Wallbox) über die Geräteliste.

Die Zuordnung ist nur ein Vorschlag. Der Dialog zeigt sie, und erst nach deiner Bestätigung
wird etwas gespeichert. Die App bekommt danach dieselben Entitäts-IDs wie bisher.
"""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er


@dataclass(frozen=True)
class _Entitaet:
    entity_id: str
    domain: str
    device_class: str | None
    unit: str | None
    name: str


# Rolle -> Formular-Schlüssel -> Regel. Ohne "dc" reicht der Name, ohne "woerter" nur der Typ.
REGELN: dict[str, dict[str, dict]] = {
    "akku": {
        "current_soc_sensor_id": {"domain": "sensor", "dc": "battery", "unit": ("%",),
                                  "woerter": ("soc", "ladezustand", "state_of_charge", "battery", "akku")},
        "battery_power_sensor_id": {"domain": "sensor", "dc": "power",
                                    "woerter": ("battery", "akku", "batterie")},
        "inverter_mode_entity_id": {"domain": "select", "woerter": ("ems", "mode", "modus")},
        "inverter_operation_mode_entity_id": {"domain": "select", "woerter": ("operation", "betriebs")},
        "min_soc_discharge_id": {"domain": "number", "woerter": ("depth", "dod", "entlade", "discharge")},
        "inverter_max_soc_entity_id": {"domain": "number", "woerter": ("eco", "max_soc")},
    },
    "ev": {
        "ev_soc_sensor_id": {"domain": "sensor", "dc": "battery", "unit": ("%",),
                             "woerter": ("ladezustand", "soc", "battery", "akku", "state")},
        "ev_reichweite_sensor_id": {"domain": "sensor", "unit": ("km",),
                                    "woerter": ("reichweite", "range")},
    },
    "wallbox": {
        "wallbox_power_sensor_id": {"domain": "sensor", "dc": "power", "unit": ("W", "kW"),
                                    "woerter": ("nrg", "leistung", "power")},
        "ev_wallbox_switch_id": {"domain": "select", "woerter": ("frc", "modus", "mode")},
        "ev_logic_mode_id": {"domain": "select", "woerter": ("lmo", "logik")},
        "ev_wallbox_status_id": {"domain": "sensor", "woerter": ("car", "status")},
        "ev_plug_sensor_id": {"domain": "binary_sensor", "woerter": ("car", "plug", "stecker")},
    },
}


def domain_zu(schluessel: str) -> str | None:
    for regeln in REGELN.values():
        if schluessel in regeln:
            return regeln[schluessel]["domain"]
    return None


def _entitaeten(hass: HomeAssistant, device_id: str) -> list[_Entitaet]:
    reg = er.async_get(hass)
    out: list[_Entitaet] = []
    for eintrag in er.async_entries_for_device(reg, device_id):
        zustand = hass.states.get(eintrag.entity_id)
        attr = zustand.attributes if zustand else {}
        dc = attr.get("device_class") or eintrag.original_device_class
        unit = attr.get("unit_of_measurement")
        name = f"{eintrag.entity_id} {eintrag.original_name or ''}".lower()
        out.append(_Entitaet(eintrag.entity_id, eintrag.domain, dc, unit, name))
    return out


def _treffer(ents: list[_Entitaet], regel: dict) -> str | None:
    for e in ents:
        if e.domain != regel["domain"]:
            continue
        if "dc" in regel and e.device_class != regel["dc"]:
            continue
        if "unit" in regel and (e.unit or "") not in regel["unit"]:
            continue
        woerter = regel.get("woerter")
        if woerter and not any(w in e.name for w in woerter):
            continue
        return e.entity_id
    return None


def vorschlaege(hass: HomeAssistant, geraete: dict[str, str | None]) -> dict[str, str]:
    """geraete: Rolle ("akku", "ev", "wallbox") -> Geräte-ID. Liefert Formular-Schlüssel -> Entitäts-ID.

    Gefundene Entitäten stehen drin, nicht gefundene fehlen. Nichts wird gespeichert.
    """
    out: dict[str, str] = {}
    for rolle, device_id in geraete.items():
        if not device_id or rolle not in REGELN:
            continue
        ents = _entitaeten(hass, device_id)
        for schluessel, regel in REGELN[rolle].items():
            eid = _treffer(ents, regel)
            if eid:
                out[schluessel] = eid
    return out
