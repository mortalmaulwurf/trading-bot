# trading-bot

Automatisierte Swing-Trading-Analyse für das "Strict Coach Mode"-System:
täglicher Scan einer Watchlist auf strukturelle Unterstützungen
(Volumenprofil: POC, VAL) mit Reversal-Bestätigung, Telegram-Push bei
Treffern und ein Report zum gemeinsamen Vertiefen der Analyse.

**Wichtig:** Das Skript platziert keine Orders. Es liefert ausschließlich
Analysen, Benachrichtigungen und informative Positionsgrößen-Vorschläge zur
Diskussion.

## Marktradar auf der Synology NAS

Das deutschsprachige Dashboard läuft eigenständig mit Python 3.12, FastAPI und
lokalem HTML, CSS und JavaScript. Scanner und Dashboard lesen gemeinsame
Kapitalgrenzen aus `config/settings.yaml`. Kein TradingView, kein Frontend-Build
und keine Orderfunktion.

### Installation mit Container Manager

1. Auf dem Rechner mit dem lokalen Branch `feature/nas-dashboard` im Projektordner
   ein Paket erzeugen. Das Archiv enthält nur die benötigten Projektdateien.

   ```bash
   git archive --format=zip -o ../marktradar.zip HEAD \
     Dockerfile compose.yaml .dockerignore requirements.txt requirements-dashboard.txt \
     dashboard config/dashboard.yaml config/settings.yaml src/__init__.py src/data_fetcher.py README.md
   ```

2. In DSM den **Container Manager** installieren. Das ZIP zum Beispiel unter
   `/volume1/docker/marktradar` entpacken. Die Datei `compose.yaml` liegt direkt in
   diesem Ordner. Das NAS braucht ausgehenden HTTPS-Zugriff zum Image- und Paketabruf,
   zu Yahoo Finance und gegebenenfalls Telegram.
3. In `config/dashboard.yaml` sind **67 Werte** hinterlegt. SPY dient als
   Benchmark und bildet den S&P 500 ab. `Sector ETFs` enthält elf US-Sektor-ETFs und
   `Sector Universe` je fünf Aktien pro Branche, darunter insgesamt 13 Xetra-Werte.
   Unter `Sektorgruppen` ist jeder ETF genau einmal als offensiv, zyklisch oder
   defensiv eingeordnet. Diese Einteilung dient als Filter und ändert keine Signale.
   Pro ETF stehen Symbol und Name, pro Aktie Yahoo-Symbol, Name und Vergleichs-ETF,
   etwa `[SAP.DE, SAP, XLK]`. Der ETF steht für die Branche. Die Aktie muss kein
   Bestandteil des ETF sein. Jedes Symbol einmal eintragen. Das Suffix `.DE`
   kennzeichnet Xetra in EUR, alle übrigen Werte gelten als US-Titel in USD.
   Beim Wechsel von den alten Beispiellisten die neue YAML-Datei übernehmen.
   Beide YAML-Dateien müssen für UID 10001 lesbar sein und enthalten keine Secrets.
   Bei einem Update auch den Abschnitt `dashboard_risk` in `config/settings.yaml`
   übernehmen und das Compose-Projekt neu erstellen.
4. Optional im Projektordner eine nur für den Betreiber lesbare `.env` anlegen.
   Compose übergibt die folgenden Variablen an den Container. Für rein lokale
   Alarme beide Telegram-Felder leer lassen. Den Bot zuvor im gewünschten Chat starten.

   ```dotenv
   TELEGRAM_BOT_TOKEN=
   TELEGRAM_CHAT_ID=
   DASHBOARD_BIND=127.0.0.1
   ```

   Keine Zugangsdaten in YAML, Git, Screenshots oder Diagnoseausgaben kopieren.
   `.env` ist von Git und dem Docker-Build ausgeschlossen. Die API liefert nur den
   Konfigurationsstatus. Der Telegram-Client protokolliert weder URL noch Antwort.
5. In **Container Manager → Projekt → Erstellen** den Ordner auswählen und die
   vorhandene `compose.yaml` verwenden. Das Projekt erstellen und starten.
   Alternativ im Projektordner per SSH ausführen.

   ```bash
   docker compose up -d --build
   docker compose ps
   curl -fsS http://127.0.0.1:8090/health
   ```

6. Standardmäßig ist Port 8090 nur auf dem NAS selbst erreichbar. Unter
   **Systemsteuerung → Anmeldeportal → Erweitert → Reverse Proxy** eine interne
   HTTPS-Adresse auf `http://127.0.0.1:8090` weiterleiten. Die App hat keine eigene
   Anmeldung. Den Zugriff per Firewall auf das eigene LAN oder VPN begrenzen.
   Für direkten LAN-Zugriff alternativ `DASHBOARD_BIND` auf die feste LAN-IP des
   NAS setzen, den Container neu erstellen und `http://NAS-IP:8090` öffnen.
   Keine Portfreigabe ins Internet einrichten.

Die Übersicht lädt beim ersten Start schrittweise. Nach Listenänderungen
`docker compose restart dashboard` ausführen. Nach Änderungen an `.env` den Container
mit `docker compose up -d --force-recreate` neu erstellen. Für Updates die Projektdateien
erneuern, eigene Listen und `.env` erhalten und erneut mit `--build` starten.
Kurse und Alarmhistorie liegen im Docker-Volume `dashboard-data`. Dieses Volume
beim Sichern einbeziehen. Ein einzelner Container mit einem Uvicorn-Worker genügt.

### Bestehendes Synology-Projekt mit Git aktualisieren

Vor dem Update im Journal „Sicherung speichern“ wählen. Den Projektordner einschließlich `.env` und `config` sowie das Volume `dashboard-data` mit der NAS-Sicherung erfassen. Das Volume enthält auch den privaten Web-Push-Schlüssel. Beim Update das vorhandene Compose-Projekt und den bisherigen Port beibehalten. Kein `down -v` ausführen.

Im SSH-Terminal der NAS zeigt folgender Befehl für den Container auf Port 8090 dessen Namen, Compose-Projektnamen und Arbeitsordner. Die Umgebungsvariablen werden dabei nicht ausgegeben.

```sh
sudo docker ps --filter publish=8090 --format '{{.Names}} | {{.Label "com.docker.compose.project"}} | {{.Label "com.docker.compose.project.working_dir"}}'
```

Fehlt der Arbeitsordner, in DSM unter **Container Manager → Projekt** nachsehen. Wenn kein Projekt zugeordnet ist, die folgenden Compose-Schritte erst nach Klärung der bisherigen Volume- und Portbelegung verwenden. Im gefundenen Ordner mit `ls -ad .git` prüfen, ob Git dort eingerichtet ist.

**Bestehender Git-Klon.** Mit `git status -sb` prüfen, dass der Branch `feature/nas-dashboard` aus diesem Repository aktiv ist. Lokale Änderungen an Konfiguration oder Code vorab sichern und mit den Neuerungen abgleichen. In einem sauberen Klon genügt:

```sh
git pull --ff-only origin feature/nas-dashboard
```

