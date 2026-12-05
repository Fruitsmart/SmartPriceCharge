"""SmartPriceCharge als Home-Assistant-Add-on.

Die App smart_price_charge.py läuft hier unverändert. Dieses Skript stellt die
AppDaemon-Schnittstelle bereit, die sie braucht: Zustände lesen und schreiben,
Dienste aufrufen, Zeitpläne und Zustandsüberwachung. Gesprochen wird über die
Home-Assistant-API. Die Einstellungen kommen aus dem Formular des Add-ons und
optional aus dem bisherigen Block `smart_price_charge:` der apps.yaml.
"""
import importlib.util
import itertools
import json
import os
import queue
import shutil
import signal
import sys
import threading
import time
import traceback
import types
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("SPC_DATA", "/data")
OPTIONS_FILE = os.environ.get("SPC_OPTIONS", os.path.join(DATA_DIR, "options.json"))
SHARE_DIR = os.environ.get("SPC_SHARE", "/share")
APP_FILE = os.environ.get("SPC_APP", os.path.join(HERE, "smart_price_charge.py"))
BACKUP_NAME = "smart_price_charge_backup.json"
POLL_SEKUNDEN = 3

# Formularfeld -> Argument der App. Die App liest diese Schlüssel ohne Vorgabe.
PFLICHTFELDER = {
    "preis_sensor": "price_sensor_id",
    "akku_soc_sensor": "current_soc_sensor_id",
    "wechselrichter_modus": "inverter_mode_entity_id",
    "akku_entladetiefe": "min_soc_discharge_id",
    "akku_kapazitaet_helfer": "battery_capacity_kwh_id",
    "akku_ladeleistung_helfer": "charger_power_kw_id",
    "ladeziel_helfer": "target_soc_id",
    "entladeschwelle_helfer": "price_discharge_threshold_id",
    "pv_prognose_schwelle_helfer": "pv_forecast_threshold_kw_id",
    "pv_schwelle_helfer": "current_pv_threshold_w_id",
}
# Optional: die häufigsten Entitäten. Alles Weitere steht im Feld erweitert_yaml.
OPTIONALE_FELDER = {
    "pv_leistung_sensor": "current_pv_power_sensor_id",
    "akku_leistung_sensor": "battery_power_sensor_id",
    "haus_verbrauch_sensor": "current_house_consumption_w_id",
    "pv_prognose_naechste_stunde": "pv_forecast_sensor_id",
    "pv_prognose_aktuelle_stunde": "pv_forecast_current_hour_sensor_id",
    "pv_prognose_rest_heute": "pv_forecast_today_remaining_sensor_id",
    "pv_prognose_morgen": "pv_forecast_tomorrow_sensor_id",
    "wallbox_leistung": "wallbox_power_sensor_id",
    "auto_soc_sensor": "ev_soc_sensor_id",
    "goe_schalter": "ev_wallbox_switch_id",
    "goe_modus": "ev_logic_mode_id",
    "goe_status": "ev_wallbox_status_id",
    "goe_stecker": "ev_plug_sensor_id",
    "gemini_model": "gemini_model",
}
GEHEIME_FELDER = {"gemini_api_key": "gemini_api_key"}


def log(msg, level="INFO"):
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"{stamp} {level} smart_price_charge: {msg}", flush=True)


