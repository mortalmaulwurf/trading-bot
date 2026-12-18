"use strict";

const $ = (selector) => document.querySelector(selector);
const escapeText = (text) =>
  String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const paths = {
  edit: "M14 5l5 5M4 20l5-1L21 7l-5-5L4 14z",
  benchmark:
    "M12 2v3M12 19v3M2 12h3M19 12h3M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  grid: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  map: "M3 3h7v18H3z M14 3h7v8h-7z M14 15h7v6h-7z",
  bell: "M5 10a7 7 0 0 1 14 0c0 6 2 6 2 7H3c0-1 2-1 2-7 M10 20q2 3 4 0",
  book: "M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14",
  x: "M6 6l12 12M18 6 6 18",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0 M15 15l6 6",
  up: "M3 17l6-6 4 4 8-9M14 6h7v7",
  no: "M5 12h14",
  filter:
    "M3 7h3m5 0h10M3 17h10m5 0h3 M6 7a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0 M13 17a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0",
  candles: "M6 2v5m0 9v5M3 7h6v9H3z M17 3v2m0 8v7M14 5h6v8h-6z",
  line: "M3 19V4m0 15h18M6 14l4-5 4 2 6-7",
  info: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 11v5m0-9v.4",
  scale: "M12 3v17M7 21h10M3 6h18 M6 6l-4 9q4 5 8 0L6 6M2 15h8M18 6l-4 9q4 5 8 0l-4-9M14 15h8",
  clock: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 6v6l4 2",
  "Zyklischer Konsum": "M4 8h16l1 13H3zM8 10V7a4 4 0 0 1 8 0v3",
  Technologie: "M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3M19 9h3m-3 6h3",
  Gesundheit: "M9 3h6v6h6v6h-6v6H9v-6H3V9h6z",
  Finanzen: "M2 9l10-6 10 6zM5 12v6m5-6v6m4-6v6m5-6v6M2 21h20",
  Energie: "M14 2 4 14h7l-1 8 10-12h-7z",
  Industrie: "M3 21V4h4l1 9 6-5v5l7-5v13z M7 17h1m4 0h1m4 0h1",
  Basiskonsum: "M2 4h3l3 12h11l3-9H6M10 20a1 1 0 1 1-2 0 1 1 0 1 1 2 0m10 0a1 1 0 1 1-2 0 1 1 0 1 1 2 0",
  Kommunikation: "M4 4h16v13H9l-5 4zM8 9h8m-8 4h5",
  Versorger: "M8 3v6m8-6v6M5 9h14v3a7 7 0 0 1-14 0zM12 19v3",
  Immobilien: "M3 21h18M5 21V3h10v18m0-12h5v12M9 7h2m-2 4h2m-2 4h2",
  Grundstoffe: "M12 2 3 7l9 5 9-5z M3 7v10l9 5 9-5V7M12 12v10",
};
const icon = (name, size = 18) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name] || paths.grid}"/></svg>`;
const sectors = [
  "Zyklischer Konsum",
  "Technologie",
  "Gesundheit",
  "Finanzen",
  "Energie",
  "Industrie",
  "Basiskonsum",
  "Kommunikation",
  "Versorger",
  "Immobilien",
  "Grundstoffe",
];
const palette = [
  "#b89aff",
  "#72aaff",
  "#f77f9d",
  "#50d6bc",
  "#ffb456",
  "#92b6e2",
  "#bbd578",
  "#68cede",
  "#f4cd60",
  "#c19bff",
  "#dfa778",
];
const badge = (a) =>
  a.benchmark
    ? `<span class="badge" style="--tint:#edbd70">${icon("benchmark", 20)}</span>`
    : `<span class="badge" style="--tint:${palette[sectors.indexOf(a.sector)] || "#85bbff"}">${icon(sectors.includes(a.sector) ? a.sector : "grid", 19)}</span>`;
