"use strict";

let journalRequest = 0;
let writingJournal = false;

async function refreshJournal() {
  if (writingJournal || $("#trade-editor[open]")) return;
  const request = ++journalRequest;
  if (!$(".journal")) {
    $("#new-trade").disabled = true;
    $("#view").innerHTML = '<p class="empty">Journal wird geladen …</p>';
  }
  try {
    const response = await fetch("/api/journal", { cache: "no-store" });
    if (!response.ok) throw Error();
    const book = await response.json();
    if (request !== journalRequest || route() !== "tagebuch" || $("#trade-editor[open]")) return;
    if ($(".journal")?.dataset.revision !== String(book.revision)) journal(book);
    if ($("#warning").textContent.startsWith("Journal nicht erreichbar")) $("#warning").textContent = "";
  } catch {
    if (request !== journalRequest || route() !== "tagebuch") return;
    $("#warning").textContent = "Journal nicht erreichbar. Bitte Verbindung zur NAS prüfen.";
    if (!$(".journal")) {
      $("#view").innerHTML = '<button class="trade-primary">Erneut versuchen</button>';
      $("#view button").onclick = refreshJournal;
    }
  }
}

async function saveJournal(book, trades, action = "save") {
  if (writingJournal) return;
  writingJournal = true;
  journalRequest++;
  const editor = $("#trade-editor");
  try {
    const response = await fetch("/api/journal", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ revision: book.revision, trades, action }),
    });
    if (response.status === 409) {
      alert(
        "Das Journal wurde inzwischen auf einem anderen Gerät geändert. Deine Änderung wurde nicht gespeichert. Bitte den aktuellen Stand prüfen und erneut bearbeiten.",
      );
      editor?.close();
      return;
    }
    if (!response.ok) throw Error();
    const saved = await response.json();
    editor?.close();
    if (action === "migrate") {
      try {
        localStorage.setItem("marktradar.journalImported", "1");
      } catch {}
    }
    if (route() === "tagebuch") journal(saved);
    return true;
  } catch {
    alert("Speichern auf der NAS nicht bestätigt. Bitte Verbindung und Eingaben prüfen.");
  } finally {
    writingJournal = false;
    if (
      route() === "tagebuch" &&
      !$("#trade-editor[open]") &&
      $(".journal")?.dataset.revision === String(book.revision)
    )
      refreshJournal();
  }
}

function backups(book) {
  const local = localBook().trades;
  if (local?.length && localStorage.getItem("marktradar.journalImported") !== "1") {
    const transfer = $("#transfer");
    transfer.hidden = false;
    transfer.textContent = local.length + " lokale Trades übernehmen";
    transfer.onclick = async () => {
      if (
        !confirm(
          "Bisherige Trades samt Notizen mit allen Nutzern dieser NAS-Ansicht teilen? Identische Einträge werden nur einmal übernommen.",
        )
      )
        return;
      await saveJournal(book, local, "migrate");
    };
  }
  $("#backup").onclick = () => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(
      new Blob([JSON.stringify({ stars: data.favorites, trades: book.trades })], {
        type: "application/json",
      }),
    );
    link.download = "marktradar.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  $("#restore").onclick = () => $("#file").click();
  $("#file").onchange = async (e) => {
    try {
      const file = e.target.files[0];
      e.target.value = "";
      if (!file || file.size > 5000000) throw Error();
      const saved = JSON.parse(await file.text());
      const validSymbol = (s) => data.assets.some((a) => a.symbol === s);
      const positive = (n) => Number.isFinite(n) && n >= 0;
      if (
        !saved.stars.every(validSymbol) ||
        !saved.trades.every(
          (t) =>
            validSymbol(t.symbol) &&
            Object.keys(t).every((key) =>
              ["symbol", "note", "entry", "exit", "cost", "qty", "day", "sold"].includes(key),
            ) &&
            (t.sold === undefined || (t.exit !== null && validDate(t.sold) && t.sold >= t.day)) &&
            typeof t.note === "string" &&
            validDate(t.day) &&
            Number.isSafeInteger(t.qty) &&
            t.qty > 0 &&
            positive(t.entry) &&
            t.entry > 0 &&
            (t.exit === null || positive(t.exit)) &&
            positive(t.cost),
        )
      )
        throw Error();
      if (
        !confirm(
          "Trades und Favoriten aus der Sicherung auf der NAS ergänzen? Abweichende Einträge bleiben separat erhalten.",
        )
      )
        return;
      if ((await saveJournal(book, saved.trades, "import")) && saved.stars.length)
        await changeFavorites("add", saved.stars);
    } catch {
      alert("Sicherung ungültig oder zu groß.");
    }
  };
}

