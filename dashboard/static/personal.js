"use strict";

const storageKey = "marktradar.v1";
function readBook() {
  try {
    return JSON.parse(localStorage.getItem(storageKey)) || { stars: [], trades: [] };
  } catch {
    return { stars: [], trades: [] };
  }
}
function saveBook(book) {
  try {
    localStorage.setItem(storageKey, JSON.stringify(book));
    return true;
  } catch {
    alert("Speichern fehlgeschlagen. Bitte Browserspeicher prüfen.");
    return false;
  }
}
function starButton(symbol) {
  const marked = readBook().stars.includes(symbol);
  return `<button class="star" data-star="${escapeText(symbol)}" aria-pressed="${marked}" aria-label="Favorit ${escapeText(symbol)}" title="Favorit umschalten">${marked ? "★" : "☆"}</button>`;
}

function rotation(a, spy) {
  if (!recentQuote(a, Date.now()) || !recentQuote(spy, Date.now())) return "Vergleich fehlt";
  const prices = new Map(spy.bars.map((b) => [b[0], b[4]]));
  const common = a.bars.filter((b) => prices.get(b[0]) > 0 && b[4] > 0);
  if (common.length < 43) return "Zu wenig gemeinsame Kurse";
  function lead(i) {
    const end = common.at(-1 - i),
      start = common.at(-22 - i);
    return 100 * (end[4] / start[4] - prices.get(end[0]) / prices.get(start[0]));
  }
  const now = lead(0),
    before = lead(21);
  const label = now > before ? "↑ Gewinnt Stärke" : now < before ? "↓ Verliert Stärke" : "→ Unverändert";
  return `${label}<br>Vorher ${price(before)} → jetzt ${price(now)} Pp.`;
}

function journal(edit = -1) {
  const book = readBook(),
    entry = book.trades[edit];
  const closed = book.trades.filter((t) => t.exit !== null);
  const profit = (t) => (t.exit - t.entry) * t.qty - t.cost;
  const total = closed.reduce((v, t) => v + profit(t), 0);
  $("#view").innerHTML = `<section class="panel journal">
    <div class="section"><h2>${closed.length} abgeschlossen · ${book.trades.length - closed.length} offen</h2><strong class="${color(total)}">${price(total)} € netto</strong></div>
    <p>Trage die tatsächlichen Produktpreise in Euro ein. Kosten umfassen Kauf, Verkauf und weitere separat berechnete Gebühren.</p>
    <form id="tradeForm">
    <label>Basiswert<select name="symbol">${data.assets.map((a) => `<option>${escapeText(a.symbol)}</option>`).join("")}</select></label>
    <label>Kaufdatum<input type="date" name="day" required></label>
    <label>Stück<input type="number" name="qty" min="1" max="100000000" required></label>
    <label>Kauf je Stück (€)<input type="number" name="entry" step="any" min="0.000001" required></label>
    <label>Verkauf je Stück (€)<input type="number" name="exit" step="any" min="0" placeholder="Noch offen"></label>
    <label>Kosten (€)<input type="number" name="cost" min="0" step="any" value="2" required></label>
    <label class="note">Produkt / WKN und Notiz<input name="note" maxlength="400" placeholder="Warum bin ich eingestiegen?"></label>
    <button>${entry ? "Änderung speichern" : "Trade eintragen"}</button></form>
    <div id="entries">${book.trades
      .map(
        (t, i) => `<article><div><strong>${escapeText(t.symbol)} · ${dateLabel(t.day, true)}</strong>
    <small>${t.qty} × ${t.entry} € → ${t.exit === null ? "offen" : t.exit + " €"} · Kosten ${t.cost} €</small>
    ${escapeText(t.note)}</div><b>${t.exit === null ? "Offen" : price(profit(t)) + " €"}</b>
    <button data-edit="${i}">Bearbeiten</button><button data-remove="${i}">Löschen</button></article>`,
      )
      .join("")}</div>
    <p>Favoriten und Tagebuch liegen nur in diesem Browser. Sichere beides vor einem Gerätewechsel oder dem Löschen der Browserdaten.</p>
    <button id="backup">Sicherung speichern</button> <button id="restore">Sicherung laden</button><input type="file" id="file" accept=".json" hidden>
    </section>`;
  const form = $("#tradeForm");
  for (const [key, value] of Object.entries(
    entry || { symbol: active || data.assets[0].symbol, day: new Date().toLocaleDateString("sv-SE") },
  )) {
    form.elements.namedItem(key).value = value ?? "";
  }
  form.onsubmit = (e) => {
    e.preventDefault();
    const t = Object.fromEntries(new FormData(form));
    for (const key of ["qty", "entry", "exit", "cost"]) t[key] = t[key] === "" ? null : Number(t[key]);
    if (entry) book.trades[edit] = t;
    else book.trades.unshift(t);
    if (saveBook(book)) journal();
  };
  $("#entries").onclick = (e) => {
    const d = e.target.dataset;
    if (d.edit !== undefined) {
      journal(Number(d.edit));
      $("#tradeForm").scrollIntoView();
    }
    if (d.remove !== undefined && confirm("Eintrag löschen?")) {
      book.trades.splice(Number(d.remove), 1);
      if (saveBook(book)) journal();
    }
  };
  $("#backup").onclick = () => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([JSON.stringify(book)], { type: "application/json" }));
    link.download = "marktradar.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  $("#restore").onclick = () => $("#file").click();
  $("#file").onchange = async (e) => {
    try {
      const file = e.target.files[0];
      if (!file || file.size > 5000000) throw Error();
      const saved = JSON.parse(await file.text());
      const validSymbol = (s) => data.assets.some((a) => a.symbol === s);
      const positive = (n) => Number.isFinite(n) && n >= 0;
      if (
        !saved.stars.every(validSymbol) ||
        !saved.trades.every(
          (t) =>
            validSymbol(t.symbol) &&
            Object.keys(t).length === 7 &&
            typeof t.note === "string" &&
            typeof t.day === "string" &&
            /^\d{4}-\d\d-\d\d$/.test(t.day) &&
            Number.isFinite(Date.parse(t.day)) &&
            Number.isSafeInteger(t.qty) &&
            t.qty > 0 &&
            positive(t.entry) &&
            t.entry > 0 &&
            (t.exit === null || positive(t.exit)) &&
            positive(t.cost),
        )
      )
        throw Error();
      if (confirm("Lokales Tagebuch und Favoriten durch Sicherung ersetzen?") && saveBook(saved)) journal();
    } catch {
      alert("Sicherung ungültig oder zu groß.");
    }
  };
}
