"""SmartPriceCharge als Home-Assistant-Integration.

Einrichtung über Einstellungen → Geräte & Dienste. Die Einstellungen und Zähler sind
normale Entitäten, die Home Assistant nach einem Neustart wiederherstellt.
"""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .runtime import Runtime

PLATTFORMEN = [Platform.NUMBER, Platform.SWITCH, Platform.SENSOR, Platform.BUTTON]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    store = hass.data.setdefault(DOMAIN, {})
    eintrag: dict = {"owned": {}}
    store[entry.entry_id] = eintrag
    await hass.config_entries.async_forward_entry_setups(entry, PLATTFORMEN)
    runtime = Runtime(hass, entry, dict(eintrag["owned"]))
    eintrag["runtime"] = runtime
    entry.async_on_unload(entry.add_update_listener(_nach_aenderung))
    await runtime.async_start()
    return True


async def _nach_aenderung(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    eintrag = hass.data[DOMAIN].pop(entry.entry_id)
    await eintrag["runtime"].async_stop()
    return await hass.config_entries.async_unload_platforms(entry, PLATTFORMEN)
