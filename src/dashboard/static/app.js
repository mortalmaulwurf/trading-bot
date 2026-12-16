"use strict";
// Trading dashboard front end: no external libraries, no network calls except data.json.

const STATE = { data: null, view: "today", tf: "1d", idx: 0, filters: { sector: "", status: "", trend: false, near: false }, hash: "" };
const STATUS = {
  0: { label: "Außerhalb", cls: "", help: "Der Kurs liegt nicht im Zonenbereich." },
  1: { label: "In der Zone", cls: "s1", help: "Der Kurs ist im Kaufbereich (Unterstützung). Jetzt auf eine Umkehr-Kerze achten." },
  2: { label: "Wartet auf Bestätigung", cls: "s2", help: "Es gab eine Umkehr-Kerze in der Zone. Bestätigt ist sie erst, wenn eine Kerze darüber schließt." },
  3: { label: "Umkehr bestätigt", cls: "s3", help: "Umkehr-Kerze wurde bestätigt. Plan (Einstieg, Stopp, Ziel) prüfen, nur Papier-Trade." },
};
const $ = (sel, root = document) => root.querySelector(sel);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nf = (v, d = 2) => (v == null ? "–" : v.toLocaleString("de-DE", { minimumFractionDigits: d, maximumFractionDigits: d }));
const pct = (v, d = 1) => (v == null ? "–" : (v > 0 ? "+" : "") + nf(v, d) + " %");

const tfOf = (asset) => asset.tf[STATE.tf];
const visible = () => STATE.data.assets.filter((a) => tfOf(a));

function sortedAssets(list) {
  return [...list].sort((a, b) => tfOf(b).status - tfOf(a).status || tfOf(a).dist_pct - tfOf(b).dist_pct);
}
function filtered() {
  const f = STATE.filters;
  return sortedAssets(visible().filter((a) => {
    const r = tfOf(a);
    if (f.sector && a.sector !== f.sector) return false;
    if (f.status !== "" && r.status !== Number(f.status)) return false;
    if (f.trend && !r.trend_ok) return false;
    if (f.near && !(r.status > 0 || (r.dist_pct >= 0 && r.dist_pct <= 5))) return false;
    return true;
  }));
}

