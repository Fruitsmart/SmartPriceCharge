"""Tests der SmartPriceCharge-Integration gegen eine echte Home-Assistant-Laufzeit.

Ausführen (im Repo-Hauptordner):
    python3 -m pytest tests/ha -v
"""
import asyncio
from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.setup import async_setup_component
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.smart_price_charge.const import DOMAIN

PFLICHT = {
    "price_sensor_id": "sensor.strompreis",
    "current_soc_sensor_id": "sensor.akku_soc",
    "inverter_mode_entity_id": "select.goodwe_ems_mode",
    "min_soc_discharge_id": "number.depth_of_discharge",
}


async def _richte_sensoren_ein(hass):
    hass.states.async_set("sensor.strompreis", "0.21", {
        "today": [{"total": 0.20, "startsAt": "2026-12-05T00:00:00+01:00"}],
        "tomorrow": [],
    })
    hass.states.async_set("sensor.akku_soc", "55")
    hass.states.async_set("select.goodwe_ems_mode", "auto",
                          {"options": ["auto", "charge_battery", "discharge_battery"]})
    hass.states.async_set("number.depth_of_discharge", "90")


def _eintrag(extra=None) -> MockConfigEntry:
    return MockConfigEntry(domain=DOMAIN, title="SmartPriceCharge",
                           data={**PFLICHT, **(extra or {})}, options={}, unique_id=DOMAIN)


def _eid(hass, entry, domain, key):
    return er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{key}")


async def _starte(hass, entry):
    entry.add_to_hass(hass)
    await _richte_sensoren_ein(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return hass.data[DOMAIN][entry.entry_id]["runtime"]


@pytest.mark.asyncio
async def test_konfigurationsablauf_legt_eintrag_an(hass):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert flow["step_id"] == "user"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], PFLICHT)
    assert flow["step_id"] == "pv"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    assert flow["step_id"] == "ev"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    assert flow["step_id"] == "ki"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"gemini_model": "gemini-3.5-flash"})
    assert flow["type"] == "create_entry"
    assert flow["data"]["price_sensor_id"] == "sensor.strompreis"


