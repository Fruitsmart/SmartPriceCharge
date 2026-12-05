"""Anzeigen (Text) und Zähler (Ersparnis, kWh). Zähler werden nach einem Neustart wiederhergestellt."""
from __future__ import annotations

import logging

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.storage import Store

from .const import ANZEIGEN, CONF_ERWEITERT, DOMAIN, ZAEHLER, device_info
from .zusatz import lese_startwerte

_LOGGER = logging.getLogger(__name__)
MAX_ZUSTAND = 255  # HA erlaubt höchstens 255 Zeichen im Zustand
STORE_VERSION = 1  # Merkt sich, welche Zähler ihren Startwert schon übernommen haben


def _zustand_kuerzen(state: str, attributes: dict | None) -> tuple[str, dict]:
    attr = dict(attributes or {})
    if len(state) > MAX_ZUSTAND:
        attr["volltext"] = state
        state = state[: MAX_ZUSTAND - 3] + "..."
    return state, attr


class Anzeige(SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, entry: ConfigEntry, key: str, name: str) -> None:
        self.key = key
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = device_info(entry)
        self._attr_extra_state_attributes = {}

    def app_set(self, state, attributes) -> None:
        zustand, attr = _zustand_kuerzen(str(state), attributes)
        self._attr_native_value = zustand
        self._attr_extra_state_attributes = {**self._attr_extra_state_attributes, **attr}
        self.async_write_ha_state()


class Zaehler(RestoreSensor):
    _attr_has_entity_name = True

    def __init__(self, entry: ConfigEntry, key: str, name: str, einheit: str, quelle: str | None,
                 store: Store | None = None, erledigt: dict | None = None) -> None:
        self.key = key
        self._quelle = quelle
        self._store = store
        self._erledigt = erledigt
        self._schluessel = f"{entry.entry_id}:{key}"
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = device_info(entry)
        self._attr_native_unit_of_measurement = einheit
        self._attr_device_class = (SensorDeviceClass.MONETARY if einheit == "EUR"
                                   else SensorDeviceClass.ENERGY)
        self._attr_state_class = SensorStateClass.TOTAL
        self._attr_native_value = 0.0

    async def _startwert_uebernehmen(self) -> bool:
        """Übernimmt den Startwert aus dem alten Helfer genau einmal, auch über Neustarts hinweg.

        Danach gewinnt immer der wiederhergestellte Zählerstand. Ist der alte Helfer noch nicht
        bereit (kein Zahlenwert), wird beim nächsten Start erneut versucht.
        """
        if not self._quelle or self._erledigt is None or self._erledigt.get(self._schluessel):
            return False
        alt = self.hass.states.get(self._quelle)
        try:
            wert = float(alt.state)
        except (AttributeError, TypeError, ValueError):
            _LOGGER.warning("Startwert für %s: %s hat keinen Zahlenwert, Übernahme beim nächsten Start",
                            self.entity_id, self._quelle)
            return False
        self._attr_native_value = wert
        self._erledigt[self._schluessel] = True
        if self._store is not None:
            await self._store.async_save(self._erledigt)
        _LOGGER.info("Startwert für %s aus %s übernommen (%s)", self.entity_id, self._quelle, wert)
        return True

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if await self._startwert_uebernehmen():
            return
        daten = await self.async_get_last_sensor_data()
        if daten is not None and daten.native_value is not None:
            try:
                self._attr_native_value = float(daten.native_value)
            except (TypeError, ValueError):
                pass

    def app_set(self, state, attributes) -> None:
        try:
            self._attr_native_value = float(state)
        except (TypeError, ValueError):
            return
        self.async_write_ha_state()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    eintrag = hass.data[DOMAIN][entry.entry_id]
    daten = {**entry.data, **entry.options}
    geheim = {k: v for k, v in daten.items() if v not in (None, "")}
    startwerte = lese_startwerte(daten.get(CONF_ERWEITERT), geheim)
    store = Store(hass, STORE_VERSION, f"{DOMAIN}_startwerte")
    erledigt = await store.async_load() or {}

    ents: list = [Anzeige(entry, key, name) for key, name in ANZEIGEN.items()]
    ents += [
        Zaehler(entry, key, name, einheit, startwerte.get(key), store, erledigt)
        for key, (name, einheit) in ZAEHLER.items()
    ]
    eintrag["owned"].update({ent.key: ent for ent in ents})
    async_add_entities(ents)
