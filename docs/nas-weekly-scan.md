# Wochen-Scan auf dem Synology NAS

Der Scanner läuft als Container, der nur kurz startet, scannt und sich beendet.

## Einrichten
1. Repo auf das NAS klonen, z. B. nach `/volume1/docker/trading-bot`.
2. `.env` mit `TELEGRAM_BOT_TOKEN` und `TELEGRAM_CHAT_ID` anlegen (nicht committen).
3. Bauen: `docker build -t trading-bot .`
4. Testlauf: `docker run --rm --env-file .env -v /volume1/docker/trading-bot/data:/app/data trading-bot`
5. Aufgabenplaner (DSM → Systemsteuerung → Aufgabenplaner → Benutzerdefiniertes Skript):
   Sonntag 10:00 Uhr, Benutzer root, dasselbe `docker run`-Kommando wie in Schritt 4.

## Prüfen
- Nach dem ersten Lauf kommt eine Telegram-Nachricht und `data/weekly_scan.json` liegt vor.
- Der erste Lauf lädt ca. 12 Jahre je Symbol, spätere Läufe nur die neuen Tage.
- Aufgabenplaner-Protokoll aktivieren, damit Fehlstarts sichtbar sind.

## Offen
- Herzschlag/Fehlermeldung bei ausgefallenem Lauf (Schritt 5 im Bauplan).
