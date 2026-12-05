# SmartPriceCharge (v6.9.7)

AppDaemon-App für Home Assistant. Sie steuert einen GoodWe-Hausakku und eine go-e-Wallbox nach **Tibber-Viertelstundenpreisen** und **PV-Prognose** (Solcast). Ziel: Netzstrom nur dann kaufen, wenn es sich lohnt, und das E-Auto so laden, dass es morgens bereit ist.

> **Status:** Eigenprojekt, im Einsatz auf einer Installation. Nicht auf allen Installationen getestet. Nutzung auf eigene Gefahr (siehe Lizenz).

---

## Funktionen

- **Preisplanung:** Erkennt Preisberge (Peak), berechnet den Bedarf des teuren Fensters und lädt nur in Slots, die sich gegen den Peak lohnen.
- **Bedarfsorientiertes Ladeziel:** Das Ladeziel aus dem Dashboard ist die Obergrenze. Geladen wird nur, was das teure Fenster verbraucht (plus Puffer).
- **Morgen-Brücke:** Lädt nachts gerade so viel, dass der Akku den Morgen-Peak übersteht. Sonnige Morgen werden berücksichtigt (PV übernimmt kurz nach Sonnenaufgang).
- **PV-Prognose:** Tagesbilanz aus Prognose minus Hauslast. Optionale Kalibrierung (Prognose gegen gemessene PV) mit automatischem Sicherheitsfaktor.
- **Hausakku:** Netzladen in geplanten Slots, auch bei Sonne. PV-Vorrang, solange der Akku unter 95 % liegt. Standby und Hold vor dem Peak.
- **E-Auto:**
  - Tagesziel (`ev_target_soc`) mit Netzladen in den günstigsten Stunden
  - Pendler-Ziel für Montagmorgen (ab Sonntag 12 Uhr bis zur Abfahrt)
  - Boost-Schalter: lädt sofort mit voller Leistung bis mindestens 80 %, danach schaltet die App selbst zurück
  - PV-Laden über den Eco-Modus der Wallbox (Neutral) mit einer PV-Sync-Automation
  - Stecker-Reflex: bei abgestecktem Auto geht die Wallbox auf Aus
- **Statistik (monatlich):**
  - Entlade-Gewinn des Akkus (Verkaufspreis minus Einstand inkl. Verluste; PV-Strom im Akku mit der Einspeisevergütung bewertet)
  - PV-Direkt (vermiedener Netzbezug, bewertet mit Preis minus Einspeisevergütung)
  - Auto-Ersparnis gegen den Preis beim Anstecken (Durchschnitt aller Anstecker-Zeitpunkte im Monat; ohne Anstecker-Erkennung als Ersatz das Fenster 14 bis 15 Uhr)
  - Gesamtsumme Haus plus Auto
- **KI-Auswertung (Gemini):** Sonntags um 18 Uhr und per Button. Mit Modell-Fallback bei nicht verfügbaren Modellen, Timeouts und Überlastung (429/500/503).

---

## Voraussetzungen

- Home Assistant mit dem AppDaemon-Add-on
- **Tibber-Integration** mit Preisdaten (`today`/`tomorrow` mit `total` und `startsAt`)
- **GoodWe-Wechselrichter** (z. B. über HACS), mit Sensoren für PV-Leistung, Hausverbrauch, Batterieleistung und SoC
- **go-e Charger** (API v2), Integration mit Energie- und Modus-Entitäten
- **Solcast** oder eine vergleichbare PV-Prognose
- Optional: Sensor für den Akkustand des E-Autos (z. B. VW-Integration oder Tibber)
- Optional: Gemini-API-Schlüssel für die KI-Auswertung

---

## Installation

Voraussetzungen siehe oben. Die Schritte in dieser Reihenfolge durchgehen:

1. **App kopieren:** `smart_price_charge.py` in den `apps`-Ordner von AppDaemon kopieren.
2. **Konfiguration:** Den Block `smart_price_charge:` aus der `apps.yaml` übernehmen. Oben stehen die 10 Pflichtfelder mit `DEIN_...`-Platzhaltern. Alles darunter (E-Auto, Statistik, KI, Feinabstimmung) ist optional und in der `apps.yaml` als Kommentar erklärt.
3. **Gemini-Schlüssel (optional, nur für die KI-Auswertung):** Nicht in die `apps.yaml` schreiben. In die `secrets.yaml` des AppDaemon-Ordners:
   ```yaml
   gemini_api_key: "DEIN_SCHLUESSEL"
   ```
   In der `apps.yaml` steht dann `gemini_api_key: !secret gemini_api_key`.
