"use strict";
// Dashboard client. All data goes into the DOM via textContent / attributes, never innerHTML.

const $ = (id) => document.getElementById(id);
const SVG = "http://www.w3.org/2000/svg";
const de = (x, d = 2) => (x == null || isNaN(x) ? "–" : Number(x).toLocaleString("de-DE", { minimumFractionDigits: d, maximumFractionDigits: d }));
const pct = (a, b) => (a / b - 1) * 100;
const sgn = (x) => (x > 0 ? "+" : "") + de(x, 1) + " %";
const DEC_LABEL = { "": "offen", genommen: "Genommen", verworfen: "Verworfen", regelfehler: "Regelfehler" };

function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids) if (c != null) el.append(c);
  return el;
}
function s(tag, attrs = {}) {
  const el = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
}
function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 1800);
}
async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
}

const state = { snap: null, journal: [], sel: null, range: 126 };

// ---------- chart ----------
// Display names: "Seit Tief" = volume profile since the lowest low of the last ~6 months.
const LEVEL_COLOR = { stop: "#FF6B5E", target: "#3DDC97", zone: "#3DDC97", sma: "#5B8DEF", other: "#8A949E" };

// spread label y positions so tags never overlap (min gap in px), keeping order
function spread(items, gap, top, bottom) {
  items.sort((a, b) => a.y - b.y);
  items.forEach((t, i) => { t.ty = Math.max(t.y, top, i ? items[i - 1].ty + gap : top); });
  for (let i = items.length - 1; i >= 0; i--)
    items[i].ty = Math.min(items[i].ty, bottom, i < items.length - 1 ? items[i + 1].ty - gap : bottom);
  return items;
}

