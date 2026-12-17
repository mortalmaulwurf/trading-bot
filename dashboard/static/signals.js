"use strict";

const reviewLabels = { new: "Neu", watch: "Beobachten", done: "Geprüft", archive: "Archiviert" };
let signalFilter = "",
  reviewFilter = "",
  settingsOpen = false,
  savingReview = false;

function signalCounts(events, stars) {
  return {
    confirmed: events.filter((e) => e.kind === "confirmed").length,
    zone: events.filter((e) => e.kind === "zone").length,
    stars: events.filter((e) => stars.includes(e.symbol)).length,
  };
}

function signalBanner() {
  const fresh = data.events.filter((e) => e.state === "new");
  if (!fresh.length) return "";
  const { confirmed, zone } = signalCounts(fresh, []);
  return `<a class="signal-banner" href="#alarme">
    ${icon("bell", 18)}<strong>${fresh.length === 1 ? "1 neues Signal" : fresh.length + " neue Signale"}</strong>
    <span>${confirmed} bestätigt · ${zone} ${zone === 1 ? "Zonenkontakt" : "Zonenkontakte"}</span><b>Ansehen →</b></a>`;
}

function signalCard(e, asset, stars) {
  const [title, close, volume] = e.text.split("\n");
  const isConfirmed = e.kind === "confirmed";
  const marked = stars.includes(e.symbol);
  const current = asset.day === e.day && !asset.error && !asset.cached;
  const phase = data.rotation?.[asset.etf]?.phase;
  const facts = [];
  if (current && asset.trend != null) facts.push(asset.trend ? "Trend erfüllt" : "Trend nicht erfüllt");
  if (current && phase) facts.push("Sektor " + phase);
  if (current && isConfirmed && asset.plan?.crv != null)
    facts.push("CRV brutto " + price(asset.plan.crv) + " : 1");
  const reason = isConfirmed ? title.split(" · ").at(-1) : "Zone erreicht";
  return `<article class="signal-card" data-index="${data.events.indexOf(e)}">
    <div>
      <div class="signal-title">
        <button data-mark="${escapeText(e.symbol)}" aria-pressed="${marked}" aria-label="Favorit ${escapeText(e.symbol)}">${marked ? "★" : "☆"}</button>
        <strong>${escapeText(e.symbol)}</strong><span>${escapeText(asset.name)}</span>
        ${e.state === "new" ? "<small>Neu</small>" : ""}
      </div>
      <div class="${isConfirmed ? "up" : "zone-label"}">${escapeText(reason)}</div>
      <small>${escapeText(close?.split(" · ").slice(1).join(" · ") || "")} · ${escapeText(volume || "")}</small>
      ${facts.length ? `<small>${escapeText(facts.join(" · "))}</small>` : ""}
    </div>
    <div class="signal-actions">
      <button data-open="${escapeText(e.symbol)}">Chart öffnen →</button>
      <select aria-label="Status für ${escapeText(e.symbol)}">${e.state === "history" ? '<option value="history" disabled selected>Historisch</option>' : ""}${Object.entries(
        reviewLabels,
      )
        .map(([v, name]) => `<option value="${v}" ${v === e.state ? "selected" : ""}>${name}</option>`)
        .join("")}</select>
    </div>
  </article>`;
}

function signalList() {
  const root = $("#signal-list");
  const stars = readBook().stars;
  const assets = new Map(data.assets.map((a) => [a.symbol, a]));
  const days = new Map();
  for (const e of data.events) {
    if (!assets.has(e.symbol)) continue;
    if (signalFilter && e.kind !== signalFilter) continue;
    if (reviewFilter === "stars" && !stars.includes(e.symbol)) continue;
    if (reviewFilter && reviewFilter !== "stars" && e.state !== reviewFilter) continue;
    if (e.state === "archive" && reviewFilter !== "archive") continue;
    if (!days.has(e.day)) days.set(e.day, []);
    days.get(e.day).push(e);
  }
  const expanded = new Set([...root.querySelectorAll("details[open]")].map((d) => d.dataset.section));
  const firstRender = !root.querySelector("details");
  root.innerHTML =
    [...days]
      .map(([day, items], i) => {
        const groups = { confirmed: [], zone: [], etf: [] };
        for (const e of items) {
          const asset = assets.get(e.symbol);
          const key = asset.groups.includes("Sector Universe") ? e.kind : "etf";
          groups[key].push(signalCard(e, asset, stars));
        }
        const totals = signalCounts(items, stars);
        return `<details class="panel signal-day" data-section="${day}" ${(firstRender && !i) || expanded.has(day) ? "open" : ""}>
      <summary>${dateLabel(day, true)} · ${items.length === 1 ? "1 Signal" : items.length + " Signale"}</summary>
      <div class="signal-totals"><span><strong>${totals.confirmed}</strong> Bestätigt</span>
      <span><strong>${totals.zone}</strong> Zone erreicht</span>
      <span><strong>${totals.stars}</strong> Favoriten</span></div>
      ${groups.confirmed.length ? "<h3>Umkehr bestätigt</h3>" + groups.confirmed.join("") : ""}
      ${groups.zone.length ? "<h3>Zone erreicht</h3>" + groups.zone.join("") : ""}
      ${
        groups.etf.length
          ? `<details class="fund-signals" data-section="fund-${day}" ${expanded.has("fund-" + day) ? "open" : ""}>
      <summary>ETFs und Benchmark · ${groups.etf.length}</summary>${groups.etf.join("")}</details>`
          : ""
      }
    </details>`;
      })
      .join("") || '<p class="panel empty">Keine Signale in dieser Auswahl.</p>';
}

function setupSignals() {
  const root = $("#signal-list");
  $("#kind").value = signalFilter;
  $("#review").value = reviewFilter;
  $("#kind").onchange = (e) => {
    signalFilter = e.target.value;
    root.replaceChildren();
    signalList();
  };
  $("#review").onchange = (e) => {
    reviewFilter = e.target.value;
    root.replaceChildren();
    signalList();
  };
  $("#signal-settings").ontoggle = (e) => {
    if (e.target.isConnected) settingsOpen = e.target.open;
  };
  root.onclick = (e) => {
    const button = e.target.closest("[data-mark]");
    if (!button) return;
    const book = readBook(),
      symbol = button.dataset.mark;
    book.stars = book.stars.includes(symbol)
      ? book.stars.filter((s) => s !== symbol)
      : [...book.stars, symbol];
    if (saveBook(book)) signalList();
  };
  root.onchange = async (e) => {
    const field = e.target;
    const item = data.events[field.closest("article").dataset.index];
    const { symbol, day, kind } = item;
    const state = field.value;
    if (savingReview) {
      field.value = item.state;
      return;
    }
    field.disabled = true;
    savingReview = true;
    try {
      const result = await fetch("/api/review", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ symbol, day, kind, state }),
      });
      if (!result.ok) throw Error();
      item.state = state;
      if (root.isConnected) signalList();
    } catch {
      field.disabled = false;
      field.value = item.state;
      $("#warning").textContent = "Status nicht gespeichert. Bitte erneut versuchen.";
    } finally {
      savingReview = false;
    }
  };
  signalList();
}

if (typeof module !== "undefined") module.exports = { signalCounts };
