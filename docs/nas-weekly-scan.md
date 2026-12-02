# Wochen-Scan auf dem Synology NAS

Der Scanner läuft als Container, der nur kurz startet, scannt und sich beendet.

## Einrichten
1. Repo auf das NAS klonen, z. B. nach `/volume1/docker/trading-bot`.
2. `.env` mit `TELEGRAM_BOT_TOKEN` und `TELEGRAM_CHAT_ID` anlegen (nicht committen).
3. Bauen: `docker build -t trading-bot .`
4. Testlauf: `docker run --rm --env-file .env -v /volume1/docker/trading-bot/data:/app/data trading-bot`
5. Aufgabenplaner (DSM → Systemsteuerung → Aufgabenplaner → Benutzerdefiniertes Skript):
   Samstag 09:00 Uhr, Benutzer root, dasselbe `docker run`-Kommando wie in Schritt 4.

## Prüfen
- Nach dem ersten Lauf kommt eine Telegram-Nachricht und `data/weekly_scan.json` liegt vor.
- Der erste Lauf lädt ca. 12 Jahre je Symbol, spätere Läufe nur die neuen Tage.
- Aufgabenplaner-Protokoll aktivieren, damit Fehlstarts sichtbar sind.

## Abendlauf: F3-Signale + Dip-Liste zur Beobachtung
Seit 02.12.2026 ist F3-Ausbruch das Hauptsignal (einzige Regel mit bestandenem Backtest).
Die Dip-Liste läuft weiter, aber nur zur Beobachtung (Backtest durchgefallen, nicht handeln).
Befehl im Aufgabenplaner bleibt unverändert (`python -m src.dip_scan`).

## Dip-Liste (abends)
Gleiches Image, anderer Befehl (Aufgabenplaner Mo–Fr 22:30 Uhr, nach US-Börsenschluss):
`docker run --rm --env-file .env -v /volume1/docker/trading-bot/data:/app/data trading-bot python -m src.dip_scan`

Regeln (fest, nicht nachjustieren): Phase 2 + RS > 0, mindestens 5 % unter dem 20-Tage-Hoch,
eine Zone auf oder bis 1,5 % unter dem Kurs (Boden, keine Decke), CRV >= 2:1 bis zur ersten Zone darüber.
Stop = min(Tief der letzten 5 Tage, Zone) minus 0,5 ATR. Ziel = erste Zone, die mehr als 1 ATR über Kurs und Stützzone liegt.
Jeder Kandidat wird in `data/dip_journal.csv` eingetragen (Semikolon, Dezimalkomma: öffnet
direkt in Excel/LibreOffice). Öffnen am PC über die Netzwerkfreigabe `\\KNAS\docker\trading-bot\data`.
In `decision` trägst du `genommen`, `verworfen` oder `Regelfehler` ein, in `reason` den Grund in
einem Satz. Speichern als CSV (Trennzeichen Semikolon). Bereits eingetragene Zeilen bleiben erhalten.

## Web-Dashboard
Einmal starten: `./update.sh web`. Danach im Browser `http://KNAS:8787` (oder die IP des NAS).
Der Container startet nach einem NAS-Neustart von selbst und bekommt bei jedem `./update.sh`
automatisch den neuen Code. Ansicht „Heute": Kandidaten mit Chart, Volumenprofil, Stop/Ziel,
Stückzahl und Journal-Knöpfen. Ansicht „Journal": alle Einträge, Filter, Fortschritt bis 30 Fälle.
Am Handy passt sich die Seite an (schlanke Ansicht).

Sicherheit: kein Login. Port 8787 nur im Heimnetz nutzen, nicht im Router freigeben.
Von unterwegs nur über VPN (z. B. Synology VPN Server oder Tailscale).

## Offen
- Herzschlag/Fehlermeldung bei ausgefallenem Lauf (Schritt 5 im Bauplan).