const terms = {
  Marktampel:
    "SPY bildet den US-Markt ab. Grün, wenn er über dem 200-Tage-Durchschnitt liegt und der 50-Tage-Durchschnitt gegenüber dem Vortag steigt. Gelb, wenn nur die erste Bedingung gilt. Sonst rot.",
  "Top 5":
    "Beobachtungsliste aus allen Aktien mit Ziel über dem Kurs und Schluss ab der Zonenunterkante. Zuerst bestätigte Umkehr, dann Umkehrkerze, Zonenkontakt und bis 3 % Abstand. Danach zählen Trend, Nähe zur Oberkante und relatives Volumen. Die Sektorrotation sortiert nur die bereits ausgewählten fünf Aktien bei gleichem Signal und Trend. Kein Kaufsignal.",
  Benchmark:
    "SPY bildet den US-Aktienindex S&P 500 ab. Verglichen wird die Kursänderung über jeweils 63 Handelstage in der Handelswährung, ohne Dividenden und Währungsumrechnung. Die Differenz steht in Prozentpunkten.",
  Sektorphase:
    "Die farbige Zeile unter der Aktie zeigt, wie ihr Sektor-ETF im Vergleich zu SPY abschneidet. Führend und Aufholend gewinnen relative Stärke, Nachlassend und Schwach verlieren sie. Neutral liegt auf einer Achse. Offen bedeutet, dass Vergleichsdaten fehlen. Details findest du unter Sektoren.",
  Sektorgruppen:
    "Offensiv, zyklisch und defensiv sind eine Einteilung für diese Watchlist. Sie beschreibt typische Marktphasen, keine garantierte Risikostufe. Die Aktien werden branchenweise verglichen und müssen nicht im ETF enthalten sein.",
  Zone: "Bereich um den VAL, jeweils eine halbe ATR nach oben und unten. Kontakt zählt, wenn das Tagestief die Oberkante erreicht oder unterschreitet und der Schluss mindestens an der Unterkante liegt.",
  VAL: "Value Area Low. Untere Grenze des Bereichs, in dem rund 70 % des Handelsvolumens liegen.",
  POC: "Point of Control. Preisstufe mit dem höchsten Handelsvolumen der letzten 120 Tage. Sie dient als Kursziel.",
  ATR: "Average True Range. Die typische tägliche Schwankung über 14 Handelstage, einschließlich Kurslücken.",
  Umsatz: "Erlöse aus dem Verkauf von Waren und Dienstleistungen im Geschäftsjahr.",
  "Operativer Umsatz": "Umsatz aus dem Kerngeschäft. Wird angezeigt, wenn der Gesamtumsatz fehlt.",
  Jahresergebnis: "Gewinn oder Verlust des Geschäftsjahres nach Steuern.",
  "Freier Cashflow": "Geld aus dem laufenden Geschäft, das nach Investitionen übrig bleibt.",
  Nettoschulden:
    "Finanzschulden abzüglich liquider Mittel. Ein negativer Betrag bedeutet einen Geldüberschuss.",
  "Netto-Liquidität":
    "Liquide Mittel abzüglich Finanzschulden. Dieser Betrag bliebe nach Rückzahlung der Finanzschulden.",
  Eigenkapital: "Vermögen abzüglich Schulden. Es dient als Puffer für Verluste.",
  "Long-Knock-out":
    "Modell für ein Zertifikat auf steigende Kurse. Der Hebel ändert sich mit dem Kurs. Beim Erreichen der Knock-out-Schwelle kann der Einsatz vollständig verloren gehen.",
  "Netto-CRV":
    "Gewinn am Ziel geteilt durch den Verlust am Stopp, jeweils nach den angesetzten Kosten. Offene Finanzierungskosten fehlen in der Rechnung.",
  CRV: "Chance-Risiko-Verhältnis. 2 zu 1 bedeutet, dass die mögliche Gewinnspanne doppelt so groß ist wie die Verlustspanne bis zum Stopp. Brutto bezieht sich auf die Kursabstände im Basiswert vor Kosten.",
  Kurs: "Während des Handels der letzte verfügbare Schluss einer Fünf-Minuten-Kerze. Die Uhrzeit gilt für dein Gerät. Bei einem Datum siehst du den Tagesschluss. Kurse können verzögert sein.",
  Heute:
    "Veränderung zum Schlusskurs des vorigen Handelstags. Ein Strich bedeutet, dass für heute kein vergleichbarer Kurs vorliegt.",
  Abstand:
    "Lage des angezeigten Kurses zur letzten Tageszone. Darüber zählt der Abstand zur Oberkante, darunter zur Unterkante, jeweils bezogen auf diese Grenze. Innerhalb der Zone ist der Abstand null.",
  Tagessignal:
    "Vom letzten abgeschlossenen Handelstag. Kontakt bedeutet, dass die Kerze die Zone berührt hat. Hammer, Engulfing und Key Reversal warten auf die Bestätigung. Sie erfordert einen Schluss über dem Hoch der Umkehrkerze am nächsten Handelstag.",
  Trend:
    "Der grüne Pfeil erscheint, wenn der Schluss über dem SMA200 liegt und der VAL höher ist als vor 20 Handelstagen. Ein Strich bedeutet, dass mindestens eine Bedingung fehlt.",
  SMA200: "Einfacher Durchschnitt der letzten 200 Tagesschlusskurse.",
  "3 Monate": "Kursänderung über 63 Handelstage. Die kleinen Linien zeigen die täglichen Schlusskurse.",
  Umkehr:
    "Hammer, bullisches Engulfing oder Key Reversal in der Zone. Ein gelbes Dreieck markiert das Muster. Schließt die Folgekerze über dessen Hoch, markiert ein grünes Dreieck die Bestätigung.",
  Volumen:
    "Die Balken zeigen die täglich gehandelten Stückzahlen. Für Alarme vergleichen wir sie mit dem Durchschnitt der letzten 20 Tage.",
  Zertifikate:
    "Geschätzte ganze Stücke des Knock-out-Produkts. Es reicht ein Anteil am Basiswert. Der tatsächliche Kaufpreis kann vom Modell abweichen.",
  Bezugsverhältnis:
    "Bei 0,1 bilden zehn Zertifikate die Kursbewegung einer Aktie ab. Bei USD-Kursen wird der Wechselkurs zum Tagesdatum verwendet.",
  Kosten:
    "Kauf und Verkauf, geschätzter Spread (Differenz zwischen Kauf- und Verkaufskurs) sowie die eingegebenen Finanzierungskosten für die gesamte Haltedauer. Offene Finanzierung ist nicht eingerechnet.",
  Modell:
    "Unbestätigte Beispielrechnung zum letzten Schlusskurs mit Stopp 0,1 ATR unter dem Tagestief. Erst bei Bestätigung gilt das Tief der Umkehrkerze mit ihrer ATR.",
  "Max. Einstieg":
    "Rechnerische Kursgrenze für das Mindest-CRV bei unveränderter Zertifikatszahl und gleichen Kosten. Bei anderem Einstieg das Risikobudget neu prüfen.",
};
function hint(key, label = key) {
  return `<button class="hint" data-tip="${terms[key]}" aria-label="${key}. ${terms[key]}">${label}${icon("info", 13)}</button>`;
}
const color = (n) => (n == null ? "" : n >= 0 ? "up" : "down");
const pct = (n) => (n == null ? "–" : (n > 0 ? "+" : "") + price(n) + " %");
const groups = ["Sector ETFs", "Sector Universe"];
let disconnected = false;
let data,
  active,
  group = 1,
  sectorFilter = "",
  styleFilter = "",
  days = 64,
  line = false,
  timeframe = "1D",
  filter = "all",
  search = "",
  sort = "",
  direction = 1;
