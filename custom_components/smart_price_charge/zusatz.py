"""Liest den Zusatzblock (YAML) aus den Einstellungen. Dort steht alles, was nicht im Formular ist."""
import yaml


def lese_zusatz(text, geheim: dict) -> dict:
    """Liest den bisherigen Block `smart_price_charge:` oder eine flache Liste aus Schlüsseln.

    `!secret NAME` nimmt den Wert aus `geheim`. Fehlt er, wird der Schlüssel weggelassen.
    """
    if text is None or not str(text).strip():
        return {}

    class Loader(yaml.SafeLoader):
        pass

    def secret(loader, node):
        return geheim.get(loader.construct_scalar(node))

    Loader.add_constructor("!secret", secret)
    daten = yaml.load(str(text), Loader=Loader)
    if daten is None:
        return {}
    if not isinstance(daten, dict):
        raise ValueError("Der Zusatzblock muss ein YAML-Mapping sein, z. B. 'price_sensor_id: sensor.x'.")
    if isinstance(daten.get("smart_price_charge"), dict):
        daten = daten["smart_price_charge"]
    for schluessel in ("module", "class"):
        daten.pop(schluessel, None)
    return {k: v for k, v in daten.items() if v is not None}


def lese_startwerte(text, geheim: dict) -> dict:
    """Liefert die Zuordnung Zähler -> alte Entität, aus denen der Startwert übernommen wird."""
    daten = lese_zusatz(text, geheim)
    werte = daten.get("startwerte") or {}
    if not isinstance(werte, dict):
        raise ValueError("startwerte muss eine Zuordnung sein, z. B. 'savings_total_id: input_number.alt'.")
    return {str(k): str(v) for k, v in werte.items() if v}
