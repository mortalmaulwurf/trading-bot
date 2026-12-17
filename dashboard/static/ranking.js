"use strict";

function recentQuote(a, now) {
  const age = Math.floor(now / 86400000) - Date.parse(a?.day) / 86400000;
  return age >= 0 && age <= 4 && !a.error && !a.cached && Number.isFinite(a.price) && a.price > 0;
}

function marketLight(spy, now = Date.now()) {
  const closes = spy?.bars?.slice(-51).map((bar) => bar[4]) ?? [];
  if (!recentQuote(spy, now) || !(spy.sma > 0) || closes.length < 51 || !closes.every(Number.isFinite))
    return ["muted", "Offen", "Aktuelle SPY-Daten fehlen"];
  if (spy.price <= spy.sma) return ["down", "Schwach", "SPY auf oder unter SMA200"];
  // The two consecutive 50-day averages share 49 closes.
  return closes[50] > closes[0]
    ? ["green", "Stark", "SPY über SMA200 · SMA50 steigt"]
    : ["yellow", "Gemischt", "SPY über SMA200 · SMA50 steigt nicht"];
}

const stage = (a) => (a.confirmed ? 3 : a.pattern ? 2 : a.inside ? 1 : 0);
const stageLabels = ["Nahe Zone", "Zone berührt", "Umkehrkerze", "Bestätigt"];

function candidates(stocks, now = Date.now()) {
  return stocks
    .filter(
      (a) =>
        recentQuote(a, now) &&
        a.zone?.poc > a.price &&
        a.price >= a.zone.bottom &&
        Number.isFinite(a.distance) &&
        (stage(a) || a.distance <= 3),
    )
    .sort(
      (a, b) =>
        stage(b) - stage(a) ||
        Number(!!b.trend) - Number(!!a.trend) ||
        Math.abs(a.distance) - Math.abs(b.distance) ||
        (b.ratio ?? 0) - (a.ratio ?? 0) ||
        a.symbol.localeCompare(b.symbol),
    );
}

// Nur innerhalb der ursprünglichen Top 5 umsortieren. Die übrigen Plätze bleiben unberührt.
function topStocks(stocks, now = Date.now(), rotation = {}) {
  const bonus = (a) => rotation[a.etf]?.bonus ?? 0;
  return candidates(stocks, now)
    .slice(0, 5)
    .sort((a, b) => stage(b) - stage(a) || Number(!!b.trend) - Number(!!a.trend) || bonus(b) - bonus(a));
}

if (typeof module !== "undefined") module.exports = { marketLight, topStocks, candidates };