let observer;
const intradayCache = {};
const list = (i) => data.assets.filter((a) => a.groups.includes(groups[i]));
const benchmark = () => data.assets.find((a) => a.benchmark);
function syncStyleTabs() {
  document
    .querySelectorAll("[data-style]")
    .forEach((b) => b.setAttribute("aria-pressed", b.dataset.style === styleFilter));
}
function styleTabs() {
  const styles = [
    ...new Set(
      list(0)
        .map((a) => a.style)
        .filter(Boolean),
    ),
  ];
  return `<div class="styles" aria-label="Sektorgruppe">${["", ...styles]
    .map(
      (style) =>
        `<button data-style="${escapeText(style)}" aria-pressed="${styleFilter === style}">${escapeText(style || "Alle")}</button>`,
    )
    .join("")}${hint("Sektorgruppen", "")}</div>`;
}
const route = () =>
  ["sektoren", "alarme", "tagebuch"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "uebersicht";
let expandedPicks = false;
function shortlist() {
  const spy = benchmark();
  const [tone, label, reason] = marketLight(spy);
  const now = Date.now();
  const all = candidates(list(1), now);
  const picks = topStocks(list(1), now, data.rotation);
  const cards = (rows, start) =>
    rows
      .map((a, i) => {
        const phase = data.rotation?.[a.etf]?.phase;
        return `<button data-pick="${escapeText(a.symbol)}"><strong><span>${start + i}</span> ${escapeText(a.symbol)}</strong>${stageLabels[stage(a)]}<small>${a.trend ? "Trend erfüllt" : a.trend == null ? "Trend offen" : "Trend –"}</small>
    <small>${escapeText(a.etf)} · ${phase || "offen"}</small></button>`;
      })
      .join("");
  return `<section class="panel shortlist">
    <div class="market">${hint("Marktampel")}<strong style="color:var(--${tone})">● ${label} ${tone === "muted" ? "" : "· " + dateLabel(spy.day)}</strong><small>${reason}</small></div>
    <div class="leaders"><div>${hint("Top 5")} · Aktien beobachten ${data.busy ? "· Aktualisierung läuft" : ""}</div>
    <div class="picks">${cards(picks, 1) || `<small>${data.busy ? "Kurse werden geprüft …" : "Keine passenden Aktien mit aktuellen Kursen."}</small>`}</div>
    ${all.length > 5 ? `<details id="more-picks" ${expandedPicks ? "open" : ""}><summary>${all.length - 5} weitere Treffer · alle Sektoren</summary><div class="picks">${cards(all.slice(5), 6)}</div></details>` : ""}
    </div></section>`;
}
const intervals = [
  ["1h", "1 Stunde"],
  ["4h", "4 Stunden"],
  ["1D", "1 Tag"],
];
function intervalButtons(quick = false) {
  return intervals
    .map(
      ([tf, label]) =>
        `<button data-tf="${tf}" title="${label}" aria-label="${quick ? "Chart öffnen, " : ""}${label}" aria-pressed="${tf === timeframe}">${tf === "1D" ? "1T" : tf}</button>`,
    )
    .join("");
}
function sectorPhase(asset) {
  if (!asset.etf || !asset.groups.includes(groups[1])) return "";
  const phase = data.rotation?.[asset.etf]?.phase ?? "Offen";
  const label = escapeText(`Sektorphase · ${asset.sector} (${asset.etf}) · ${phase}`);
  return `<small class="sector-phase" title="${label}" aria-label="${label}" style="--phase:${phaseColor(phase)}">${escapeText(phase)}</small>`;
}

const favorites = (stars) => data.assets.filter((a) => stars.includes(a.symbol));

function watchlistTabs() {
  const count = favorites(data.favorites).length;
  return `<div class="switch" role="group" aria-label="Watchlist">
    <button data-group="1" aria-pressed="${group === 1}">Alle Aktien <b>${list(1).length}</b></button>
    <button data-group="stars" id="stars" aria-pressed="${group === "stars"}"><span><span aria-hidden="true">★</span> Favoriten</span> <b>${count}</b></button>
    <button data-group="0" aria-pressed="${group === 0}">ETFs <b>${list(0).length}</b></button>
  </div>`;
}

// Die Liste folgt auch nachgeladenen Jahreszahlen und dem geöffneten Rechner.
const matchColumns = new ResizeObserver((entries) => {
  for (const { target, contentRect } of entries) {
    if (target.id === "details") {
      target.previousElementSibling.style.setProperty("--details-height", contentRect.height + "px");
      continue;
    }
    // Nach einer Drehung nur die Liste verschieben, nie den Chart aus dem Bild scrollen.
    const selected = target.querySelector('.asset[aria-pressed="true"]');
    if (!selected) continue;
    const row = selected.getBoundingClientRect();
    const list = target.getBoundingClientRect();
    const top = list.top + target.querySelector(".labels").offsetHeight;
    if (row.bottom > list.bottom) target.scrollTop += row.bottom - list.bottom;
    else if (row.top < top) target.scrollTop += row.top - top;
  }
});

function overview() {
  matchColumns.disconnect();
  $("#view").innerHTML = `<div id="jump"></div>${signalBanner()}${shortlist()}<div class="workspace">
      <section class="panel table">
        <div class="toolbar">
          ${watchlistTabs()}
          ${styleTabs()}
          <div class="tools">
            <button class="square" id="find" aria-label="Wert suchen" title="Suchen">${icon("search")}</button>
            <button class="square" id="filters" aria-label="Filter anzeigen" title="Filtern">${icon("filter")}</button>
          </div>
        </div>
        <div class="controls" ${search || sectorFilter || filter !== "all" ? "" : "hidden"}>
          <input type="search" id="query" placeholder="Symbol, Name oder Sektor" aria-label="Symbol, Name oder Sektor" value="${escapeText(search)}">
          <select aria-label="Sektor filtern" id="sector"><option value="">Alle Sektoren</option>
            ${list(0)
              .map((a) => `<option value="${escapeText(a.symbol)}">${escapeText(a.name)}</option>`)
              .join("")}
          </select>
          <select aria-label="Signale filtern" id="filter"><option value="all">Alle Werte</option><option value="inZone">Kurs in der Zone</option><option value="zone">Kontakt im Tageschart</option><option value="pending">Umkehr unbestätigt</option><option value="trend">Trend erfüllt</option><option value="confirmed">Bestätigt</option></select>
          <button class="square" id="reset" aria-label="Filter zurücksetzen">${icon("x")}</button>
        </div>
        <div class="quote-key">${data.quoting ? "Kurse werden abgerufen …" : "Kurse ggf. verzögert · Datum beim Schlusskurs"}<span>Signale zum Tagesschluss</span></div>
        <div class="scroll"><div id="rows"></div></div>
      </section>
      <aside id="details"></aside></div>`;
  matchColumns.observe($("#details"));
  matchColumns.observe($(".scroll"));
  const extras = $("#more-picks");
  if (extras)
    extras.ontoggle = () => {
      if (extras.isConnected) expandedPicks = extras.open;
    };
  $("#filter").value = filter;
  $("#sector").value = sectorFilter;
  $("#sector").onchange = (e) => {
    sectorFilter = e.target.value;
    if (sectorFilter) {
      styleFilter = "";
      syncStyleTabs();
    }
    rows();
  };
  $("#query").oninput = (e) => {
    search = e.target.value;
    rows();
  };
  $("#filter").onchange = (e) => {
    filter = e.target.value;
    rows();
  };
  rows();
}

function rows() {
  const query = search.trim().toLowerCase();
  const matches = (a) => [a.symbol, a.name, a.sector, a.etf].join(" ").toLowerCase().includes(query);
  const stars = data.favorites;
  const onlyStars = group === "stars";
  const visible = (onlyStars ? favorites(stars) : list(group))
    .map(watchRow)
    .filter(
      (a) =>
        (filter === "all" || (filter === "zone" ? a.inside : a[filter])) &&
        (!styleFilter || a.style === styleFilter) &&
        (!sectorFilter || a.etf === sectorFilter) &&
        matches(a),
    );
  if (sort)
    visible.sort((a, b) => {
      if (a[sort] == null || b[sort] == null) return Number(a[sort] == null) - Number(b[sort] == null);
      if (sort === "gap") return direction * (Math.abs(a.gap) - Math.abs(b.gap));
      return direction * (sort === "symbol" ? a.symbol.localeCompare(b.symbol) : a[sort] - b[sort]);
    });
  const first = visible[0];
  const ref = benchmark();
  if (!onlyStars && !sectorFilter && ref && filter === "all" && matches(ref)) visible.unshift(watchRow(ref));
  if (!visible.some((a) => a.symbol === active)) active = (first || visible[0])?.symbol;
  const head = (key, name, tip = "") =>
    `<span><button data-sort="${key}">${name}${sort === key ? (direction > 0 ? " ↑" : " ↓") : ""}</button>${tip ? hint(tip, "") : ""}</span>`;
  const empty =
    onlyStars && !stars.length
      ? "Markiere eine Aktie oder einen ETF mit dem Stern neben dem Symbol im Chart."
      : "Keine passenden Werte. Ändere die Suche oder den Filter.";
  $("#rows").innerHTML =
    `<svg class="defs" aria-hidden="true"><defs><linearGradient id="spark-shade" x1="0" x2="0" y1="0" y2="1">
      <stop stop-color="var(--c-91bdff)" stop-opacity=".2"/><stop offset="1" stop-color="var(--c-91bdff)" stop-opacity="0"/>
    </linearGradient></defs></svg>
      <div class="row labels">${head("symbol", "Wert", "Trend")}${head("rate", "Kurs", "Kurs")}${head("today", "Heute", "Heute")}<span>3 Monate</span>${head("gap", "Zone", "Abstand")}${head("signal", "Signal", "Tagessignal")}</div>
      ${
        visible
          .map(
            (
              a,
            ) => `<button class="row asset${a.benchmark ? " reference" : ""}" data-symbol="${escapeText(a.symbol)}" aria-pressed="${a.symbol === active}">
        <span class="identity">${badge(a)}<span><strong>${stars.includes(a.symbol) ? "★ " : ""}${escapeText(a.symbol)}</strong>${trendMark(a)}<small>${a.benchmark ? "Benchmark" : escapeText(a.name)}</small>${sectorPhase(a)}</span></span>
        ${
          a.price != null
            ? `<span class="price">${price(a.rate)}<small>${a.currency} · ${quoteStamp(a)}</small></span>
        <span class="today ${color(a.today)}">${pct(a.today)}</span>
        ${spark(a)}${zoneCell(a.gap)}${signalCell(a)}`
            : `<span class="unavailable">${a.error ? "Kurs nicht verfügbar" : "Lade Tageskurse …"}</span>`
        }
      </button>`,
          )
          .join("") || `<p class="empty">${empty}</p>`
      }`;
  $(".scroll").scrollTop = 0;
  detail();
}

function comparison(a) {
  const ref = benchmark();
  const comparable =
    ref && !a.benchmark && a.day === ref.day && a.performance != null && ref.performance != null;
  const diff = comparable ? a.performance - ref.performance : null;
  return `<div class="compare">
    <strong>${hint("3 Monate")} · bis ${dateLabel(a.day)}</strong>
    <div><span>${escapeText(a.symbol)} <b class="${color(a.performance)}">${pct(a.performance)}</b></span>
    ${!a.benchmark && ref ? `<span>${hint("Benchmark", "SPY")} <b>${comparable ? pct(ref.performance) : "–"}</b></span>` : ""}</div>
    ${comparable ? `<small>${diff === 0 ? "Gleichauf mit SPY" : price(Math.abs(diff)) + " Prozentpunkte " + (diff > 0 ? "vor" : "hinter") + " SPY"}${a.currency !== ref.currency ? " · ohne Währungsumrechnung" : ""}</small>` : a.benchmark ? "" : "<small>Kein Vergleich für denselben Stichtag</small>"}
  </div>`;
}

function detail() {
  observer?.disconnect();
  const a = data.assets.find((x) => x.symbol === active);
  const el = $("#details");
  if (!el) return;
  $("#jump").innerHTML = a?.bars
    ? `<span>${icon("candles", 18)} ${escapeText(a.symbol)} · Chart</span><div class="periods intervals">${intervalButtons(true)}</div>`
    : "";
  if (!a) {
    el.innerHTML = "";
    return;
  }
  if (!a.bars) {
    el.innerHTML = `<section class="panel empty">${a.error ? "Kein Kurs verfügbar. Nächster Versuch beim stündlichen Abruf." : "Tageskurse werden geladen …"}</section>`;
    return;
  }
  const q = watchRow(a);
  const z = a.zone;
  const status = a.confirmed
    ? "Bestätigt"
    : a.pattern
      ? "Umkehrkerze"
      : a.inside
        ? "Zone berührt"
        : !z
          ? "Ohne Zone"
          : a.distance > 0
            ? "Über der Zone"
            : "Unter der Zone";
  const dayStatus = `<span class="pill ${a.confirmed ? "success" : a.inside ? "touch" : ""}">${status}</span>`;
  el.innerHTML = `<section class="panel chartcard">
      <div class="section"><div class="identity">${brands.has(a.symbol) ? companyMark(a) : badge(a)}<div><div class="section"><h2>${escapeText(a.symbol)}</h2>${starButton(a.symbol)}</div><small>${escapeText(a.name)} · ${dateLabel(a.day)}</small></div></div>
      <span class="pill ${q.gap === 0 ? "success" : ""}">${q.gap == null ? "Ohne Zone" : q.gap === 0 ? "In der Zone" : q.gap > 0 ? "Über der Zone" : "Unter der Zone"}</span></div>
      <div class="quotehead"><div class="current"><span id="last-price">${price(q.rate)}</span> <small>${a.currency}</small></div>
        <span class="${color(q.today)}">${pct(q.today)} <small>Heute</small></span>
        ${a.plan && data.sizing ? '<button id="risk-jump" title="Zur Tagesrechnung"></button>' : ""}</div>
      <small class="quote-source">${q.quote.asOf ? `Stand ${quoteStamp(q)} Uhr · Schluss am ${dateLabel(a.day)} · ${price(a.price)} ${a.currency}` : `Tagesschluss vom ${dateLabel(a.day, true)}`}</small>
      ${reaction(q)}
      <div class="section controls-chart">
        <div class="periods intervals" role="group" aria-label="Kerzenintervall">${intervalButtons()}</div>
        <div class="charttypes">${["candles", "line"].map((n, i) => `<button data-chart="${n}" aria-pressed="${Boolean(i) === line}" aria-label="${i ? "Linienchart" : "Kerzenchart"}">${icon(n, 17)}</button>`).join("")}</div>
      </div>
      <div class="range-row">
        ${
          timeframe === "1D"
            ? `<div class="periods" role="group" aria-label="Zeitraum">${[
                [22, "1M"],
                [64, "3M"],
                [126, "6M"],
                [252, "1J"],
              ]
                .map(([n, t]) => `<button data-days="${n}" aria-pressed="${n === days}">${t}</button>`)
                .join("")}</div>`
            : '<small id="bar-stamp">Schluss der letzten Kerze</small>'
        }
      </div>
      <div id="chart" tabindex="0" aria-label="${timeframe === "1D" ? "Tageskurse" : timeframe + "-Kurse"}, mit Pfeiltasten erkunden"></div>
      ${
        timeframe === "1D"
          ? ""
          : `<div class="section day-summary"><strong>Tagesanalyse · ${dateLabel(a.day)}</strong>${dayStatus}</div>
        <small class="daily-note">Zone, Signale und Risiko basieren auf dem Tageschart.</small>`
      }
      <div class="legend">${
        z
          ? `<span><i></i>${hint("Zone")} ${price(z.bottom)} – ${price(z.top)}</span>
        <span><i></i>${hint("POC")} ${price(z.poc)}</span>`
          : "Zu wenig Daten für ein Volumenprofil"
      }</div>
      <div class="facts"><span>${hint("VAL")} ${price(z?.val)}</span><span>${hint("ATR")} ${price(a.atr)}</span><span>${hint("Volumen")} ${price(a.ratio)}×</span></div>
      ${
        a.etf
          ? `<div class="related"><span>${escapeText(a.style)} · ${escapeText(a.sector)}</span>${sectorPhase(a)}
          ${a.symbol === a.etf ? `<button data-stocks="${escapeText(a.etf)}">Aktien anzeigen →</button>` : `<button data-etf="${escapeText(a.etf)}">Zum ETF ${escapeText(a.etf)} →</button>`}</div>`
          : ""
      }
      ${a.error || a.cached ? `<p class="notice">Gespeicherte Tagesanalyse vom ${dateLabel(a.day, true)}</p>` : ""}
      ${comparison(a)}
      </section>${risk(a)}`;
  bindCalculator(a);
  companyPanel(a);
  const elChart = $("#chart");
  observer = new ResizeObserver(() => drawSelected(elChart, a));
  observer.observe(elChart);
}

const INTRADAY_TTL = 15 * 60 * 1000;
const notice = (el, text) => {
  el.innerHTML = `<p class="notice">${text}</p>`;
};
function drawSelected(el, a) {
  if (!el.isConnected) return;
  if (timeframe === "1D") return drawChart(el, a, days, line);
  const key = `${a.symbol}|${timeframe}`;
  const entry = intradayCache[key];
  if (entry?.bars && Date.now() - entry.at < INTRADAY_TTL) {
    if (!entry.bars.length) {
      notice(el, entry.message);
      const retry = document.createElement("button");
      retry.textContent = "Erneut laden";
      retry.onclick = () => {
        delete intradayCache[key];
        detail();
      };
      el.append(retry);
      return;
    }
    const last = entry.bars.at(-1),
      close = last[4];
    $("#bar-stamp").textContent =
      `${timeframe} · Kerzenbeginn ${timeLabel(last[0])} · Schluss ${price(close)}`;
    return drawChart(
      el,
      { ...a, price: close, zone: null, bars: entry.bars, boxes: [], intraday: true },
      el.clientWidth < 450 ? 40 : 72,
      line,
    );
  }
  notice(el, "Kurse werden geladen …");
  if (entry?.loading) return;
  intradayCache[key] = { loading: true, at: Date.now() };
  const requested = timeframe;
  fetch(`/api/intraday/${encodeURIComponent(a.symbol)}?tf=${requested}`, { cache: "no-store" })
    .then((response) => {
      if (!response.ok) throw Error(String(response.status));
      return response.json();
    })
    .then((json) => {
      if (!json.bars?.length) throw Error("empty");
      intradayCache[key] = { bars: json.bars, at: Date.now() };
    })
    .catch((error) => {
      const message =
        error.message === "404"
          ? "Stundenchart fehlt auf dem Server. Bitte die Dashboard-Version prüfen."
          : "Keine Stundenkurse verfügbar. Prüfe die Verbindung oder lade erneut.";
      intradayCache[key] = { bars: [], message, at: Date.now() };
    })
    .finally(() => {
      if (active === a.symbol && timeframe === requested && $("#chart")) drawSelected($("#chart"), a);
    });
}

const euro = (n) => (n == null ? "–" : price(n) + " €");
const numberDE = (n) => n.toLocaleString("de-DE", { maximumFractionDigits: 6 });
function result(p, financing, barrier = null, currency = "") {
  const messages = {
    fx: "Der Wechselkurs fehlt. Es gibt keine Stückzahlschätzung.",
    stop: "Der Zertifikatspreis reicht nicht für den Abstand zum Stopp. Produkt und Knock-out-Schwelle prüfen.",
    budget: "Das Budget reicht für kein Zertifikat mit diesem Bezugsverhältnis.",
    barrier:
      "Knock-out auf oder über dem Stopp. Das Zertifikat kann schon vor dem geplanten Ausstieg verfallen.",
  };
  if (p.reason) return `<p class="notice">${messages[p.reason]}</p>`;
  return `<div class="metrics outcome">
      <span>${hint("Netto-CRV")}<strong class="${p.ok ? "up" : "below-min"}">${price(p.net)} : 1</strong></span>
      <span>Am Stopp<strong class="down">−${euro(p.loss_eur)}</strong></span>
      <span>Am Ziel<strong class="${color(p.reward_eur)}">${p.reward_eur > 0 ? "+" : ""}${euro(p.reward_eur)}</strong></span></div>
    ${!p.ok ? `<p class="notice">Netto-CRV unter ${numberDE(data.sizing.min_crv)} : 1</p>` : ""}
    <div class="levels"><span>Stopp<strong class="down">${price(p.stop)}</strong></span><span>Einstieg<strong>${price(p.entry)}</strong></span><span>Ziel · POC<strong class="up">${price(p.target)}</strong></span></div>
    <div class="bar" aria-label="Kursabstände im Basiswert vor Kosten"><i style="flex:${p.entry - p.stop}"></i><i style="flex:${p.target - p.entry}"></i></div>
    <div class="section gross"><span>${hint("CRV", "Brutto-CRV")} ${price(p.crv)} : 1</span> <span>${hint("Max. Einstieg", "CRV-Grenze")} ${price(p.maximum)}</span></div>
    <div class="fine">${hint("Long-Knock-out")} · ${p.quoted ? "Briefkurs" : "Modellpreis"} ${euro(p.unit_eur)}</div>
    <p class="assumptions">Hebel ${numberDE(+p.leverage.toFixed(2))}× · ${hint("Bezugsverhältnis")} ${numberDE(p.certificate_ratio)}${barrier == null ? "" : ` · KO ${numberDE(barrier)} ${currency}`}</p>
    <div class="metrics position">
      <span>${hint("Zertifikate")}<strong>${p.certificates} Stück</strong></span>
      <span>Einsatz${p.capped ? " (begrenzt)" : ""}<strong>${euro(p.stake_eur)}</strong></span>
      <span>${hint("Kosten")}<strong>${euro(p.costs_eur)}</strong></span></div>
    <p class="assumptions">Gebühren ${euro(p.fees_eur)} · Spread ${euro(p.costs_eur - p.fees_eur - (financing || 0))} · Finanzierung ${financing == null ? "offen" : euro(financing)}</p>
    ${p.leverage > data.sizing.leverage ? `<p class="notice">Der berechnete Hebel übersteigt ${numberDE(data.sizing.leverage)}×. Produktdaten prüfen.</p>` : ""}
    <p class="assumptions">${barrier == null ? "Knock-out-Schwelle ungeprüft." : "Schwelle unter dem Stopp."} Bei Kurslücken oder Knock-out ist ein Totalverlust möglich.</p>`;
}

function risk(a) {
  const p = a.plan,
    s = data.sizing;
  if (!s) return "";
  return `<section class="panel risk">
      <div class="section"><h3>${icon("scale", 20)}Chance &amp; Risiko</h3><span class="budget">Risikobudget <strong>${numberDE(s.risk_eur)} €</strong></span></div>
      ${
        p
          ? `<div class="planstate">${a.confirmed ? "Umkehr bestätigt" : hint("Modell", "Ohne Bestätigung")} · Tagesschluss ${dateLabel(a.day)} · ${a.currency}</div>
      <div id="estimate" aria-live="polite">${result(p, s.financing_eur)}</div>
      <details class="calculator"><summary>Produktdaten prüfen</summary>
        <p>Kein konkretes Wertpapier hinterlegt. Nutze die Daten desselben Long-Knock-outs ohne Währungssicherung bei finanzen.net ZERO. Der Briefkurs muss zum angezeigten Einstieg passen. Ohne Briefkurs gilt der Modellhebel ${numberDE(s.leverage)}×.</p>
        <form id="certificate">
          <label>Bezugsverhältnis<input name="ratio" type="number" step="any" min="0.000001" required value="${s.certificate_ratio}"></label>
          <label>Briefkurs in €<input name="ask_eur" type="number" step="any" min="0.000001" placeholder="Modellpreis"></label>
          <label>Knock-out in ${a.currency}<input name="barrier" type="number" min="0.000001" step="any" placeholder="Ungeprüft"></label>
          <label>Spread gesamt in %<input name="spread_pct" type="number" step="any" min="0" max="100" required value="${s.spread_pct}"></label>
          <label>Finanzierung in €<input name="financing_eur" type="number" step="any" min="0" value="${s.financing_eur ?? ""}" placeholder="Nicht eingerechnet"></label>
          <label>Gebühren gesamt in €<input name="fees_eur" type="number" step="any" min="0" placeholder="Automatisch"></label>
          <button type="submit">Berechnen</button>
          <button type="reset">Zum Modell</button>
        </form>
        <p id="calc-status" role="status">Die Eingaben gelten nur in dieser Ansicht.</p>
        <p>Gebührenannahme für Kauf und Verkauf zusammen ${euro(s.fees_eur)}${s.free_from_units ? `, ab ${s.free_from_units} Stück 0 €` : ""}. Aktuelle Kosten beim Broker prüfen und ggf. eintragen.</p>
      </details>`
          : `<p class="empty">${a.zone && a.zone.poc <= a.price ? "Das Ziel (POC) liegt nicht über dem Kurs. Keine Long-Position berechenbar." : "Kein gültiger Abstand zwischen Stopp, Einstieg und Ziel."}</p>`
      }
      <p class="account">Konto ${numberDE(s.capital_eur)} € · Risiko ${price((100 * s.risk_eur) / s.capital_eur)} % · bis ${numberDE(s.max_position_eur)} € Einsatz</p>
    </section>`;
}

function bindCalculator(asset) {
  const form = $("#certificate");
  if (!form) return;
  const status = $("#calc-status"),
    output = $("#estimate"),
    initial = output.innerHTML;
  const jump = $("#risk-jump");
  jump.onclick = () => $(".risk").scrollIntoView({ block: "start" });
  function showRatio(plan) {
    jump.textContent = plan?.net == null ? "Zum Rechner ↓" : `Netto-CRV\n${price(plan.net)} : 1 ↓`;
  }
  showRatio(asset.plan);
  let revision = 0;
  form.onreset = () => {
    revision++;
    output.classList.remove("pending");
    showRatio(asset.plan);
    output.innerHTML = initial;
    status.textContent = "Modellwerte wiederhergestellt.";
  };
  form.oninput = () => {
    revision++;
    status.textContent = "Eingaben geändert. Bitte neu berechnen.";
    showRatio(null);
    output.classList.add("pending");
  };
  form.onsubmit = async (e) => {
    e.preventDefault();
    const request = ++revision;
    const values = Object.fromEntries(
      [...new FormData(form)].map(([k, v]) => [k, v === "" ? null : Number(v)]),
    );
    showRatio(null);
    status.textContent = "Berechne …";
    try {
      const response = await fetch("/api/certificate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ symbol: asset.symbol, ...values }),
      });
      const plan = await response.json();
      if (request !== revision) return;
      output.classList.remove("pending");
      if (!response.ok) {
        status.textContent = typeof plan.detail === "string" ? plan.detail : "Bitte Produktdaten prüfen.";
        output.textContent = status.textContent;
        return;
      }
      if (["entry", "stop", "target"].some((key) => plan[key] !== asset.plan[key])) {
        output.textContent = status.textContent = "Kursdaten geändert. Bitte Ansicht aktualisieren.";
        return;
      }
      showRatio(plan);
      output.innerHTML = result(plan, values.financing_eur, values.barrier, asset.currency);
      status.textContent = plan.reason
        ? output.textContent
        : "Rechnung oben aktualisiert. Keine Speicherung.";
    } catch {
      if (request === revision) status.textContent = "Berechnung fehlgeschlagen. Verbindung prüfen.";
    }
  };
}

