"""Einrichtung über Einstellungen → Geräte & Dienste.

Die Felder sind Entitäts-Auswahlen. Das Zusatz-YAML ist nur für Admins gedacht (Einstellungen
sind ohnehin nur für Admins zugänglich).
"""
from __future__ import annotations

from typing import Any

import voluptuous as vol
import yaml
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    ALLE_ENTITAETEN,
    CONF_ERWEITERT,
    DOMAIN,
    FELDER_EV,
    FELDER_PFLICHT,
    FELDER_PV,
    GEHEIM,
)
from .app_felder import abschnitts_schema, flach
from .zusatz import lese_zusatz


def _entitaeten_schema(felder, daten: dict[str, Any], pflicht: bool) -> vol.Schema:
    """Entitäts-Auswahl je Feld. Vorschlagswerte statt Vorgaben, damit man ein Feld leeren kann."""
    schema: dict = {}
    for key, domain in felder:
        marker = vol.Required if pflicht else vol.Optional
        vorschlag = daten.get(key)
        schema[marker(key, description={"suggested_value": vorschlag})] = selector.EntitySelector(
            selector.EntitySelectorConfig(domain=domain)
        )
    return vol.Schema(schema)


def _ki_schema(daten: dict[str, Any]) -> vol.Schema:
    return vol.Schema({
        vol.Optional(GEHEIM, description={"suggested_value": daten.get(GEHEIM)}): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
        ),
        vol.Optional("gemini_model", description={"suggested_value": daten.get("gemini_model")}): str,
    })


def _erweitert_schema(daten: dict[str, Any]) -> vol.Schema:
    return vol.Schema({
        vol.Optional(CONF_ERWEITERT, description={"suggested_value": daten.get(CONF_ERWEITERT)}):
            selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
    })


def _yaml_gueltig(text: str | None, geheim: dict) -> bool:
    try:
        lese_zusatz(text, geheim)
    except (yaml.YAMLError, ValueError):
        return False
    return True


class SmartPriceChargeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._daten: dict[str, Any] = {}

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            self._daten.update(user_input)
            return await self.async_step_pv()
        return self.async_show_form(step_id="user",
                                    data_schema=_entitaeten_schema(FELDER_PFLICHT, {}, pflicht=True))

    async def async_step_pv(self, user_input=None):
        if user_input is not None:
            self._daten.update(user_input)
            return await self.async_step_ev()
        return self.async_show_form(step_id="pv", data_schema=_entitaeten_schema(FELDER_PV, {}, pflicht=False))

    async def async_step_ev(self, user_input=None):
        if user_input is not None:
            self._daten.update(user_input)
            return await self.async_step_ki()
        return self.async_show_form(step_id="ev", data_schema=_entitaeten_schema(FELDER_EV, {}, pflicht=False))

    async def async_step_ki(self, user_input=None):
        if user_input is not None:
            self._daten.update(user_input)
            await self.async_set_unique_id(DOMAIN)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title="SmartPriceCharge", data=self._daten)
        return self.async_show_form(step_id="ki", data_schema=_ki_schema({}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return SmartPriceChargeOptionsFlow()


class SmartPriceChargeOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        errors: dict[str, str] = {}
        aktuell = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            geheim = {k: v for k, v in {**aktuell, **flach(user_input)}.items() if v not in (None, "")}
            if not _yaml_gueltig(user_input.get(CONF_ERWEITERT), geheim):
                errors[CONF_ERWEITERT] = "ungueltiges_yaml"
            else:
                # Zusammenführen: ein fehlender Abschnitt löscht keine gespeicherten Werte
                neu = {**self.config_entry.options, **flach(user_input)}
                return self.async_create_entry(title="", data=neu)
        schema = vol.Schema({
            **_entitaeten_schema(ALLE_ENTITAETEN, aktuell, pflicht=False).schema,
            **_ki_schema(aktuell).schema,
            **abschnitts_schema(aktuell).schema,
            **_erweitert_schema(aktuell).schema,
        })
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