function validDate(day) {
  return (
    typeof day === "string" &&
    /^\d{4}-\d\d-\d\d$/.test(day) &&
    Number.isFinite(Date.parse(day)) &&
    new Date(day).toISOString().slice(0, 10) === day
  );
}

function netCents(t) {
  // Zertifikate können sechs Nachkommastellen haben. Erst das Ergebnis auf Cent runden.
  const micros = (value) => Math.round(value * 1_000_000);
  const net = t.qty * (micros(t.exit) - micros(t.entry)) - micros(t.cost);
  return Math.sign(net) * Math.round(Math.abs(net) / 10_000);
}

function netLabel(cents) {
  return (cents > 0 ? "+" : "") + euro(cents / 100);
}

const netTone = (cents) => (cents === 0 ? "" : color(cents));

function tradeSummary(trades) {
  const closed = trades.filter((t) => t.exit !== null);
  const open = trades.filter((t) => t.exit === null);
  const wins = closed.filter((t) => netCents(t) > 0).length;
  const total = closed.reduce((sum, t) => sum + netCents(t), 0);
  const invested = open.reduce((sum, t) => sum + t.entry * t.qty, 0);
  const rate = closed.length ? Math.round((wins / closed.length) * 100) : 0;
  return { total, invested, wins, rate, opened: open.length, completed: closed.length };
}

function tradeStats(trades) {
  const { total, invested, wins, rate, opened, completed } = tradeSummary(trades);
  return `<div class="trade-stats">
    <section class="panel"><div>Realisiertes Ergebnis<strong class="${netTone(total)}">${netLabel(total)}</strong><small>Nach Kosten · vor Steuern</small></div>
    <span class="trade-icon">${icon("scale", 24)}</span></section>
    <section class="panel"><div>Offene Positionen<strong>${opened}</strong><small>${euro(invested)} Kaufwert</small></div><span class="trade-icon">${icon("candles", 24)}</span></section>
    <section class="panel"><div>Trefferquote<strong>${completed ? rate + " %" : "–"}</strong><small>${completed ? `${wins} von ${completed} im Plus` : "Noch kein Verkauf"}</small></div><span class="win-ring" style="--rate:${rate}%" aria-hidden="true"></span></section>
  </div>`;
}

const productPrice = (n) => n.toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 6 });