function drawChart(c) {
  const box = $("chart");
  box.replaceChildren();
  const mobile = matchMedia("(max-width:760px)").matches;
  const W = mobile ? 420 : 900, H = mobile ? 250 : 380, VH = mobile ? 0 : 70;
  const PR = mobile ? 0 : 90;          // volume profile
  const LG = mobile ? 92 : 150;        // label gutter
  const plotW = W - PR - LG;
  const bars = c.bars.slice(-state.range);
  if (!bars.length) return;
  const lo = Math.min(...bars.map((b) => b.l), c.stop) * 0.99;
  const hi = Math.max(...bars.map((b) => b.h), c.target) * 1.01;
  const y = (p) => 8 + (H - 16) * (1 - (p - lo) / (hi - lo));
  const step = plotW / bars.length;
  const x = (i) => i * step + step / 2;
  const svg = s("svg", { viewBox: `0 0 ${W} ${H + VH}`, class: "chart", role: "img",
    "aria-label": `Tageschart ${c.name}: Kurs ${de(c.close)}, Boden ${de(c.zone_price)}, Stop ${de(c.stop)}, Ziel ${de(c.target)}` });

  // volume profile (calendar year) at the far right
  if (PR && c.profile.length) {
    const maxV = Math.max(...c.profile.map((p) => p.v));
    for (const p of c.profile) {
      if (p.hi < lo || p.lo > hi) continue;
      const y1 = y(Math.min(p.hi, hi)), y2 = y(Math.max(p.lo, lo));
      const w = (p.v / maxV) * (PR - 8);
      const inZone = p.hi >= c.zone_price && p.lo <= c.close;
      svg.append(s("rect", { x: W - w, y: y1, width: w, height: Math.max(1, y2 - y1 - 1),
        fill: inZone ? "rgba(61,220,151,.35)" : "rgba(155,164,173,.16)" }));
    }
  }
  // collect every horizontal level once (same price = one tag)
  const sma = c.sma30w.filter((p) => p.d >= bars[0].d);
  const tags = [
    { p: c.target, name: "Ziel", kind: "target" },
    { p: c.zone_price, name: "Boden", kind: "zone" },
    { p: c.stop, name: "Stop", kind: "stop" },
  ];
  if (!mobile) {
    for (const l of c.levels) {
      if (l.price < lo || l.price > hi || l.name === "30-W-Linie") continue;
      if (Math.abs(l.price - c.zone_price) < 1e-6 || Math.abs(l.price - c.target) < 1e-6) continue;
      tags.push({ p: l.price, name: l.name, kind: "other" });
    }
    if (sma.length) tags.push({ p: sma[sma.length - 1].v, name: "30-W-Linie", kind: "sma" });
  }
  // faint lines for the other zones, dashed for stop/target, band for the floor
  for (const t of tags) {
    if (t.kind === "other") svg.append(s("line", { x1: 0, x2: plotW, y1: y(t.p), y2: y(t.p), stroke: "#2B333B", "stroke-width": 1 }));
  }
  svg.append(s("rect", { x: 0, width: plotW, y: y(c.zone_price * 1.004), height: Math.max(3, y(c.zone_price * 0.996) - y(c.zone_price * 1.004)), fill: "rgba(61,220,151,.16)" }));
  for (const [p, col] of [[c.stop, LEVEL_COLOR.stop], [c.target, LEVEL_COLOR.target]])
    svg.append(s("line", { x1: 0, x2: plotW, y1: y(p), y2: y(p), stroke: col, "stroke-width": 1.4, "stroke-dasharray": "6 5" }));
  if (sma.length > 1) {
    const idx = (d) => { const i = bars.findIndex((b) => b.d >= d); return i < 0 ? bars.length - 1 : i; };
    svg.append(s("polyline", { points: sma.map((p) => `${x(idx(p.d))},${y(p.v)}`).join(" "), fill: "none", stroke: LEVEL_COLOR.sma, "stroke-width": 1.5 }));
  }
  // candles
  const bw = Math.max(1, step * 0.6);
  bars.forEach((b, i) => {
    const up = b.c >= b.o, col = up ? "#3DDC97" : "#FF6B5E";
    svg.append(s("line", { x1: x(i), x2: x(i), y1: y(b.h), y2: y(b.l), stroke: col, "stroke-width": 1 }));
    svg.append(s("rect", { x: x(i) - bw / 2, width: bw, y: y(Math.max(b.o, b.c)), height: Math.max(1, Math.abs(y(b.o) - y(b.c))), fill: col }));
  });
  // current price marker
  tags.push({ p: c.close, name: "Kurs", kind: "price" });

  // tags in the gutter: thin connector from the level to a pill that never overlaps another
  const gap = mobile ? 17 : 19;
  for (const t of spread(tags.map((t) => ({ ...t, y: y(t.p) })), gap, 10, H - 10)) {
    const col = t.kind === "price" ? "#E6EAEE" : LEVEL_COLOR[t.kind];
    const gx = plotW + 6;
    svg.append(s("polyline", { points: `${plotW},${t.y} ${gx},${t.y} ${gx + 6},${t.ty}`, fill: "none", stroke: col, "stroke-width": 1, opacity: t.kind === "other" ? 0.5 : 0.9 }));
    const pill = s("rect", { x: gx + 6, y: t.ty - 8, width: LG - 16, height: 16, rx: 4,
      fill: t.kind === "price" ? "#E6EAEE" : t.kind === "other" ? "#1B2127" : "rgba(20,24,29,.95)",
      stroke: t.kind === "other" || t.kind === "price" ? "none" : col, "stroke-width": 1 });
    svg.append(pill);
    const label = mobile ? de(t.p) : `${t.name} ${de(t.p)}`;
    const tx = s("text", { x: gx + 11, y: t.ty + 4, "font-size": mobile ? 10.5 : 11,
      fill: t.kind === "price" ? "#0B0D10" : t.kind === "other" ? "#AEB6BE" : col,
      "font-weight": t.kind === "other" ? 400 : 600 });
    tx.textContent = label;
    svg.append(tx);
  }
  // volume
  if (VH) {
    const maxV = Math.max(...bars.map((b) => b.v)) || 1;
    svg.append(s("line", { x1: 0, x2: W, y1: H + 2, y2: H + 2, stroke: "#232A31" }));
    bars.forEach((b, i) => {
      const vh = (b.v / maxV) * (VH - 8);
      svg.append(s("rect", { x: x(i) - bw / 2, width: bw, y: H + VH - vh, height: vh, fill: b.c >= b.o ? "#2E6B52" : "#7A3B35" }));
    });
  }
  box.append(svg);
}

// ---------- today ----------
function all() { return [...state.snap.candidates, ...state.snap.near_misses]; }

