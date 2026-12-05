"""Schalter: App aktiv, Boost, E-Auto-Steuerung."""
from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN, SCHALTER, device_info


class AppSchalter(SwitchEntity, RestoreEntity):
    _attr_has_entity_name = True

    def __init__(self, entry: ConfigEntry, key: str, name: str, vorgabe: bool) -> None:
        self.key = key
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = device_info(entry)
        self._attr_is_on = vorgabe

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        letzter = await self.async_get_last_state()
        if letzter is not None and letzter.state in ("on", "off"):
            self._attr_is_on = letzter.state == "on"

    async def async_turn_on(self, **kwargs) -> None:
        self._attr_is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        self._attr_is_on = False
        self.async_write_ha_state()

    def app_set(self, state, attributes) -> None:
        if state in ("on", "off"):
            self._attr_is_on = state == "on"
            self.async_write_ha_state()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    eintrag = hass.data[DOMAIN][entry.entry_id]
    ents = [AppSchalter(entry, key, name, vorgabe) for key, (name, vorgabe) in SCHALTER.items()]
    eintrag["owned"].update({ent.key: ent for ent in ents})
    async_add_entities(ents)