function journal(book) {
  $("#new-trade").disabled = false;
  const trades = book.trades;
  const assets = new Map(data.assets.map((a) => [a.symbol, a]));
  $("#view").innerHTML = `<div class="journal" data-revision="${book.revision}">
    ${tradeStats(trades)}
    <section class="panel ledger">
      <div class="trade-tools" ${trades.length ? "" : "hidden"}>
        <div class="trade-filters" role="group" aria-label="Trades filtern">
          <button data-state="all" aria-pressed="true">Alle <b>${trades.length}</b></button>
          <button data-state="open" aria-pressed="false">Offen</button>
          <button data-state="closed" aria-pressed="false">Abgeschlossen</button>
        </div>
        <label class="trade-search">${icon("search", 16)}<input type="search" aria-label="Trades suchen" placeholder="Symbol, WKN oder Notiz" /></label>
      </div>
      <div id="entries"></div>
    </section>
    <div class="trade-backup"><small>Journal und Favoriten · gemeinsam auf der NAS</small>
      <div><button id="transfer" hidden></button><button id="backup">Sicherung speichern</button><button id="restore">Sicherung laden</button></div>
      <input type="file" id="file" accept=".json" hidden>
    </div>
    <dialog id="trade-editor" aria-labelledby="editor-title"></dialog>
  </div>`;
  let filter = "all";
  const search = $(".trade-search input");
  function listTrades() {
    const query = search.value.trim().toLowerCase();
    const rows = trades
      .map((t, i) => ({ t, i }))
      .filter(
        ({ t }) =>
          (filter === "all" || (filter === "open") === (t.exit === null)) &&
          [t.symbol, t.note, assets.get(t.symbol)?.name].join(" ").toLowerCase().includes(query),
      )
      .sort((a, b) => b.t.day.localeCompare(a.t.day));
    if (!trades.length) {
      $("#entries").innerHTML = `<div class="trade-empty"><span>${icon("book", 34)}</span>
        <h2>Dein erster Trade</h2><p>Trage deinen Kauf ein. Den Verkauf kannst du später ergänzen, dann berechnet Marktradar dein Ergebnis.</p>
        <button class="trade-primary" data-create>Trade eintragen</button></div>`;
      return;
    }
    $("#entries").innerHTML = rows.length
      ? `
      <div class="trade-grid trade-head"><span>Basiswert / Kauf</span><span>Stück × Kaufkurs</span><span>Verkauf</span><span>Kosten</span><span>Ergebnis</span><span></span></div>
      ${rows
        .map(({ t, i }) => {
          const open = t.exit === null;
          const net = open ? 0 : netCents(t);
          const asset = assets.get(t.symbol);
          return `<article class="trade-grid">
          <div class="trade-name">${asset ? badge(asset) : ""}<div><strong>${escapeText(t.symbol)}</strong><small>${dateLabel(t.day, true)}</small></div></div>
          <div class="trade-entry">${numberDE(t.qty)} × ${productPrice(t.entry)} €<small>Kaufwert ${euro(t.entry * t.qty)}</small></div>
          <div class="trade-sale">${open ? "–" : productPrice(t.exit) + " €"}<small>${open ? "Noch offen" : t.sold ? dateLabel(t.sold, true) : "Verkauft"}</small></div>
          <div class="trade-cost">${euro(t.cost)}</div>
          <div class="trade-net">${open ? '<span class="pill touch">Offen</span>' : `<strong class="${netTone(net)}">${netLabel(net)}</strong>`}</div>
          <div class="trade-actions">${open ? `<button data-sell="${i}">Verkauf eintragen</button>` : ""}
          <button class="square" title="Bearbeiten" aria-label="${escapeText(t.symbol)} bearbeiten" data-edit="${i}">${icon("edit", 16)}</button></div>
          ${t.note ? `<p>${escapeText(t.note)}</p>` : ""}
        </article>`;
        })
        .join("")}`
      : '<p class="empty">Keine Trades für diese Auswahl.</p>';
  }
  search.oninput = listTrades;
  $(".trade-filters").onclick = (e) => {
    const button = e.target.closest("[data-state]");
    if (!button) return;
    filter = button.dataset.state;
    document.querySelectorAll("[data-state]").forEach((b) => b.setAttribute("aria-pressed", b === button));
    listTrades();
  };
  $("#new-trade").onclick = () => editTrade(book);
  $("#entries").onclick = (e) => {
    const button = e.target.closest("button");
    if (!button) return;
    const { sell, edit } = button.dataset;
    editTrade(book, Number(sell ?? edit ?? -1), sell !== undefined);
  };
  listTrades();
  backups(book);
}