**Ursprüngliche ZIP-Installation.** Das vorhandene Projekt behalten. Im Projektordner den aktuellen Quellcode separat in den Nachbarordner laden. Bei privaten Repositories einen auf das Repository beschränkten Lesezugang verwenden. Keine Zugangsdaten in die URL schreiben.

```sh
git clone --branch feature/nas-dashboard --single-branch https://github.com/mortalmaulwurf/trading-bot.git ../marktradar-quellcode
```

Bei späteren Updates stattdessen `git -C ../marktradar-quellcode pull --ff-only origin feature/nas-dashboard` aufrufen. Nach erfolgreichem Abruf aus dem bisherigen Projektordner die Programmdateien übernehmen. Die folgenden Befehle setzen den unveränderten Aufbau des Marktradar-ZIP voraus. Vorher eigene Codeänderungen sichern.

```sh
quelle=../marktradar-quellcode
test -f compose.yaml && test -d dashboard && test -d src &&
cp -R "$quelle/dashboard" . &&
cp "$quelle/src/__init__.py" "$quelle/src/data_fetcher.py" src/ &&
cp "$quelle/Dockerfile" "$quelle/.dockerignore" "$quelle/requirements.txt" "$quelle/requirements-dashboard.txt" .
```

Eigene `.env`, `config/` und `compose.yaml` bleiben beim Kopieren erhalten. Die Compose-Datei mit der neuen Fassung vergleichen und neue Variablen wie `MORNING_REPORT` bei Bedarf im bestehenden Projekt ergänzen.

**Für beide Varianten** in DSM das bestehende Projekt neu bauen. Alternativ im Projektordner per SSH mit dem oben ermittelten Projektnamen starten. `PROJEKTNAME` durch den echten Namen ersetzen. Bei älteren DSM-Versionen kann der Befehl `docker-compose` heißen.

```sh
sudo docker compose -p PROJEKTNAME up -d --build dashboard
sudo docker compose -p PROJEKTNAME ps
```

Danach an der bisherigen Dashboard-Adresse `/health` aufrufen. Die Antwort sollte `{"ok":true}` sein. Browser oder Home-Bildschirm-App neu laden. Alte lokale Trades einmal im bisherigen Browser unter derselben Adresse ins Journal übernehmen.

### Kurse und Signale lesen

Die Marktübersicht startet mit **Alle Aktien** (55). **★ Favoriten** zeigt deine markierten Werte aus beiden Listen einschließlich SPY, **ETFs** die elf Sektor-ETFs. SPY zählt als Benchmark separat. Einzelmeldungen öffnen den Chart, Sammelmeldungen die Signalübersicht.

Unter dem Firmennamen steht die farbige Phase des zugehörigen Sektor-ETFs im Vergleich zu SPY. „Offen“ bedeutet, dass dafür Daten fehlen. Über das Filtersymbol kannst du einen bestimmten Sektor auswählen und die Auswahl mit Trend oder Signalstatus kombinieren. Die Filter betreffen nur die Tabelle. Top 5 und Alarme bleiben davon unabhängig.

- `src/data_fetcher.py` lädt über yfinance 550 Kalendertage OHLCV. Das sind
  Eröffnung, Hoch, Tief, Schluss und Handelsvolumen. Beim Start und anschließend
  stündlich erfolgt ein Scan. Die heutige Tageskerze zählt für US-Symbole ab 16:15 Uhr
  in New York und für Xetra ab 17:45 Uhr in Berlin. Diese Zeitgrenzen gelten
  auch an verkürzten Handelstagen. Kurse können verzögert sein.
  Bei Abruffehlern bleibt der letzte gespeicherte Stand markiert sichtbar.
- **Kurs** mit Uhrzeit zeigt den Schluss einer Fünf-Minuten-Kerze in der Zeitzone
  des Geräts. Yahoo Finance kann verzögert liefern. Bei geöffneter Ansicht fragt
  `dashboard/quotes.py` die verfügbaren Kurse über `src/data_fetcher.py` etwa
  alle 15 Minuten ab, gemeinsam für alle Geräte. Die Abfrage beginnt werktags
  nach der ersten Kerze ab 09:00 Uhr in Berlin bzw. 09:30 Uhr in New York und
  endet mit dem Puffer zum regulären Handelsschluss. Es gibt keinen gesonderten
  Feiertagskalender. Ohne aktuellen Kurs oder bei einem Alter über 40 Minuten
  steht der letzte Tagesschluss mit Datum in der Tabelle.
- **Heute** vergleicht diesen Kurs mit dem Schluss des vorigen Handelstags.
  Ein Strich bedeutet, dass ein Tageskurs oder die passende Vergleichsbasis
  fehlt. Nach dem Tagesschluss zählt die Änderung zwischen den letzten beiden
  Tageskerzen. Die kleine blaue Linie zeigt den Verlauf über drei Monate.
- **Zone** bezieht sich auf den angezeigten Kurs und die letzte berechnete
  Tageszone. Bei 102 € und einer Oberkante von 100 € steht dort „2 % darüber“.
  Unterhalb der Zone ist die Unterkante die Bezugsgröße. „Kurs in der Zone“
  filtert nach diesem Kurs. „Kontakt im Tageschart“ bezieht sich auf die
  letzte abgeschlossene Tageskerze. Das kann zu unterschiedlichen Treffern führen.
- **Signal** und Trendpfeil beziehen sich auf abgeschlossene Tageskerzen.
  Der Filter „Umkehr unbestätigt“ zeigt unter anderem Hammer. In der Detailansicht
  steht das Hoch der Umkehrkerze. Ein Kurs darüber während des Handelstags
  bestätigt die Umkehr noch nicht. Tageschart, Netto-CRV, Top 5, Sektorrotation
  und Benachrichtigungen verwenden weiterhin ausschließlich Tagesdaten.
- **3 Monate** vergleicht den Schluss mit dem vor 63 Handelstagen. Die Heatmap
  nutzt die Rendite des jeweiligen Sektor-ETFs. ±1 % einschließlich gilt als
  seitwärts. Die Gruppenfilter gelten auch in der Heatmap. Über „Aktien anzeigen“
  öffnet sich die passende Aktienauswahl zum ETF. SPY erscheint separat in beiden
  Watchlists. Bei gleichem Schlussdatum zeigt die Detailansicht die Differenz der
  Kursrenditen in Prozentpunkten. Die 63 Handelstage können wegen abweichender
  Feiertage an verschiedenen Tagen beginnen. Die Renditen werden in der jeweiligen
  Handelswährung ausgewiesen, ohne Dividenden und Wechselkurseffekte.
- **Zone Reversal + CRV** in `dashboard/strategy.py` übernimmt den gelieferten
  Pine-v6-Standardmodus mit VAL als Anker. Jede der letzten 120 Kerzen trägt ihr
  gesamtes Volumen auf einer von 40 Preisstufen am Preis `(Hoch + Tief + Schluss) / 3`
  bei. Das unterscheidet sich vom über die Spanne verteilten Profil des alten Scanners.
  Vom volumenstärksten Preis (POC) wächst die Value Area bis mindestens 70 %.
  Ihre Unterkante (VAL) bildet die Mitte der Zone von ±0,5 ATR(14).
  Der Trendpfeil verlangt Schluss über SMA200 und VAL über dem Wert vor 20 Kerzen.
