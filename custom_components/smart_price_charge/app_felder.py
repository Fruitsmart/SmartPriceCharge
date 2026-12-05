"""App-Einstellungen, die früher nur in der Zusatz-YAML standen.

Jeder Schlüssel ist genau das Argument, das die App liest. Die Form bietet je nach Art an:
- ("zahl", Vorgabe, min, max, Schritt): Zahlenfeld
- ("bool", Vorgabe): Schalter
- ("text", Vorgabe): Textfeld
- ("entity", Domain): Entitäts-Auswahl, leer = Vorgabe der App
"""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector

ABSCHNITTE: dict[str, tuple[str, dict[str, tuple]]] = {
    "speicher": ("Akku und Laden", {
        "efficiency_factor": ("Wirkungsgrad Akku", "zahl", 0.90, 0.5, 1.0, 0.01),
        "soc_threshold_medium": ("Mittlerer Akku-Ladestand ab (%)", "zahl", 75.0, 0, 100, 1),
        "spread_medium_soc_eur": ("Mindest-Preisspanne bei mittlerem Akku (€/kWh)", "zahl", 0.15, 0, 1, 0.01),
        "soc_threshold_high": ("Hoher Akku-Ladestand ab (%)", "zahl", 90.0, 0, 100, 1),
        "spread_high_soc_eur": ("Mindest-Preisspanne bei hohem Akku (€/kWh)", "zahl", 0.25, 0, 1, 0.01),
        "sleep_over_soc": ("Schlafmodus: Mindest-Ladestand (%)", "zahl", 30.0, 0, 100, 1),
        "home_battery_priority_soc": ("Heimspeicher-Zielschwelle (%)", "zahl", 95.0, 0, 100, 1),
        "home_battery_priority_hysteresis": ("Hysterese Heimspeicher (%)", "zahl", 5.0, 0, 50, 0.5),
        "boost_battery_reserve_soc": ("Akku-Reserve beim Sofort-Laden (%)", "zahl", 30.0, 0, 100, 1),
        "max_load_w": ("Maximale Ladeleistung des Akkus (W)", "zahl", 1000.0, 0, 20000, 50),
        "morning_load_w": ("Last am Morgen (W)", "zahl", 0.0, 0, 5000, 10),
        "peak_reserve_margin": ("Reserve für Preisspitzen", "zahl", 0.10, 0, 1, 0.01),
        "need_based_target": ("Ladeziel am Bedarf ausrichten", "bool", True),
        "grid_charge_in_sun": ("Laden aus dem Netz bei Sonne erlauben", "bool", True),
        "inverter_stuck_after_s": ("Wartezeit, bevor der Wechselrichter als hängend gilt (s)", "zahl", 300, 30, 3600, 30),
    }),
    "preise": ("Strompreise", {
        "min_price_spread_eur": ("Mindest-Preisspanne (€/kWh)", "zahl", 0.06, 0, 1, 0.01),
        "min_cycle_profit_eur": ("Mindestgewinn je Ladezyklus (€)", "zahl", 0.02, 0, 1, 0.01),
        "morning_min_diff": ("Mindest-Preisunterschied am Morgen (€/kWh)", "zahl", 0.10, 0, 1, 0.01),
        "peak_swing_eur": ("Preisschwankung, ab der es eine Spitze ist (€/kWh)", "zahl", 0.10, 0, 1, 0.01),
        "price_tie_eur": ("Preise gelten als gleich bei Differenz unter (€/kWh)", "zahl", 0.01, 0, 0.5, 0.01),
        "feed_in_price_eur": ("Einspeisevergütung (€/kWh)", "zahl", 0.08, 0, 1, 0.01),
    }),
    "pv": ("Photovoltaik", {
        "pv_forecast_safety_factor": ("Sicherheitsfaktor PV-Prognose", "zahl", 0.50, 0, 1, 0.05),
        "pv_takeover_min_kwh": ("PV-Übernahme ab (kWh)", "zahl", 4.0, 0, 50, 0.5),
        "pv_takeover_delay_h": ("PV-Übernahme Verzögerung (h)", "zahl", 2.0, 0, 24, 0.5),
        "pv_auto_calibrate": ("PV-Prognose automatisch kalibrieren", "bool", False),
        "avg_consumption_sensor_id": ("Hausverbrauch Mittelwert", "entity", "sensor"),
        "pv_forecast_today_sensor_id": ("PV-Prognose heute gesamt", "entity", "sensor"),
        "pv_peak_time_sensor_id": ("Zeitpunkt der PV-Spitze heute", "entity", "sensor"),
    }),
    "ev": ("E-Auto und Wallbox", {
        "ev_battery_capacity_kwh": ("Akkugröße E-Auto (kWh)", "zahl", 77.0, 1, 200, 0.5),
        "ev_charger_power_kw": ("Ladeleistung Wallbox (kW)", "zahl", 11.0, 0.5, 50, 0.5),
        "ev_immediate_charge_price": ("E-Auto sofort laden unter, Ersatzwert (€/kWh)", "zahl", 0.20, 0, 1, 0.01),
        "monday_deadline_start_hour": ("Pendler: Planung ab Stunde am Montag", "zahl", 12, 0, 23, 1),
        "monday_deadline_time_id": ("Pendler: Abfahrtszeit Montag", "entity", "input_datetime"),
        "ev_charge_plan_id": ("E-Auto-Ladeplan (Textfeld)", "entity", "input_text"),
    }),
    "wechselrichter": ("Wechselrichter (für Fachleute)", {
        "inverter_operation_mode_entity_id": ("Betriebsart des Wechselrichters", "entity", "select"),
        "inverter_max_soc_entity_id": ("Eco-Modus Ziel-Ladestand", "entity", "number"),
        "inverter_mode_charge": ("Modus Laden (EMS)", "text", "charge_battery"),
        "inverter_mode_general": ("Modus Allgemein (EMS)", "text", "auto"),
        "inverter_mode_backup": ("Modus Backup (EMS)", "text", "battery_standby"),
        "inverter_op_mode_charge": ("Betriebsart Laden", "text", "eco_charge"),
        "inverter_op_mode_general": ("Betriebsart Allgemein", "text", "general"),
        "inverter_op_mode_backup": ("Betriebsart Backup", "text", "backup"),
    }),
    "erweitert": ("Erweitert", {
        "startup_delay_seconds": ("Wartezeit nach Neustart (s)", "zahl", 120, 0, 600, 1),
        "debug_mode": ("Debug-Modus", "bool", False),
        "log_debug_level": ("Ausführliches Protokoll", "bool", False),
    }),
}

