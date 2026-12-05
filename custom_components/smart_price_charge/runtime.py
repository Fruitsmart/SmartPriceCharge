"""Laufzeit: startet die App im Home-Assistant-Prozess.

Die App smart_price_charge.py ist unverändert. Sie erwartet die AppDaemon-Schnittstelle
(hass.Hass). Diese Datei stellt sie bereit, nun direkt auf Home Assistant:

- Zustände lesen: hass.states (nur lesend aus dem Worker-Thread)
- Zustände schreiben: Entitäten der Integration bekommen den Wert über den Loop von HA,
  alle anderen Entitäten direkt über hass.states
- Dienste aufrufen: hass.services.async_call, blockierend über run_coroutine_threadsafe
- Zeitpläne und Zustandsüberwachung: eigener Scheduler mit einem Worker-Thread,
  Callbacks laufen nacheinander, wie unter AppDaemon
"""
from __future__ import annotations

import asyncio
import importlib.util
import itertools
import logging
import os
import queue
import sys
import threading
import traceback
import types
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.core import HomeAssistant

from .const import (
    ALLE_ENTITAETEN,
    BACKUP_NAME,
    CONF_ERWEITERT,
    DATA_SUBDIR,
    GEHEIM,
    KI_SCHALTFLAECHE,
)
from .app_felder import FELDER
from .zusatz import lese_startwerte, lese_zusatz

_LOGGER = logging.getLogger(__name__)
APP_FILE = Path(__file__).with_name("smart_price_charge.py")
POLL_SEKUNDEN = 3
_APPDAEMON_MODULE = (
    "appdaemon",
    "appdaemon.plugins",
    "appdaemon.plugins.hass",
    "appdaemon.plugins.hass.hassapi",
)
_import_lock = threading.Lock()


def load_app_class(base: type) -> type:
    """Lädt die App und bindet ihre Basisklasse an `base`. Die AppDaemon-Module werden nur während des Imports gesetzt."""
    with _import_lock:
        gesichert = {name: sys.modules.get(name) for name in _APPDAEMON_MODULE}
        try:
            for name in _APPDAEMON_MODULE[:3]:
                sys.modules.setdefault(name, types.ModuleType(name))
            api = types.ModuleType(_APPDAEMON_MODULE[3])
            api.Hass = base
            sys.modules[_APPDAEMON_MODULE[3]] = api
            spec = importlib.util.spec_from_file_location("smart_price_charge_app", APP_FILE)
            modul = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(modul)
            return modul.SmartPriceCharge
        finally:
            for name, modul in gesichert.items():
                if modul is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = modul


class Scheduler:
    """Zeitpläne (run_in, run_every, run_daily) und Zustandsüberwachung (listen_state)."""

    def __init__(self, tz, read, log):
        self.tz = tz
        self.read = read
        self.log = log
        self.jobs: dict[int, dict] = {}
        self.listeners: list[dict] = []
        self._ids = itertools.count(1)
        self._lock = threading.RLock()
        self._queue: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        for ziel in (self._worker, self._tick_loop):
            thread = threading.Thread(target=ziel, daemon=True, name=f"spc-{ziel.__name__}")
            thread.start()
            self._threads.append(thread)

    def stop(self) -> None:
        self._stop.set()
        self._queue.put(None)

    def _worker(self) -> None:
        while not self._stop.is_set():
            item = self._queue.get()
            if item is None:
                break
            fn, args = item
            self._sicher(fn, args)

    def _sicher(self, fn, args) -> None:
        try:
            fn(*args)
        except Exception:
            self.log(f"Fehler in {getattr(fn, '__name__', fn)}:\n{traceback.format_exc()}", "ERROR")

    def _ausfuehren(self, fn, args) -> None:
        self._queue.put((fn, args))

    def _tick_loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:
                self.log(f"Scheduler-Fehler:\n{traceback.format_exc()}", "ERROR")
            self._stop.wait(1)

    def naechste_uhrzeit(self, zeit_des_tages, now):
        kandidat = datetime.combine(now.date(), zeit_des_tages).replace(tzinfo=self.tz)
        if kandidat <= now:
            kandidat += timedelta(days=1)
        return kandidat

    def add(self, art, callback, kwargs, at, interval=None, uhrzeit=None) -> int:
        with self._lock:
            jid = next(self._ids)
            self.jobs[jid] = {"art": art, "cb": callback, "kwargs": kwargs, "at": at,
                              "interval": interval, "uhrzeit": uhrzeit}
            return jid

    def cancel(self, handle) -> None:
        with self._lock:
            self.jobs.pop(handle, None)

    def listen(self, callback, entity_id, attribute, kwargs) -> dict:
        with self._lock:
            try:
                last = self.read(entity_id, attribute)
            except Exception as err:
                self.log(f"Zustand {entity_id} beim Start nicht lesbar: {err}", "WARNING")
                last = None
            listener = {"cb": callback, "entity": entity_id, "attribute": attribute,
                        "kwargs": kwargs, "last": last, "next": None}
            self.listeners.append(listener)
            return listener

    def tick(self, now=None) -> None:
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
        for listener in listeners:
            if listener["next"] is not None and now < listener["next"]:
                continue
            listener["next"] = now + timedelta(seconds=POLL_SEKUNDEN)
            try:
                neu = self.read(listener["entity"], listener["attribute"])
            except Exception as err:
                self.log(f"Zustand {listener['entity']} nicht lesbar: {err}", "WARNING")
                continue
            if neu != listener["last"]:
                alt, listener["last"] = listener["last"], neu
                self._ausfuehren(listener["cb"], (listener["entity"], listener["attribute"], alt, neu,
                                                  listener["kwargs"]))


