"""Tests für SmartPriceCharge. Laufen ohne AppDaemon und ohne Home Assistant.

Ausführen (im Repo-Hauptordner):
    python3 -m unittest discover -s tests -v
"""
import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TZ = ZoneInfo("Europe/Berlin")


class FakeHass:
    """Minimaler Ersatz für AppDaemon: speichert Zustände und Aufrufe."""

    def __init__(self, args, states, now):
        self.args = args
        self.states = states
        self._now = now
        self.calls = []
        self.logs = []
        self.set = {}

    def log(self, msg, level="INFO"):
        self.logs.append((level, msg))

    def get_state(self, eid, attribute=None):
        v = self.states.get(eid)
        if attribute is None:
            return v.get("state") if isinstance(v, dict) else v
        if attribute == "all":
            return v
        if isinstance(v, dict):
            return (v.get("attributes") or {}).get(attribute)
        return None

    def set_state(self, eid, state=None, attributes=None):
        self.set[eid] = state

    def call_service(self, service, **kwargs):
        self.calls.append(("service", service, kwargs))

    def run_in(self, cb, delay, **kwargs):
        self.calls.append(("run_in", cb.__name__, kwargs))
        return object()

    def run_every(self, *a, **k):
        return None

    def run_daily(self, *a, **k):
        return None

    def listen_state(self, *a, **k):
        return None

    def listen_event(self, *a, **k):
        return None

    def turn_on(self, eid):
        self.calls.append(("turn_on", eid))

    def turn_off(self, eid):
        self.calls.append(("turn_off", eid))

    def cancel_timer(self, handle):
        return None

    def get_now(self):
        return self._now


def install_fake_appdaemon():
    for name in ("appdaemon", "appdaemon.plugins", "appdaemon.plugins.hass"):
        sys.modules.setdefault(name, types.ModuleType(name))
    hassapi = types.ModuleType("appdaemon.plugins.hass.hassapi")
    hassapi.Hass = FakeHass
    sys.modules["appdaemon.plugins.hass.hassapi"] = hassapi