- Der **interne Abstand für die Top 5** bleibt wie in Pine `100 × (Schluss − Zonenoberkante) / Schluss`.
  Der Wert kann auch bei Zonenkontakt positiv sein. Kontakt gilt bei Tief auf oder
  unter der Oberkante und Schluss auf oder über der Unterkante. Der erste solche
  Tag nach einem Tag ohne Kontakt löst den Zonenalarm aus.
- **Umkehr** bedeutet Hammer, bullisches Engulfing oder Key Reversal in der Zone.
  Nur ein Schluss **strikt über dem Hoch** dieser Kerze am nächsten Handelstag
  bestätigt sie. Eine neue Umkehrkerze ersetzt die vorige. Volumen und Trend
  sind Zusatzinformationen. Die Alarme werden unabhängig vom CRV ausgelöst.
- **Chance und Risiko** zeigt vor einer Bestätigung eine markierte Modellrechnung
  zum letzten Schluss mit Stopp unter dem Tagestief. Bei Bestätigung gilt der
  Schluss als Einstieg, das Tief der Umkehrkerze minus 0,1 ihrer ATR als Stopp
  und der aktuelle POC als Ziel. Farbige Boxen zeigen gültige bestätigte Setups
  über 15 Kerzen. Die gelbe Linie markiert die rechnerische Kursgrenze für
  das Mindest-CRV bei gleicher Zertifikatszahl und unveränderten Kosten.
  Bei anderem Einstieg das Risikobudget neu prüfen.
- **Telegram** meldet einzelne Zoneneintritte und Bestätigungen mit Stückvolumen und Verhältnis
  zum 20-Tage-Mittel. Beim ersten Scan wird nur die jüngste Kerze gemeldet.
  Ältere Signale erscheinen als historisch. Später werden verpasste Handelstage im
  verfügbaren Zeitraum nachgeholt. SQLite speichert je Symbol, Datum und Alarmtyp
  einen Eintrag. Fehlgeschlagene Sendungen werden beim nächsten Scan erneut versucht.
  Nach unklarer Netzantwort kann Telegram eine Meldung doppelt erhalten.
  Ohne Zugangsdaten bleiben neue Meldungen lokal. Die Ansicht zeigt die letzten 100.

### Unternehmenszahlen im Aktienchart

In der zweispaltigen Ansicht wächst die Kursliste mit der rechten Spalte. Bei mehr Treffern als Platz bleibt die Liste scrollbar. Auf schmalen Bildschirmen stehen Liste und Details untereinander.

Die Unternehmenszahlen stehen offen unter „Chance & Risiko“. Nach Auswahl einer Aktie lädt die Ansicht die letzten verfügbaren Jahreszahlen über `src/data_fetcher.py` (Yahoo Finance über yfinance). Der Abruf läuft getrennt vom Kursscan. Die NAS hält Ergebnisse bis zu 24 Stunden im Arbeitsspeicher, leere Antworten fünf Minuten. Bei ETFs und SPY entfällt die Anzeige.

Die Karten zeigen Beträge in Millionen der Berichtswährung und die Veränderung zum Vorjahr. Bei einem Vorjahreswert von null oder negativen Werten steht dort die absolute Differenz. Bei Nettoschulden ist eine Abnahme grün. Haben beide Jahre einen Liquiditätsüberschuss, wird dieser als positive Netto-Liquidität dargestellt.