class HAClient:
    """REST-Zugang zu Home Assistant. Im Add-on läuft er über den Supervisor."""

    def __init__(self, base=None, token=None):
        if base is None:
            if os.environ.get("SUPERVISOR_TOKEN"):
                base = "http://supervisor/core/api"
                token = token or os.environ["SUPERVISOR_TOKEN"]
            else:
                base = os.environ.get("HA_URL", "http://homeassistant:8123/api")
                token = token or os.environ.get("HA_TOKEN", "")
        self.base = base.rstrip("/")
        self.http = requests.Session()
        self.http.headers.update({"Authorization": f"Bearer {token}", "Content-Type": "application/json"})

    def get_state(self, entity_id):
        r = self.http.get(f"{self.base}/states/{entity_id}", timeout=20)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()

    def set_state(self, entity_id, state, attributes=None):
        # Wie AppDaemon: vorhandene Attribute bleiben erhalten, neue kommen dazu.
        vorhanden = self.get_state(entity_id) or {}
        attr = {**(vorhanden.get("attributes") or {}), **(attributes or {})}
        body = {"state": state, "attributes": attr}
        self.http.post(f"{self.base}/states/{entity_id}", json=body, timeout=20).raise_for_status()

    def call_service(self, domain, service, data):
        self.http.post(f"{self.base}/services/{domain}/{service}", json=data, timeout=30).raise_for_status()

    def time_zone(self):
        r = self.http.get(f"{self.base}/config", timeout=20)
        r.raise_for_status()
        return r.json().get("time_zone", "UTC")


def lese_zustand(ha, entity_id, attribute=None):
    """Wie AppDaemon get_state: Zustand, ein Attribut oder mit 'all' der ganze Eintrag. None, wenn es die Entität nicht gibt."""
    data = ha.get_state(entity_id)
    if data is None:
        return None
    if attribute == "all":
        return data
    if attribute:
        return (data.get("attributes") or {}).get(attribute)
    return data.get("state")


class Scheduler:
    """Zeitpläne und Zustandsüberwachung. Callbacks laufen nacheinander in einem Thread, wie bei AppDaemon."""

    def __init__(self, tz, read, sync=False):
        self.tz = tz
        self.read = read
        self.sync = sync
        self.jobs = {}
        self.listeners = []
        self._ids = itertools.count(1)
        self._lock = threading.RLock()
        self._queue = queue.Queue()
        if not sync:
            threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        while True:
            fn, args = self._queue.get()
            self._sicher(fn, args)

    @staticmethod
    def _sicher(fn, args):
        try:
            fn(*args)
        except Exception:
            log(f"Fehler in {getattr(fn, '__name__', fn)}:\n{traceback.format_exc()}", level="ERROR")

    def _ausfuehren(self, fn, args):
        if self.sync:
            self._sicher(fn, args)
        else:
            self._queue.put((fn, args))

    def naechste_uhrzeit(self, zeit_des_tages, now):
        kandidat = datetime.combine(now.date(), zeit_des_tages).replace(tzinfo=self.tz)
        if kandidat <= now:
            kandidat += timedelta(days=1)
        return kandidat

    def add(self, art, callback, kwargs, at, interval=None, uhrzeit=None):
        with self._lock:
            jid = next(self._ids)
            self.jobs[jid] = {"art": art, "cb": callback, "kwargs": kwargs, "at": at,
                              "interval": interval, "uhrzeit": uhrzeit}
            return jid

    def cancel(self, handle):
        with self._lock:
            self.jobs.pop(handle, None)

    def listen(self, callback, entity_id, attribute, kwargs):
        with self._lock:
            try:
                last = self.read(entity_id, attribute)
            except Exception as e:
                log(f"Zustand {entity_id} beim Start nicht lesbar: {e}", level="WARNING")
                last = None
            listener = {"cb": callback, "entity": entity_id, "attribute": attribute,
                        "kwargs": kwargs, "last": last, "next": None}
            self.listeners.append(listener)
            return listener

    def tick(self, now=None):
        now = now or datetime.now(self.tz)
        faellig = []
        with self._lock:
            for jid, job in list(self.jobs.items()):
                if job["at"] > now:
                    continue
                faellig.append((job["cb"], (job["kwargs"],)))
                if job["art"] == "every":
                    job["at"] = now + timedelta(seconds=job["interval"])
                elif job["art"] == "daily":
                    job["at"] = self.naechste_uhrzeit(job["uhrzeit"], now)
                else:
                    del self.jobs[jid]
            listeners = list(self.listeners)
        for cb, args in faellig:
            self._ausfuehren(cb, args)
        for l in listeners:
            if l["next"] is not None and now < l["next"]:
                continue
            l["next"] = now + timedelta(seconds=POLL_SEKUNDEN)
            try:
                neu = self.read(l["entity"], l["attribute"])
            except Exception as e:
                log(f"Zustand {l['entity']} nicht lesbar: {e}", level="WARNING")
                continue
            if neu != l["last"]:
                alt, l["last"] = l["last"], neu
                self._ausfuehren(l["cb"], (l["entity"], l["attribute"], alt, neu, l["kwargs"]))

    def run_forever(self):
        while True:
            try:
                self.tick()
            except Exception:
                log(f"Scheduler-Fehler:\n{traceback.format_exc()}", level="ERROR")
            time.sleep(1)


