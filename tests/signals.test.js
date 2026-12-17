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
