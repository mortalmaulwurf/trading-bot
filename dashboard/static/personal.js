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
    const changed = JSON.stringify(readBook().stars) !== JSON.stringify(book.stars);
    localStorage.setItem(storageKey, JSON.stringify(book));
    if (changed) window.dispatchEvent(new Event("stars-changed"));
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
