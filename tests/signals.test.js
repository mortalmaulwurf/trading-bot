"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { companySummary } = require("../dashboard/static/company");
const { signalCounts } = require("../dashboard/static/signals");

test("missing company figures are never treated as zero", () => {
  const current = { profit: null, netDebt: null, fcf: null };
  assert.match(companySummary({ current, previous: { profit: 4, netDebt: 5 } }), /fehlen/);
  assert.match(
    companySummary({ current: { profit: 2, fcf: -3, netDebt: 5 }, previous: { profit: 4, netDebt: 3 } }),
    /Gewinn sank.*nicht vollständig.*stiegen/,
  );
});
test("favorites overlap the two signal types", () => {
  const items = [
    { symbol: "ABC", kind: "confirmed" },
    { symbol: "XYZ", kind: "zone" },
  ];
  assert.deepEqual(signalCounts(items, ["ABC"]), { confirmed: 1, zone: 1, stars: 1 });
});

test("annual comparison distinguishes profit, spending and falling debt", () => {
  const { yearChange } = require("../dashboard/static/company");
  assert.deepEqual(yearChange(939e6, 912e6), { text: "+2,96 %", tone: "up" });
  assert.deepEqual(yearChange(322e6, 794e6), { text: "−59,45 %", tone: "down" });
  assert.deepEqual(yearChange(800e6, 1000e6, true), { text: "−20 %", tone: "up" });
  assert.match(companySummary({ current: { fcf: 322 }, previous: { fcf: 794 } }), /sank.*positiv/);
});

test("year change omits missing figures and avoids percentages across zero", () => {
  const { yearChange } = require("../dashboard/static/company");
  assert.equal(yearChange(3, null), null);
  assert.equal(yearChange(null, 3), null);
  assert.equal(yearChange(1e6, 0).text, "+1 Mio.");
  assert.equal(yearChange(3e6, -1e6).text, "+4 Mio.");
  assert.deepEqual(yearChange(-2e6, 3e6, true), { text: "−5 Mio.", tone: "up" });
});
