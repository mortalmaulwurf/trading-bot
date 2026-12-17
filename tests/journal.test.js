"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { netCents, tradeSummary, validDate } = require("../dashboard/static/journal");

test("open purchases contribute to purchase value only", () => {
  const trade = { qty: 50, entry: 3.4, cost: 2 };
  assert.deepEqual(
    tradeSummary([
      { ...trade, exit: null },
      { ...trade, exit: 4.5 },
      { ...trade, exit: 0 },
      { ...trade, exit: 3.44 },
    ]),
    { opened: 1, completed: 3, invested: 170, wins: 1, rate: 33, total: -11900 },
  );
});

test("round once, including half cents and fractional product prices", () => {
  const trade = { qty: 1, entry: 1, cost: 0 };
  assert.equal(netCents({ ...trade, exit: 1.005 }), 1);
  assert.equal(netCents({ ...trade, exit: 0.995 }), -1);
  assert.equal(netCents({ ...trade, qty: 10000, exit: 1.000001 }), 1);
});

test("invalid calendar days in imported journals are rejected", () => {
  assert.equal(validDate("2024-02-29"), true);
  assert.equal(validDate("2025-02-29"), false);
  assert.equal(validDate("2026-03-32"), false);
});
