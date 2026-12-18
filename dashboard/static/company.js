"use strict";

function companySummary({ current: c, previous: p }) {
  const notes = [];
  if (c.profit != null) {
    if (c.profit < 0) notes.push("Das Unternehmen schrieb Verlust.");
    else if (!c.profit) notes.push("Das Ergebnis war ausgeglichen.");
    else if (p?.profit == null) notes.push("Das Unternehmen erzielte Gewinn.");
    else if (p.profit < 0) notes.push("Auf einen Verlust folgte ein Gewinn.");
    else if (c.profit === p.profit) notes.push("Der Gewinn blieb unverändert.");
    else notes.push(c.profit > p.profit ? "Der Gewinn stieg." : "Der Gewinn sank.");
  }
  if (c.fcf != null)
    notes.push(
      c.fcf > 0
        ? p?.fcf > c.fcf
          ? "Der freie Cashflow sank, blieb aber positiv."
          : "Nach Investitionen blieb Geld übrig."
        : c.fcf < 0
          ? "Der laufende Betrieb deckte die Investitionen nicht vollständig."
          : "Der freie Cashflow war null.",
    );
  if (c.netDebt < 0) notes.push("Die liquiden Mittel überstiegen die Finanzschulden.");
  else if (c.netDebt != null && p?.netDebt != null && c.netDebt !== p.netDebt)
    notes.push(c.netDebt > p.netDebt ? "Die Nettoschulden stiegen." : "Die Nettoschulden sanken.");
  if (c.equity != null && p?.equity != null && c.equity !== p.equity)
    notes.push(c.equity > p.equity ? "Das Eigenkapital stieg." : "Das Eigenkapital sank.");
  return notes.join(" ") || "Für eine Einordnung fehlen Kennzahlen.";
}

const brands = new Set(
  "AAPL MSFT NVDA AVGO SAP.DE GOOGL META NFLX AMZN TSLA MCD MBG.DE V CAT GE SIE.DE WMT KO".split(" "),
);

function companyMark(asset) {
  const symbol = asset.symbol;
  const mark = brands.has(symbol)
    ? `<svg width="24" height="24" fill="currentColor"><use href="/brands.svg#${symbol}"/></svg>`
    : escapeText(symbol.split(".")[0].slice(0, 5));
  return `<span aria-hidden="true" class="company-mark">${mark}</span>`;
}

const millions = (n) => (n == null ? "–" : (n / 1e6).toLocaleString("de-DE", { maximumFractionDigits: 1 }));

function yearChange(current, prior, debt = false) {
  if (current == null || prior == null) return null;
  const diff = current - prior;
  if (!diff) return { text: "±0", tone: "" };
  // Verlust, Nulllinie oder Wechsel des Vorzeichens: Differenz in Berichtseinheiten.
  const relative = prior > 0 && current >= 0;
  const amount = relative
    ? ((100 * Math.abs(diff)) / prior).toLocaleString("de-DE", { maximumFractionDigits: 2 })
    : millions(Math.abs(diff));
  const sign = diff > 0 ? "+" : "−";
  return {
    text: sign + (amount === "0" ? (relative ? "<0,01" : "<0,1") : amount) + (relative ? " %" : " Mio."),
    tone: (debt ? diff < 0 : diff > 0) ? "up" : "down",
  };
}

function companyFigures(info, asset) {
  const { current, previous, currency, stale } = info;
  const cash = current.netDebt < 0 && (previous?.netDebt == null || previous.netDebt <= 0);
  const labels = {
    revenue: info.operating ? "Operativer Umsatz" : "Umsatz",
    profit: "Jahresergebnis",
    fcf: "Freier Cashflow",
    netDebt: cash ? "Netto-Liquidität" : "Nettoschulden",
    equity: "Eigenkapital",
  };
  const cards = Object.keys(labels)
    .filter((k) => k in current)
    .map((k) => {
      const value = (n) => (cash && k === "netDebt" && n != null ? -n : n);
      const now = value(current[k]),
        prior = value(previous?.[k]);
      const change = yearChange(now, prior, k === "netDebt" && !cash);
      return `<div class="figure">
      ${hint(labels[k])}
      <div><strong>${millions(now)}</strong>${change ? `<b class="${change.tone}">${change.text}</b>` : ""}</div>
      <small>${prior == null ? "Kein Vorjahreswert" : escapeText(previous.day.slice(0, 4)) + " · " + millions(prior)}</small>
    </div>`;
    })
    .join("");
  const note =
    asset.etf === "XLF"
      ? "Das Eigenkapital allein sagt wenig über die Risiken aus."
      : asset.etf === "XLRE"
        ? "Abschreibungen können den Gewinn stark beeinflussen."
        : "";
  return `<small>Jahresabschluss · ${dateLabel(current.day, true)} · Mio. ${currency ? escapeText(currency) : "(Währung offen)"}</small>
    ${stale ? '<p class="notice">Der Abschluss ist über 18 Monate alt.</p>' : ""}
    <div class="figures">${cards}</div>
    <p>${companySummary(info)} ${note}</p>
    <small>Quelle · Yahoo Finance${previous ? " · Änderung zum Vorjahr" : ""}</small>`;
}

let companyTimer;
function companyPanel(asset) {
  clearTimeout(companyTimer);
  if (!asset.groups.includes(groups[1])) return;
  const panel = document.createElement("section");
  panel.className = "panel company";
  panel.innerHTML = `<div class="identity">${companyMark(asset)}<div><h3>Unternehmenszahlen</h3>
    <small>${escapeText(asset.name)} · ${escapeText(asset.symbol)}</small></div></div>
    <div role="status">Jahresabschluss wird geladen …</div>`;
  const content = panel.querySelector('[role="status"]');
  async function loadFigures() {
    if (!panel.isConnected) return;
    content.textContent = "Jahresabschluss wird geladen …";
    try {
      const response = await fetch("/api/company/" + encodeURIComponent(asset.symbol));
      if (!response.ok) throw Error();
      content.innerHTML = companyFigures(await response.json(), asset);
    } catch {
      content.innerHTML = "Keine Jahreszahlen verfügbar. <button>Erneut versuchen</button>";
      content.querySelector("button").onclick = loadFigures;
    }
  }
  $("#details").append(panel);
  // Beim schnellen Durchblättern nur den zuletzt gewählten Titel laden.
  companyTimer = setTimeout(loadFigures, 300);
}
if (typeof module !== "undefined") module.exports = { companySummary, yearChange };
