# NAS-Dashboard (Ersatz für die TradingView-Arbeitsweise)

Statische Seite, die der Scanner-Code erzeugt: Chart-Übersicht aller Werte, Zonen-Logik aus dem Pine-Skript
"Zone Reversal + CRV" v4, Sektor-Heatmap mit Rotation und Telegram-Alarm. Nur Papier-Trading, keine Orders.

## Starten

```bash
pip install -r requirements.txt
python -m src.dashboard.build --demo      # erfundene Kurse, kein Netz nötig (Ansicht testen)
python -m src.dashboard.build             # echte Daten (Yahoo Finance), danach Alarme
python -m http.server 8080 -d site/dashboard
```

Docker auf der Synology: `docker compose -f deploy/docker-compose.yml up -d` (Seite auf Port 8080).
Alternativ per Cron, z. B. werktags 22:30 UTC: `30 22 * * 1-5 cd /pfad/trading-bot && .venv/bin/python -m src.dashboard.build`.

## Dateien

| Datei | Aufgabe |
|---|---|
| `config/sectors.yaml` | Sektor-ETFs, Aktien je Sektor, Zonen-Parameter (Pine-Defaults), Alarm-Regeln |
| `src/dashboard/zones.py` | Port des Pine-Skripts: Volumenprofil, Zone, Umkehrkerzen, Bestätigung, CRV-Plan |
| `src/dashboard/sectors.py` | Performance 1M/3M, relativ zum Markt, Rotation |
| `src/dashboard/market_data.py` | Yahoo-Abruf über `data_fetcher`, CSV-Cache in `data/cache/`, Wochenkerzen |
| `src/dashboard/alerts.py` | Alarm bei Zoneneintritt und bestätigter Umkehr, Zustand in `data/alert_state.json` |
| `src/dashboard/build.py` | Einstieg: baut `site/dashboard/` (HTML, JS, CSS, `data.json`) |

## Alarm-Logik

- `in_zone`: Wert wechselt von außerhalb in die Zone (nur bei Trend ok, abschaltbar), `confirmed`: Umkehr bestätigt.
- Jede Meldung nennt das Volumen als Vielfaches des 20-Kerzen-Schnitts. `alerts.min_vol_ratio` filtert schwaches Volumen.
- Der erste Lauf speichert nur den Zustand und sendet nichts (`--notify-initial` ändert das).
- Schlägt Telegram fehl, bleibt der alte Zustand erhalten und der nächste Lauf versucht es erneut.

## Bekannte Grenzen

- Alarme beruhen auf **abgeschlossenen Kerzen** (Tagesschluss). Ein Intraday-Touch der Zone wie bei einem TradingView-Preisalarm wird nicht gemeldet.
- Yahoo Finance ist inoffiziell und kann Lücken oder Verzögerungen haben. Bei Fehlern wird der Cache genutzt und der Wert als veraltet markiert.
- Das Volumenprofil ist wie im Pine-Skript eine Näherung (Volumen je Kerze auf hlc3 gebucht).
- Die Sektor-"Geldflüsse" sind aus Kursen abgeleitet, keine echten Fondsflüsse.
- Die Aktienliste in `config/sectors.yaml` ist ein Vorschlag und muss durch das echte "Sektor-Universum" ersetzt werden.
