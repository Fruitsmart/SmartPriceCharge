"""Gemeinsame Einrichtung für die Home-Assistant-Tests (echte HA-Laufzeit über pytest-homeassistant-custom-component)."""
import pytest



@pytest.fixture(autouse=True)
def _eigene_integrationen_laden(enable_custom_integrations):
    yield
