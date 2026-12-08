"use strict";
const NS = "http://www.w3.org/2000/svg";
const num = (t) => parseFloat(String(t).replace(",", "."));
const COL = { ac: "#3DDC97", bl: "#5B8DEF", mu: "#9BA4AD", ln: "#232A31", tx: "#E6EAEE", am: "#F5B84B" };

function el(tag, attrs, text) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, String(v));
  if (text !== undefined) e.textContent = text;
  return e;
}

function funnel(latest, tradable) {
  const svg = document.getElementById("funnel");
  svg.replaceChildren();
  const n = Number(latest.breadth_n), s2 = Number(latest.stage2_n), sig = Number(latest.signals_week);
  const steps = [
    [n, "Aktien im Scan", COL.mu, 1.0],
    [s2, "davon im Aufwärtstrend", COL.bl, 0.78],
    [sig, "frische Ausbrüche = Signale", COL.am, 0.6],
    [tradable, "handelbar bei 15 € Risiko", COL.ac, 0.46],
  ];
  steps.forEach(([value, label, color, width], i) => {
    const w = 640 * width, x = (720 - w) / 2, y = 8 + i * 56;
    svg.appendChild(el("rect", { x, y, width: w, height: 44, rx: 8, fill: color, opacity: 0.85 }));
    svg.appendChild(el("text", { x: 360, y: y + 28, "text-anchor": "middle", fill: "#06231A", "font-size": 15, "font-weight": 600 }, `${value}  ${label}`));
  });
}

function breadth(rows) {
  const svg = document.getElementById("breadth");
  svg.replaceChildren();
  if (rows.length < 2) return;
  const L = 36, R = 12, T = 10, B = 24, W = 720, H = 240;
  const x = (i) => L + (i / (rows.length - 1)) * (W - L - R);
  const y = (v) => T + (1 - v / 100) * (H - T - B);
  rows.forEach((r, i) => {
    if (r.spy_stage2 === "1") {
      const w = (W - L - R) / (rows.length - 1);
      svg.appendChild(el("rect", { x: x(i) - w / 2, y: T, width: w, height: H - T - B, fill: "rgba(61,220,151,.22)" }));
    }
  });
  [0, 25, 50, 75, 100].forEach((v) => {
    svg.appendChild(el("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: v === 50 ? COL.mu : COL.ln, "stroke-dasharray": v === 50 ? "4 4" : "0" }));
    svg.appendChild(el("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end", fill: COL.mu, "font-size": 11 }, `${v}%`));
  });
  const pts = rows.map((r, i) => `${x(i).toFixed(1)},${y(num(r.breadth_pct)).toFixed(1)}`).join(" ");
  svg.appendChild(el("polyline", { points: pts, fill: "none", stroke: COL.bl, "stroke-width": 2 }));
  [0, rows.length - 1].forEach((i) => svg.appendChild(el("text", { x: x(i), y: H - 6, "text-anchor": i === 0 ? "start" : "end", fill: COL.mu, "font-size": 11 }, rows[i].date)));
}

function signals(rows) {
  const body = document.getElementById("sig");
  body.replaceChildren();
  if (!rows.length) {
    const tr = body.insertRow(), td = tr.insertCell();
    td.colSpan = 6; td.className = "mu"; td.textContent = "Keine Signale in der letzten Woche.";
    return;
  }
  for (const r of rows) {
    const tr = body.insertRow();
    const cells = [r.symbol, r.sector || "–", `${num(r.volume_x).toFixed(1)}×`, `${num(r.stop_pct).toFixed(0)} %`, r.shares === "" ? "–" : r.shares, r.fee_r === "" ? "–" : num(r.fee_r).toFixed(2)];
    cells.forEach((text, i) => {
      const td = tr.insertCell();
      td.textContent = text;
      if (i >= 2) td.className = "r num";
      if (i === 4 && text === "0") td.className += " rd";
    });
  }
}

async function main() {
  const msg = document.getElementById("msg");
  try {
    const res = await fetch("/api/weinstein");
    const data = await res.json();
    if (!data.latest) { msg.textContent = "Noch keine Daten: erst ./update.sh paper ausführen."; return; }
    document.getElementById("funnel-cap").textContent = `Trichter der Woche bis ${data.latest.date}`;
    document.getElementById("sig-cap").textContent = `Signale der Woche bis ${data.latest.date}`;
    funnel(data.latest, data.tradable);
    breadth(data.market);
    signals(data.signals);
  } catch (e) {
    msg.textContent = "Daten konnten nicht geladen werden.";
  }
}
main();
