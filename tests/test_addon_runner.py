"""Tests für das Add-on (smartpricecharge/). Laufen ohne Home Assistant.

Der Shim spricht gegen einen lokalen Fake-Home-Assistant über HTTP. Der Umzug
wird mit einer Sicherungsdatei aus /share durchgespielt, und die echte App
läuft bis initialize() gegen den Fake.

Ausführen (im Repo-Hauptordner):
    python3 -m unittest discover -s tests -v
"""
import http.server
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from datetime import datetime, time, timedelta
from io import StringIO
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDON = os.path.join(ROOT, "smartpricecharge")
sys.path.insert(0, ADDON)

import requests  # noqa: E402
import yaml  # noqa: E402
import runner  # noqa: E402

TZ = ZoneInfo("Europe/Berlin")
TOKEN = "test-token"
APPDAEMON_MODULE = ["appdaemon", "appdaemon.plugins", "appdaemon.plugins.hass", "appdaemon.plugins.hass.hassapi"]
_gesichert = {}


def setUpModule():
    # Der Shim registriert ein eigenes AppDaemon-Modul. Die Tests der Haupt-App sollen davon unberührt bleiben.
    _gesichert.update({name: sys.modules.get(name) for name in APPDAEMON_MODULE})


def tearDownModule():
    for name, modul in _gesichert.items():
        if modul is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = modul


class FakeHA:
    """Minimaler Home Assistant über HTTP: Zustände, Dienstaufrufe, Token-Prüfung."""

    def __init__(self):
        self.zustaende = {}
        self.aufrufe = []
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}/api"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def _handler(self):
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def _antwort(self, code, obj=None):
                body = b"" if obj is None else json.dumps(obj).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _erlaubt(self):
                if self.headers.get("Authorization") == f"Bearer {TOKEN}":
                    return True
                self._antwort(401, {"message": "Unauthorized"})
                return False

            def _body(self):
                laenge = int(self.headers.get("Content-Length") or 0)
                return json.loads(self.rfile.read(laenge) or b"{}")

            def _entitaet(self):
                return self.path.rsplit("/", 1)[1]

            def do_GET(self):
                if not self._erlaubt():
                    return
                if self.path == "/api/config":
                    return self._antwort(200, {"time_zone": "Europe/Berlin"})
                if self.path.startswith("/api/states/"):
                    eid = self._entitaet()
                    if eid in fake.zustaende:
                        return self._antwort(200, fake.zustaende[eid])
                    return self._antwort(404, {"message": "Entity not found."})
                self._antwort(404, {"message": "Not found"})

            def do_POST(self):
                if not self._erlaubt():
                    return
                body = self._body()
                if self.path.startswith("/api/states/"):
                    eid = self._entitaet()
                    fake.zustaende[eid] = {"entity_id": eid, "state": body.get("state"),
                                           "attributes": body.get("attributes") or {}}
                    return self._antwort(200, fake.zustaende[eid])
                if self.path.startswith("/api/services/"):
                    fake.aufrufe.append((self.path[len("/api/services/"):], body))
                    return self._antwort(200, [])
                self._antwort(404, {"message": "Not found"})

        return Handler


class ShimTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeHA()
        self.ha = runner.HAClient(base=self.fake.base, token=TOKEN)
        runner.Hass.ha = self.ha

    def tearDown(self):
        self.fake.stop()

    def test_unbekannte_entitaet_ist_none(self):
        self.assertIsNone(self.ha.get_state("sensor.gibt_es_nicht"))

    def test_falscher_token_wird_abgelehnt(self):
        schlecht = runner.HAClient(base=self.fake.base, token="falsch")
        with self.assertRaises(requests.HTTPError):
            schlecht.get_state("sensor.x")

    def test_zeitzone_kommt_von_home_assistant(self):
        self.assertEqual(self.ha.time_zone(), "Europe/Berlin")

    def test_set_state_behaelt_vorhandene_attribute(self):
        self.fake.zustaende["sensor.x"] = {"entity_id": "sensor.x", "state": "1",
                                           "attributes": {"unit_of_measurement": "kWh", "friendly_name": "X"}}
        self.ha.set_state("sensor.x", "2.5", {"icon": "mdi:flash"})
        zustand = self.fake.zustaende["sensor.x"]
        self.assertEqual(zustand["state"], "2.5")
        self.assertEqual(zustand["attributes"],
                         {"unit_of_measurement": "kWh", "friendly_name": "X", "icon": "mdi:flash"})

    def test_set_state_legt_neue_entitaet_an(self):
        self.ha.set_state("sensor.neu", "7")
        self.assertEqual(self.fake.zustaende["sensor.neu"]["state"], "7")

    def test_call_service_nutzt_domain_und_dienst(self):
        self.ha.call_service("select", "select_option", {"entity_id": "select.a", "option": "2"})
        self.assertEqual(self.fake.aufrufe, [("select/select_option", {"entity_id": "select.a", "option": "2"})])

    def test_hass_get_state_all_liefert_ganzen_eintrag(self):
        self.fake.zustaende["input_text.x"] = {"entity_id": "input_text.x", "state": "hallo",
                                               "attributes": {"last_reset_date": "2026-12-01"}}
        eintrag = runner.Hass().get_state("input_text.x", attribute="all")
        self.assertEqual(eintrag["attributes"]["last_reset_date"], "2026-12-01")
        self.assertEqual(runner.Hass().get_state("input_text.x", attribute="last_reset_date"), "2026-12-01")
        self.assertEqual(runner.Hass().get_state("input_text.x"), "hallo")

    def test_hass_turn_on_nutzt_homeassistant(self):
        runner.Hass().turn_on("input_boolean.x")
        self.assertEqual(self.fake.aufrufe[-1], ("homeassistant/turn_on", {"entity_id": "input_boolean.x"}))

    def test_hass_set_state_ohne_wert_schreibt_leer(self):
        runner.Hass().set_state("sensor.leer")
        self.assertEqual(self.fake.zustaende["sensor.leer"]["state"], "")


class SchedulerTests(unittest.TestCase):
    JETZT = datetime(2026, 12, 5, 12, 0, 0, tzinfo=TZ)

    def scheduler(self, werte=None):
        werte = werte if werte is not None else {}
        return runner.Scheduler(TZ, read=lambda e, a=None: werte.get(e), sync=True)

    def test_run_in_feuert_einmal(self):
        s = self.scheduler()
        aufrufe = []
        s.add("in", lambda kw: aufrufe.append(kw), {"option": "2"}, at=self.JETZT + timedelta(seconds=5))
        s.tick(self.JETZT + timedelta(seconds=4))
        self.assertEqual(aufrufe, [])
        s.tick(self.JETZT + timedelta(seconds=6))
        s.tick(self.JETZT + timedelta(seconds=7))
        self.assertEqual(aufrufe, [{"option": "2"}])

    def test_run_every_wiederholt(self):
        s = self.scheduler()
        aufrufe = []
        s.add("every", lambda kw: aufrufe.append(1), {}, at=self.JETZT, interval=60)
        s.tick(self.JETZT)
        s.tick(self.JETZT + timedelta(seconds=30))
        self.assertEqual(len(aufrufe), 1)
        s.tick(self.JETZT + timedelta(seconds=61))
        self.assertEqual(len(aufrufe), 2)

    def test_run_daily_feuert_zur_uhrzeit(self):
        s = self.scheduler()
        aufrufe = []
        uhr = time(4, 0, 0)
        start = datetime(2026, 12, 5, 3, 0, 0, tzinfo=TZ)
        jid = s.add("daily", lambda kw: aufrufe.append(1), {}, at=s.naechste_uhrzeit(uhr, start), uhrzeit=uhr)
        s.tick(datetime(2026, 12, 5, 3, 59, 0, tzinfo=TZ))
        self.assertEqual(aufrufe, [])
        s.tick(datetime(2026, 12, 5, 4, 0, 1, tzinfo=TZ))
        s.tick(datetime(2026, 12, 5, 4, 30, 0, tzinfo=TZ))
        self.assertEqual(len(aufrufe), 1)
        self.assertEqual(s.jobs[jid]["at"], datetime(2026, 12, 6, 4, 0, 0, tzinfo=TZ))

    def test_listen_state_feuert_bei_aenderung(self):
        werte = {"sensor.a": "alt"}
        s = self.scheduler(werte)
        aufrufe = []
        s.listen(lambda e, a, alt, neu, kw: aufrufe.append((e, a, alt, neu, kw)), "sensor.a", None, {"tag": 1})
        s.tick(self.JETZT)
        werte["sensor.a"] = "neu"
        s.tick(self.JETZT + timedelta(seconds=1))
        self.assertEqual(aufrufe, [])
        s.tick(self.JETZT + timedelta(seconds=4))
        self.assertEqual(aufrufe, [("sensor.a", None, "alt", "neu", {"tag": 1})])

    def test_cancel_verhindert_ausfuehrung(self):
        s = self.scheduler()
        aufrufe = []
        jid = s.add("in", lambda kw: aufrufe.append(1), {}, at=self.JETZT + timedelta(seconds=5))
        s.cancel(jid)
        s.tick(self.JETZT + timedelta(seconds=10))
        self.assertEqual(aufrufe, [])

    def test_fehler_im_callback_stoppt_nichts(self):
        s = self.scheduler()
        ok = []

        def kaputt(kw):
            raise RuntimeError("absichtlich")

        s.add("in", kaputt, {}, at=self.JETZT)
        s.add("in", lambda kw: ok.append(1), {}, at=self.JETZT)
        with redirect_stdout(StringIO()):
            s.tick(self.JETZT + timedelta(seconds=1))
        self.assertEqual(ok, [1])


