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
from .geraete import REGELN, vorschlaege
from .zusatz import lese_zusatz

# Geräte-Auswahl im Optionen-Dialog: Feld -> Rolle für die Sensorsuche
GERAETE_FELDER = ("akku_geraet", "ev_geraet", "wallbox_geraet")
ROLLE_VON_FELD = {"akku_geraet": "akku", "ev_geraet": "ev", "wallbox_geraet": "wallbox"}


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
                entwurf = {k: v for k, v in flach(user_input).items() if k not in GERAETE_FELDER}
                gewaehlt = {ROLLE_VON_FELD[f]: user_input[f] for f in GERAETE_FELDER if user_input.get(f)}
                if gewaehlt:
                    # Geräte gewählt: zuerst die gefundenen Sensoren zur Bestätigung zeigen
                    self._entwurf = entwurf
                    self._rollen = list(gewaehlt)
                    self._vorschlag = vorschlaege(self.hass, gewaehlt)
                    return await self.async_step_bestaetigen()
                # Zusammenführen: ein fehlender Abschnitt löscht keine gespeicherten Werte
                return self.async_create_entry(title="", data={**self.config_entry.options, **entwurf})
        schema = vol.Schema({
            **_entitaeten_schema(ALLE_ENTITAETEN, aktuell, pflicht=False).schema,
            **_ki_schema(aktuell).schema,
            **abschnitts_schema(aktuell).schema,
            **_erweitert_schema(aktuell).schema,
            **{vol.Optional(f): selector.DeviceSelector(selector.DeviceSelectorConfig())
               for f in GERAETE_FELDER},
        })
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)

    async def async_step_bestaetigen(self, user_input=None):
        if user_input is not None:
            # Ein geleertes Feld löscht auch den Vorschlag dafür
            felder = [k for rolle in self._rollen for k in REGELN[rolle]]
            gefunden = {k: user_input.get(k) or None for k in felder}
            return self.async_create_entry(title="", data={**self.config_entry.options, **self._entwurf, **gefunden})
        felder: dict = {}
        for rolle in self._rollen:
            for key, regel in REGELN[rolle].items():
                vorschlag = self._vorschlag.get(key) or self._entwurf.get(key)
                felder[vol.Optional(key, description={"suggested_value": vorschlag})] = selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=regel["domain"]))
        return self.async_show_form(step_id="bestaetigen", data_schema=vol.Schema(felder))