4. **Helfer einbinden:** In der `configuration.yaml` unter `homeassistant:` eintragen:
   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```
   Dann `ha/helfer_smart_price_charge.yaml` in den Ordner `packages/` kopieren und Home Assistant neu starten. Die Tabelle unten zeigt die wichtigsten Helfer.
5. **Automationen (nur mit E-Auto):** `ha/automationen_smart_price_charge.yaml` enthält drei Automationen, getrennt durch `---`. Jede einzeln unter Einstellungen → Automationen → Neue Automation → YAML bearbeiten einfügen. Die Platzhalter `DEINE_GOE_CONFIG_ID` und `goe_XXXXXX` durch deine Werte ersetzen.
6. **Boost-Skript (optional):** `ha/skript_boost.yaml` als Skript anlegen (Einstellungen → Skripte → YAML bearbeiten) und auf dem Dashboard als Button einbinden. Es schaltet `input_boolean.ev_boost_mode` ein. Die App lädt dann sofort bis 80 % und schaltet danach selbst zurück.
7. **Neustart und Check:** AppDaemon neu starten. Im Log muss `SmartPriceCharge v6.9.7 gestartet` stehen. Fehlende Entitäten meldet die App als `WARNUNG: Diese konfigurierten Entitäten fehlen in Home Assistant: ...`. Dann die Namen in der `apps.yaml` korrigieren.
8. **Vorzeichen der PV-Sync-Werte prüfen:** Siehe Hinweis zur PV-Sync-Automation weiter unten.
9. **Update von älteren Versionen:** Falls du den Zähler `input_number.e_auto_pv_kwh_monat` schon vor v6.9.7 hattest, einmal auf 0 setzen, damit alte Werte nicht mitgezählt werden.

### Helfer (Auswahl)

| Typ | Entität | Zweck |
|---|---|---|
| Schalter | `input_boolean.tibber_smart_charge_app_aktiv` | Hauptschalter der App |
| Schalter | `input_boolean.ev_laden_aktiv` | Planung für das E-Auto an/aus |
| Schalter | `input_boolean.ev_boost_mode` | Boost: sofort laden bis mindestens 80 % |
| Button | `input_button.start_ki_analyse` | KI-Auswertung starten |
| Zahl | `input_number.batteriekapazitaet_kwh` | Nutzbare Akkugröße |
| Zahl | `input_number.ladeleistung_kw` | Ladeleistung des Hausakkus |
| Zahl | `input_number.ladeziel_soc_prozent` | Ladeziel des Hausakkus (Obergrenze) |
| Zahl | `input_number.anzahl_guenstigste_ladestunden` | **Anzahl 15-Minuten-Slots**, nicht Stunden (16 = 4 Stunden) |
| Zahl | `input_number.ev_target_soc` | Tagesziel des E-Autos |
| Zahl | `input_number.ev_montag_sicherheits_soc` | Pendler-Ziel für Montag |
| Zeit | `input_datetime.ev_montag_abfahrtszeit` | Abfahrtszeit am Montag |
| Zahl | `input_number.ev_immediate_charge_price` | Sofort-Laden unter diesem Preis (EUR/kWh) |
| Zahl | `input_number.tibber_entladeschwelle_eur_per_kwh` | Entladeschwelle (Untergrenze) |
| Zahl | `input_number.pv_prognose_ladeschwelle_kw` | PV-Schwelle für die Sonnen-Erkennung |
| Zahl | `input_number.aktuelle_pv_ladeschwelle_w` | Aktuelle PV-Leistung, ab der Sonne gilt |
| Zahl | `input_number.tibber_smart_discharge_ersparnis_monat` | Statistik: Entlade-Gewinn |
| Zahl | `input_number.tibber_smart_pv_savings_monat` | Statistik: PV-Direkt |
| Text | `input_text.tibber_smart_charge_status` | Status-Text des Akkus |
| Text | `input_text.ev_ladeplan` | Ladeplan des E-Autos |
| Text | `input_text.smart_charge_ki_empfehlung` | Ergebnis der KI-Auswertung |

Die App legt außerdem diese Sensoren an, du brauchst sie nicht selbst zu erstellen:
- `sensor.smart_ev_ist_preis_monat`: bezahlter Durchschnitt pro kWh fürs Auto
- `sensor.smart_ev_vergleichspreis_monat`: Durchschnittspreis im Anstecker-Fenster
- `sensor.smart_ev_ersparnis_monat`: Auto-Ersparnis
- `sensor.smart_ersparnis_haus_monat`: Haus-Ersparnis (Entladen plus PV-Direkt)
- `sensor.smart_ersparnis_gesamt_monat`: Haus plus Auto

Die Auto-Zahlen (kWh, Kosten) kommen aus Tibber-Sensoren (`sensor.tibber_wallbox_kwh_monat` und `sensor.tibber_wallbox_kosten_monat`), die ein separates AppDaemon-Skript aus der Tibber-API füllt (liegt nicht im Repo).

### PV-Sync-Automation (go-e)

Damit die Wallbox den PV-Überschuss sekundengenau bekommt, sendet diese Automation alle 10 Sekunden die Netz-, PV- und Akkuwerte:

```yaml
alias: "Wallbox: PV-Überschuss synchronisieren (go-e)"
mode: single
triggers:
  - trigger: time_pattern
    seconds: /10
