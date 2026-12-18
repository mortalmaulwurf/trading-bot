"use strict";

// Daily fields stay untouched so ranking, chart candles and risk keep the same reference.
function zoneGap(price, zone) {
  if (
    !Number.isFinite(price) ||
    !Number.isFinite(zone?.top) ||
    !Number.isFinite(zone?.bottom) ||
    zone.top < zone.bottom
  )
    return null;
  const edge = price > zone.top ? zone.top : price < zone.bottom ? zone.bottom : null;
  if (edge === null) return 0;
  return edge > 0 ? (100 * (price - edge)) / edge : null;
}

function watchRow(a) {
  const quote = a.quote ?? { price: a.price, day: a.day, change: null };
  const gap = zoneGap(quote.price, a.zone);
  return {
    ...a,
    quote,
    rate: quote.price,
    today: quote.change,
    gap,
    inZone: gap === 0,
    pending: Boolean(a.pattern && !a.confirmed),
    signal: a.price == null ? null : a.confirmed ? 3 : a.pattern ? 2 : a.inside ? 1 : 0,
  };
}

function quoteStamp(a) {
  if (a.quote.asOf)
    return new Date(a.quote.asOf).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  return a.day ? a.day.slice(8, 10) + "." + a.day.slice(5, 7) + "." : "–";
}

function zoneCell(gap) {
  if (gap == null) return '<span class="zone-cell">–</span>';
  if (gap === 0) return '<span class="zone-cell up">In der<br>Zone</span>';
  const magnitude = Math.abs(gap);
  const amount =
    magnitude < 0.1 ? "&lt;0,1" : magnitude.toLocaleString("de-DE", { maximumFractionDigits: 1 });
  return `<span class="zone-cell ${gap < 0 ? "down" : gap <= 3 ? "near" : ""}">${amount} %<small>${gap < 0 ? "darunter" : "darüber"}</small></span>`;
}

function signalCell(a) {
  const name =
    a.pattern === "Bullisches Engulfing"
      ? "Engulfing"
      : a.pattern === "Key Reversal"
        ? "Key Rev."
        : a.pattern;
  const label = a.confirmed ? "Bestätigt" : name || (a.inside ? "Kontakt" : "Warten");
  return `<span class="daily-signal stage-${a.signal}" title="Tagesschluss · ${dateLabel(a.day)}">${escapeText(label)}</span>`;
}

function trendMark(a) {
  const label = a.trend == null ? "Trend offen" : a.trend ? "Trend erfüllt" : "Trend nicht erfüllt";
  return `<span class="trend-mark ${a.trend ? "up" : ""}" title="${label}" aria-label="${label}">${a.trend == null ? "?" : icon(a.trend ? "up" : "no", 14)}</span>`;
}

// A provisional crossing must never become a daily confirmation.
function reversalState(a) {
  const previous = a.bars.at(-2);
  if (a.pattern && !a.confirmed) {
    const candle = a.bars.at(-1);
    const comparable = a.quote.asOf && a.quote.change != null;
    return {
      name: a.pattern,
      day: candle[0],
      high: candle[2],
      phase: comparable ? (a.rate > candle[2] ? "above" : "below") : "wait",
    };
  }
  if (!previous?.[6]) return null;
  return {
    name: previous[6],
    day: previous[0],
    high: previous[2],
    phase: a.confirmed ? "confirmed" : "expired",
  };
}

function reaction(a) {
  const state = reversalState(a);
  if (!state) return "";
  const text = {
    above: "Kurs über dem Hoch. Bestätigung zum Tagesschluss steht aus.",
    below: "Kurs noch nicht über dem Hoch. Der Tagesschluss entscheidet.",
    wait: "Für die Bestätigung muss der nächste Tagesschluss über dem Hoch liegen.",
    confirmed: `Am ${dateLabel(a.day)} mit ${price(a.price)} ${a.currency} bestätigt.`,
    expired: `Am ${dateLabel(a.day)} mit ${price(a.price)} ${a.currency} nicht bestätigt.`,
  };
  return `<div class="reaction ${state.phase}">
    <div><strong>${hint("Umkehr", escapeText(state.name))} · ${dateLabel(state.day)}</strong>
    <span>Hoch <b>${price(state.high)} ${a.currency}</b></span></div>
    <p>${text[state.phase]}</p></div>`;
}

if (typeof module !== "undefined") module.exports = { zoneGap, watchRow, reversalState };