function sectorsView() {
  const etfs = list(0).filter((a) => !styleFilter || a.style === styleFilter);
  $("#view").innerHTML = `${styleTabs()}
    <div id="rotation-board"></div>
    <h2>Heatmap · 3 Monate</h2>
    <p class="intro">Kursänderung der Sektor-ETFs. Zwischen −1 % und +1 % gilt der Verlauf als seitwärts.</p>
    <div class="heat">${etfs
      .sort((a, b) => (b.performance ?? -Infinity) - (a.performance ?? -Infinity))
      .map((a) => {
        const n = a.performance,
          flat = Math.abs(n) <= 1;
        const description =
          n == null
            ? "Es fehlen Kursdaten."
            : flat
              ? "Der Sektor läuft seitwärts."
              : n > 0
                ? "Der Sektor steigt."
                : "Der Sektor fällt.";
        return `<button class="panel tile" data-open="${escapeText(a.symbol)}" style="--wash:${flat ? "#8797ad" : n > 0 ? "var(--green)" : "var(--down)"};--amount:${flat ? 9 : Math.min(33, 10 + Math.abs(n) * 1.6)}%">
          <span class="section"><strong>${escapeText(a.name)}</strong><small>${escapeText(a.symbol)}</small></span>
          <span class="change ${flat ? "" : color(n)}">${pct(n)}</span>${description}<div class="rotation">${rotationCaption(data.rotation?.[a.symbol])}</div><small class="tile-style">${escapeText(a.style)}</small></button>`;
      })
      .join("")}</div>`;
  rotationBoard(etfs, data.rotation ?? {});
}