function renderSelected() {
  const c = state.sel;
  if (!c) {
    $("c-title").textContent = "Heute kein Kandidat";
    $("c-sub").textContent = "";
    $("chart").replaceChildren(h("div", { class: "empty", text: "Die Regeln haben heute keinen Wert durchgelassen." }));
    $("levels").replaceChildren();
    $("decide").hidden = true;
    return;
  }
  $("c-title").textContent = `${c.name} · ${c.symbol}`;
  $("c-sub").textContent = `${de(c.close)} ${c.currency} · ${sgn(-c.dip_pct)} vom 20T-Hoch · CRV ${de(c.crv, 1)}`;
  drawChart(c);
  const lv = [
    ["Einstieg", de(c.close), "Schluss", "entry", ""],
    ["Boden", de(c.zone_price), `${c.zone} · ${sgn(pct(c.zone_price, c.close))}`, "", ""],
    ["Stop", de(c.stop), sgn(pct(c.stop, c.close)), "", "rd"],
    ["Ziel", de(c.target), `${sgn(pct(c.target, c.close))} · ${c.target_name}`, "", "ac"],
  ];
  $("levels").replaceChildren(...lv.map(([l, v, sub, cls, col]) =>
    h("div", { class: cls }, h("span", { text: l }), h("b", { class: col, text: v }), h("span", { text: sub }))));
  // journal box only for real candidates (near misses are not in the journal)
  const row = state.journal.find((r) => r.date === c.date && r.symbol === c.symbol);
  $("decide").hidden = c.status !== "kandidat" || !row;
  if (row) {
    $("d-cap").textContent = `Journal · ${c.name}` + (row.decision ? ` · ${DEC_LABEL[row.decision]}` : "");
    $("reason").value = row.reason || "";
    document.querySelectorAll("#decide [data-d]").forEach((b) => b.classList.toggle("on", b.dataset.d === row.decision));
  }
  $("risk").replaceChildren(...riskRows(c));
  document.querySelectorAll("#cands tr").forEach((tr) => tr.classList.toggle("sel", tr.dataset.pick === c.symbol));
}

function riskRows(c) {
  const r = state.snap.rules;
  const rows = [
    ["Konto", `${de(r.account_eur, 0)} €`],
    ["Risiko je Trade", `${de(r.risk_per_trade_eur, 0)} €`],
    ["Max. Positionen", `${r.max_positions}`],
    ["Verlustgrenze", `${de(r.loss_limit_eur, 0)} €`],
  ];
  if (c) {
    rows.push([`Stück ${c.symbol}`, `${c.shares}`]);
    rows.push(["Risiko real", `${de(c.real_risk)} ${c.currency === "EUR" ? "€" : "$"}`]);
  }
  return rows.map(([a, b]) => h("div", { class: "kv" }, h("span", { class: "mu", text: a }), h("span", { class: "num", text: b })));
}