class _Schnittstelle:
    """Basisklasse der App. Sie hat die Methoden, die die App aus AppDaemon kennt. Die Laufzeit wird pro Instanz gesetzt."""

    _runtime: "Runtime" = None

    def __init__(self, *_, **__):
        self.args: dict = {}

    def log(self, msg, level="INFO", *_, **__):
        self._runtime.log(msg, level)

    def get_state(self, entity_id, attribute=None, **_):
        return self._runtime.get_state(entity_id, attribute)

    def set_state(self, entity_id, state=None, attributes=None, **_):
        self._runtime.set_state(entity_id, "" if state is None else str(state), attributes)

    def call_service(self, service, **kwargs):
        self._runtime.call_service(service, kwargs)

    def turn_on(self, entity_id, **kwargs):
        self._runtime.call_service("homeassistant/turn_on", {"entity_id": entity_id, **kwargs})

    def turn_off(self, entity_id, **kwargs):
        self._runtime.call_service("homeassistant/turn_off", {"entity_id": entity_id, **kwargs})

    def get_now(self):
        return self._runtime.now()

    def run_in(self, callback, delay, **kwargs):
        return self._runtime.sched.add("in", callback, kwargs,
                                       at=self.get_now() + timedelta(seconds=float(delay)))

    def run_every(self, callback, start, interval, **kwargs):
        at = start if isinstance(start, datetime) else self.get_now()
        if at.tzinfo is None:
            at = at.replace(tzinfo=self._runtime.tz)
        return self._runtime.sched.add("every", callback, kwargs, at=at, interval=float(interval))

    def run_daily(self, callback, start, **kwargs):
        at = self._runtime.sched.naechste_uhrzeit(start, self.get_now())
        return self._runtime.sched.add("daily", callback, kwargs, at=at, uhrzeit=start)

    def listen_state(self, callback, entity_id, attribute=None, **kwargs):
        return self._runtime.sched.listen(callback, entity_id, attribute, kwargs)

    def listen_event(self, callback, event, **kwargs):
        self.log(f"Ereignis '{event}' wird nicht überwacht. Automationen, die es auslösen, wirken nicht.",
                 level="WARNING")
        return None

    def cancel_timer(self, handle):
        if handle is not None:
            self._runtime.sched.cancel(handle)


