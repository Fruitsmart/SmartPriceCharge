# Changelog

Alle Versionen seit der Übernahme der Produktivversion 6.5.2.

## 6.9.7
- Einrichtung vereinfacht: Schnellstart in der README, `apps.yaml` mit 10 Pflichtfeldern oben und optionalen Abschnitten darunter.
- Helfer-Paket `ha/helfer_smart_price_charge.yaml`, Automationen `ha/automationen_smart_price_charge.yaml` und Boost-Skript `ha/skript_boost.yaml` als Vorlagen.
- Start-Check: Die App meldet beim Start konfigurierte Entitäten, die in Home Assistant fehlen.
- Review-Korrekturen: `charged_kwh_month_id` ist in der `apps.yaml` aktiv (der Helfer für den geladenen kWh-Zähler wurde sonst nie befüllt). Standard-Modell ist `gemini-3.5-flash` (`gemini-2.5-flash` lieferte 404). Ungenutzte Variablen entfernt.
- Backup: Die App schreibt täglich um 04:00 und beim Beenden `smart_price_charge_backup.json` mit Pv-Kalibrierung und Auto-Statistik. Fehlen Dateien beim Start, werden sie aus dieser Sicherung wiederhergestellt. Vorhandene Dateien werden nie überschrieben. Neue Optionen: `backup_file`, `pv_calibration_file`.
- Add-on: Dieselbe App als Home-Assistant-Add-on im Ordner `smartpricecharge/`. Formular für die Pflichtentitäten, Feld `erweitert_yaml` für den bisherigen Block `smart_price_charge:`. Umzug mit Sicherungsdatei aus `/share`, Anleitung in `smartpricecharge/DOCS.md`.

## 6.9.6
- Auto-Vergleichspreis: Die App merkt sich den Tibber-Preis, wenn das Auto angesteckt wird. Der Vergleich ist dann der Durchschnitt dieser Anstecker-Preise. Ohne Anstecker-Erkennung bleibt das Fenster 14 bis 15 Uhr als Ersatz.
- Ersparnis-Sensor und KI-Prompt nennen den neuen Vergleichspreis.

## 6.9.5
- Aufräumen: ungenutzter Referenzpreis entfernt. Standard für `log_debug_level` ist jetzt `false` (in der `apps.yaml` lässt sich das wieder einschalten).
- Tests im Ordner `tests/` (ohne AppDaemon lauffähig): `python3 -m unittest discover -s tests -v`.

## 6.9.4
- Wallbox aus dem Hausverbrauch herausrechnen: Planung (Morgenbedarf, Prüfung ob die Sonne reicht, Hold) und Ladeaufteilung in der Statistik rechnen ohne Wallbox-Leistung.
- Boost hält den Hausakku im Standby, solange er über `boost_battery_reserve_soc` liegt (Standard 30 %). Vorher konnte er im Boost aus dem Netz laden.

## 6.9.3
- KI-Prompt nennt Netzkosten, Haus-Ersparnis, Auto-Kennzahlen und die Gesamtsumme. Ton sachlich, ohne Dringlichkeit.

## 6.9.2
- Neue Sensoren `sensor.smart_ersparnis_haus_monat` (Entladen plus PV-Direkt) und `sensor.smart_ersparnis_gesamt_monat` (Haus plus Auto).

## 6.9.1
- Die Wallbox wird aus dem Hausverbrauch herausgerechnet. PV-Direkt zählt nur das Haus und wird gegen die Einspeisevergütung bewertet.
- Während das Auto lädt, wird keine Entladeersparnis gebucht.

## 6.9.0
- Laden-Ersparnis (Vergleich mit dem Referenzpreis) entfernt. Sie hat sich mit dem Entlade-Gewinn überschnitten.
- PV-Strom im Akku wird mit der Einspeisevergütung (8 ct) bewertet statt mit 0 €.
- Auto-Ersparnis gegen den Durchschnittspreis im Anstecker-Fenster 14 bis 15 Uhr, aus den Tibber-Zahlen für das Auto.

## 6.8.8
- KI-Auswertung nutzt dieselbe Ersparnis-Definition wie das Dashboard. PV-Direkt wird separat genannt.

## 6.8.7
- Die KI wiederholt bei Überlastung (429, 500, 503) mit Wartezeiten und weicht auf ein anderes Flash-Modell aus.

## 6.8.6
- KI-Timeout auf 120 Sekunden. Bei Timeout Ausweichen auf das neueste Flash-Modell. Modell und Dauer im Log.

## 6.8.5
- KI mit Modell-Fallback bei 404. Der API-Schlüssel steht nur im Header, nie in der URL oder im Log.

## 6.8.4
- PV-Kalibrierung: Prognose gegen gemessene PV, Eintrag um 22 Uhr. Optional automatischer Sicherheitsfaktor.

## 6.8.3
- Morgen-Brücke rechnet den Bedarf aus dem Morgen-Preisfenster, nicht mit fester Last mal 5 Stunden. Vorher lud sie jede Nacht bis 100 %.

## 6.8.2
- GoodWe-Selbstheilung wartet 300 Sekunden, nach einem Reload 180 Sekunden Ruhe. Tracking-Werte werden nur bei Änderung geschrieben.

## 6.8.1
- Dashboard-Status zeigt beim Netzladen Restslots, Bedarf, Ziel-SoC und Peak.

## 6.8.0
- Bedarfsorientiertes Ladeziel. Das Dashboard-Ziel ist die Obergrenze. Morgen-Brücke sonnenaufgangsbewusst.

## 6.7.0
- Netzladen im Plan-Slot auch bei Sonne. Deadline ist der nächste Preisberg, nicht das globale Maximum. PV-Bilanz statt Gesamt-PV. Dynamische Preisschwelle.

## 6.6.1
- Ausgangsbasis (Produktivversion des Nutzers).

## 6.6.0
- Peak-Absicherung und PV-Überschuss-Bilanz, Netzladen im Plan-Slot auch bei Sonne.

## 6.5.2
- Übernahme der Produktivversion als Ausgangspunkt. Zugangsdaten über `!secret`.
