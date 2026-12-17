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