let savingChannel = false;
function alertsView() {
  function toggle(key, name) {
    const mobile = key.startsWith("push_");
    const available = mobile ? data.devices > 0 : data.telegram;
    const on = available && data.channels?.[key];
    return `<button role="switch" aria-label="${name}" aria-checked="${!!on}" data-channel="${key}" ${available ? "" : "disabled"}></button>`;
  }
  const row = (title, key) =>
    `<span>${title}</span>${toggle("push_" + key, "Push · " + title)}${toggle("telegram_" + key, "Telegram · " + title)}`;
  $("#view").innerHTML = `<div class="signal-bar">
      <select id="kind" aria-label="Signaltyp"><option value="">Alle Signale</option><option value="confirmed">Bestätigt</option><option value="zone">Zone erreicht</option></select>
      <select id="review" aria-label="Bearbeitungsstatus"><option value="">Alle aktiven</option><option value="stars">★ Favoriten</option>
      ${Object.entries(reviewLabels)
        .map(([key, label]) => `<option value="${key}">${label}</option>`)
        .join("")}</select></div>
      <details class="panel log" id="signal-settings" ${settingsOpen ? "open" : ""}>
      <summary>Einstellungen für Mitteilungen</summary>
      <p>Die Auswahl gilt für die gesamte NAS. Pro Scan erhältst du je Kanal eine Sammelmeldung. Einzelmeldungen für bestätigte Favoriten kannst du über die Glocke aktivieren.</p>
      <div class="channels" role="group" aria-label="Benachrichtigungen">
        <strong>Signal</strong><strong>Push</strong><strong>Telegram</strong>
        ${row("Zone erreicht", "zone")}${row("Umkehr bestätigt", "confirmed")}
        ${row("ETFs einbeziehen", "etf")}
        <span>Morgenbericht</span><span>–</span>${toggle("morning", "Telegram · Morgenbericht")}
        <span>Sonntagsbericht</span><span>–</span>${toggle("weekly", "Telegram · Sonntagsbericht")}
      </div>
      <small id="save-status" role="status"></small>
      <p>${data.devices ? "Registrierte Push-Geräte · " + data.devices + "." : "Push über die Glocke auf dem iPhone einrichten."} ${data.telegram ? "Telegram für NAS-Updates bleibt unabhängig." : "Telegram ist auf der NAS nicht eingerichtet."}</p>
      </details><div id="signal-list"></div>`;
  setupSignals();
  $(".channels").onclick = async (e) => {
    const button = e.target.closest("[data-channel]");
    if (!button || savingChannel || button.disabled) return;
    savingChannel = true;
    const name = button.dataset.channel;
    const active = button.getAttribute("aria-checked") !== "true";
    const status = $("#save-status");
    status.textContent = "Speichert …";
    try {
      const result = await fetch("/api/notifications", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, active }),
      });
      if (!result.ok) throw Error();
      data.channels = await result.json();
      document
        .querySelectorAll("[data-channel]:enabled")
        .forEach((b) => b.setAttribute("aria-checked", data.channels[b.dataset.channel]));
      status.textContent = "Auf der NAS gespeichert";
    } catch {
      status.textContent = "Speichern fehlgeschlagen. Bitte erneut versuchen.";
    } finally {
      savingChannel = false;
    }
  };
}