class Runtime:
    """Hält die laufende App und übersetzt zwischen App und Home Assistant."""

    def __init__(self, hass: HomeAssistant, entry, owned: dict[str, Any]):
        self.hass = hass
        self.entry = entry
        self.owned = owned
        self.ids = {key: ent.entity_id for key, ent in owned.items()}
        self._by_id = {ent.entity_id: ent for ent in owned.values()}
        self.app = None
        self.sched: Scheduler | None = None
        self.tz = ZoneInfo(hass.config.time_zone)

    # Brücke zu Home Assistant. Nur aus dem Worker-Thread aufrufen, nie aus dem Loop.
    def _call(self, coro, timeout: float = 60):
        return asyncio.run_coroutine_threadsafe(coro, self.hass.loop).result(timeout=timeout)

    def now(self) -> datetime:
        return datetime.now(self.tz)

    def log(self, msg, level="INFO") -> None:
        nummer = logging.getLevelNamesMapping().get(str(level).upper(), logging.INFO)
        _LOGGER.log(nummer, "%s", msg)

    def get_state(self, entity_id, attribute=None):
        zustand = self.hass.states.get(entity_id)
        if zustand is None:
            return None
        if attribute == "all":
            return {"entity_id": entity_id, "state": zustand.state, "attributes": dict(zustand.attributes)}
        if attribute:
            return zustand.attributes.get(attribute)
        return zustand.state

    def set_state(self, entity_id, state, attributes=None) -> None:
        ent = self._by_id.get(entity_id)
        if ent is not None:
            self._call(self._async_eigene_entitaet(ent, state, attributes))
        else:
            self._call(self._async_fremde_entitaet(entity_id, state, attributes))

    async def _async_eigene_entitaet(self, ent, state, attributes):
        ent.app_set(state, attributes)

    async def _async_fremde_entitaet(self, entity_id, state, attributes):
        alt = self.hass.states.get(entity_id)
        attr = {**(dict(alt.attributes) if alt else {}), **(attributes or {})}
        self.hass.states.async_set(entity_id, state, attr)

    def call_service(self, service, data) -> None:
        domain, name = service.split("/", 1)
        self._call(self.hass.services.async_call(domain, name, data, blocking=True))

    def request_ai(self) -> None:
        """Wird von der Schaltfläche aufgerufen. Die App startet dann die KI-Analyse im Worker."""
        if self.app is None or self.sched is None:
            return
        app = self.app
        self.sched.add("in", lambda kw: app.trigger_ai_analysis_button(None, None, None, None, {}),
                       {}, at=self.now())

    def _lese_wert(self, entity_id, attribute=None):
        return self.get_state(entity_id, attribute)

    def build_args(self) -> tuple[dict, dict]:
        """Argumente für die App aus den Einstellungen. Eigene Entitäten bekommen ihre echte Entitäts-ID."""
        daten = {**self.entry.data, **self.entry.options}
        geheim = {k: v for k, v in daten.items() if v not in (None, "")}
        zusatz = lese_zusatz(daten.get(CONF_ERWEITERT), geheim)
        startwerte = lese_startwerte(daten.get(CONF_ERWEITERT), geheim)
        zusatz.pop("startwerte", None)
        args: dict = {"language": "DE", **zusatz}
        # Einstellungen aus dem Dialog gewinnen über die Zusatz-YAML
        for schluessel in FELDER:
            wert = daten.get(schluessel)
            if wert not in (None, ""):
                args[schluessel] = wert
        for feld, _domain in ALLE_ENTITAETEN:
            wert = daten.get(feld)
            if wert not in (None, ""):
                args[feld] = str(wert).strip()
        for feld in ("gemini_model",):
            wert = daten.get(feld)
            if wert not in (None, ""):
                args[feld] = str(wert).strip()
        if daten.get(GEHEIM):
            args["gemini_api_key"] = str(daten[GEHEIM]).strip()
        args.update(self.ids)
        args[KI_SCHALTFLAECHE] = None
        data_dir = self.hass.config.path(DATA_SUBDIR)
        args["backup_file"] = os.path.join(data_dir, BACKUP_NAME)
        args["pv_calibration_file"] = os.path.join(data_dir, "pv_calibration.json")
        args["ev_stats_file"] = os.path.join(data_dir, "ev_stats.json")
        return args, startwerte

    async def async_start(self) -> None:
        await self.hass.async_add_executor_job(self._start)

    def _start(self) -> None:
        try:
            self.sched = Scheduler(self.tz, read=self._lese_wert, log=self.log)
            basis = type("Hass", (_Schnittstelle,), {"_runtime": self})
            cls = load_app_class(basis)
            self.app = cls()
            self.app.args, _ = self.build_args()
            Path(self.hass.config.path(DATA_SUBDIR)).mkdir(parents=True, exist_ok=True)
            self.app.initialize()
            self.sched.start()
        except Exception:
            self.log(f"Start der App fehlgeschlagen:\n{traceback.format_exc()}", "ERROR")

    async def async_stop(self) -> None:
        await self.hass.async_add_executor_job(self._stop)

    def _stop(self) -> None:
        if self.app is not None:
            try:
                self.app.terminate()
            except Exception:
                self.log(f"Fehler beim Beenden:\n{traceback.format_exc()}", "ERROR")
        if self.sched is not None:
            self.sched.stop()
        self.app = None
