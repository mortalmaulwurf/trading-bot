"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const { watchRow, zoneGap, reversalState } = require("../dashboard/static/quotes");

test("zone shows actual location relative to the closest edge", () => {
  const zone = { bottom: 80, top: 100 };
  assert.equal(zoneGap(78, zone), -2.5);
  for (const price of [80, 90, 100]) assert.equal(zoneGap(price, zone), 0);
  assert.equal(zoneGap(104, zone), 4);
  assert.equal(zoneGap(100, null), null);
  assert.equal(zoneGap(null, zone), null);
});

const hammer = ["2026-03-13", 99, 101, 90, 100, 1000, "Hammer", false];
const daily = {
  price: 100,
  pattern: "Hammer",
  confirmed: false,
  day: hammer[0],
  bars: [hammer],
  zone: { top: 100, bottom: 95 },
};
test("crossing the hammer high never changes the daily signal or reference price", () => {
  for (const [price, phase] of [
    [100, "below"],
    [101, "below"],
    [102, "above"],
  ]) {
    const row = watchRow({ ...daily, quote: { asOf: "2026-03-16T11:00-04:00", price, change: price - 100 } });
    assert.equal(reversalState(row).phase, phase);
    assert.equal(row.signal, 2);
    assert.equal(row.confirmed, false);
    assert.equal(row.price, 100);
    assert.equal(row.gap, price - 100);
    assert.equal(row.inZone, price === 100);
    assert.equal(row.pending, true);
  }
  assert.equal(reversalState(watchRow(daily)).phase, "wait");
  assert.equal(
    reversalState(watchRow({ ...daily, quote: { asOf: "2026-03-16T11:00-04:00", price: 105, change: null } }))
      .phase,
    "wait",
  );
});

test("only the next daily bar can confirm or expire a reversal", () => {
  const bars = [hammer, ["2026-03-16", 100, 104, 97, 102, 1000, null, true]];
  const confirmed = watchRow({ ...daily, day: bars[1][0], price: 102, bars, confirmed: true });
  assert.equal(reversalState(confirmed).phase, "confirmed");
  assert.equal(reversalState(confirmed).high, 101);
  assert.equal(reversalState({ ...confirmed, pattern: null, confirmed: false }).phase, "expired");
});