class Hass:
    """Teil der AppDaemon-Klasse hass.Hass, den die App verwendet."""

    ha = None
    sched = None

    def __init__(self, *_, **__):
        self.args = {}

    def log(self, msg, level="INFO", *_, **__):
        log(msg, level)

    def get_state(self, entity_id, attribute=None, **_):
        return lese_zustand(self.ha, entity_id, attribute)

    def set_state(self, entity_id, state=None, attributes=None, **_):
        self.ha.set_state(entity_id, "" if state is None else str(state), attributes)

    def call_service(self, service, **kwargs):
        domain, name = service.split("/", 1)
        self.ha.call_service(domain, name, kwargs)

    def turn_on(self, entity_id, **kwargs):
        self.ha.call_service("homeassistant", "turn_on", {"entity_id": entity_id, **kwargs})

    def turn_off(self, entity_id, **kwargs):
        self.ha.call_service("homeassistant", "turn_off", {"entity_id": entity_id, **kwargs})

    def get_now(self):
        return datetime.now(self.sched.tz)

    def run_in(self, callback, delay, **kwargs):
        return self.sched.add("in", callback, kwargs, at=self.get_now() + timedelta(seconds=float(delay)))

    def run_every(self, callback, start, interval, **kwargs):
        at = start if isinstance(start, datetime) else self.get_now()
        if at.tzinfo is None:
            at = at.replace(tzinfo=self.sched.tz)
        return self.sched.add("every", callback, kwargs, at=at, interval=float(interval))

    def run_daily(self, callback, start, **kwargs):
        at = self.sched.naechste_uhrzeit(start, self.get_now())
        return self.sched.add("daily", callback, kwargs, at=at, uhrzeit=start)

    def listen_state(self, callback, entity_id, attribute=None, **kwargs):
        return self.sched.listen(callback, entity_id, attribute, kwargs)

    def listen_event(self, callback, event, **kwargs):
        self.log(f"Ereignis '{event}' wird im Add-on nicht überwacht. Automationen, die es auslösen, wirken nicht.",
                 level="WARNING")
        return None

    def cancel_timer(self, handle):
        if handle is not None:
            self.sched.cancel(handle)


def registriere_appdaemon():
    """Macht `import appdaemon.plugins.hass.hassapi` für die App verfügbar."""
    for name in ("appdaemon", "appdaemon.plugins", "appdaemon.plugins.hass"):
        sys.modules.setdefault(name, types.ModuleType(name))
    hassapi = types.ModuleType("appdaemon.plugins.hass.hassapi")
    hassapi.Hass = Hass
    sys.modules["appdaemon.plugins.hass.hassapi"] = hassapi