class KonfigurationTests(unittest.TestCase):
    def lade_config(self):
        with open(os.path.join(ADDON, "config.yaml"), encoding="utf-8") as f:
            return yaml.safe_load(f)

    def test_app_kopie_ist_identisch(self):
        with open(os.path.join(ROOT, "smart_price_charge.py"), "rb") as a, \
                open(os.path.join(ADDON, "smart_price_charge.py"), "rb") as b:
            self.assertEqual(a.read(), b.read(),
                             "Die Kopie im Add-on weicht von der App ab. Nach jeder Änderung: "
                             "cp smart_price_charge.py smartpricecharge/")

    def test_version_stimmt_mit_app_ueberein(self):
        with open(os.path.join(ROOT, "smart_price_charge.py"), encoding="utf-8") as f:
            app_version = re.search(r'APP_VERSION = "([^"]+)"', f.read()).group(1)
        self.assertEqual(self.lade_config()["version"], app_version)

    def test_formularfelder_passen_zum_runner(self):
        config = self.lade_config()
        erwartet = (set(runner.PFLICHTFELDER) | set(runner.OPTIONALE_FELDER)
                    | set(runner.GEHEIME_FELDER) | {"erweitert_yaml"})
        self.assertEqual(set(config["schema"]), erwartet)
        self.assertEqual(set(config["options"]), erwartet)

    def test_pflichtfelder_sind_pflicht(self):
        config = self.lade_config()
        for feld in runner.PFLICHTFELDER:
            self.assertEqual(config["schema"][feld], "str", feld)

    def test_geheimnis_ist_passwortfeld(self):
        self.assertEqual(self.lade_config()["schema"]["gemini_api_key"], "password?")

    def test_keine_persoenlichen_entitaeten_als_vorgabe(self):
        config = self.lade_config()
        self.assertTrue(all(v == "" for v in config["options"].values()))


class BaueArgsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.opt = {feld: f"entity.{feld}" for feld in runner.PFLICHTFELDER}
        self.opt.update({"erweitert_yaml": "", "gemini_api_key": "", "gemini_model": ""})

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_fehlende_pflichtfelder_werfen_fehler(self):
        self.opt["preis_sensor"] = ""
        with self.assertRaises(ValueError) as cm:
            runner.baue_args(self.opt, self.tmp)
        self.assertIn("preis_sensor", str(cm.exception))

    def test_pflichtfelder_werden_app_argumente(self):
        args = runner.baue_args(self.opt, self.tmp)
        self.assertEqual(args["price_sensor_id"], "entity.preis_sensor")
        self.assertEqual(args["min_soc_discharge_id"], "entity.akku_entladetiefe")
        self.assertEqual(args["current_pv_threshold_w_id"], "entity.pv_schwelle_helfer")

    def test_datenpfade_liegen_im_datenordner(self):
        args = runner.baue_args(self.opt, self.tmp)
        self.assertEqual(args["backup_file"], os.path.join(self.tmp, "smart_price_charge_backup.json"))
        self.assertEqual(args["pv_calibration_file"], os.path.join(self.tmp, "pv_calibration.json"))
        self.assertEqual(args["ev_stats_file"], os.path.join(self.tmp, "ev_stats.json"))

    def test_zusatzblock_uebernommen_formular_gewinnt(self):
        self.opt["erweitert_yaml"] = (
            "smart_price_charge:\n"
            "  module: smart_price_charge\n"
            "  class: SmartPriceCharge\n"
            "  language: DE\n"
            "  price_sensor_id: sensor.alt\n"
            "  pv_auto_calibrate: false\n"
            "  morning_load_w: 0\n"
            "  inverter_op_mode_charge: \"eco_charge\"\n"
        )
        args = runner.baue_args(self.opt, self.tmp)
        self.assertNotIn("module", args)
        self.assertNotIn("class", args)
        self.assertEqual(args["price_sensor_id"], "entity.preis_sensor")
        self.assertIs(args["pv_auto_calibrate"], False)
        self.assertEqual(args["morning_load_w"], 0)
        self.assertEqual(args["inverter_op_mode_charge"], "eco_charge")

    def test_secret_wird_aus_formular_aufgeloest(self):
        self.opt["gemini_api_key"] = "geheim-123"
        self.opt["erweitert_yaml"] = "gemini_api_key: !secret gemini_api_key\n"
        self.assertEqual(runner.baue_args(self.opt, self.tmp)["gemini_api_key"], "geheim-123")

    def test_secret_ohne_wert_faellt_weg(self):
        self.opt["erweitert_yaml"] = "gemini_api_key: !secret gemini_api_key\nlanguage: DE\n"
        self.assertNotIn("gemini_api_key", runner.baue_args(self.opt, self.tmp))

    def test_zusatzblock_als_liste_ist_fehler(self):
        self.opt["erweitert_yaml"] = "- a\n- b\n"
        with self.assertRaises(ValueError):
            runner.baue_args(self.opt, self.tmp)

    def test_optionale_felder_ohne_wert_fehlen(self):
        self.assertNotIn("ev_soc_sensor_id", runner.baue_args(self.opt, self.tmp))


class BackupImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.data = os.path.join(self.tmp, "data")
        self.share = os.path.join(self.tmp, "share")
        os.makedirs(self.share)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def schreibe_share(self, inhalt):
        with open(os.path.join(self.share, runner.BACKUP_NAME), "w", encoding="utf-8") as f:
            f.write(inhalt)

    def test_uebernimmt_wenn_lokal_nichts_liegt(self):
        self.schreibe_share("A")
        self.assertTrue(runner.importiere_backup(self.data, self.share))
        with open(os.path.join(self.data, runner.BACKUP_NAME), encoding="utf-8") as f:
            self.assertEqual(f.read(), "A")

    def test_ueberschreibt_vorhandene_sicherung_nicht(self):
        self.schreibe_share("A")
        runner.importiere_backup(self.data, self.share)
        self.schreibe_share("B")
        self.assertFalse(runner.importiere_backup(self.data, self.share))
        with open(os.path.join(self.data, runner.BACKUP_NAME), encoding="utf-8") as f:
            self.assertEqual(f.read(), "A")

    def test_ohne_datei_in_share_passiert_nichts(self):
        self.assertFalse(runner.importiere_backup(self.data, self.share))


class UmzugTests(unittest.TestCase):
    """Die echte App startet gegen den Fake-Home-Assistant und übernimmt die Daten aus /share."""

    def setUp(self):
        self.fake = FakeHA()
        self.ha = runner.HAClient(base=self.fake.base, token=TOKEN)
        self.tmp = tempfile.mkdtemp()
        self.data = os.path.join(self.tmp, "data")
        self.share = os.path.join(self.tmp, "share")
        os.makedirs(self.share)
        self.opt = {feld: f"sensor.{feld}" for feld in runner.PFLICHTFELDER}
        self.opt.update({"erweitert_yaml": "", "gemini_api_key": "", "gemini_model": ""})

    def tearDown(self):
        self.fake.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_app_startet_und_uebernimmt_sicherung(self):
        sicherung = {
            "format": "smart_price_charge_backup",
            "format_version": 1,
            "app_version": "6.9.7",
            "created": "2026-12-04T04:00:00",
            "files": {
                "pv_calibration.json": [{"forecast": 2.0, "measured": 1.8}],
                "ev_stats.json": {"days": {"2026-12-03": 4.5}, "sessions": []},
            },
        }
        with open(os.path.join(self.share, runner.BACKUP_NAME), "w", encoding="utf-8") as f:
            json.dump(sicherung, f)

        with redirect_stdout(StringIO()):
            app, sched = runner.bereite_vor(self.opt, self.ha, self.data, self.share, sync=True)

        self.assertEqual(type(app).__name__, "SmartPriceCharge")
        self.assertTrue(any(getattr(j["cb"], "__name__", "") == "start_app_routine" for j in sched.jobs.values()))
        with open(os.path.join(self.data, "pv_calibration.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), [{"forecast": 2.0, "measured": 1.8}])
        with open(os.path.join(self.data, "ev_stats.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["days"], {"2026-12-03": 4.5})

    def test_ohne_pflichtfelder_startet_nichts(self):
        self.opt["ladeziel_helfer"] = ""
        with self.assertRaises(ValueError):
            runner.bereite_vor(self.opt, self.ha, self.data, self.share, sync=True)


if __name__ == "__main__":
    unittest.main()