def load_app_module():
    install_fake_appdaemon()
    spec = importlib.util.spec_from_file_location("smart_price_charge", os.path.join(ROOT, "smart_price_charge.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def price_slots(day, base=0.30, peak=0.62, peak_hour=17.75):
    """96 Viertelstunden-Preise mit Abendpeak."""
    out = []
    start = datetime(day.year, day.month, day.day, tzinfo=TZ)
    for i in range(96):
        h = i / 4
        dist = abs(h - peak_hour)
        price = peak if dist < 0.5 else base + (peak - base) * max(0.0, 1 - dist / 6)
        out.append({"startsAt": (start + timedelta(minutes=15 * i)).isoformat(), "total": round(price, 4)})
    return out


BASE_ARGS = {
    "price_sensor_id": "sensor.preis",
    "current_soc_sensor_id": "sensor.soc",
    "inverter_mode_entity_id": "select.ems",
    "battery_capacity_kwh_id": "input_number.kwh",
    "charger_power_kw_id": "input_number.ladeleistung",
    "target_soc_id": "input_number.ziel",
    "pv_forecast_threshold_kw_id": "input_number.fc_schwelle",
    "current_pv_threshold_w_id": "input_number.pv_schwelle",
    "price_discharge_threshold_id": "input_number.entladeschwelle",
    "min_soc_discharge_id": "number.dod",
    "current_pv_power_sensor_id": "sensor.pv",
    "battery_power_sensor_id": "sensor.batt",
    "current_house_consumption_w_id": "sensor.haus",
    "pv_forecast_today_remaining_sensor_id": "sensor.fc_rest",
    "startup_delay_seconds": 0,
}


def make_app(now, states=None, extra=None):
    module = load_app_module()
    args = dict(BASE_ARGS)
    tmp = tempfile.mkdtemp()
    args["ev_stats_file"] = os.path.join(tmp, "ev_stats.json")
    args.update(extra or {})
    base_states = {
        "sensor.preis": {"state": "0.3", "attributes": {"today": price_slots(now.date()), "tomorrow": []}},
        "sensor.soc": "67",
        "sensor.pv": "0",
        "sensor.batt": "0",
        "sensor.haus": "500",
        "sensor.fc_rest": "2",
        "select.ems": "auto",
        "input_number.kwh": "7.5",
        "input_number.ladeleistung": "3.5",
        "input_number.ziel": "100",
        "input_number.fc_schwelle": "1.0",
        "input_number.pv_schwelle": "1000",
        "input_number.entladeschwelle": "0.30",
        "number.dod": "90",
        "input_boolean.ev_boost_mode": "off",
    }
    base_states.update(states or {})
    app = module.SmartPriceCharge.__new__(module.SmartPriceCharge)
    FakeHass.__init__(app, args, base_states, now)
    app.initialize()
    return app


def last_ems_target(app):
    cmds = [c for c in app.calls if c[0] == "run_in" and c[1] == "_delayed_ems_mode_cmd"]
    return cmds[-1][2]["target_mode"] if cmds else None


class PeakTests(unittest.TestCase):
    def test_naechster_peak_wird_gefunden(self):
        module = load_app_module()
        app = module.SmartPriceCharge.__new__(module.SmartPriceCharge)
        prices = [{"price": p, "time_dt": i} for i, p in enumerate([0.30, 0.31, 0.45, 0.62, 0.40, 0.35])]
        peak = app._find_next_peak(prices, 0.10)
        self.assertEqual(peak["price"], 0.62)


class BoostTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 27, 15, 0, tzinfo=TZ)
        self.car = {
            "input_boolean.ev_boost_mode": "on",
            "sensor.haus": "11493",
            "sensor.pv": "843",
            "sensor.batt": "3550",
            "sensor.wb": "11000",
            "binary_sensor.plug": "on",
            "sensor.wb_status": "laden",
            "select.wb_frc": "2",
        }
        self.extra = {
            "wallbox_power_sensor_id": "sensor.wb",
            "ev_boost_switch_id": "input_boolean.ev_boost_mode",
            "ev_plug_sensor_id": "binary_sensor.plug",
            "ev_wallbox_status_id": "sensor.wb_status",
            "ev_wallbox_switch_id": "select.wb_frc",
        }

    def test_boost_haelt_akku_im_standby(self):
        app = make_app(self.now, states=dict(self.car, **{"sensor.soc": "67"}), extra=self.extra)
        app.main_logic({})
        self.assertEqual(last_ems_target(app), "battery_standby")

    def test_boost_unter_reserve_schuetzt_akku_auch(self):
        app = make_app(self.now, states=dict(self.car, **{"sensor.soc": "20"}), extra=self.extra)
        app.main_logic({})
        self.assertEqual(last_ems_target(app), "battery_standby")


class TrackingTests(unittest.TestCase):
    def test_pv_direkt_zaehlt_nur_das_haus(self):
        now = datetime(2026, 11, 27, 15, 0, tzinfo=TZ)
        app = make_app(now, extra={"wallbox_power_sensor_id": "sensor.wb", "feed_in_price_eur": 0.08,
                                       "pv_savings_month_id": "input_number.pv_monat", "pv_savings_total_id": "input_number.pv_gesamt"})
        app.states["sensor.wb"] = "11000"
        app._update_tracking_stats(0.5, 843, 0, 11493)
        erwartet = (493 / 1000.0) * (1.0 / 60.0) * (0.5 - 0.08)
        self.assertAlmostEqual(float(app.set[app.pv_savings_month_id]), erwartet, places=6)

    def test_pv_im_akku_hat_einspeise_einstand(self):
        now = datetime(2026, 11, 27, 12, 0, tzinfo=TZ)
        app = make_app(now, extra={"feed_in_price_eur": 0.08})
        app._battery_stored_kwh = 0.0
        app._battery_avg_buy_price = 0.25
        app._update_tracking_stats(0.45, 3000, -2000, 500)
        self.assertAlmostEqual(app._battery_avg_buy_price, 0.08, places=4)


class EvPlugTests(unittest.TestCase):
    def test_anstecker_preis_ist_vergleichspreis(self):
        now = datetime(2026, 11, 27, 14, 30, tzinfo=TZ)
        states = {"sensor.tibber_wallbox_kwh_monat": "184.32", "sensor.tibber_wallbox_kosten_monat": "72.39"}
        app = make_app(now, states=states, extra={"ev_plug_sensor_id": "binary_sensor.plug"})
        app._ev_plugged("binary_sensor.plug", None, "off", "on", {})
        self.assertEqual(len(app._ev_sessions), 1)
        preis = app._ev_sessions[0]["price"]
        app._ev_update(now, app.states["sensor.preis"]["attributes"]["today"])
        self.assertAlmostEqual(float(app.set["sensor.smart_ev_vergleichspreis_monat"]), preis, places=4)
        ist = 72.39 / 184.32
        self.assertAlmostEqual(float(app.set["sensor.smart_ev_ersparnis_monat"]), 184.32 * (preis - ist), places=1)

    def test_nur_wechsel_auf_an_zaehlt(self):
        now = datetime(2026, 11, 27, 14, 30, tzinfo=TZ)
        app = make_app(now, extra={"ev_plug_sensor_id": "binary_sensor.plug"})
        app._ev_plugged("binary_sensor.plug", None, "on", "on", {})
        app._ev_plugged("binary_sensor.plug", None, "on", "off", {})
        self.assertEqual(app._ev_sessions, [])


class EntityCheckTests(unittest.TestCase):
    def test_fehlende_entitaet_wird_gemeldet(self):
        now = datetime(2026, 11, 27, 14, 30, tzinfo=TZ)
        app = make_app(now, extra={"ev_wallbox_status_id": "sensor.gibt_es_nicht"})
        app._check_entities()
        meldung = [m for lvl, m in app.logs if "fehlen" in m]
        self.assertTrue(meldung)
        self.assertIn("ev_wallbox_status_id=sensor.gibt_es_nicht", meldung[0])
        self.assertNotIn("sensor.soc", meldung[0])


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.now = datetime(2026, 11, 27, 14, 30, tzinfo=TZ)

    def _pfade(self, ordner):
        return {
            "pv_calibration_file": os.path.join(ordner, "pv_calibration.json"),
            "ev_stats_file": os.path.join(ordner, "ev_stats.json"),
            "backup_file": os.path.join(self.tmp, "backup.json"),
        }

    def _sicherung(self):
        return {
            "format": "smart_price_charge_backup",
            "format_version": 1,
            "files": {
                "ev_stats.json": {"days": {"2026-11-26": 0.31}, "sessions": []},
                "pv_calibration.json": [{"forecast": 5.0, "measured": 4.5}],
            },
        }

    def test_export_schreibt_beide_dateien(self):
        ordner = os.path.join(self.tmp, "quelle")
        os.makedirs(ordner)
        pfade = self._pfade(ordner)
        with open(pfade["pv_calibration_file"], "w", encoding="utf-8") as f:
            json.dump([{"forecast": 5.0, "measured": 4.5}], f)
        with open(pfade["ev_stats_file"], "w", encoding="utf-8") as f:
            json.dump({"days": {"2026-11-26": 0.31}, "sessions": []}, f)
        app = make_app(self.now, extra=pfade)
        self.assertTrue(app._backup_export())
        with open(pfade["backup_file"], encoding="utf-8") as f:
            backup = json.load(f)
        self.assertEqual(backup["format"], "smart_price_charge_backup")
        self.assertEqual(backup["files"]["ev_stats.json"]["days"]["2026-11-26"], 0.31)
        self.assertEqual(backup["files"]["pv_calibration.json"][0]["measured"], 4.5)

    def test_export_ohne_daten_schreibt_nichts(self):
        ordner = os.path.join(self.tmp, "leer")
        os.makedirs(ordner)
        pfade = self._pfade(ordner)
        app = make_app(self.now, extra=pfade)
        self.assertFalse(app._backup_export())
        self.assertFalse(os.path.exists(pfade["backup_file"]))

    def test_restore_stellt_fehlende_dateien_her(self):
        ordner = os.path.join(self.tmp, "neu")
        os.makedirs(ordner)
        pfade = self._pfade(ordner)
        with open(pfade["backup_file"], "w", encoding="utf-8") as f:
            json.dump(self._sicherung(), f)
        make_app(self.now, extra=pfade)
        with open(pfade["ev_stats_file"], encoding="utf-8") as f:
            self.assertEqual(json.load(f)["days"]["2026-11-26"], 0.31)
        self.assertTrue(os.path.exists(pfade["pv_calibration_file"]))

    def test_restore_ueberschreibt_vorhandene_dateien_nicht(self):
        ordner = os.path.join(self.tmp, "bestand")
        os.makedirs(ordner)
        pfade = self._pfade(ordner)
        with open(pfade["backup_file"], "w", encoding="utf-8") as f:
            json.dump(self._sicherung(), f)
        with open(pfade["ev_stats_file"], "w", encoding="utf-8") as f:
            json.dump({"days": {"2026-11-20": 0.10}, "sessions": []}, f)
        make_app(self.now, extra=pfade)
        with open(pfade["ev_stats_file"], encoding="utf-8") as f:
            self.assertEqual(json.load(f)["days"], {"2026-11-20": 0.10})

    def test_unbekanntes_backup_format_wird_ignoriert(self):
        ordner = os.path.join(self.tmp, "fremd")
        os.makedirs(ordner)
        pfade = self._pfade(ordner)
        with open(pfade["backup_file"], "w", encoding="utf-8") as f:
            json.dump({"format": "etwas_anderes", "files": self._sicherung()["files"]}, f)
        make_app(self.now, extra=pfade)
        self.assertFalse(os.path.exists(pfade["ev_stats_file"]))


if __name__ == "__main__":
    unittest.main()