# Gleiche Struktur ohne die Abschnittsnamen: Schlüssel -> Art und Vorgabe
FELDER: dict[str, tuple] = {}
for _name, _inhalt in ABSCHNITTE.items():
    FELDER.update(_inhalt[1] if isinstance(_inhalt, tuple) else _inhalt)


def _selektor(spec: tuple):
    art = spec[1]
    if art == "zahl":
        _, _, _vorgabe, lo, hi, schritt = spec
        return selector.NumberSelector(selector.NumberSelectorConfig(
            min=lo, max=hi, step=schritt, mode=selector.NumberSelectorMode.BOX))
    if art == "bool":
        return selector.BooleanSelector()
    if art == "text":
        return selector.TextSelector()
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=spec[2]))


def abschnitts_schema(daten: dict[str, Any]) -> vol.Schema:
    """Formular mit einklappbaren Abschnitten. Gespeicherte Werte sind vorausgefüllt."""
    abschnitte: dict = {}
    for name, (_titel, eintraege) in ABSCHNITTE.items():
        inhalt: dict = {}
        for key, spec in eintraege.items():
            if spec[1] == "entity":
                inhalt[vol.Optional(key, description={"suggested_value": daten.get(key)})] = _selektor(spec)
            else:
                inhalt[vol.Optional(key, default=daten.get(key, spec[2]))] = _selektor(spec)
        abschnitte[vol.Optional(name)] = section(vol.Schema(inhalt), {"collapsed": True})
    return vol.Schema(abschnitte)


def _wert(spec: tuple | None, wert: Any) -> Any:
    if wert in (None, ""):
        return None
    if spec and spec[1] == "zahl" and isinstance(spec[2], int):
        return int(round(float(wert)))
    return wert


def flach(eingabe: dict[str, Any]) -> dict[str, Any]:
    """Holt die Werte aus den Abschnitten heraus. Ganzzahlen bleiben ganz, wie die App sie erwartet."""
    out: dict[str, Any] = {}
    for k, v in eingabe.items():
        if k in ABSCHNITTE and isinstance(v, dict):
            for key, wert in v.items():
                out[key] = _wert(FELDER.get(key), wert)
        else:
            out[k] = v
    return out