Die Logos in `dashboard/static/brands.svg` stammen aus [Simple Icons 12.0.0](https://github.com/simple-icons/simple-icons/tree/12.0.0) ([CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)). Markenrechte liegen bei den jeweiligen Inhabern. Für weitere Unternehmen erscheint das Börsenkürzel. Der Browser lädt die Logos direkt von der NAS.

Die Karten enthalten je nach Verfügbarkeit Umsatz (ersatzweise operativer Umsatz), Jahresergebnis, freier Cashflow und Nettoschulden. Letztere sind Finanzschulden minus liquide Mittel. Negative Nettoschulden bedeuten einen Überschuss an liquiden Mitteln. Bei Finanzwerten wird stattdessen das Eigenkapital gezeigt und bei Finanz- und Immobilienwerten entfällt der freie Cashflow. Die Sektorzuordnung folgt der Watchlist.

Das Datum bezeichnet das Geschäftsjahresende. Nur zum gleichen Stichtag gemeldete Werte fließen in den jeweiligen Jahresvergleich ein. Ein fehlender Wert erscheint als Strich, ein fehlendes Vergleichsjahr bleibt offen. Abschlüsse älter als rund 18 Monate tragen einen Hinweis. Die Angaben können inzwischen überholt sein. Sie ersetzen keine Bonitätsprüfung und ändern weder Top 5 noch Signale.

### Positionsgröße für Long-Knock-outs

Ein Tipp auf **Netto-CRV** beim Kurs führt zur Tagesrechnung. Sie zeigt den möglichen Gewinn am Ziel und den Verlust am Stopp inklusive der angesetzten Kosten. Das Risikobudget kann wegen der Einsatzgrenze oder der Rundung auf ganze Zertifikate höher sein als der berechnete Verlust. Es gibt keine automatische Produktauswahl, Brokerverbindung oder Order.

In `config/settings.yaml` stehen 2.000 € Gesamtkapital und höchstens 300 €
Einsatz pro Position. Das Dashboard rechnet mit einem Einstiegshebel von 2,
einem Bezugsverhältnis von 0,1 und 15 € geplantem Risiko inklusive der angesetzten
Kosten (0,75 % des Kontos). Der separate bisherige Scanner nutzt höchstens
Hebel 2 und behält seine eigenen Risiko- und CRV-Grenzen von 10 € und 3 zu 1.
Die NAS-Ansicht nutzt weiterhin 2 zu 1. Geänderte Einstellungen werden nach
`docker compose restart dashboard` übernommen.

- Die Zone, der Stopp und das Ziel beziehen sich auf den Basiswert. Der Modellpreis
  pro Zertifikat ist der in Euro umgerechnete Einstieg mal Bezugsverhältnis
  geteilt durch den Hebel. Für US-Titel gilt der `EURUSD=X`-Kurs vom Handelstag.
  Ohne Wechselkurs bleibt die Stückzahl offen. Das Modell unterstellt einen
  gleichbleibenden Wechselkurs und ein Produkt ohne Währungssicherung.
- `dashboard/sizing.py` berechnet die größte ganze Anzahl **Zertifikate**, die
  zu Risiko, Kapital und Positionsgrenze passt. Bei 0,1 entsprechen zehn Stück
  der Kursbewegung einer Aktie. Die Handelbarkeit ganzer Aktien ist kein Filter.
  Die Alarme beziehen sich weiterhin ausschließlich auf den Basiswert.
- Die Gebühren sind Modellannahmen. Prüfe die Konditionen bei finanzen.net ZERO
  vor jeder Rechnung. Unter 500 Zertifikaten je Order
  werden 1 € pro Kauf und Verkauf angesetzt. Ab 500 Stück entfällt im Modell
  der Zuschlag. Zusätzlich sind 0,5 % Spread auf den Einsatz für Ein- und Ausstieg
  zusammen angenommen. Der Spread ist die Differenz zwischen Kauf- und Verkaufspreis.
  Finanzierungskosten sind offen, bis ein Betrag für die gesamte Haltedauer
  eingetragen ist. Aktuelle Konditionen und Produktblatt prüfen.
- Unter **Produktdaten prüfen** lassen sich Bezugsverhältnis, Briefkurs in Euro
  zum angezeigten Einstieg, Spread, Finanzierung und Gesamtgebühren überschreiben.
  Der Briefkurs ist der Kaufpreis eines Zertifikats. Bei Eingabe ergibt sich der
  modellierte Hebel aus diesem Preis. Eine Gebühreneingabe ersetzt die automatische
  Staffelung. Das Bezugsverhältnis ist produktspezifisch. Der tatsächliche Hebel,
  Briefkurs und Spread können sich laufend ändern. Die Eingaben gelten nur für
  diese Ansicht. **Zum Modell** stellt die Vorgaben wieder her.
- Optional die Knock-out-Schwelle in der Währung des Basiswerts eingeben.
  Bei einer Schwelle auf oder über dem Stopp gibt der Rechner keine Stückzahl
  aus. Auch eine tiefere Schwelle garantiert keinen Ausstieg am Stopp.
- Beispiel mit einem Basiswert bei 100 € und Stopp bei 97 €. Bei Hebel 2 und
  Bezugsverhältnis 0,1 kostet das Zertifikat im Modell 5 €. Für 40 Stück
  ergeben sich 200 € Einsatz, 12 € Kursverlust, 1 € Spread und 2 € Gebühren.
  Das sind 15 € vor eventueller Finanzierung.
- Es gibt keine Abfrage von Produktverfügbarkeit oder Knock-out-Schwelle.
  Tatsächlicher Hebel, Finanzierung und Abstand zur Barriere sind produktabhängig.
  Kurslücken und Knock-out können bis zum vollständigen Verlust des Einsatzes führen.
  Das geplante Stopprisiko ist keine Verlustgarantie.

### Lokal entwickeln und testen

Im vollständigen Checkout mit Python 3.12 ausführen. Für lokale Tests ohne Versand
die Telegram-Variablen im Prozess leer lassen. Die Python-App liest sie aus der
Prozessumgebung. Die automatische Übergabe aus `.env` übernimmt nur Compose.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dashboard.txt
python -m unittest discover -s tests
python -m uvicorn dashboard.app:app --host 127.0.0.1 --port 8090 --no-access-log
```

Unter `http://127.0.0.1:8090` öffnen. Lokal liegt die SQLite-Datei in
`.dashboard/`. Die Tests unter `tests/test_dashboard_*.py` nutzen feste Kerzen
und simulieren den Telegram-Versand.

## Wie der bisherige Scanner funktioniert

1. Für jeden Ticker der Watchlist werden Daily-Kursdaten (Standard: 6 Monate)
   und 1h-Intraday-Daten (Standard: 60 Tage, zusätzlich zu 4h resampled)
   über [yfinance](https://github.com/ranaroussi/yfinance) geladen.
2. Aus den Daily-Daten wird ein Volumenprofil berechnet: **POC** (Point of
   Control), **VAL**/**VAH** (Value Area Low/High). Da yfinance kein
   echtes Volumen-pro-Preis liefert, wird das Tagesvolumen jeder Kerze
   näherungsweise über ihre Handelsspanne verteilt – eine übliche
   Approximation ohne Tick-/Orderbuchdaten.
3. Liegt der aktuelle Kurs innerhalb der konfigurierten Schwelle
   (Standard: 1,5%) um POC oder VAL, gilt das als **Treffer**.
4. Als Bestätigung werden geprüft: RSI (überverkauft), Volumen-Spike am
   letzten Handelstag, und ein einfaches Intraday-Momentum-Signal (1h/4h).
   Je mehr Bestätigungen, desto höher die Einschätzung ("schwach" /
   "moderat" / "stark").
5. Zusätzlich wird ein **langfristiges Volumenprofil** (Standard: 12 Monate)
   berechnet. Liegt ein langfristiges POC/VAL nahe am kurzfristigen
   Treffer-Level (Standard: ±2%), gilt das als **Konfluenz** – ein
   deutlich stärkeres strukturelles Signal, da sich mehrere Zeiträume
   einig sind. Aus denselben Langzeitdaten wird außerdem ein einfacher
   **Wochentrend-Filter** abgeleitet (aktueller Wochenschluss über/unter
   dem gleitenden Durchschnitt der letzten 10 Wochen) – als Kontext, ob
   der übergeordnete Trend für oder gegen einen Long-Einstieg spricht.
6. Bei einem Treffer wird ein informativer **Plan (Long)** berechnet:
   Stop = getroffenes Level minus ATR, Ziel = nächstes strukturelles Level
   oberhalb des Kurses (POC/VAH, kurz- oder langfristig). Daraus ergeben sich
   der **variable Hebel** (höchster Hebel, bei dem die KO-Schwelle noch
   `ko_buffer` weiter als der Stop entfernt liegt, gedeckelt bei
   `max_leverage`), der Einsatz (max. Risiko pro Trade, optional inkl.
   Gebühren und Spread), das **Brutto- und Netto-CRV** und das Mindest-Ziel
   für das geforderte Netto-CRV. Bei Index-ETFs werden Einstieg, Stop und Ziel
   zusätzlich in **Indexwerte** umgerechnet (`index_symbol` in der Watchlist),
   weil die Knock-out-Zertifikate auf den Index laufen.
   Alle Parameter stehen in `config/settings.yaml`.

   **Telegram-Alarm** gibt es nur, wenn ein Treffer alle Regel-Checks besteht
   (Stand Regelwerk Okt. 2026):

   - **Bestätigte Umkehr auf Tagesbasis** (`analysis.require_daily_close_reversal`):
     die Zone um das Level wurde in den letzten `reversal_lookback_bars`
     Tageskerzen getestet (Tief ≤ Level + `reversal_test_tolerance_pct`) und
     der letzte Tagesschluss liegt über dem Level und die Tageskerze ist grün
     (`reversal_require_bullish_candle`, Schluss über Eröffnung).
   - **Netto-CRV** mindestens `risk.min_net_crv` (Standard 3:1; ab
     `risk.a_setup_net_crv`, Standard 4:1, als "A-Setup" markiert).
   - Optional mindestens `notifications.min_confirmations` der Zusatzsignale
     (RSI, Volumen-Spike, Intraday-Momentum; Standard 0).

   Alle übrigen Treffer stehen weiter im Report (inkl. `rule_checks`, welche
   Regel nicht erfüllt war), lösen aber keinen Push aus.

   **Papier-Trades (Anzeige-Stufe):** Erfüllt ein Treffer alle Regeln, liegt
   das Netto-CRV aber zwischen `risk.paper_net_crv` (Standard 2:1) und
   `risk.min_net_crv`, gilt er als Papier-Trade für das Journal. Er erscheint
   im Report (`is_paper_trade`, `paper_trades_count`), als Badge auf der
   HTML-Seite und in der 8-Uhr-Statusmeldung, löst aber keinen Telegram-Alarm
   aus. `paper_net_crv` gleich `min_net_crv` oder höher schaltet die Stufe ab.

   **Volumenprofil mit festem Startdatum:** `analysis.profile_anchor_date`
   (z.B. `2026-09-18`) berechnet POC/VAL/VAH nur aus den Kerzen ab diesem Tag,
   analog zum Fixed Range Volume Profile in TradingView. Ohne Datum gilt
   `analysis.lookback_days_daily`.
7. Für jeden Ticker wird geprüft, ob in den nächsten 7 Tagen (Standard)
   **Quartalszahlen** (via yfinance) oder ein bekannter **Makro-Termin**
   (z.B. Fed-Zinsentscheid) anstehen. Der US-Arbeitsmarktbericht wird
   automatisch erkannt (immer der erste Freitag im Monat), Fed-/EZB-Termine
   werden manuell in `config/macro_events.yaml` gepflegt (siehe unten). Das
   ist reiner Zusatzkontext zum Gap-Risiko, kein Ausschlusskriterium.
8. Ergebnisse werden als Markdown + JSON in `reports/` geschrieben
   (`reports/latest.md`, `reports/latest.json` sowie ein tagesdatiertes
   Archiv), zusätzlich als einfache HTML-Seite (`site/index.html`,
   siehe "Online-Übersicht" unten) und bei Treffern per Telegram gepusht.

## Projektstruktur

```
config/
  settings.yaml     Risiko- und Analyse-Parameter (Schwellenwerte, Indikatoren, ...)
  watchlist.yaml     Liste der beobachteten Ticker – frei erweiterbar
  macro_events.yaml   Manuell gepflegte Fed-/EZB-/Makro-Termine
src/
  config.py           Config-/Secrets-Loading
  data_fetcher.py      yfinance-Anbindung (Daily, Intraday, FX-Kurs)
  volume_profile.py    POC/VAL/VAH-Berechnung
  indicators.py        RSI, Volumen-Spike, Intraday-Momentum, Wochentrend
  events.py            Bevorstehende Quartalszahlen & Makro-Termine
  risk.py              Positionsgrößen-Vorschlag (informativ)
  signal_engine.py       Kombiniert alles zu einer Ticker-Analyse
  report.py               Markdown-/JSON-/HTML-Report-Erzeugung
  html_report.py            HTML-Übersichtsseite (für Render o.ä.)
  rule_lights.py            Regel-Ampel und Papier-Trade-Kandidaten (wie im Dashboard)
  svg_chart.py              Kerzenchart als Inline-SVG
  formatting.py             Deutsche Zahlenformate
  notifier.py                 Telegram-Versand
  main.py                       Orchestrierung / Einstiegspunkt
reports/                       Generierte Reports (werden vom Workflow committed)
site/                          Generierte HTML-Übersichtsseite (dito)
.github/workflows/
  daily_analysis.yml            GitHub-Actions-Zeitplan
```

## Watchlist & Parameter anpassen

- **Ticker hinzufügen/entfernen:** `config/watchlist.yaml` bearbeiten. Jeder
  Eintrag hat ein `symbol` (muss dem Yahoo-Finance-Symbol entsprechen, z.B.
  `RWE.DE` für RWE an der Xetra) und einen frei wählbaren `name` (Klarname,
  erscheint in Report/Telegram statt des kryptischen Symbols).
- **Schwellenwerte, Risiko, Indikator-Parameter:** `config/settings.yaml`
  bearbeiten – jede Zeile ist kommentiert. Änderungen wirken sich sofort
  beim nächsten Lauf aus, kein Code-Änderung nötig.

## Makro-Termine (Fed, EZB, US-Inflation, ...)

Folgende Termine werden **automatisch** erkannt, ohne manuelle Pflege:

- **US-Arbeitsmarktbericht:** regelbasiert (erster Freitag im Monat).
- **FOMC-Zinsentscheide, EZB-Ratssitzungen, US-Inflationsdaten (CPI):**
  `src/macro_calendar.py` liest dafür bei jedem Lauf live die offiziellen
  Kalenderseiten von `federalreserve.gov`, `ecb.europa.eu` und `bls.gov`
  aus (Text nach Datumsmustern durchsucht, da es dafür keine
  strukturierte kostenlose API gibt).

**Wichtiger Hinweis zur Zuverlässigkeit:** Das ist Web-Scraping offizieller
Seiten, kein offizielles API – ändert eine Behörde ihr Seitenlayout, findet
die Funktion ggf. vorübergehend nichts mehr (loggt das nur, bricht den Scan
aber nicht ab). Falls dir auffällt, dass ein bekannter Termin fehlt, prüf
kurz `reports/latest.md`/die Logs des GitHub-Actions-Laufs, ob eine der drei
Quellen `WARNING ... Makro-Kalender-Abruf fehlgeschlagen` meldet.

Zusätzlich kannst du eigene Termine in `config/macro_events.yaml` eintragen
(z.B. falls eine der obigen Quellen mal ausfällt oder du weitere Termine
ergänzen willst) – die Datei ist kommentiert und wird additiv ausgewertet.

Quartalszahlen werden automatisch über yfinance abgerufen – hier ist keine
manuelle Pflege nötig, die Schätzung kann aber va. bei Nicht-US-Tickern
ungenau sein.

## Telegram-Bot einrichten

1. In Telegram mit **@BotFather** chatten, `/newbot` senden und den Namen
   vergeben. Du bekommst einen **Bot-Token** (Format `123456:ABC-DEF...`).
2. Deine **Chat-ID** herausfinden: dem neuen Bot eine beliebige Nachricht
   schreiben, dann im Browser
   `https://api.telegram.org/bot<DEIN_TOKEN>/getUpdates` öffnen und das
   Feld `"chat":{"id":...}` ablesen. Alternativ kurz mit
   **@userinfobot** chatten.

## Automatisierung: GitHub Actions (empfohlen)

Der Workflow `.github/workflows/daily_analysis.yml` läuft automatisch
werktags um 22:00 UTC (sicher nach US-Marktschluss) und schreibt den
Report per Commit zurück ins Repo, damit du ihn direkt hier in Claude
oder auf GitHub einsehen kannst.

**Einrichtung:**

1. Im GitHub-Repo zu **Settings → Secrets and variables → Actions** gehen.
2. Zwei Repository-Secrets anlegen:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
3. Fertig – der Workflow läuft ab dem nächsten Zeitplan-Tick automatisch.
   Manuell testen: im Tab **Actions** → "Daily Swing-Trading Scan" →
   **Run workflow**.

**Telegram isoliert testen:** Der Scan-Workflow schickt eine Nachricht nur,
wenn es Treffer gibt. Um nur die Telegram-Zugangsdaten zu prüfen (ohne auf
einen Treffer zu warten), im Tab **Actions** → "Test Telegram
Notification" → **Run workflow** ausführen. Schlägt das fehl, in den
Logs des Schritts "Send test message" nachsehen – dort steht die genaue
Fehlermeldung von Telegram (z.B. `404 Not Found` bedeutet meist: der
hinterlegte `TELEGRAM_BOT_TOKEN`-Secret ist falsch/veraltet).

**Hinweis:** GitHub deaktiviert geplante (`schedule`-)Workflows automatisch,
wenn 60 Tage lang kein Commit ins Repo ging. Der Workflow committet bei
jedem Treffer/Report selbst wieder ins Repo, was das i.d.R. verhindert –
bei längerer Pause ggf. im Tab **Actions** manuell wieder aktivieren.

## Online-Übersicht (Render Static Site)

Jeder Lauf erzeugt zusätzlich `site/index.html` – eine eigenständige HTML-Seite
im App-Design (Karten, hell/dunkel) mit derselben Information wie das Dashboard:
Status und Alter des Reports (mit Warnung ab 30 h, montags 80 h), pro Instrument
Kurs, POC/VAL/VAH, Kerzenchart (letzte 90 Tage, aus `reports/charts.json`) mit
Level-, Einstiegs-, Stop- und Ziel-Linien, Regel-Ampel (Level-Treffer, Umkehr,
grüne Kerze, Netto-CRV), Planwerte und Termine. Setups sind hervorgehoben, Treffer,
die nur an Umkehr oder Netto-CRV scheitern, als "Papier-Trade-Kandidat" markiert
(nur Anzeige). Die Seite braucht kein externes CSS/JS; eine kurze Inline-Zeile
berechnet nur das Alter. Damit sie dauerhaft unter einer festen URL erreichbar ist
(z.B. um sie direkt in die Telegram-Nachricht zu packen):

1. Auf [render.com](https://render.com) registrieren/einloggen (kostenlose
   Stufe reicht).
2. **New** → **Static Site** → dieses GitHub-Repo verbinden
   (`mortalmaulwurf/trading-bot`).
3. Branch: `main` · Build Command: leer lassen (kein Build nötig) ·
   Publish directory: `site`.
4. Deployen – Render vergibt eine URL wie
   `https://trading-bot-xxxx.onrender.com`.
5. Diese URL in `config/settings.yaml` unter `notifications.site_url`
   eintragen und committen.

Da der Workflow nach jedem Lauf automatisch neue Inhalte ins Repo committet,
erkennt Render das (bei verbundenem GitHub-Repo) und deployt automatisch neu
– die URL bleibt dabei immer gleich. Ab dann hängt jede Telegram-Nachricht
bei Treffern den Link an.

**Hinweis:** Ohne eingetragene `site_url` funktioniert alles wie bisher,
nur ohne den Link in der Telegram-Nachricht – die HTML-Seite wird trotzdem
lokal/im Repo erzeugt.

## Alternative: Lokale Ausführung (Cronjob / Task Scheduler)

Falls du das Skript stattdessen lokal laufen lassen willst:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID eintragen
python -m src.main
```

- **Linux/Mac (Cronjob):** `crontab -e`, z.B. für 22:00 Uhr UTC werktags:
  ```
  0 22 * * 1-5 cd /pfad/zu/trading-bot && /pfad/zu/.venv/bin/python -m src.main
  ```
- **Windows (Task Scheduler):** Neue Aufgabe anlegen, Trigger täglich
  (Mo-Fr) nach US-Marktschluss, Aktion `python.exe -m src.main` mit
  Startverzeichnis = Projektordner.

## Ergebnisse ansehen

- `reports/latest.md` – kompakte, lesbare Zusammenfassung des letzten Laufs.
- `reports/latest.json` – strukturierte Daten für die Weiterverarbeitung.
- `reports/YYYY-MM-DD.md` / `.json` – Tages-Archiv.

Bei GitHub-Actions-Betrieb landen diese automatisch im Repo – einfach die
Datei in einer Claude-Session zu diesem Repo öffnen/lesen lassen, um die
Analyse gemeinsam zu vertiefen.

## Einschränkungen & Hinweise

- **yfinance** ist eine inoffizielle, aber kostenlose und zuverlässige
  Anbindung an Yahoo-Finance-Daten – ausreichend für täglichen Multi-Ticker-
  Abruf inkl. Intraday. Offizielle kostenlose Alternativen (z.B. Alpha
  Vantage, Twelve Data) haben deutlich engere Rate-Limits (teils nur 25
  Requests/Tag) und eignen sich hier schlechter.
- Das Volumenprofil ist eine **Näherung** aus OHLCV-Daten, kein echtes
  Orderbuch-/Tick-Volumenprofil.
- Intraday-Daten (`1h`) sind bei yfinance auf die letzten ~730 Tage
  begrenzt und können am Wochenende/außerhalb der Handelszeiten dünn
  ausfallen – das Skript fängt das ab und lässt die Intraday-Bestätigung
  in dem Fall einfach weg.
- Für die Positionsgrößen-Berechnung bei USD-Tickern wird der aktuelle
  EUR/USD-Kurs live abgerufen (mit Fallback-Näherungswert bei Fehlern).

### Marktampel und Top 5 im NAS-Dashboard

Die Marktampel beschreibt den US-Markt anhand von SPY. Grün bedeutet, dass SPY über seinem 200-Tage-Durchschnitt schließt und der 50-Tage-Durchschnitt gegenüber dem Vortag steigt. Gelb bedeutet, dass nur die erste Bedingung erfüllt ist. Auf oder unter dem 200-Tage-Durchschnitt ist die Ampel rot. Bei unzureichenden Daten bleibt sie grau.

Die Top 5 dienen zur Beobachtung, unabhängig von Ampelfarbe und Tabellenfiltern. Das Ziel (POC) muss über dem Schlusskurs liegen und der Schlusskurs mindestens auf Höhe der Zonenunterkante. Die Reihenfolge ist bestätigte Umkehr, Umkehrkerze, Zonenkontakt, dann Nähe zur Zone (höchstens 3 % Abstand zur Oberkante). Innerhalb einer Stufe zählen zuerst der Trend, dann der absolute Abstand zur Oberkante und schließlich das relative Volumen. Ein Klick öffnet den Tageschart und setzt die Tabellenfilter zurück.

Die Sektorrotation beeinflusst nur die Reihenfolge **innerhalb der bereits ausgewählten fünf Aktien**. Bei gleicher Signalstufe und gleichem Trendstatus rücken Aktien aus Sektoren mit verbesserter relativer Stärke nach vorn. Das gilt auch im Morgenbericht. Ein schwacher Sektor oder fehlende Vergleichsdaten schließen keine Aktie aus. „Weitere Treffer“ zeigt alle übrigen passenden Aktien. Die Regeln für Zonen- und Bestätigungsalarme bleiben unverändert.

Beide Anzeigen schließen fehlerhafte, als Cache markierte und über vier Kalendertage alte Kurse aus. Die Auswahl kann weniger als fünf Aktien enthalten. Sie löst keine zusätzlichen Telegram-Nachrichten oder Orders aus. Tests der Auswahl mit `node --test tests/ranking.test.js`. Auf der NAS ist kein Node.js nötig.

### Favoriten, Tagebuch und Sektorrotation

Mit dem Stern am Chart markierst du Aktien, ETFs und SPY. „★ Favoriten“ zeigt deine Auswahl über beide Listen hinweg. Die Top 5 bleiben unabhängig davon. Unter „Journal → Neuer Trade“ erfasst du Stückzahl und tatsächliche Produktpreise in Euro. „Offen“ speichert den Kauf. „Verkauf eintragen“ ergänzt den Verkaufskurs und das Verkaufsdatum. Bei einem Totalverlust kannst du 0 € eintragen. Das Stiftsymbol öffnet die Bearbeitung. Die Trefferquote zeigt den Anteil der abgeschlossenen Trades mit positivem Ergebnis nach Kosten. Die drei Kennzahlen beziehen sich auf das gesamte Journal, auch bei gefilterter Liste. Das Ergebnis abgeschlossener Trades ist die Preisdifferenz mal Stückzahl abzüglich erfasster Kosten, vor Steuern. Die voreingestellten 2 € sind eine veränderbare Annahme. Im Preis enthaltene Kosten nicht doppelt abziehen.

**Favoriten und Journal gelten für die gesamte NAS.** Beide liegen in `/data/dashboard.sqlite3` im persistenten Docker-Volume. Wer das Dashboard erreicht, kann auch Beträge und Notizen lesen, ändern und löschen. Es gibt keine getrennten Benutzerkonten. Zugriff auf vertrauenswürdige Geräte im Heimnetz oder per VPN beschränken. Keine öffentliche Portfreigabe. Die App aktualisiert sich bei Rückkehr in den Vordergrund und im Normalbetrieb etwa einmal pro Minute. Offene Eingaben haben Vorrang. Bei konkurrierenden Journaländerungen wird der ältere Speicherversuch abgewiesen.

**Beim Umstieg** die App auf jedem bisher genutzten Gerät und im ursprünglichen Browserprofil unter der bisherigen Adresse öffnen. Favoriten werden automatisch zusammengeführt. Entfernte Sterne bleiben bei späteren Geräteimporten entfernt. Unter „Journal“ bei Bedarf **lokale Trades übernehmen** bestätigen. Die alten Trades bleiben als lokale Kopie erhalten. Identische Daten aus mehreren Geräten werden einmal übernommen, unterschiedliche Fassungen bleiben getrennt. Bitte nach dem Import prüfen. Neue Trades werden direkt auf der NAS gespeichert.

Unter „Journal“ kannst du die gemeinsamen Daten als unverschlüsselte JSON-Datei sichern. „Sicherung laden“ ergänzt Trades und Favoriten nach Bestätigung. Bewahre die Datei privat auf.

Die Sektorrotation vergleicht zwei aufeinanderfolgende Zeiträume mit je 21 gemeinsamen Handelstagen. Angezeigt wird die ETF-Rendite minus SPY-Rendite in Prozentpunkten. Ein Anstieg von −5 auf −2 bedeutet, dass der Sektor aufholt, obwohl er noch hinter SPY liegt.

Unter „Sektoren“ zeigt die waagerechte Achse den aktuellen Vorsprung vor SPY, die senkrechte Achse seine Veränderung. Die Rangliste sortiert nach Vorsprung. Ein Klick auf eine Zahl oder einen Sektor zeigt dessen Bewegung in Schritten von fünf Handelstagen und bis zu drei Aktien. Passende Kandidaten stehen zuerst. Die weiteren Werte sind nach Drei-Monats-Rendite sortiert und mit „Nur beobachten“ gekennzeichnet.

Die Einschätzung direkt unter dem Diagramm erklärt den letzten Pfeil. Sie vergleicht den zuletzt gemessenen 21-Tage-Vorsprung und seine Dynamik mit den Werten vor fünf Handelstagen. So kann ein Sektor weiterhin „Führend“ sein, obwohl sein Vorsprung zuletzt geschrumpft ist. Für diesen Vergleich sind mindestens 48 gemeinsame Schlusskurse nötig.

| Phase | Lage gegenüber SPY | Entwicklung |
| --- | --- | --- |
| Führend | davor | Vorsprung wächst |
| Nachlassend | davor | Vorsprung schrumpft |
| Aufholend | dahinter | Rückstand schrumpft |
| Schwach | dahinter | Rückstand wächst |

Auf den Achsen gilt „Neutral“. Für eine Einordnung braucht es mindestens 43 gemeinsame Schlusskurse mit demselben aktuellen Enddatum. Bei fehlenden Daten bleibt der Sektor in der Rangliste mit „Offen“ sichtbar. Relative Stärke sagt nichts darüber aus, ob der Kurs absolut gestiegen ist. Dafür gibt es weiter unten die Heatmap über drei Monate.

### Signale und Benachrichtigungen

Der Hinweis über den Top 5 öffnet die neuen Signale. Unter **Signale** (weiterhin `#alarme`) sind die letzten 100 Meldungen nach Handelstag gruppiert. Bestätigungen stehen vor Zonenkontakten, ETFs einschließlich SPY sind eingeklappt. Trend, Sektorphase und Brutto-CRV erscheinen nur, wenn passende aktuelle Daten vorliegen. Kurs und Volumen stammen aus dem Signal. Beim ersten Start nach dem Update erscheinen frühere Einträge als historisch, aktuelle Meldungen des neuesten Tages als neu.

Der Bearbeitungsstatus „Neu“, „Beobachten“, „Geprüft“ oder „Archiviert“ gilt auf der gesamten NAS. Beobachtete und archivierte Einträge bleiben über die 100 Meldungen hinaus aufrufbar. Archivierte Signale findest du über den Statusfilter. Der Stern markiert den Wert unabhängig davon als gemeinsamen Favoriten.

Mehrere Signale pro Scan werden je Gerät und Telegram-Chat zusammengefasst. Die Sammelmeldung nennt die Bestätigungen zuerst und zählt, wie viele verfügbare Volumenverhältnisse über dem 20-Tage-Mittel liegen. Die Übersicht enthält die Einzelheiten. ETFs und SPY bleiben standardmäßig in der App. Der Schalter „ETFs einbeziehen“ ergänzt sie zusätzlich für die jeweils aktivierten Signalarten.

Optional unter der Glocke „Bestätigte Favoriten einzeln melden“ einschalten. Die Einstellung gilt je Gerät und nutzt die aktuelle gemeinsame Liste. Die einzeln gesendeten Bestätigungen entfallen in der Sammelmeldung dieses Geräts. Deaktivieren lässt die gemeinsame Liste unverändert.

Unter **Signale → Einstellungen für Mitteilungen** schaltest du „Zone erreicht“ und „Umkehr bestätigt“ jeweils für Push und Telegram getrennt ein oder aus. Die Schalter gelten für alle Geräte und werden sofort in SQLite gespeichert. Alle Nutzer mit Zugriff auf das Dashboard können sie ändern. Zugriff auf das eigene Heimnetz oder VPN beschränken.

Beim ersten Start dieser Version bleiben Push-Signale aktiv. Ist schon ein Gerät registriert, starten beide Telegram-Signale ausgeschaltet. Eine Registrierung garantiert keine Zustellung. Prüfe über die Glocke die Berechtigung und die Beispielmeldung. Ohne registriertes Gerät bleiben Telegram-Signale zunächst eingeschaltet. Spätere Änderungen der Gerätezahl ändern die Auswahl nicht. Das lokale Signalprotokoll und die Telegram-Meldungen des NAS-Update-Skripts bleiben unabhängig.

Telegram benötigt weiterhin die Zugangsdaten aus der Umgebung. Morgen- und Sonntagsbericht lassen sich separat schalten. Die Umgebungsvariablen `MORNING_REPORT` und `WEEKLY_ROTATION` liefern nur die Vorgaben, bis der jeweilige Schalter erstmals gespeichert wird. Standardmäßig sind beide Berichte aus.

**Sonntagsbericht** · Der erste Scan mit gültigem Vergleich sonntags zwischen 17 Uhr und vor 21 Uhr Berliner Zeit sendet die Sektorrangliste mit Vorsprung und Phase.

**Morgenbericht**

Montag bis Freitag (auch an Feiertagen) beim ersten abgeschlossenen Scan ab 07 Uhr und vor 10 Uhr Berliner Zeit sendet das Dashboard Marktampel und bis zu fünf Aktien mit Zonenabstand und relativem Volumen. Ein erfolgreicher Versand wird in SQLite vermerkt. Bei Fehlern versucht es der nächste Scan im Zeitfenster erneut. Persönliche Browserdaten werden nicht übertragen.

### Darstellung, Stundencharts und iPhone-Mitteilungen

Der Sonne-Mond-Schalter folgt anfangs der Geräteeinstellung. Eine eigene Wahl bleibt im Browser gespeichert. Im Chart stehen 1h, 4h und 1T für die Dauer einer Kerze. Auf schmalen Bildschirmen öffnet die Leiste über der Marktampel direkt den gewünschten Chart. 1M bis 1J bestimmen die sichtbare Spanne im Tageschart.

Die NAS lädt stündliche Kurse bei Bedarf und speichert sie für 15 Minuten im Arbeitsspeicher. Vierstundenfenster beginnen mit der ersten gelieferten Stundenkerze des jeweiligen Börsentags. Das letzte Fenster eines Tages kann weniger Handelszeit umfassen. Es erscheint erst nach Ablauf des Zeitfensters. Die Kopfzeile behält beim Intervallwechsel den Übersichtskurs. Direkt über dem Stundenchart stehen Beginn und Schlusskurs der letzten abgeschlossenen Kerze. Zeiten erscheinen in der Zeitzone des Geräts. Signale, Vergleich zum SPY, Zonen und Risiko bleiben auf Tagesbasis.

Für Web-Push auf dem iPhone ab iOS 16.4 die HTTPS-Adresse in Safari über „Teilen“ zum Home-Bildschirm hinzufügen. Dann das neue Symbol öffnen, die Glocke antippen und Push erlauben. Das Beispiel prüft die lokale Anzeige. Für den Empfang echter Signale braucht die NAS ausgehenden HTTPS-Zugriff zum Push-Dienst. Beim Öffnen des verlinkten Charts muss die NAS über WLAN oder VPN erreichbar sein. Web-Push läuft unabhängig vom Telegram-Versand. Der optionale Morgenbericht bleibt bei Telegram.

Bei fehlenden Intervallen das Compose-Projekt mit aktuellem Quellcode und Abhängigkeiten über `docker compose up -d --build` neu bauen. Anschließend die Web-App schließen und neu öffnen. Unter `/api/intraday/AAPL?tf=1h` sollte eine Liste von Kerzen im Feld `bars` erscheinen.

### Marktradar mit einem Klick im DSM-Aufgabenplaner aktualisieren

Das Skript `scripts/marktradar-update.sh` ist für die bestehende Installation unter `/volume1/docker/marktradar` mit dem separaten Git-Klon `/volume1/docker/marktradar-git`, dem Branch `feature/nas-dashboard`, dem Compose-Projekt `marktradar` und dem Volume `marktradar_dashboard-data` ausgelegt. Es benötigt Docker Compose v2 und einen sauberen Git-Klon mit Lesezugriff ohne interaktive Passwortabfrage. Nur vertrauenswürdige Administratoren dürfen Projekt und Git-Klon ändern. Das Skript installiert den aktuellen Stand des Branches ohne zusätzliche Release-Prüfung.

Nach dem ersten Update mit dieser Funktion die Seite einmal neu öffnen. Bei weiteren Updates erkennt ein offener Tab die neue Oberfläche beim nächsten Datenabruf (normalerweise innerhalb einer Minute). Der Browser lädt die Seite und die zugehörigen Skripte und Styles automatisch neu. Geöffnete Dialoge und der Produktrechner verschieben das Neuladen bis zum Schließen. Die Installation auf der NAS bleibt manuell.

Einmalig per SSH als Besitzer des Klons ausführen. Nach Änderungen am Update-Skript selbst die Installation wiederholen. Die Kopie außerhalb des Klons verhindert, dass sich das laufende Skript beim Git-Abruf selbst überschreibt.

```sh
cd /volume1/docker/marktradar-git &&
git pull --ff-only origin feature/nas-dashboard &&
sudo mkdir -p /usr/local/sbin &&
sudo install -m 700 scripts/marktradar-update.sh /usr/local/sbin/marktradar-update
```

Zum Testen `sudo /bin/sh /usr/local/sbin/marktradar-update` starten. Danach unter **Systemsteuerung → Aufgabenplaner → Erstellen → Geplante Aufgabe → Benutzerdefiniertes Skript** eine Aufgabe „Marktradar Update“ mit Benutzer `root` anlegen. Für den manuellen Betrieb die zeitgesteuerte Ausführung deaktiviert lassen und die Aufgabe bei Bedarf über „Ausführen“ starten. Als benutzerdefiniertes Skript genügt diese Zeile.

```sh
/bin/sh /usr/local/sbin/marktradar-update
```

Beim ersten Lauf entsteht ein Image mit der Git-Kennung. Weitere Aufrufe überspringen bereits installierte Versionen. Das Skript sichert Projekt und Daten unter `/volume1/marktradar-backups` und behält das bisherige Image als `marktradar-rollback` mit Zeitstempel. Konfiguration, Compose-Datei und .env bleiben bestehen. Die Sicherungen enthalten vertrauliche Daten. Zugriff einschränken und Speicherplatz sowie alte Images und Sicherungen regelmäßig prüfen. Vor dem Umstieg lokale Daten zusätzlich im bisherigen Journal sichern.

Vor dem Wechsel wird die neue Anwendung im Container importiert. Danach prüft das Skript die interne Erreichbarkeit von `/health` und `/api/dashboard`. Bei einem fehlgeschlagenen Wechsel versucht es, Daten, Programmdateien und das vorherige Image wiederherzustellen. Änderungen am Datenvolume seit der Sicherung können dabei verloren gehen. HTTPS, externe Kursanbieter und Push-Zustellung sind nicht Teil der Prüfung. Telegram nutzt die bestehende Container-Konfiguration, wenn der Container erreichbar ist. Bei Abbruch oder Stromausfall den Aufgabenstatus und das letzte Backup prüfen. Eine liegen gebliebene Sperre unter `/volume1/marktradar-backups/lock` nur entfernen, wenn keine Aufgabe mehr läuft.
