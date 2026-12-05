# SmartPriceCharge

Steuert Akku und E-Auto-Wallbox nach Tibber-Viertelstundenpreisen und Solcast-PV-Prognose. Dieses Add-on führt dieselbe App aus, die bisher unter AppDaemon lief. Die Datenbasis bleibt erhalten, wenn du die Sicherung mitnimmst (siehe unten).

## Vor der Installation

1. **Helfer-Paket** einbinden: `helfer_smart_price_charge.yaml` in den Ordner `packages/` legen und in der `configuration.yaml` `homeassistant: packages: !include_dir_named packages` setzen. Ohne Helfer läuft die App nicht.
2. **Automationen** (PV-Sync, E-Auto-Anteil, Monatsreset) und das Boost-Skript wie in der README anlegen. Sie gehören zu Home Assistant und bleiben beim Umzug unverändert.

## Einrichtung im Formular

Die Pflichtfelder sind die Entitäten der Helfer und des Wechselrichters. Die optionalen Felder kannst du leer lassen, wenn du sie nicht nutzt.

Alles, was im Formular fehlt, trägst du im Feld **erweitert_yaml** ein. Dort kommt der bisherige Block `smart_price_charge:` aus deiner `apps.yaml` hinein, unverändert, inklusive Zeilen wie `inverter_op_mode_charge`. Der Eintrag `gemini_api_key: !secret gemini_api_key` funktioniert auch hier, der Wert kommt dann aus dem Feld gemini_api_key. Werte aus dem Formular haben Vorrang.

## Umzug von AppDaemon ohne Datenverlust

1. **Vollständige Home-Assistant-Sicherung** anlegen.
2. In AppDaemon die App stoppen oder AppDaemon neu starten. Dabei schreibt die App ihre aktuelle Sicherung nach `smart_price_charge_backup.json` im App-Ordner.
3. Die Datei `smart_price_charge_backup.json` aus dem App-Ordner nach `/share` kopieren (über das Samba-Share-Add-on oder den Datei-Editor). Beim ersten Start übernimmt das Add-on sie in seinen Datenordner. PV-Kalibrierung und E-Auto-Statistik sind darin enthalten.
4. **AppDaemon-App deaktivieren oder entfernen**, bevor das Add-on läuft. Beide gleichzeitig würden die Wallbox und den Wechselrichter doppelt steuern.
5. Add-on starten und im Log `SmartPriceCharge v6.9.7 gestartet` suchen.

Die Monatswerte und Lifetime-Werte liegen in den Helfern von Home Assistant. Sie bleiben beim Umzug unberührt.

Eine Sicherung wird nur übernommen, wenn im Datenordner des Add-ons noch keine liegt. Vorhandene Daten werden nie überschrieben.

## Grenzen

- Ereignis-Auslöser von AppDaemon (`listen_event`) werden nicht überwacht. Die KI-Analyse läuft über die Schaltfläche im Dashboard.
- Das Add-on ist nicht auf einer echten Home-Assistant-Instanz getestet. Beim ersten Start alle Werte im Log prüfen.