function editTrade(book, index = -1, sell = false) {
  const entry = book.trades[index];
  const editor = $("#trade-editor");
  const today = new Date().toLocaleDateString("sv-SE");
  const symbols = [...new Set(data.assets.map((a) => a.symbol).concat(entry ? [entry.symbol] : []))].sort();
  editor.innerHTML = `<div class="section"><h2 id="editor-title">${sell ? "Verkauf eintragen" : entry ? "Trade bearbeiten" : "Neuer Trade"}</h2>
    <button class="square" id="dismiss-trade" aria-label="Schließen">${icon("x")}</button></div>
    <form id="tradeForm">
    <div class="trade-filters" role="group" aria-label="Status">
      <button type="button" id="keep-open">Offen</button><button type="button" id="complete">Abgeschlossen</button>
    </div>
    <p>Verwende die Preise deines Produkts in Euro. Bei Zertifikaten zählt der Zertifikatspreis. Gib Gebühren für Kauf und Verkauf zusammen an.</p>
    <div class="trade-fields">
      <label>Basiswert<select name="symbol">${symbols.map((s) => `<option>${escapeText(s)}</option>`).join("")}</select></label>
      <label>Kaufdatum<input type="date" name="day" max="${today}" required></label>
      <label>Stückzahl<input type="number" name="qty" inputmode="numeric" min="1" max="100000000" placeholder="100" required></label>
      <label>Kauf je Stück (€)<input type="text" name="entry" inputmode="decimal" placeholder="3,50" required></label>
      <label>Verkaufsdatum<input type="date" name="sold" max="${today}"></label>
      <label>Verkauf je Stück (€)<input type="text" name="exit" inputmode="decimal" placeholder="4,00" required></label>
      <label>Gesamtkosten (€)<input type="text" name="cost" inputmode="decimal" value="2" required></label>
      <label>WKN und Notiz<input name="note" maxlength="400" placeholder="Optional"></label>
    </div>
    <div class="trade-preview" aria-live="polite"></div>
    <div class="trade-buttons">${entry ? '<button type="button" id="delete-trade">Löschen</button>' : ""}
      <button type="button" id="cancel-trade">Abbrechen</button><button class="trade-primary" type="submit">Speichern</button>
    </div></form>`;
  const form = $("#tradeForm");
  const fields = form.elements;
  for (const [k, v] of Object.entries(entry || { symbol: active || "SPY", day: today }))
    fields.namedItem(k).value =
      typeof v === "number" && k !== "qty" ? String(v).replace(".", ",") : (v ?? "");
  if (!entry || entry.exit === null) fields.sold.value = today;
  fields.sold.required = !entry || entry.exit === null || !!entry.sold;
  function preview() {
    const t = Object.fromEntries(new FormData(form));
    t.qty = Number(t.qty);
    if (!t.sold) delete t.sold;
    for (const k of ["entry", "exit", "cost"]) {
      const field = fields.namedItem(k);
      const value = field.value.trim().replace(",", ".");
      const num = Number(value);
      const valid =
        /^\d+(\.\d{1,6})?$/.test(value) && Number.isFinite(num) && num <= 1e9 && (k !== "entry" || num > 0);
      field.setCustomValidity(
        !field.value || valid || field.disabled
          ? ""
          : "Bitte einen gültigen Preis mit bis zu sechs Nachkommastellen eingeben.",
      );
      t[k] = field.disabled ? null : num;
    }
    fields.sold.min = t.day;
    const valid = form.matches(":valid");
    const amount = t.exit === null ? euro(t.entry * t.qty) : netLabel(netCents(t));
    $(".trade-preview").innerHTML =
      `<span>${t.exit === null ? "Kaufwert ohne Kosten" : "Ergebnis nach Kosten"}</span><strong>${valid ? amount : "–"}</strong>`;
    return t;
  }
  function status(closed) {
    $("#complete").setAttribute("aria-pressed", closed);
    $("#keep-open").setAttribute("aria-pressed", !closed);
    for (const f of [fields.exit, fields.sold]) {
      f.disabled = !closed;
      f.parentElement.hidden = !closed;
    }
    preview();
  }
  $("#keep-open").onclick = () => status(false);
  $("#complete").onclick = () => status(true);
  form.oninput = preview;
  status(sell || Boolean(entry && entry.exit !== null));
  form.onsubmit = async (e) => {
    e.preventDefault();
    const t = preview();
    if (!form.reportValidity()) return;
    const trades = [...book.trades];
    if (entry) trades[index] = t;
    else trades.unshift(t);
    await saveJournal(book, trades);
  };
  $("#cancel-trade").onclick = $("#dismiss-trade").onclick = () => editor.close();
  if (entry)
    $("#delete-trade").onclick = () => {
      if (!confirm(`Trade für ${entry.symbol} vom ${dateLabel(entry.day, true)} löschen?`)) return;
      saveJournal(
        book,
        book.trades.filter((_, i) => i !== index),
      );
    };
  editor.onclose = () => {
    if (!writingJournal && route() === "tagebuch") refreshJournal();
  };
  editor.showModal();
  if (sell) fields.exit.focus();
  else if (!entry) fields.qty.focus();
}

if (typeof module !== "undefined") module.exports = { validDate, netCents, tradeSummary };