actions:
  - action: goecharger_api2.set_pv_data
    data:
      configid: DEINE_GOE_CONFIG_ID
      pgrid: "{{ states('sensor.active_power_total_inverted') | float(0) }}"
      ppv: "{{ states('sensor.pv_power') | float(0) }}"
      pakku: "{{ states('sensor.battery_power') | float(0) }}"
```

**Achtung:** Die Vorzeichen von `pgrid` und `pakku` müssen zur Konvention der go-e-Wallbox passen. Prüfe das an einem sonnigen Tag, an dem die Wallbox PV-Überschuss anzeigt. Die Entitäten sind Beispiele aus einer GoodWe-Installation.

Die Wallbox sollte die Phasenumschaltung auf **Automatisch** stehen haben. Bei dreiphasigem Dauerbetrieb startet das PV-Laden erst ab etwa 4,2 kW Überschuss, mit Automatik ab 1,4 kW (einphasig).

---

## Backup und Umzug

Die App sichert ihre Daten (PV-Kalibrierung und Auto-Statistik) täglich um 04:00 Uhr und beim Beenden in `smart_price_charge_backup.json`, im Ordner der App. Beim Start stellt die App fehlende Dateien aus der Sicherung wieder her. Vorhandene Dateien werden nicht überschrieben.

Umzug von AppDaemon auf das Add-on: Anleitung in `smartpricecharge/DOCS.md`. Kurzfassung: AppDaemon neu starten (dabei entsteht die aktuelle Sicherung), die Datei nach `/share` kopieren, AppDaemon-App deaktivieren, Add-on starten.

## Als Add-on (Alternative zu AppDaemon)

Im Ordner `smartpricecharge/` liegt dieselbe App als Home-Assistant-Add-on. Der Shim in `runner.py` stellt die AppDaemon-Schnittstelle bereit, die App selbst bleibt unverändert. Die Einstellungen stehen als Formular im Add-on, den bisherigen Block `smart_price_charge:` fügst du im Feld `erweitert_yaml` ein. Das Add-on ist noch nicht auf einer echten Home-Assistant-Instanz getestet.

Die Kopie `smartpricecharge/smart_price_charge.py` muss nach jeder Änderung an der App neu kopiert werden. Der Test `test_app_kopie_ist_identisch` schlägt sonst fehl.

---

## Konfiguration (wichtigste Schlüssel)

Alle Schlüssel sind in der Beispiel-`apps.yaml` kommentiert. Die Standardwerte stehen im Code.

| Schlüssel | Standard | Bedeutung |
|---|---|---|
| `grid_charge_in_sun` | `true` | Netzladen im geplanten Slot auch bei Sonne |
| `need_based_target` | `true` | Ladeziel nur als Obergrenze, Bedarf aus dem teuren Fenster |
| `peak_reserve_margin` | `0.10` | Puffer auf den Bedarf des teuren Fensters |
| `peak_swing_eur` | `0.10` | Ab diesem Preishub zählt ein Preisberg als Peak |
| `max_load_w` | `1000` | Obergrenze der Hauslast für die PV-Bilanz |
| `morning_load_w` | `0` | Hauslast für den Morgenbedarf (0 = automatisch) |
| `pv_takeover_min_kwh` | `4.0` | Ab dieser PV-Tagesprognose endet der Morgenbedarf nach Sonnenaufgang |
| `pv_takeover_delay_h` | `2.0` | Stunden nach Sonnenaufgang, ab denen die PV das Haus übernimmt |
| `home_battery_priority_soc` | `95` | Ab diesem Akkustand darf das Auto PV-Überschuss bekommen |
| `inverter_stuck_after_s` | `300` | Sekunden ohne Ladeleistung, bevor die GoodWe-Integration neu geladen wird |
| `pv_auto_calibrate` | `false` | Sicherheitsfaktor automatisch aus den letzten Tagen ableiten |
| `feed_in_price_eur` | `0.08` | Einspeisevergütung, bewertet PV-Strom im Akku und PV-Direkt |
| `ev_compare_from_h` / `ev_compare_to_h` | `14` / `15` | Ersatz-Fenster für den Vergleichspreis, falls kein Anstecken erkannt wird |
| `ev_plug_sensor_id` | (aus `apps.yaml`) | Sensor, der das Anstecken des Autos meldet. Grundlage für den Anstecker-Preis |
| `wallbox_power_sensor_id` | `sensor.goe_XXXXXX_nrg_11` | Wallbox-Leistung, wird aus dem Hausverbrauch herausgerechnet |
| `gemini_model` | `gemini-3.5-flash` | KI-Modell (fällt bei Bedarf auf das neueste Flash-Modell zurück) |

---

## Entscheidungslogik (Reihenfolge jede Minute)

1. **EV-Schutz:** Lädt das Auto und liegt der Akku unter 50 %, geht der Akku in Standby.
2. **Geplantes Netzladen:** In den berechneten Slots, im Panic-Modus kurz vor dem Peak oder unter dem Sofort-Preis. Auch bei Sonne, außer die PV deckt den Lader allein.
3. **PV-Vorrang:** Bei ausreichender Sonne lädt der Akku aus dem Überschuss. Ab 95 % Akkustand bekommt das Auto den Überschuss.
4. **Hold:** Der Akku wird für den nächsten Peak gehalten.
5. **Entladen:** Der Akku versorgt das Haus, bis die Reserve erreicht ist.

Die Wallbox steuert die App über den Modus Eco (Neutral für PV) und die Freigabe. Der Boost setzt den Modus auf Default und die Freigabe auf Ein.

---

## Bekannte Grenzen

- Die Wallbox startet PV-Laden erst ab etwa 1,4 kW Überschuss. Kleinere Überschüsse gehen ins Netz.
- Die Tibber-Zahlen für das Auto enthalten nur den Netzstrom. PV- und Akkuanteile fehlen dort.
- Strom, den der Akku ans Auto abgibt, zählt nicht zur Hausersparnis. Die Summe fällt dadurch eher zu niedrig aus.
- Energiezähler des Wechselrichters aktualisieren sich nicht immer sofort. Vor Auswertungen Zählerstände prüfen.
- Die Auto-Ersparnis ist nur so gut wie der Vergleichspreis. Lädst du sofort beim Anstecken, liegt sie nahe null.

---

## Tests

Die Tests laufen ohne AppDaemon und ohne Home Assistant:

```bash
python3 -m unittest discover -s tests -v
```

## Lizenz und Haftung

Lizenziert unter der MIT-Lizenz (siehe `LICENSE`).

Teile des Codes wurden mit Unterstützung von Claude Code (Anthropic) erstellt. Prüfung und Veröffentlichung verantwortet der Autor. Die App greift in die Steuerung von Wechselrichter und Wallbox ein. Nutzung auf eigene Gefahr. Vor dem Einsatz Logs prüfen und die Grenzen für deine Hardware setzen.