function render() {
  if (!data) return;
  observer?.disconnect();
  matchColumns.disconnect();
  const page = route();
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", a.hash === "#" + page));
  $("h1").textContent = {
    uebersicht: "Marktübersicht",
    sektoren: "Sektorrotation",
    alarme: "Signale",
    tagebuch: "Trading-Journal",
  }[page];
  $("#new-trade").hidden = page !== "tagebuch";
  $("#stamp").hidden = page === "tagebuch";
  document.title = "Marktradar · " + $("h1").textContent;
  const lastDay = (currency) =>
    data.assets
      .filter((a) => a.currency === currency && a.day)
      .map((a) => a.day)
      .sort()
      .at(-1);
  const us = lastDay("USD"),
    de = lastDay("EUR");
  const stamp =
    us && de && us !== de
      ? `USA · ${dateLabel(us)}  /  Xetra · ${dateLabel(de)}`
      : us || de
        ? "Tagesanalyse · " + dateLabel(us || de, true)
        : "Keine Tageskurse";
  const errors = data.assets.filter((a) => a.error).length;
  $("#stamp").innerHTML =
    `<i class="${data.busy || errors || data.failed ? "waiting" : ""}"></i>${data.busy ? "Kurse werden geladen …" : stamp}`;
  $("#foot").textContent = data.updated
    ? "Letzter Abruf um " +
      new Date(data.updated).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }) +
      " Uhr"
    : "";
  if (data.version) $("#foot").textContent += " · Version " + data.version;
  $("#warning").textContent = data.failed
    ? "Scan fehlgeschlagen. Speicher und Konfiguration prüfen."
    : errors
      ? errors + " Werte konnten nicht aktualisiert werden."
      : "";
  if (page === "uebersicht") overview();
  else if (page === "sektoren") sectorsView();
  else if (page === "tagebuch") {
    refreshJournal();
  } else alertsView();
}
function reset() {
  sectorFilter = "";
  styleFilter = "";
  search = "";
  filter = "all";
  sort = "";
}
document.addEventListener("click", (e) => {
  if (e.target.closest(".signal-banner")) {
    signalFilter = "";
    reviewFilter = "new";
  }
  const button = e.target.closest("button");
  if (!button) return;
  const d = button.dataset;
  if (d.star) return toggleFavorite(button, d.star);
  if (d.style !== undefined) {
    styleFilter = d.style;
    sectorFilter = "";
    if (route() === "sektoren") sectorsView();
    else {
      $("#sector").value = "";
      syncStyleTabs();
      rows();
    }
  }
  if (d.stocks || d.etf) {
    reset();
    group = d.stocks ? 1 : 0;
    sectorFilter = d.stocks || "";
    active = d.etf;
    overview();
    if (matchMedia("(max-width: 1000px)").matches) $(".table").scrollIntoView();
  }
  if (d.group !== undefined) {
    group = d.group === "stars" ? "stars" : Number(d.group);
    reset();
    overview();
  }
  if (d.pick) {
    reset();
    group = 1;
    active = d.pick;
    overview();
    const mobile = matchMedia("(max-width: 1000px)").matches;
    $(mobile ? "#details" : '.asset[aria-pressed="true"]')?.scrollIntoView({
      block: mobile ? "start" : "nearest",
    });
  }
  if (d.symbol) {
    active = d.symbol;
    document
      .querySelectorAll(".asset")
      .forEach((b) => b.setAttribute("aria-pressed", b.dataset.symbol === active));
    detail();
    if (matchMedia("(max-width: 1000px)").matches) $("#details").scrollIntoView({ block: "start" });
  }
  if (d.open) {
    reset();
    active = d.open;
    group = list(1).some((a) => a.symbol === active) ? 1 : 0;
    location.hash = "uebersicht";
    window.scrollTo(0, 0);
  }
  if (d.sort) {
    direction = sort === d.sort ? -direction : ["symbol", "gap"].includes(d.sort) ? 1 : -1;
    sort = d.sort;
    rows();
  }
  if (d.days) {
    days = +d.days;
    detail();
  }
  if (d.chart) {
    line = d.chart === "line";
    detail();
  }
  if (d.tf) {
    const jump = button.closest("#jump");
    timeframe = d.tf;
    detail();
    if (jump) $("#details").scrollIntoView({ block: "start" });
    document.querySelector(`#details [data-tf="${timeframe}"]`)?.focus({ preventScroll: true });
  }
  if (button.id === "find" || button.id === "filters") {
    $(".controls").hidden = false;
    $(button.id === "find" ? "#query" : "#sector").focus();
  }
  if (button.id === "reset") {
    reset();
    overview();
  }
});
document
  .querySelectorAll("[data-icon]")
  .forEach((b) => b.insertAdjacentHTML("afterbegin", icon(b.dataset.icon)));