// ---------- chart drawing ----------
function drawChart(canvas, asset, opts = {}) {
  const r = tfOf(asset), full = !opts.mini;
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  canvas.width = w * dpr; canvas.height = h * dpr;
  const g = canvas.getContext("2d");
  g.scale(dpr, dpr); g.clearRect(0, 0, w, h);
  const candles = r.candles, n = candles.length;
  const padR = full ? 104 : 4, padB = full ? 20 : 2, padT = full ? 8 : 2;
  const volH = full ? (h - padB - padT) * 0.2 : 0;
  const plotW = w - padR, plotH = h - padB - padT - volH;
  let lo = Math.min(...candles.map((c) => c[3])), hi = Math.max(...candles.map((c) => c[2]));
  const z = r.zone, levels = [z.top, z.bottom];
  if (full) { levels.push(z.target); if (r.plan) levels.push(r.plan.stop, r.plan.entry); }
  levels.forEach((v) => { if (v != null) { lo = Math.min(lo, v); hi = Math.max(hi, v); } });
  const span = hi - lo || 1; lo -= span * 0.04; hi += span * 0.04;
  const y = (v) => padT + (hi - v) / (hi - lo) * plotH;
  const step = plotW / n, x = (i) => (i + 0.5) * step;

  // zone band + profile lines
  g.fillStyle = "rgba(143,211,255,0.14)"; g.fillRect(0, y(z.top), plotW, y(z.bottom) - y(z.top));
  g.strokeStyle = "rgba(143,211,255,0.6)"; g.lineWidth = 1; g.strokeRect(0, y(z.top), plotW, y(z.bottom) - y(z.top));
  const labelYs = [], labels = [];
  const line = (v, color, dash, label) => {
    if (v == null) return;
    if (label) { labelYs.push(y(v)); labels.push({ y: y(v), text: label + " " + nf(v), color }); }
    g.strokeStyle = color; g.setLineDash(dash); g.beginPath(); g.moveTo(0, y(v)); g.lineTo(plotW, y(v)); g.stroke(); g.setLineDash([]);
  };
  line(z.val, "rgba(143,211,255,.7)", [2, 3], "VAL"); line(z.poc, "rgba(143,211,255,.9)", [2, 3], "POC"); line(z.vah, "rgba(143,211,255,.7)", [2, 3], "VAH");
  if (full && r.plan) {
    line(r.plan.target, "#26a69a", [], "Ziel"); line(r.plan.entry, r.plan.ok ? "#4d8dff" : "#ff9800", [], "Einstieg");
    line(r.plan.stop, "#ff5c8a", [], "Stopp"); line(r.plan.max_entry, "#ffb300", [5, 4], "Max");
  } else if (full && r.pending) {
    line(r.pending.trigger, "#ffb300", [5, 4], "Trigger"); line(r.pending.invalid_below, "#ff5c8a", [5, 4], "Ungültig");
  } else if (full) line(z.target, "#26a69a", [5, 4], "Ziel");

  if (full) {  // right-hand labels, pushed apart so they stay readable
    g.font = "11px system-ui"; labels.sort((a, b) => a.y - b.y);
    let prev = -99; labels.forEach((l) => { l.dy = Math.max(l.y, prev + 12); prev = l.dy; });
    labels.forEach((l) => { g.fillStyle = l.color; g.fillText(l.text, plotW + 4, l.dy + 4); });
  }
  // volume bars
  const vmax = Math.max(...candles.map((c) => c[5])) || 1;
  const sigAt = {}; r.signals.forEach((s) => { sigAt[s.i] = s; });
  if (full) candles.forEach((c, i) => {
    const up = c[4] >= c[1], bh = c[5] / vmax * volH * 0.95;
    g.fillStyle = sigAt[i] ? "#ffb300" : up ? "rgba(38,166,154,.55)" : "rgba(255,92,138,.55)";
    g.fillRect(x(i) - step * 0.35, h - padB - bh, step * 0.7, bh);
  });
  // candles
  candles.forEach((c, i) => {
    const up = c[4] >= c[1]; g.strokeStyle = g.fillStyle = up ? "#26a69a" : "#ff5c8a";
    g.beginPath(); g.moveTo(x(i), y(c[2])); g.lineTo(x(i), y(c[3])); g.stroke();
    const top = y(Math.max(c[1], c[4])), bh = Math.max(1, Math.abs(y(c[1]) - y(c[4])));
    g.fillRect(x(i) - Math.max(1, step * 0.35), top, Math.max(2, step * 0.7), bh);
  });
  // signal markers
  if (full) r.signals.forEach((s) => {
    const c = candles[s.i], cx = x(s.i), cy = y(c[3]) + 12;
    if (s.kind === "reversal") { g.fillStyle = "#ffb300"; g.beginPath(); g.moveTo(cx, cy - 7); g.lineTo(cx - 6, cy + 3); g.lineTo(cx + 6, cy + 3); g.fill(); }
    else { g.fillStyle = "#26a69a"; g.fillRect(cx - 12, cy - 6, 24, 14); g.fillStyle = "#fff"; g.font = "bold 10px system-ui"; g.fillText("OK", cx - 7, cy + 5); }
  });
  if (full) {
    g.fillStyle = "#8a9bb3"; g.font = "11px system-ui";
    for (let k = 0; k <= 4; k++) { const v = lo + (hi - lo) * k / 4; if (labelYs.every((ly) => Math.abs(ly - y(v)) > 14)) g.fillText(nf(v), plotW + 4, y(v) + 4); }
    for (let k = 0; k < 5; k++) { const i = Math.round((n - 1) * k / 4); g.fillText(candles[i][0].slice(2), Math.min(x(i) - 22, plotW - 50), h - 4); }
  }
}