function spark(values) {
  const svg = s("svg", { viewBox: "0 0 80 28", width: 80, height: 28, "aria-hidden": "true" });
  if (values.length < 2) return svg;
  const mn = Math.min(...values), mx = Math.max(...values);
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * 80},${26 - ((v - mn) / (mx - mn || 1)) * 24}`).join(" ");
  svg.append(s("polyline", { points: pts, fill: "none", stroke: "#3DDC97", "stroke-width": 1.5 }));
  return svg;
}

function renderToday() {
  const sn = state.snap;
  $("date").textContent = new Date(sn.date).toLocaleDateString("de-DE", { weekday: "short", day: "2-digit", month: "2-digit", year: "numeric" });
  const run = new Date(sn.generated_at);
  const stale = (Date.now() - run.getTime()) / 36e5 > 30;
  $("run").replaceChildren(h("span", { class: "dot" + (stale || sn.issues.length ? " warn" : "") }),
    `Lauf ${run.toLocaleString("de-DE", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}` + (sn.issues.length ? ` · ${sn.issues.length} Datenhinweis(e)` : ""));
  $("run").title = sn.issues.join("\n");

  $("cands").replaceChildren(...(all().length ? all().map((c) =>
    h("tr", { "data-pick": c.symbol, class: c.status === "kandidat" ? "" : "dim", onclick: () => { state.sel = c; renderSelected(); } },
      h("td", {}, h("b", { text: c.name }), " ", h("span", { class: "mu", text: c.symbol })),
      h("td", { class: "r", text: de(c.close) }), h("td", { class: "r", text: de(c.zone_price) }),
      h("td", { class: "r rd", text: de(c.stop) }), h("td", { class: "r ac", text: de(c.target) }),
      h("td", { class: "r", text: de(c.crv, 1) }),
      h("td", { class: "mu", text: c.status === "kandidat" ? "Kandidat" : "knapp verfehlt" })))
    : [h("tr", {}, h("td", { colspan: 7, class: "empty", text: "Keine Kandidaten heute." }))]));

  const f = Object.entries(sn.funnel);
  $("funnel").replaceChildren(...f.map(([k, v]) => h("div", {}, h("b", { text: String(v) }), h("span", { text: k }))));

  $("weekly").replaceChildren(...(sn.weekly.length ? sn.weekly.map((w) =>
    h("div", { class: "wk" }, h("span", {}, w.name, h("small", { text: w.symbol })),
      h("span", { class: "ac num", text: w.rs == null ? "–" : sgn(w.rs * 100) }), spark(w.spark)))
    : [h("div", { class: "empty", text: "Keine Phase-2-Werte." })]));

  if (!state.sel || !all().some((c) => c.symbol === state.sel.symbol)) state.sel = sn.candidates[0] || null;
  else state.sel = all().find((c) => c.symbol === state.sel.symbol);
  $("risk").replaceChildren(...riskRows(state.sel));
  renderSelected();
}

async function decideToday(decision) {
  const c = state.sel;
  try {
    await api("/api/journal", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ date: c.date, symbol: c.symbol, decision, reason: $("reason").value }) });
    toast(`Gespeichert: ${DEC_LABEL[decision]}`);
    await loadJournal();
    renderSelected();
  } catch (e) { toast(`Fehler: ${e.message}`); }
}

// ---------- journal ----------
function renderJournal() {
  const rows = state.journal;
  const count = (d) => rows.filter((r) => r.decision === d).length;
  const rated = count("genommen") + count("verworfen");
  $("jstats").replaceChildren(...[["Bewertet", `${rated} / 30`], ["Genommen", count("genommen")], ["Verworfen", count("verworfen")], ["Offen", count("")], ["Regelfehler", count("regelfehler")]]
    .map(([l, v]) => h("div", {}, h("b", { text: String(v) }), h("span", { text: l }))));
  $("jprog").style.width = `${Math.min(100, (rated / 30) * 100)}%`;
  $("jprog-t").textContent = rated >= 30 ? "Genug Fälle: Auswertung Regel gegen Auge möglich." : `Noch ${30 - rated} bewertete Fälle bis zur ersten Auswertung. Regelfehler zählen nicht.`;

  const f = $("jfilter").value;
  const shown = rows.filter((r) => f === "all" || r.decision === f);
  $("jbody").replaceChildren(...(shown.length ? shown.map(jrow) : [h("tr", {}, h("td", { colspan: 9, class: "empty", text: rows.length ? "Keine Einträge für diesen Filter." : "Das Journal ist noch leer. Neue Kandidaten landen hier automatisch." }))]));
}

// journal numbers are stored with decimal comma ("207,7")
const csvNum = (v, d = 2) => de(parseFloat(String(v).replace(",", ".")), d);

function jrow(r) {
  const sel = h("select", { "aria-label": `Entscheidung ${r.symbol} ${r.date}` },
    ...Object.entries(DEC_LABEL).map(([v, l]) => h("option", { value: v, text: l, selected: v === r.decision })));
  const inp = h("input", { value: r.reason || "", maxlength: 300, placeholder: "Grund", "aria-label": `Grund ${r.symbol}` });
  const save = h("button", { class: "btn", style: "flex:none;padding:0 14px", text: "Speichern", onclick: async () => {
    try {
      await api("/api/journal", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ date: r.date, symbol: r.symbol, decision: sel.value, reason: inp.value }) });
      toast("Gespeichert");
      await loadJournal();
      renderJournal();
    } catch (e) { toast(`Fehler: ${e.message}`); }
  } });
  const d = new Date(r.date).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "2-digit" });
  return h("tr", { class: "jrow num" },
    h("td", { class: "mu", text: d }),
    h("td", { class: "full-m" }, h("b", { text: r.name }), " ", h("span", { class: "mu", text: r.symbol })),
    h("td", { class: "r", "data-label": "Kurs", text: csvNum(r.close) }), h("td", { class: "r rd", "data-label": "Stop", text: csvNum(r.stop) }),
    h("td", { class: "r ac", "data-label": "Ziel", text: csvNum(r.target) }), h("td", { class: "r", "data-label": "CRV", text: csvNum(r.crv, 1) }),
    h("td", { class: "full" }, sel), h("td", { class: "full" }, inp), h("td", { class: "full" }, save));
}

// ---------- boot ----------
async function loadJournal() { state.journal = await api("/api/journal"); }

function show(view) {
  document.querySelectorAll("nav.tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.view === view)));
  $("view-today").hidden = view !== "today";
  $("view-journal").hidden = view !== "journal";
  if (view === "journal") renderJournal();
  history.replaceState(null, "", view === "journal" ? "#journal" : "#");
}

document.querySelectorAll("nav.tabs button").forEach((b) => b.addEventListener("click", () => show(b.dataset.view)));
document.querySelectorAll("#range button").forEach((b) => b.addEventListener("click", () => {
  state.range = Number(b.dataset.n);
  document.querySelectorAll("#range button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
  if (state.sel) drawChart(state.sel);
}));
document.querySelectorAll("#decide [data-d]").forEach((b) => b.addEventListener("click", () => decideToday(b.dataset.d)));
$("jfilter").addEventListener("change", renderJournal);
let rz; addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => state.sel && drawChart(state.sel), 150); });

(async () => {
  try {
    await loadJournal();
    state.snap = await api("/api/snapshot");
    renderToday();
  } catch (e) {
    $("view-today").replaceChildren(h("div", { class: "card empty", style: "flex:1", text: e.message }));
  }
  show(location.hash === "#journal" ? "journal" : "today");
})();