$("dl").innerHTML = Object.entries(terms)
  .map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`)
  .join("");
$("#help").onclick = () => $("#glossary").showModal();
$("#close").onclick = () => $("#glossary").close();
function showTip(e) {
  const target = e.target.closest("[data-tip]");
  const tip = $("#tip");
  tip.hidden = !target;
  if (!target) return;
  tip.textContent = target.dataset.tip;
  const r = target.getBoundingClientRect();
  tip.style.left =
    Math.max(10, Math.min(innerWidth - tip.offsetWidth - 10, r.left + r.width / 2 - tip.offsetWidth / 2)) +
    "px";
  tip.style.top = (r.top > tip.offsetHeight + 12 ? r.top - tip.offsetHeight - 8 : r.bottom + 8) + "px";
}
for (const type of ["focusin", "pointerover", "click"]) document.addEventListener(type, showTip);
for (const type of ["scroll", "focusout", "pointerout", "keydown"])
  document.addEventListener(
    type,
    () => {
      $("#tip").hidden = true;
    },
    true,
  );
window.addEventListener("hashchange", () => {
  render();
  if (active && matchMedia("(max-width: 1000px)").matches && route() === "uebersicht")
    $("#details")?.scrollIntoView();
});
let refreshTimer;
let loading = false;
function scheduleLoad(delay) {
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(load, delay);
}
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) load();
});
async function load() {
  if (loading) return;
  loading = true;
  const revision = favoriteRevision;
  try {
    const response = await fetch("/api/dashboard", { cache: "no-store" });
    if (!response.ok) throw Error();
    const next = await response.json();
    if (
      savingFavorites ||
      revision !== favoriteRevision ||
      savingReview ||
      savingChannel ||
      $(".calculator[open], dialog[open]")
    )
      return scheduleLoad(5000);
    const uiVersion = $('meta[name="ui-version"]')?.content;
    if (uiVersion && next.ui_version && next.ui_version !== uiVersion) {
      location.reload();
      return;
    }
    next.favorites ??= [];
    let importFailed = false;
    try {
      await migrateFavorites(next);
    } catch {
      importFailed = true;
    }
    if (savingFavorites || revision !== favoriteRevision) return scheduleLoad(5000);
    // Link aus einer Benachrichtigung öffnet direkt die Detailansicht des Symbols.
    const deepLink = new URLSearchParams(location.search).get("symbol");
    const linked = !data && deepLink && next.assets.find((a) => a.symbol === deepLink);
    if (linked) {
      active = linked.symbol;
      group = Number(linked.groups.includes(groups[1]));
    }
    if (
      disconnected ||
      !data ||
      JSON.stringify(next.favorites) !== JSON.stringify(data.favorites) ||
      next.quoting !== data.quoting ||
      next.assets.some(
        (a, i) =>
          a.quote?.asOf !== data.assets[i]?.quote?.asOf || a.quote?.change !== data.assets[i]?.quote?.change,
      ) ||
      next.devices !== data.devices ||
      JSON.stringify(next.events) !== JSON.stringify(data.events) ||
      JSON.stringify(next.channels) !== JSON.stringify(data.channels) ||
      next.updated !== data.updated ||
      next.busy ||
      data.busy ||
      next.failed !== data.failed
    ) {
      const scrollTop = $(".scroll")?.scrollTop;
      const focus = document.activeElement;
      const controlsOpen = $(".controls")?.hidden === false;
      disconnected = false;
      data = next;
      render();
      if (linked) $("#details")?.scrollIntoView({ block: "start" });
      if (controlsOpen && $(".controls")) $(".controls").hidden = false;
      if (scrollTop && $(".scroll")) $(".scroll").scrollTop = scrollTop;
      if (focus.matches("#filter,#sector,#query,#kind")) {
        const field = document.getElementById(focus.id);
        field.value = focus.value;
        field.focus({ preventScroll: true });
        if (focus.id === "query") field.setSelectionRange(focus.selectionStart, focus.selectionEnd);
        if (focus.id === "kind") field.onchange();
      }
    } else if (route() === "tagebuch") refreshJournal();
    if (importFailed) {
      $("#warning").textContent =
        "Lokale Favoriten konnten noch nicht übernommen werden. Neuer Versuch beim nächsten Abruf.";
      disconnected = true;
    }
  } catch {
    $("#warning").textContent = "Verbindung unterbrochen. Der Abruf wird automatisch wiederholt.";
    disconnected = true;
  } finally {
    loading = false;
  }
  scheduleLoad(data?.busy ? 2000 : data?.quoting ? 10000 : 60000);
}
load();
