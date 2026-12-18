"use strict";

const storageKey = "marktradar.v1";
function localBook() {
  try {
    return JSON.parse(localStorage.getItem(storageKey)) || { stars: [], trades: [] };
  } catch {
    return { stars: [], trades: [] };
  }
}

let favoriteRevision = 0;
let savingFavorites = 0;
let favoriteQueue = Promise.resolve();
async function writeFavorites(action, symbols) {
  const response = await fetch("/api/favorites", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, symbols: [...new Set(symbols)] }),
  });
  if (!response.ok) throw Error();
  return response.json();
}

async function migrateFavorites(next) {
  const legacy = localBook().stars;
  if (!Array.isArray(legacy) || !legacy.length) return;
  const symbols = legacy.filter((s) => next.assets.some((a) => a.symbol === s));
  if (!symbols.length) return;
  next.favorites = await writeFavorites("migrate", symbols);
  const book = localBook();
  book.stars = book.stars.filter((s) => !symbols.includes(s));
  localStorage.setItem(storageKey, JSON.stringify(book));
}

async function changeFavorites(action, symbols) {
  savingFavorites++;
  favoriteRevision++;
  try {
    const request = favoriteQueue.then(() => writeFavorites(action, symbols));
    favoriteQueue = request.catch(() => {});
    data.favorites = await request;
    return true;
  } catch {
    alert("Favoriten konnten nicht auf der NAS gespeichert werden. Bitte erneut versuchen.");
    return false;
  } finally {
    favoriteRevision++;
    savingFavorites--;
  }
}

async function toggleFavorite(button, symbol) {
  button.disabled = true;
  const action = button.getAttribute("aria-pressed") === "true" ? "remove" : "add";
  const saved = await changeFavorites(action, [symbol]);
  button.disabled = false;
  if (!saved) return;
  if ($("#signal-list")) signalList();
  if ($("#stars")) {
    $("#stars b").textContent = favorites(data.favorites).length;
    if (group === "stars") rows();
    else {
      document.querySelectorAll(".asset").forEach((row) => {
        const name = row.querySelector(".identity strong");
        name.textContent = (data.favorites.includes(row.dataset.symbol) ? "★ " : "") + row.dataset.symbol;
      });
      const star = $(".star[data-star]");
      if (star) star.outerHTML = starButton(star.dataset.star);
    }
  }
}

function starButton(symbol) {
  const marked = data.favorites.includes(symbol);
  return `<button class="star" data-star="${escapeText(symbol)}" aria-pressed="${marked}" aria-label="Favorit ${escapeText(symbol)}" title="Favorit umschalten">${marked ? "★" : "☆"}</button>`;
}