// ---------- views ----------
function badge(r) { return `<span class="badge ${STATUS[r.status].cls}">${STATUS[r.status].label}</span>`; }
function distText(r) {
  if (r.status >= 1) return "im Zonenbereich";
  return r.dist_pct > 0 ? `${nf(r.dist_pct, 1)} % über der Zone` : `${nf(-r.dist_pct, 1)} % unter der Zone`;
}
function volText(v) {
  if (v == null) return "–";
  return `${nf(v, 1)}× Schnitt` + (v >= 1.5 ? " (stark)" : v >= 1 ? " (normal+)" : " (schwach)");
}
function cardHtml(a, i) {
  const r = tfOf(a);
  return `<button class="card" data-asset="${esc(a.symbol)}"><div class="top"><b>${esc(a.symbol)}</b>${badge(r)}</div>
    <div class="sub">${esc(a.name)} · ${esc(distText(r))}</div><canvas data-mini="${esc(a.symbol)}"></canvas>
    <div class="sub">Vol ${volText(r.vol_ratio)} · 3M ${pct(a.perf_3m, 0)}${r.trend_ok ? " · Trend ok" : ""}</div></button>`;
}
function paintMinis(root) {
  const by = Object.fromEntries(STATE.data.assets.map((a) => [a.symbol, a]));
  root.querySelectorAll("canvas[data-mini]").forEach((cv) => drawChart(cv, by[cv.dataset.mini], { mini: true }));
}
function bindCards(root) {
  root.querySelectorAll("[data-asset]").forEach((el) => el.addEventListener("click", () => openAsset(el.dataset.asset)));
}
function openAsset(symbol) {
  STATE.filters = { sector: "", status: "", trend: false, near: false };
  STATE.idx = Math.max(0, filtered().findIndex((a) => a.symbol === symbol));
  show("charts");
}

function viewToday() {
  const list = sortedAssets(visible());
  const groups = [
    [3, "Umkehr bestätigt", list.filter((a) => tfOf(a).status === 3)],
    [2, "Umkehr-Kerze gesehen, wartet auf Bestätigung", list.filter((a) => tfOf(a).status === 2)],
    [1, "Im Zonenbereich", list.filter((a) => tfOf(a).status === 1)],
    [0, "Nah dran (bis 5 % über der Zone, Trend ok)", list.filter((a) => tfOf(a).status === 0 && tfOf(a).trend_ok && tfOf(a).dist_pct >= 0 && tfOf(a).dist_pct <= 5)],
  ];
  const rot = STATE.data.rotation;
  const mood = rot.mood ? `${rot.mood.label} (Offensiv minus Defensiv: ${pct(rot.mood.spread, 1)})` : "–";
  let html = `<div class="stats">${groups.map(([s, t, l]) => `<div class="stat"><b>${l.length}</b>${esc(t)}</div>`).join("")}
    <div class="stat"><b style="font-size:18px">${esc(mood)}</b>Marktstimmung 3M</div></div>
    <p class="muted">Zeitrahmen: ${STATE.tf === "1d" ? "Tageskerzen" : "Wochenkerzen"}. Klick auf eine Karte öffnet den Chart.</p>`;
  for (const [, title, l] of groups) {
    html += `<h2>${esc(title)} (${l.length})</h2>` + (l.length ? `<div class="grid">${l.map(cardHtml).join("")}</div>` : `<p class="muted">Aktuell keine.</p>`);
  }
  const errs = Object.keys(STATE.data.errors);
  if (errs.length) html += `<p class="note">Keine oder fehlerhafte Daten für: ${errs.map(esc).join(", ")}</p>`;
  return html;
}

