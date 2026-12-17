"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { marketLight, topStocks, candidates } = require("../dashboard/static/ranking");
const day = "2026-03-16";
const now = Date.parse(day);
const quote = { day, price: 100, zone: { bottom: 95, poc: 110 }, distance: 2 };

test("SPY combines long trend and daily SMA50 change", () => {
  const spy = { ...quote, sma: 99, bars: Array.from({ length: 51 }, () => [0, 0, 0, 0, 100]) };
  assert.equal(marketLight(spy, now)[0], "yellow");
  spy.bars[0][4] = 90;
  assert.equal(marketLight(spy, now)[0], "green");
  assert.equal(marketLight({ ...spy, sma: 100 }, now)[0], "down");
  for (const bad of [undefined, quote, { ...spy, cached: true }, { ...spy, day: "2026-03-10" }])
    assert.equal(marketLight(bad, now)[0], "muted");
});

test("signals outrank trend and distance, with at most five picks", () => {
  const rows = [
    {},
    { trend: true },
    { inside: true },
    { pattern: "Hammer" },
    { confirmed: true },
    { distance: 3 },
  ];
  assert.deepEqual(
    topStocks(
      rows.map((r, i) => ({ ...quote, ...r, symbol: String(i) })),
      now,
    ).map((a) => a.symbol),
    ["4", "3", "2", "1", "0"],
  );
});

test("do not fill empty slots with invalid or distant quotes", () => {
  const rows = [{ error: true }, { price: 110 }, { price: 94 }, { distance: 3.1 }, { zone: null }];
  assert.deepEqual(
    topStocks(
      rows.map((r) => ({ ...quote, ...r })),
      now,
    ),
    [],
  );
});

test("rotation preserves all five slots, signal and trend priority, and extra matches", () => {
  const rows = [
    { confirmed: true, etf: "WEAK" },
    { pattern: "Hammer", trend: true, etf: "WEAK" },
    { pattern: "Hammer", etf: "STRONG" },
    { etf: "UNKNOWN" },
    { etf: "STRONG" },
    { etf: "STRONG" },
  ].map((r, i) => ({ ...quote, ...r, symbol: String(i), distance: i / 2 }));
  const rotation = { STRONG: { bonus: 1 }, WEAK: { bonus: 0 } };
  const symbols = (rows) => rows.map((a) => a.symbol);
  assert.deepEqual(symbols(topStocks(rows, now)), ["0", "1", "2", "3", "4"]);
  assert.deepEqual(symbols(topStocks(rows, now, rotation)), ["0", "1", "2", "4", "3"]);
  assert.deepEqual(symbols(candidates(rows, now)), ["0", "1", "2", "3", "4", "5"]);
});