@pytest.mark.asyncio
async def test_einrichtung_legt_einstellungen_und_schalter_an(hass, caplog):
    entry = _eintrag()
    rt = await _starte(hass, entry)
    ladeziel = _eid(hass, entry, "number", "target_soc_id")
    assert ladeziel is not None
    assert float(hass.states.get(ladeziel).state) == 90
    assert hass.states.get(_eid(hass, entry, "switch", "app_enabled_switch_id")).state == "on"
    assert rt.app is not None
    assert "Start der App fehlgeschlagen" not in caplog.text
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_dashboard_aenderung_kommt_bei_der_app_an(hass):
    entry = _eintrag()
    rt = await _starte(hass, entry)
    ladeziel = _eid(hass, entry, "number", "target_soc_id")
    await hass.services.async_call("number", "set_value", {"entity_id": ladeziel, "value": 75}, blocking=True)
    wert = await hass.async_add_executor_job(rt.get_state, ladeziel)
    assert float(wert) == 75
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_app_schreibt_in_eigene_entitaet(hass):
    entry = _eintrag()
    rt = await _starte(hass, entry)
    anzeige = _eid(hass, entry, "sensor", "dashboard_status_text_id")
    await hass.async_add_executor_job(rt.set_state, anzeige, "Testlauf", None)
    assert hass.states.get(anzeige).state == "Testlauf"
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_app_schaltet_schalter_per_dienst(hass):
    assert await async_setup_component(hass, "homeassistant", {})
    entry = _eintrag()
    rt = await _starte(hass, entry)
    schalter = _eid(hass, entry, "switch", "ev_boost_switch_id")
    await hass.async_add_executor_job(rt.call_service, "homeassistant/turn_on", {"entity_id": schalter})
    assert hass.states.get(schalter).state == "on"
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_zaehler_bleibt_nach_neustart_erhalten(hass):
    entry = _eintrag()
    rt = await _starte(hass, entry)
    gesamt = _eid(hass, entry, "sensor", "savings_total_id")
    await hass.async_add_executor_job(rt.set_state, gesamt, "12.5", None)
    await hass.async_block_till_done()
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert float(hass.states.get(gesamt).state) == 12.5
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_startwert_kommt_aus_altem_helfer(hass):
    hass.states.async_set("input_number.alt_gesamt", "123.4")
    entry = _eintrag({"erweitert_yaml": "startwerte:\n  savings_total_id: input_number.alt_gesamt\n"})
    await _starte(hass, entry)
    gesamt = _eid(hass, entry, "sensor", "savings_total_id")
    assert float(hass.states.get(gesamt).state) == 123.4
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_startwert_nachtraeglich_per_yaml_und_nur_einmal(hass):
    # Ausgangslage wie in der Praxis: Einrichtung ohne YAML, der Zähler startet bei 0
    entry = _eintrag()
    await _starte(hass, entry)
    gesamt = _eid(hass, entry, "sensor", "savings_total_id")
    hass.states.async_set("input_number.alt_gesamt", "123.4")
    # YAML danach hinzufügen: die Übernahme muss trotz gespeichertem 0-Wert greifen
    hass.config_entries.async_update_entry(
        entry, options={**entry.options,
                        "erweitert_yaml": "startwerte:\n  savings_total_id: input_number.alt_gesamt\n"})
    await hass.async_block_till_done()
    assert float(hass.states.get(gesamt).state) == 123.4
    # Ein späterer Neustart darf den alten Helfer nicht mehr übernehmen
    hass.states.async_set("input_number.alt_gesamt", "999.0")
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert float(hass.states.get(gesamt).state) == 123.4
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_ki_knopf_ruft_app_auf(hass):
    entry = _eintrag()
    rt = await _starte(hass, entry)
    knopf = er.async_get(hass).async_get_entity_id("button", DOMAIN, f"{entry.entry_id}_ai_trigger_button_id")
    with patch.object(rt.app, "trigger_ai_analysis_button") as aufruf:
        await hass.services.async_call("button", "press", {"entity_id": knopf}, blocking=True)
        for _ in range(60):
            if aufruf.called:
                break
            await asyncio.sleep(0.1)
        assert aufruf.called
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_entladen_beendet_app(hass):
    entry = _eintrag()
    rt = await _starte(hass, entry)
    with patch.object(rt.app, "terminate", wraps=rt.app.terminate) as beenden:
        await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        assert beenden.called


@pytest.mark.asyncio
async def test_lange_anzeige_wird_gekuerzt(hass):
    entry = _eintrag()
    rt = await _starte(hass, entry)
    bericht = _eid(hass, entry, "sensor", "report_id")
    text = "x" * 600
    await hass.async_add_executor_job(rt.set_state, bericht, text, {"last_reset_date": "2026-12-01"})
    zustand = hass.states.get(bericht)
    assert len(zustand.state) <= 255
    assert zustand.attributes["volltext"] == text
    assert zustand.attributes["last_reset_date"] == "2026-12-01"
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_optionen_lehnen_kaputtes_yaml_ab(hass):
    entry = _eintrag()
    entry.add_to_hass(hass)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    ergebnis = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"erweitert_yaml": "- a\n- b\n"})
    assert ergebnis["errors"]["erweitert_yaml"] == "ungueltiges_yaml"


@pytest.mark.asyncio
async def test_app_einstellungen_im_dialog_speichern(hass):
    entry = _eintrag()
    await _starte(hass, entry)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == "form"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={"speicher": {"efficiency_factor": 0.77}, "preise": {"min_price_spread_eur": 0.12}},
    )
    assert result["type"] == "create_entry"
    assert entry.options["efficiency_factor"] == 0.77
    assert entry.options["min_price_spread_eur"] == 0.12
    await hass.async_block_till_done()
    assert hass.data[DOMAIN][entry.entry_id]["runtime"].app.args["efficiency_factor"] == 0.77
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_dialog_gewinnt_ueber_zusatz_yaml(hass):
    entry = MockConfigEntry(domain=DOMAIN, title="SmartPriceCharge",
                            data={**PFLICHT, "erweitert_yaml": "efficiency_factor: 0.5\n"},
                            options={"efficiency_factor": 0.77}, unique_id=DOMAIN)
    rt = await _starte(hass, entry)
    assert rt.app.args["efficiency_factor"] == 0.77
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