function viewCharts() {
  const list = filtered();
  const sectors = STATE.data.sectors;
  if (STATE.idx >= list.length) STATE.idx = 0;
  const f = STATE.filters;
  let html = `<div class="toolbar">
    <select id="f-sector"><option value="">Alle Sektoren</option>${sectors.map((s) => `<option value="${s.symbol}" ${f.sector === s.symbol ? "selected" : ""}>${esc(s.name)} (${s.symbol})</option>`).join("")}</select>
    <select id="f-status"><option value="">Alle Status</option>${[1, 2, 3, 0].map((s) => `<option value="${s}" ${String(f.status) === String(s) ? "selected" : ""}>${STATUS[s].label}</option>`).join("")}</select>
    <label class="chk"><input type="checkbox" id="f-trend" ${f.trend ? "checked" : ""}>nur Trend ok</label>
    <label class="chk"><input type="checkbox" id="f-near" ${f.near ? "checked" : ""}>nur nah an der Zone</label>
    <span class="spacer"></span><span class="muted">${list.length} Werte · Pfeiltasten ← → blättern</span>
    <button class="btn" id="prev">←</button><button class="btn" id="next">→</button></div>`;
  if (!list.length) return html + `<p class="muted">Kein Wert passt zu den Filtern.</p>`;
  const a = list[STATE.idx], r = tfOf(a), z = r.zone;
  const potential = z.target && r.last_close ? (z.target / r.last_close - 1) * 100 : null;
  const plan = r.plan;
  html += `<div class="detail"><div class="panel"><div class="toolbar"><h3 style="margin:0">${esc(a.name)} <span class="muted">${esc(a.symbol)} · ${STATE.idx + 1}/${list.length}</span></h3>${badge(r)}</div>
    <canvas id="big"></canvas>
    <p class="note">Blaues Band = Zone (Unterstützung aus dem Volumenprofil). Gelbes Dreieck = Umkehr-Kerze, grünes OK = bestätigt, gelbe Volumenbalken = Signal-Kerzen.</p></div>
    <div class="panel"><h3>${esc(STATUS[r.status].label)}</h3><p class="note" style="margin-top:0">${esc(STATUS[r.status].help)}</p>
    <dl><dt>Kurs</dt><dd>${nf(r.last_close)}</dd>
    <dt>Zone</dt><dd>${nf(z.bottom)} – ${nf(z.top)}</dd>
    <dt>Abstand</dt><dd>${esc(distText(r))}</dd>
    <dt>Ziel (${z.target === z.poc ? "POC" : "VAH"})</dt><dd>${nf(z.target)} (${pct(potential, 1)})</dd>
    <dt>Trend</dt><dd class="${r.trend_ok ? "good" : "bad"}">${r.trend_ok ? "ok" : "nicht ok"}</dd>
    <dt>Volumen</dt><dd>${volText(r.vol_ratio)}</dd>
    <dt>Performance 1M / 3M</dt><dd>${pct(a.perf_1m, 1)} / ${pct(a.perf_3m, 1)}</dd>
    <dt>Daten bis</dt><dd>${esc(a.last_date)}${a.stale ? " (veraltet)" : ""}</dd></dl>
    ${plan ? `<h3 style="margin-top:14px">Plan (Papier-Trade)</h3><dl>
      <dt>Einstieg</dt><dd>${nf(plan.entry)}</dd><dt>Stopp</dt><dd>${nf(plan.stop)}</dd><dt>Ziel</dt><dd>${nf(plan.target)}</dd>
      <dt>CRV brutto / netto</dt><dd>${nf(plan.crv, 1)} / ${plan.net_crv == null ? "–" : nf(plan.net_crv, 1)}</dd>
      <dt>Max-Einstieg</dt><dd>${nf(plan.max_entry)}</dd><dt>Stückzahl</dt><dd>${plan.qty}</dd>
      <dt>Einstieg ok?</dt><dd class="${plan.ok ? "good" : "bad"}">${plan.ok ? "ja" : "zu weit, Limit setzen"}</dd></dl>` : ""}
    ${r.pending ? `<p class="note">Bestätigung, wenn eine Kerze über ${nf(r.pending.trigger)} schließt. Ungültig bei Schluss unter ${nf(r.pending.invalid_below)}.</p>` : ""}
    ${STATE.tf === "1w" ? `<p class="note">Wochenchart: "Trend ok" ist hier nur eingeschränkt aussagekräftig (120-Wochen-Profil).</p>` : ""}
    </div></div>
    <h2>Alle Werte im Überblick</h2><div class="grid" id="minis">${list.map(cardHtml).join("")}</div>`;
  return html;
}