def lade_app(pfad=APP_FILE):
    spec = importlib.util.spec_from_file_location("smart_price_charge", pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def lese_optionen(pfad=OPTIONS_FILE):
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


def lese_zusatzblock(text, geheim):
    """Liest den bisherigen Block `smart_price_charge:` aus der apps.yaml. `!secret NAME` nimmt den Wert aus den Optionen."""
    if text is None or not str(text).strip():
        return {}

    class Loader(yaml.SafeLoader):
        pass

    def secret(loader, node):
        return geheim.get(loader.construct_scalar(node))

    Loader.add_constructor("!secret", secret)
    daten = yaml.load(str(text), Loader=Loader)
    if daten is None:
        return {}
    if not isinstance(daten, dict):
        raise ValueError("Der Zusatzblock muss ein YAML-Mapping sein, z. B. 'price_sensor_id: sensor.x'.")
    if isinstance(daten.get("smart_price_charge"), dict):
        daten = daten["smart_price_charge"]
    for schluessel in ("module", "class"):
        daten.pop(schluessel, None)
    return {k: v for k, v in daten.items() if v is not None}


def baue_args(opt, data_dir=DATA_DIR):
    """Argumente für die App. Das Formular gewinnt, der Zusatzblock füllt den Rest. Datenpfade liegen immer im Datenordner."""
    fehlend = [feld for feld in PFLICHTFELDER if not str(opt.get(feld) or "").strip()]
    if fehlend:
        raise ValueError("Pflichtfelder fehlen im Add-on-Formular: " + ", ".join(fehlend))
    geheim = {k: v for k, v in opt.items() if v not in (None, "")}
    args = lese_zusatzblock(opt.get("erweitert_yaml"), geheim)
    args.setdefault("language", "DE")
    args["backup_file"] = os.path.join(data_dir, BACKUP_NAME)
    args["pv_calibration_file"] = os.path.join(data_dir, "pv_calibration.json")
    args["ev_stats_file"] = os.path.join(data_dir, "ev_stats.json")
    for feld, arg in {**PFLICHTFELDER, **OPTIONALE_FELDER, **GEHEIME_FELDER}.items():
        wert = str(opt.get(feld) or "").strip()
        if wert:
            args[arg] = wert
    return args


def importiere_backup(data_dir=DATA_DIR, share_dir=SHARE_DIR):
    """Übernimmt die Sicherung aus /share, aber nur wenn im Datenordner noch keine liegt. Vorhandene Daten werden nie überschrieben."""
    quelle = os.path.join(share_dir, BACKUP_NAME)
    ziel = os.path.join(data_dir, BACKUP_NAME)
    if os.path.exists(ziel) or not os.path.isfile(quelle):
        return False
    os.makedirs(data_dir, exist_ok=True)
    shutil.copyfile(quelle, ziel)
    log(f"Sicherung übernommen: {quelle}")
    return True


def bereite_vor(opt, ha, data_dir=DATA_DIR, share_dir=SHARE_DIR, sync=False):
    """Baut Schnittstelle, Scheduler und App und ruft initialize() auf. Liefert (app, scheduler)."""
    args = baue_args(opt, data_dir)
    os.makedirs(data_dir, exist_ok=True)
    importiere_backup(data_dir, share_dir)
    sched = Scheduler(ZoneInfo(ha.time_zone()), read=lambda e, a=None: lese_zustand(ha, e, a), sync=sync)
    Hass.ha = ha
    Hass.sched = sched
    registriere_appdaemon()
    modul = lade_app()
    app = modul.SmartPriceCharge()
    app.args = args
    app.initialize()
    return app, sched


def starte():
    opt = lese_optionen()
    app, sched = bereite_vor(opt, HAClient())

    def beende(signum, frame):
        try:
            app.terminate()
        except Exception:
            log(f"Fehler beim Beenden:\n{traceback.format_exc()}", level="ERROR")
        sys.exit(0)

    signal.signal(signal.SIGTERM, beende)
    sched.run_forever()


def main():
    try:
        starte()
    except ValueError as e:
        log(str(e), level="ERROR")
        sys.exit(1)
    except Exception:
        log(f"Start fehlgeschlagen:\n{traceback.format_exc()}", level="ERROR")
        sys.exit(1)


if __name__ == "__main__":
    main()
