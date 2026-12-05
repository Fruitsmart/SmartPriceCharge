"""Schaltfläche für die KI-Analyse."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, KI_SCHALTFLAECHE, device_info


class KiSchaltflaeche(ButtonEntity):
    _attr_has_entity_name = True
    _attr_name = "KI-Analyse starten"

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.key = KI_SCHALTFLAECHE
        self._hass = hass
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_{KI_SCHALTFLAECHE}"
        self._attr_device_info = device_info(entry)

    async def async_press(self) -> None:
        runtime = self._hass.data[DOMAIN][self._entry.entry_id].get("runtime")
        if runtime is not None:
            runtime.request_ai()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    eintrag = hass.data[DOMAIN][entry.entry_id]
    ent = KiSchaltflaeche(hass, entry)
    eintrag["owned"][ent.key] = ent
    async_add_entities([ent])
