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

from .const import ANZEIGEN, CONF_ERWEITERT, DOMAIN, ZAEHLER, device_info
from .zusatz import lese_startwerte

_LOGGER = logging.getLogger(__name__)
MAX_ZUSTAND = 255  # HA erlaubt höchstens 255 Zeichen im Zustand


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

    def __init__(self, entry: ConfigEntry, key: str, name: str, einheit: str, quelle: str | None) -> None:
        self.key = key
        self._quelle = quelle
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = device_info(entry)
        self._attr_native_unit_of_measurement = einheit
        self._attr_device_class = (SensorDeviceClass.MONETARY if einheit == "EUR"
                                   else SensorDeviceClass.ENERGY)
        self._attr_state_class = SensorStateClass.TOTAL
        self._attr_native_value = 0.0

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        daten = await self.async_get_last_sensor_data()
        if daten is not None and daten.native_value is not None:
            try:
                self._attr_native_value = float(daten.native_value)
                return
            except (TypeError, ValueError):
                pass
        if self._quelle:
            # Startwert aus einem alten Helfer, nur wenn hier noch nichts wiederhergestellt wurde
            alt = self.hass.states.get(self._quelle)
            try:
                self._attr_native_value = float(alt.state) if alt else 0.0
                _LOGGER.info("Startwert für %s aus %s übernommen", self.entity_id, self._quelle)
            except (TypeError, ValueError):
                self._attr_native_value = 0.0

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

    ents: list = [Anzeige(entry, key, name) for key, name in ANZEIGEN.items()]
    ents += [
        Zaehler(entry, key, name, einheit, startwerte.get(key))
        for key, (name, einheit) in ZAEHLER.items()
    ]
    eintrag["owned"].update({ent.key: ent for ent in ents})
    async_add_entities(ents)
