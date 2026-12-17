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
        ? "Nach Investitionen blieb Geld übrig."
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

function companyTable(info, asset) {
  const { current, previous, currency, stale } = info;
  const labels = {
    revenue: info.operating ? "Operativer Umsatz" : "Umsatz",
    profit: "Jahresergebnis",
    fcf: "Freier Cashflow",
    netDebt: "Nettoschulden",
    equity: "Eigenkapital",
  };
  const amount = (n) => (n == null ? "–" : (n / 1e6).toLocaleString("de-DE", { maximumFractionDigits: 1 }));
  const note =
    asset.etf === "XLF"
      ? "Bei Finanzwerten zählt auch die Kapitalausstattung. Eigenkapital allein sagt wenig über die Risiken aus."
      : (asset.etf === "XLRE"
          ? "Bei Immobilienwerten können Abschreibungen den Gewinn stark beeinflussen. "
          : "Freier Cashflow ist der Geldüberschuss aus dem laufenden Geschäft nach Investitionen. ") +
        "Nettoschulden sind Finanzschulden abzüglich liquider Mittel.";
  return `<small>Jahresabschluss · ${dateLabel(current.day, true)} · Yahoo Finance</small>
    ${stale ? '<p class="notice">Der Abschluss ist über 18 Monate alt.</p>' : ""}
    <p>${companySummary(info)}</p>
    <table><thead><tr><th>In Mio. ${currency ? escapeText(currency) : "(Währung offen)"}</th>
      <th>${current.day.slice(0, 4)}</th><th>${previous?.day.slice(0, 4) ?? "Vorjahr"}</th></tr></thead>
    <tbody>${Object.keys(labels)
      .filter((k) => k in current)
      .map(
        (k) =>
          `<tr><th>${labels[k]}</th><td>${amount(current[k])}</td><td>${amount(previous?.[k])}</td></tr>`,
      )
      .join("")}</tbody></table>
    <small>${note} Ein Strich bedeutet, dass der Wert fehlt.</small>`;
}

let openCompany;
function companyPanel(asset) {
  if (!asset.groups.includes(groups[1])) return;
  const panel = document.createElement("details");
  panel.className = "panel company";
  panel.innerHTML = '<summary>Unternehmenszahlen</summary><div role="status"></div>';
  const content = panel.querySelector("div");
  async function loadFigures() {
    content.textContent = "Jahresabschluss wird geladen …";
    try {
      const response = await fetch("/api/company/" + encodeURIComponent(asset.symbol));
      if (!response.ok) throw Error();
      content.innerHTML = companyTable(await response.json(), asset);
    } catch {
      content.innerHTML = "Keine Jahreszahlen verfügbar. <button>Erneut versuchen</button>";
      content.querySelector("button").onclick = loadFigures;
    }
  }
  panel.ontoggle = () => {
    if (!panel.isConnected) return;
    openCompany = panel.open ? asset.symbol : null;
    if (panel.open && !content.childNodes.length) loadFigures();
  };
  $(".chartcard").after(panel);
  panel.open = openCompany === asset.symbol;
}
if (typeof module !== "undefined") module.exports = { companySummary };