function heatColor(v, max) {
  if (v == null) return "#2a3547";
  const t = Math.max(-1, Math.min(1, v / max)), a = 0.25 + 0.65 * Math.abs(t);
  return t >= 0 ? `rgba(38,166,154,${a})` : `rgba(255,92,138,${a})`;
}
function viewSectors() {
  const rows = STATE.data.sectors, rot = STATE.data.rotation;
  const by = Object.fromEntries(rows.map((r) => [r.symbol, r]));
  const key = STATE.sectorMetric || "perf_3m";
  const max = Math.max(5, ...rows.map((r) => Math.abs(r[key] ?? 0)));
  const tile = (r) => `<div class="tile" style="background:${heatColor(r[key], max)}"><small>${esc(r.symbol)}</small><b>${pct(r[key], 1)}</b>${esc(r.name)}<br><small>3M ${pct(r.perf_3m, 1)} · 1M ${pct(r.perf_1m, 1)}</small></div>`;
  const groups = [["offensiv", "Offensiv (Wachstum, Risiko-an)"], ["zyklisch", "Zyklisch (konjunkturabhängig)"], ["defensiv", "Defensiv (stabile Nachfrage)"]];
  const names = (syms) => syms.map((s) => `${by[s]?.name ?? s} (${s})`).join(", ") || "–";
  let html = `<div class="toolbar"><div class="seg" id="metric">${[["perf_3m", "3 Monate"], ["perf_1m", "1 Monat"], ["rel_3m", "3M vs. Markt"]].map(([k, t]) => `<button data-m="${k}" class="${key === k ? "active" : ""}">${t}</button>`).join("")}</div>
    <span class="muted">Markt = ${esc(STATE.data.benchmark)} (3M: ${pct(rot.benchmark_perf_3m, 1)})</span></div>
    <div class="panel"><h3>Kurz erklärt</h3>
    <p style="margin:4px 0"><b class="good">Es läuft:</b> ${esc(names(rot.leaders))}</p>
    <p style="margin:4px 0"><b class="bad">Es hängt:</b> ${esc(names(rot.laggards))}</p>
    <p style="margin:4px 0"><b>Stimmung:</b> ${rot.mood ? `${esc(rot.mood.label)}. Offensive Sektoren liegen ${nf(Math.abs(rot.mood.spread), 1)} Punkte ${rot.mood.spread >= 0 ? "vor" : "hinter"} den defensiven.` : "–"}</p>
    <p style="margin:4px 0"><b>Wohin dreht der Schwung (letzter Monat):</b></p>
    <div class="arrows">${rot.arrows.length ? rot.arrows.map((p) => `<div class="arrow">${esc(by[p.from]?.name ?? p.from)} <b>→</b> ${esc(by[p.to]?.name ?? p.to)}</div>`).join("") : '<span class="muted">Keine klare Rotation.</span>'}</div>
    <p class="note">Grün = Sektor ist gestiegen, rot = gefallen. Die Pfeile zeigen, wo im letzten Monat Schwung verloren ging (links) und wo er dazukam (rechts). Das ist aus Kursen abgeleitet, keine echten Geldflüsse (dafür bräuchte es Fondsdaten).</p></div>`;
  for (const [g, title] of groups) {
    const items = rows.filter((r) => r.group === g);
    if (items.length) html += `<div class="groupname">${title}</div><div class="heat">${items.map(tile).join("")}</div>`;
  }
  html += `<h2>Tabelle</h2><div class="panel"><table><tr><th>Sektor</th><th>1M</th><th>3M</th><th>3M vs. Markt</th><th>Rotation</th></tr>
    ${[...rows].sort((a, b) => (b.perf_3m ?? -99) - (a.perf_3m ?? -99)).map((r) => `<tr><td>${esc(r.name)} <span class="muted">${r.symbol}</span></td><td>${pct(r.perf_1m)}</td><td>${pct(r.perf_3m)}</td><td>${pct(r.rel_3m)}</td><td class="${(r.rotation ?? 0) >= 0 ? "good" : "bad"}">${pct(r.rotation)}</td></tr>`).join("")}</table>
    <p class="note">Rotation = Monatsleistung gegen den Markt minus ein Drittel der 3-Monats-Leistung gegen den Markt. Plus: der Sektor gewinnt gerade an Schwung.</p></div>`;
  return html;
}
function viewHelp() {
  return `<div class="panel"><h3>So liest du das Dashboard</h3>
  <p><b>Zone:</b> Preisbereich, in dem in den letzten 120 Kerzen viel gehandelt wurde. Fällt der Kurs dorthin zurück, haben dort schon viele gekauft; das kann als Unterstützung wirken (muss aber nicht).</p>
  <p><b>VAL / POC / VAH:</b> Untere Kante, Mitte (meistgehandelter Preis) und obere Kante der Wertzone, in der 70 % des Volumens lagen. Die Zone liegt um den VAL, das Ziel ist der POC.</p>
  <p><b>Umkehr-Kerze:</b> Hammer (langer unterer Docht), bullisches Engulfing oder Key Reversal, jeweils in der Zone. Sie zeigt, dass Käufer einsteigen.</p>
  <p><b>Bestätigung:</b> Erst wenn die nächste Kerze über dem Hoch der Umkehr-Kerze schließt, gilt das Signal. Fällt sie unter das Tief, ist es ungültig.</p>
  <p><b>Volumen:</b> Vergleich mit dem 20-Kerzen-Schnitt. Ab ca. 1,5× ist ein Signal belastbarer, weil mehr Handel dahintersteht.</p>
  <p><b>Trend ok:</b> Kurs über dem 200er-Schnitt und der VAL steigt. Ein Rücksetzer im Aufwärtstrend ist ein besseres Umfeld als ein fallendes Messer.</p>
  <p><b>CRV:</b> Chance-Risiko-Verhältnis: Abstand zum Ziel geteilt durch Abstand zum Stopp. Max-Einstieg ist der höchste Preis, bei dem das Mindest-CRV nach Gebühren noch stimmt.</p>
  <p class="note">Nichts hier ist eine Handelsempfehlung. Erste Signale nur als Papier-Trades festhalten.</p></div>`;
}