def _geraet(hass, quelle, ident, name):
    return dr.async_get(hass).async_get_or_create(
        config_entry_id=quelle.entry_id, identifiers={("goodwe", ident)}, name=name)


@pytest.mark.asyncio
async def test_geraete_vorschlaege_finden_akku_und_ev_sensoren(hass):
    from custom_components.smart_price_charge.geraete import vorschlaege
    quelle = MockConfigEntry(domain="goodwe")
    quelle.add_to_hass(hass)
    reg = er.async_get(hass)
    akku = _geraet(hass, quelle, "akku", "GoodWe")
    reg.async_get_or_create("sensor", "goodwe", "soc", suggested_object_id="battery_state_of_charge", device_id=akku.id)
    hass.states.async_set("sensor.battery_state_of_charge", "55", {"device_class": "battery", "unit_of_measurement": "%"})
    reg.async_get_or_create("select", "goodwe", "ems", suggested_object_id="goodwe_ems_mode", device_id=akku.id)
    hass.states.async_set("select.goodwe_ems_mode", "auto", {"options": ["auto"]})
    reg.async_get_or_create("number", "goodwe", "dod", suggested_object_id="depth_of_discharge_on_grid", device_id=akku.id)
    hass.states.async_set("number.depth_of_discharge_on_grid", "90")
    ergebnis = vorschlaege(hass, {"akku": akku.id})
    assert ergebnis["current_soc_sensor_id"] == "sensor.battery_state_of_charge"
    assert ergebnis["inverter_mode_entity_id"] == "select.goodwe_ems_mode"
    assert ergebnis["min_soc_discharge_id"] == "number.depth_of_discharge_on_grid"

    ev = _geraet(hass, quelle, "ev", "ID.4")
    reg.async_get_or_create("sensor", "goodwe", "ev_soc", suggested_object_id="id_4_ladezustand", device_id=ev.id)
    hass.states.async_set("sensor.id_4_ladezustand", "38", {"device_class": "battery", "unit_of_measurement": "%"})
    reg.async_get_or_create("sensor", "goodwe", "ev_range", suggested_object_id="id_4_reichweite", device_id=ev.id)
    hass.states.async_set("sensor.id_4_reichweite", "310", {"unit_of_measurement": "km"})
    ergebnis = vorschlaege(hass, {"ev": ev.id})
    assert ergebnis["ev_soc_sensor_id"] == "sensor.id_4_ladezustand"
    assert ergebnis["ev_reichweite_sensor_id"] == "sensor.id_4_reichweite"


@pytest.mark.asyncio
async def test_dialog_schlaegt_sensoren_vor_und_speichert_nach_bestaetigung(hass):
    entry = _eintrag()
    await _starte(hass, entry)
    quelle = MockConfigEntry(domain="goodwe")
    quelle.add_to_hass(hass)
    akku = _geraet(hass, quelle, "akku2", "GoodWe 2")
    er.async_get(hass).async_get_or_create("sensor", "goodwe", "soc2",
                                           suggested_object_id="akku_soc_test", device_id=akku.id)
    hass.states.async_set("sensor.akku_soc_test", "55", {"device_class": "battery", "unit_of_measurement": "%"})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], user_input={"akku_geraet": akku.id})
    assert result["type"] == "form"
    assert result["step_id"] == "bestaetigen"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"current_soc_sensor_id": "sensor.akku_soc_test"})
    assert result["type"] == "create_entry"
    assert entry.options["current_soc_sensor_id"] == "sensor.akku_soc_test"
    assert "akku_geraet" not in entry.options
    await hass.async_block_till_done()
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


def test_app_kopie_der_integration_ist_identisch():
    """Die App liegt einmal im Repo-Root und einmal in der Integration. Beide müssen gleich sein."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    quelle = (root / "smart_price_charge.py").read_bytes()
    kopie = (root / "custom_components" / "smart_price_charge" / "smart_price_charge.py").read_bytes()
    assert quelle == kopie, "Kopie in custom_components weicht ab. Nach jeder Änderung neu kopieren."
