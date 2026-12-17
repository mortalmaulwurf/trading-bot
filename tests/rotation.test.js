"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { sectorInsight } = require("../dashboard/static/rotation");

const explain = (previous, current) =>
  sectorInsight({ lead: current[0], change: current[1], path: [previous, current] });

test("the latest arrow can recover while remaining below an earlier high", () => {
  const text = sectorInsight({
    lead: 7.77,
    change: 7.89,
    path: [
      [6.67, 13.96],
      [12.04, 18.88],
      [7.42, 6.83],
      [7.77, 7.89],
    ],
  });
  assert.match(text, /21 Handelstage.*7,77 Prozentpunkte vor SPY/);
  assert.match(text, /5 Handelstagen ist der Vorsprung gewachsen/);
  assert.match(text, /Dynamik nahm zu/);
});

test("distance and momentum move independently of the current quadrant", () => {
  assert.match(explain([5, 3], [4, 4]), /Vorsprung geschrumpft\. Die Dynamik nahm zu/);
  assert.match(explain([-5, 3], [-2, 1]), /hinter SPY.*Rückstand geschrumpft\. Die Dynamik ließ nach/);
  assert.match(explain([-1, -2], [-3, -2]), /Rückstand gewachsen\. Die Dynamik blieb gleich/);
  assert.match(explain([2, -4], [2, -1]), /Abstand zu SPY gleich geblieben\. Die Dynamik nahm zu/);
});

test("crossing the benchmark and matching SPY are stated explicitly", () => {
  assert.match(explain([-2, 0], [1, 0]), /SPY überholt/);
  assert.match(explain([1, 0], [-1, 0]), /hinter SPY zurückgefallen/);
  assert.match(explain([-1, 2], [0, 0]), /gleichauf mit SPY.*gleichgezogen/);
});

test("missing and partial data never imply a movement", () => {
  assert.match(sectorInsight(), /fehlen aktuelle gemeinsame Kurse/);
  assert.match(
    sectorInsight({ lead: -0.5, change: 1, path: [[-0.5, 1]] }),
    /0,50 Prozentpunkte hinter SPY.*fehlen ältere Kurse/,
  );
});