// ---------- shell ----------
function show(view) {
  STATE.view = view;
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  render();
}
function render() {
  const app = $("#app");
  if (!STATE.data) return;
  app.innerHTML = { today: viewToday, charts: viewCharts, sectors: viewSectors, help: viewHelp }[STATE.view]();
  bindCards(app);
  if (STATE.view === "today" || STATE.view === "charts") paintMinis(app);
  if (STATE.view === "charts") bindCharts(app);
  if (STATE.view === "sectors") app.querySelectorAll("#metric button").forEach((b) => b.addEventListener("click", () => { STATE.sectorMetric = b.dataset.m; render(); }));
}
function bindCharts(app) {
  const list = filtered();
  const set = (k, v) => { STATE.filters[k] = v; STATE.idx = 0; render(); };
  $("#f-sector")?.addEventListener("change", (e) => set("sector", e.target.value));
  $("#f-status")?.addEventListener("change", (e) => set("status", e.target.value));
  $("#f-trend")?.addEventListener("change", (e) => set("trend", e.target.checked));
  $("#f-near")?.addEventListener("change", (e) => set("near", e.target.checked));
  $("#prev")?.addEventListener("click", () => step(-1));
  $("#next")?.addEventListener("click", () => step(1));
  if (list.length) drawChart($("#big"), list[STATE.idx]);
}
function step(d) {
  const n = filtered().length;
  if (!n) return;
  STATE.idx = (STATE.idx + d + n) % n;
  render();
  window.scrollTo({ top: 0 });
}

async function init() {
  document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => show(b.dataset.view)));
  document.querySelectorAll("#tf-toggle button").forEach((b) => b.addEventListener("click", () => {
    STATE.tf = b.dataset.tf;
    document.querySelectorAll("#tf-toggle button").forEach((x) => x.classList.toggle("active", x === b));
    render();
  }));
  document.addEventListener("keydown", (e) => {
    if (STATE.view !== "charts" || /^(INPUT|SELECT)$/.test(e.target.tagName)) return;
    if (e.key === "ArrowRight") step(1); else if (e.key === "ArrowLeft") step(-1);
  });
  window.addEventListener("resize", () => { if (STATE.data && (STATE.view === "charts" || STATE.view === "today")) render(); });
  try {
    const res = await fetch("data.json", { cache: "no-store" });
    if (!res.ok) throw new Error("HTTP " + res.status);
    STATE.data = await res.json();
  } catch (err) {
    $("#app").innerHTML = `<p class="bad">data.json konnte nicht geladen werden (${esc(err.message)}). Zuerst "python -m src.dashboard.build" ausführen.</p>`;
    return;
  }
  const q = new URLSearchParams(location.search);
  if (q.get("tf") === "1w") { STATE.tf = "1w"; document.querySelectorAll("#tf-toggle button").forEach((x) => x.classList.toggle("active", x.dataset.tf === "1w")); }
  if (["today", "charts", "sectors", "help"].includes(q.get("view"))) { STATE.view = q.get("view"); document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.view === STATE.view)); }
  $("#demo-banner").hidden = !STATE.data.demo;
  const age = (Date.now() - Date.parse(STATE.data.generated_at_utc)) / 36e5;
  $("#meta").textContent = `Stand ${new Date(STATE.data.generated_at_utc).toLocaleString("de-DE")}` + (age > 30 ? " (veraltet!)" : "");
  render();
}
init();
