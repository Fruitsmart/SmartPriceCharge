"""Konstanten der SmartPriceCharge-Integration."""
from homeassistant.helpers.device_registry import DeviceInfo

DOMAIN = "smart_price_charge"
DEVICE_NAME = "SmartPriceCharge"
BACKUP_NAME = "smart_price_charge_backup.json"
DATA_SUBDIR = "smart_price_charge"

CONF_ERWEITERT = "erweitert_yaml"
GEHEIM = "gemini_api_key"

# Pflichtfelder: Entitäten, die die App ohne Vorgabe liest. (Formularfeld = Argument der App)
FELDER_PFLICHT = [
    ("price_sensor_id", "sensor"),
    ("current_soc_sensor_id", "sensor"),
    ("inverter_mode_entity_id", "select"),
    ("min_soc_discharge_id", "number"),
]
FELDER_PV = [
    ("current_pv_power_sensor_id", "sensor"),
    ("battery_power_sensor_id", "sensor"),
    ("current_house_consumption_w_id", "sensor"),
    ("pv_forecast_sensor_id", "sensor"),
    ("pv_forecast_current_hour_sensor_id", "sensor"),
    ("pv_forecast_today_remaining_sensor_id", "sensor"),
    ("pv_forecast_tomorrow_sensor_id", "sensor"),
    ("sun_sensor_id", "sun"),
    ("weather_sensor_id", "weather"),
    ("cloud_coverage_sensor_id", "sensor"),
]
FELDER_EV = [
    ("wallbox_power_sensor_id", "sensor"),
    ("ev_soc_sensor_id", "sensor"),
    ("ev_wallbox_switch_id", "select"),
    ("ev_logic_mode_id", "select"),
    ("ev_wallbox_status_id", "sensor"),
    ("ev_plug_sensor_id", "binary_sensor"),
]
# Alle Formularfelder mit Entitäts-Auswahl, in Reihenfolge der Schritte
ALLE_ENTITAETEN = FELDER_PFLICHT + FELDER_PV + FELDER_EV

# Einstellungen, die man am Dashboard ändert. Name, Einheit, min, max, Schritt, Vorgabe.
EINSTELLUNGEN = {
    "battery_capacity_kwh_id": ("Batteriekapazität", "kWh", 1, 50, 0.1, 10.0),
    "charger_power_kw_id": ("Akku-Ladeleistung", "kW", 0.5, 15, 0.1, 3.0),
    "target_soc_id": ("Akku-Ladeziel", "%", 10, 100, 1, 90),
    "charge_intervals_input_id": ("Anzahl günstigste Viertelstunden", None, 0, 48, 1, 4),
    "price_discharge_threshold_id": ("Entladeschwelle Strompreis", "EUR/kWh", 0, 1, 0.01, 0.25),
    "pv_forecast_threshold_kw_id": ("PV-Prognose-Schwelle", "kW", 0, 10, 0.1, 1.0),
    "current_pv_threshold_w_id": ("PV-Schwelle aktuell", "W", 0, 10000, 10, 1400),
    "ev_target_soc_id": ("E-Auto Tagesziel", "%", 0, 100, 1, 80),
    "monday_min_soc_id": ("E-Auto Pendler-Ziel Montag", "%", 0, 100, 1, 60),
    "ev_immediate_charge_price_id": ("E-Auto sofort laden unter", "EUR/kWh", 0, 1, 0.01, 0.20),
}

# Schalter: Name, Vorgabe
SCHALTER = {
    "app_enabled_switch_id": ("App aktiv", True),
    "ev_boost_switch_id": ("Sofort-Laden (Boost)", False),
    "ev_logic_active_id": ("E-Auto-Steuerung aktiv", True),
}

# Anzeigen, die die App schreibt
ANZEIGEN = {
    "dashboard_status_text_id": "Status",
    "next_charge_time_id": "Nächste Ladezeit",
    "cheap_hours_text_id": "Günstigste Stunden",
    "cheap_hour_toggle_id": "Günstige Stunde jetzt",
    "ai_advice_text_id": "KI-Empfehlung",
    "ev_charge_plan_id": "E-Auto-Ladeplan",
    "report_id": "Monatsbericht",
}

# Zähler: Name, Einheit (EUR oder kWh). Sie werden wiederhergestellt, wenn HA neu startet.
ZAEHLER = {
    "savings_month_id": ("Ersparnis Monat", "EUR"),
    "discharge_savings_month_id": ("Ersparnis Entladen Monat", "EUR"),
    "pv_savings_month_id": ("Ersparnis PV-Direkt Monat", "EUR"),
    "charged_kwh_month_id": ("Geladene kWh Akku Monat", "kWh"),
    "cost_month_id": ("Netzkosten Monat", "EUR"),
    "savings_total_id": ("Ersparnis gesamt", "EUR"),
    "discharge_savings_total_id": ("Ersparnis Entladen gesamt", "EUR"),
    "pv_savings_total_id": ("Ersparnis PV-Direkt gesamt", "EUR"),
    "charged_kwh_total_id": ("Geladene kWh Akku gesamt", "kWh"),
    "cost_total_id": ("Netzkosten gesamt", "EUR"),
}

# Die Auslöser-Schaltfläche für die KI-Analyse. Die App wird direkt von der Schaltfläche aufgerufen.
KI_SCHALTFLAECHE = "ai_trigger_button_id"


def device_info(entry) -> DeviceInfo:
    return DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=DEVICE_NAME)
