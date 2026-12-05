"""Einstellungen als Zahlen-Regler auf dem Dashboard."""
from __future__ import annotations

from homeassistant.components.number import RestoreNumber
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, EINSTELLUNGEN, device_info


class Einstellung(RestoreNumber):
    _attr_has_entity_name = True

    def __init__(self, entry: ConfigEntry, key: str, spec: tuple) -> None:
        name, unit, lo, hi, step, vorgabe = spec
        self.key = key
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = device_info(entry)
        self._attr_native_unit_of_measurement = unit
        self._attr_native_min_value = lo
        self._attr_native_max_value = hi
        self._attr_native_step = step
        self._attr_native_value = float(vorgabe)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        daten = await self.async_get_last_number_data()
        if daten is not None and daten.native_value is not None:
            self._attr_native_value = float(daten.native_value)

    async def async_set_native_value(self, value: float) -> None:
        self._attr_native_value = float(value)
        self.async_write_ha_state()

    def app_set(self, state, attributes) -> None:
        try:
            self._attr_native_value = float(state)
        except (TypeError, ValueError):
            return
        self.async_write_ha_state()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    eintrag = hass.data[DOMAIN][entry.entry_id]
    ents = [Einstellung(entry, key, spec) for key, spec in EINSTELLUNGEN.items()]
    eintrag["owned"].update({ent.key: ent for ent in ents})
    async_add_entities(ents)
