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

// ---------- items and marks ----------
// Two kinds of selectable items: "trade" (dip candidate or near miss, has stop/target/floor)
// and "watch" (any stock from the weekly scan, chart and zones only).
const COL = { stop: "#FF6B5E", target: "#3DDC97", zone: "#3DDC97", sma: "#5B8DEF", other: "#8A949E", price: "#E6EAEE",
  breakout: "#3DDC97", exit: "#F5B84B", entry: "#C9D0D6" };
const F3_STATUS = { neu: "Kauf zur Eröffnung", offen: "Modell offen", ausstieg: "Verkauf zur Eröffnung" };
// a new breakout that is not tradable with whole shares at 15 EUR risk is to be skipped
const f3Skip = (it) => it.kind === "f3" && it.status === "neu" && !it.shares;
const f3Label = (it) => (f3Skip(it) ? "Überspringen: kein ganzes Stück" : F3_STATUS[it.status]);
const SAME = (a, b) => Math.abs(a - b) < 0.006 * Math.max(1, b / 100);

function tradeItem(c) { return { ...c, kind: "trade" }; }
function f3Item(x) { return { ...x, kind: "f3" }; }
function watchItem(w) {
  return { kind: "watch", symbol: w.symbol, name: w.name, close: w.last, currency: w.currency, dip_pct: w.dip_pct,
    rs: w.rs, stage: w.stage, sma30: w.sma30, earnings: w.earnings, earnings_warning: w.earnings_warning, levels: w.levels, bars: w.bars, profile: w.profile, sma30w: w.sma30w };
}

// every horizontal mark once; zones on the same price as target/floor are merged into that mark
function marks(it) {
  const out = [{ name: "Kurs", sub: "", p: it.close, kind: "price" }];
  const used = new Set();
  if (it.kind === "trade") {
    const extra = (p) => it.levels.filter((l, i) => SAME(l.price, p) && !used.has(i) && used.add(i)).map((l) => l.name);
    out.push({ name: "Ziel", sub: extra(it.target).join(", "), p: it.target, kind: "target" });
    out.push({ name: "Boden", sub: extra(it.zone_price).join(", "), p: it.zone_price, kind: "zone" });
    out.push({ name: "Stop", sub: "", p: it.stop, kind: "stop" });
  }
  if (it.kind === "f3") {
    out.push({ name: "Ausbruch", sub: "20T-Hoch", p: it.breakout, kind: "breakout" });
    out.push({ name: "Ausstieg", sub: "Schluss unter 20T-Tief", p: it.exit_level, kind: "exit" });
    out.push({ name: "Stop", sub: "3 ATR", p: it.stop, kind: "stop" });
    if (it.entry) out.push({ name: "Einstieg", sub: `Modell ${new Date(it.entry_date).toLocaleDateString("de-DE")}`, p: it.entry, kind: "entry" });
    out.push({ name: "200-Tage-Linie", sub: "", p: it.sma200, kind: "other" });
  }
  it.levels.forEach((l, i) => {
    if (!used.has(i)) out.push({ name: l.name, sub: "", p: l.price, kind: l.name === "30-W-Linie" ? "sma" : "other" });
  });
  return out;
}

// ---------- chart ----------
function spread(items, gap, top, bottom) {
  items.sort((a, b) => a.y - b.y);
  items.forEach((t, i) => { t.ty = Math.max(t.y, top, i ? items[i - 1].ty + gap : top); });
  for (let i = items.length - 1; i >= 0; i--)
    items[i].ty = Math.min(items[i].ty, bottom, i < items.length - 1 ? items[i + 1].ty - gap : bottom);
  return items;
}

function drawChart(it) {
  const box = $("chart");
  box.replaceChildren();
  const mobile = matchMedia("(max-width:760px)").matches;
  const trade = it.kind === "trade";
  const W = mobile ? 420 : 900, H = mobile ? 250 : 380, VH = mobile ? 0 : 70;
  const PR = mobile ? 0 : 80, LG = mobile ? 70 : 170;
  const plotW = W - PR - LG;
  const bars = it.bars.slice(-state.range);
  if (!bars.length) return;
  const ms = marks(it);
  const f3 = it.kind === "f3";
  const keyPrices = trade ? [it.stop, it.target] : f3 ? [it.stop, it.exit_level, it.breakout] : [];
  const lo = Math.min(...bars.map((b) => b.l), ...keyPrices) * 0.99;
  const hi = Math.max(...bars.map((b) => b.h), ...keyPrices) * 1.01;
  const y = (p) => 8 + (H - 16) * (1 - (p - lo) / (hi - lo));
  const step = plotW / bars.length, x = (i) => i * step + step / 2;
  const svg = s("svg", { viewBox: `0 0 ${W} ${H + VH}`, class: "chart", role: "img",
    "aria-label": `Tageschart ${it.name}, Kurs ${de(it.close)}` + (trade ? `, Boden ${de(it.zone_price)}, Stop ${de(it.stop)}, Ziel ${de(it.target)}` : "") });

  if (PR && it.profile.length) {
    const maxV = Math.max(...it.profile.map((p) => p.v));
    for (const p of it.profile) {
      if (p.hi < lo || p.lo > hi) continue;
      const y1 = y(Math.min(p.hi, hi)), y2 = y(Math.max(p.lo, lo)), w = (p.v / maxV) * (PR - 8);
      const hot = trade && p.hi >= it.zone_price && p.lo <= it.close;
      svg.append(s("rect", { x: W - w, y: y1, width: w, height: Math.max(1, y2 - y1 - 1), fill: hot ? "rgba(61,220,151,.35)" : "rgba(155,164,173,.16)" }));
    }
  }
  // quiet lines for the other zones; a wide invisible line on top shows the name on hover
  for (const m of ms.filter((m) => m.kind === "other" && m.p > lo && m.p < hi)) {
    svg.append(s("line", { x1: 0, x2: plotW, y1: y(m.p), y2: y(m.p), stroke: "#2B333B", "stroke-width": 1 }));
    const hit = s("line", { x1: 0, x2: plotW, y1: y(m.p), y2: y(m.p), stroke: "transparent", "stroke-width": 9, class: "hit" });
    const t = s("title", {}); t.textContent = `${m.name} ${de(m.p)} (${sgn(pct(m.p, it.close))})`;
    hit.append(t); svg.append(hit);
  }
  if (trade) {
    svg.append(s("rect", { x: 0, width: plotW, y: y(it.zone_price * 1.004), height: Math.max(3, y(it.zone_price * 0.996) - y(it.zone_price * 1.004)), fill: "rgba(61,220,151,.16)" }));
    for (const [p, c] of [[it.stop, COL.stop], [it.target, COL.target]])
      svg.append(s("line", { x1: 0, x2: plotW, y1: y(p), y2: y(p), stroke: c, "stroke-width": 1.4, "stroke-dasharray": "6 5" }));
  }
  if (f3) {
    for (const [p, c, w] of [[it.stop, COL.stop, 1.4], [it.exit_level, COL.exit, 1.4], [it.breakout, COL.breakout, 1]])
      svg.append(s("line", { x1: 0, x2: plotW, y1: y(p), y2: y(p), stroke: c, "stroke-width": w, "stroke-dasharray": "6 5" }));
    if (it.entry) svg.append(s("line", { x1: 0, x2: plotW, y1: y(it.entry), y2: y(it.entry), stroke: COL.entry, "stroke-width": 1, "stroke-dasharray": "2 4" }));
  }
  const sma = it.sma30w.filter((p) => p.d >= bars[0].d);
  if (sma.length > 1) {
    const idx = (d) => { const i = bars.findIndex((b) => b.d >= d); return i < 0 ? bars.length - 1 : i; };
    svg.append(s("polyline", { points: sma.map((p) => `${x(idx(p.d))},${y(p.v)}`).join(" "), fill: "none", stroke: COL.sma, "stroke-width": 1.5 }));
  }
  const bw = Math.max(1, step * 0.6);
  bars.forEach((b, i) => {
    const c = b.c >= b.o ? "#3DDC97" : "#FF6B5E";
    svg.append(s("line", { x1: x(i), x2: x(i), y1: y(b.h), y2: y(b.l), stroke: c, "stroke-width": 1 }));
    svg.append(s("rect", { x: x(i) - bw / 2, width: bw, y: y(Math.max(b.o, b.c)), height: Math.max(1, Math.abs(y(b.o) - y(b.c))), fill: c }));
  });

  // tags: trade marks (and the 30-week line on desktop), never the quiet zones
  const tagKinds = trade ? ["price", "target", "zone", "stop"] : f3 ? ["price", "stop", "exit", "breakout", "entry"] : ["price", "sma"];
  if (!mobile && (trade || f3)) tagKinds.push("sma");
  const two = !mobile;
  const th = two ? 30 : 16;
  const tags = spread(ms.filter((m) => tagKinds.includes(m.kind) && m.p > lo && m.p < hi).map((m) => ({ ...m, y: y(m.p) })), th + 4, th / 2 + 2, H - th / 2 - 2);
  for (const t of tags) {
    const c = COL[t.kind], price = t.kind === "price", gx = plotW + 6;
    svg.append(s("polyline", { points: `${plotW},${t.y} ${gx},${t.y} ${gx + 6},${t.ty}`, fill: "none", stroke: c, "stroke-width": 1, opacity: 0.85 }));
    svg.append(s("rect", { x: gx + 6, y: t.ty - th / 2, width: LG - 14, height: th, rx: 5, fill: price ? COL.price : "#14181D", stroke: price ? "none" : c }));
    const l1 = s("text", { x: gx + 13, y: two ? t.ty - 2 : t.ty + 4, "font-size": two ? 12 : 10.5, "font-weight": 600, fill: price ? "#0B0D10" : c });
    l1.textContent = two ? `${t.name} ${de(t.p)}` : de(t.p);
    svg.append(l1);
    if (two) {
      const l2 = s("text", { x: gx + 13, y: t.ty + 10, "font-size": 10, fill: price ? "#3A4048" : "#9BA4AD" });
      l2.textContent = price ? "aktueller Kurs" : [t.sub, sgn(pct(t.p, it.close))].filter(Boolean).join(" · ");
      svg.append(l2);
    }
  }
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

// price ladder: every mark sorted from top to bottom, the current price highlighted
function renderLadder(it) {
  const ms = marks(it).sort((a, b) => b.p - a.p);
  const label = { target: "Ziel", zone: "Boden", stop: "Stop", breakout: "Ausbruch", exit: "Ausstieg", entry: "Einstieg" };
  $("ladder").replaceChildren(...ms.map((m) => {
    const c = COL[m.kind], key = m.kind !== "other";
    return h("div", { class: "rung" + (m.kind === "price" ? " now" : "") },
      h("span", { class: "bar", style: `background:${c}` }),
      h("span", {}, h("span", { class: key ? "b" : "", style: key && m.kind !== "price" ? `color:${c}` : "", text: label[m.kind] || m.name }),
        m.sub ? h("small", { text: ` · ${m.sub}` }) : null),
      h("span", { class: "num r" }, h("b", { text: de(m.p) }), h("small", { text: m.kind === "price" ? "jetzt" : sgn(pct(m.p, it.close)) })));
  }));
}

// ---------- today ----------
function tradeItems() { return [...state.snap.candidates.map(tradeItem), ...state.snap.near_misses.map(tradeItem)]; }

function whyNoSetup(it) {
  const r = state.snap.rules, b = it.bars;
  const prevHigh = Math.max(...b.slice(-21, -1).map((x) => x.h));
  const sma200 = b.length >= 200 ? b.slice(-200).reduce((a, x) => a + x.c, 0) / 200 : null;
  const f3 = sma200 && it.close < sma200 ? `F3: kein Signal, Kurs unter der 200-Tage-Linie (${de(sma200)}).`
    : `F3: kein Ausbruch, Kurs ${de(-pct(it.close, prevHigh), 1)} % unter dem 20-Tage-Hoch (${de(prevHigh)}).`;
  const dip = it.dip_pct < r.dip_min_pct ? `kein Rücksetzer (nur ${de(it.dip_pct, 1)} %, Regel ≥ ${de(r.dip_min_pct, 0)} %)`
    : `Rücksetzer ${de(it.dip_pct, 1)} %, aber kein Boden bis ${de(r.zone_tol_pct, 1)} % darunter`;
  return `${f3} Dip (Beobachtung): ${dip}.`;
}

function renderSelected() {
  const it = state.sel;
  const mobile = matchMedia("(max-width:760px)").matches;
  if (!it) {
    $("c-title").textContent = "Heute kein neuer F3-Ausbruch";
    $("c-sub").textContent = "Klick auf einen Wert in den Listen, um seinen Chart zu sehen.";
    $("chart").replaceChildren(h("div", { class: "empty", text: "Kein Kauf- oder Verkaufssignal heute." }));
    $("earn").hidden = true;
    $("levels").replaceChildren(); $("ladder").replaceChildren(); $("why").hidden = true;
    $("decide").hidden = true;
    $("risk").replaceChildren(...riskRows(null));
    $("turbo").hidden = true;
    return;
  }
  const trade = it.kind === "trade", f3 = it.kind === "f3";
  $("c-title").textContent = (trade ? "Beobachtung · " : "") + `${it.name} · ${it.symbol}`;
  $("c-sub").textContent = trade
    ? `${de(it.close)} ${it.currency} · ${sgn(-it.dip_pct)} vom 20T-Hoch · CRV ${de(it.crv, 1)} · Dip-Regel, nicht handeln`
    : f3 ? `${de(it.close)} ${it.currency} · ${f3Label(it)}` + (it.r_now != null ? ` · ${it.r_now >= 0 ? "+" : ""}${de(it.r_now, 1)} R` : "")
    : `${de(it.close)} ${it.currency} · Phase ${it.stage} · RS ${it.rs == null ? "–" : sgn(it.rs * 100)} · ${sgn(pct(it.close, it.sma30))} zur 30-W-Linie`;
  $("earn").hidden = !it.earnings_warning && !it.earnings;
  $("earn").className = "earn" + (it.earnings_warning ? " warn" : "");
  $("earn").textContent = it.earnings_warning
    ? `${it.earnings_warning}: An diesem Tag kann der Kurs über Nacht unter den Stop springen.`
    : it.earnings ? `Nächste Zahlen: ${new Date(it.earnings).toLocaleDateString("de-DE")}` : "";
  drawChart(it);
  $("levels").hidden = !(trade || f3);
  if (f3) {
    const lv = [[it.entry ? "Einstieg (Modell)" : "Einstieg", de(it.entry || it.close), it.entry ? new Date(it.entry_date).toLocaleDateString("de-DE") : "Schluss, Kauf zur Eröffnung", "entry", ""],
      ["Ausbruch", de(it.breakout), `20T-Hoch · ${sgn(pct(it.breakout, it.close))}`, "", ""],
      ["Stop", de(it.stop), `3 ATR · ${sgn(pct(it.stop, it.close))}`, "", "rd"],
      ["Ausstieg", de(it.exit_level), `Schluss darunter · ${sgn(pct(it.exit_level, it.close))}`, "", ""]];
    $("levels").replaceChildren(...lv.map(([l, v, sub, cls, col]) => h("div", { class: cls }, h("span", { text: l }), h("b", { class: col, text: v }), h("span", { text: sub }))));
  }
  if (trade) {
    const lv = [["Einstieg", de(it.close), "Schluss", "entry", ""], ["Boden", de(it.zone_price), `${it.zone} · ${sgn(pct(it.zone_price, it.close))}`, "", ""],
      ["Stop", de(it.stop), sgn(pct(it.stop, it.close)), "", "rd"], ["Ziel", de(it.target), `${sgn(pct(it.target, it.close))} · ${it.target_name}`, "", "ac"]];
    $("levels").replaceChildren(...lv.map(([l, v, sub, cls, col]) => h("div", { class: cls }, h("span", { text: l }), h("b", { class: col, text: v }), h("span", { text: sub }))));
  }
  document.querySelectorAll(".legend .lg-f3, .legend .lg-dip").forEach((el) => {
    el.hidden = !((f3 && el.classList.contains("lg-f3")) || (trade && el.classList.contains("lg-dip")));
  });
  $("why").hidden = it.checked ? !f3Skip(it) : trade || (f3 && !f3Skip(it));
  if (f3Skip(it)) $("why").textContent = "Schon 1 Aktie riskiert am Stop mehr als 15 €. Diese Signale überspringen: Im Backtest brachten sie im Schnitt etwa 0 R (Zertifikate kosten mehr, als sie bringen).";
  else if (!trade && !f3 && !it.checked) $("why").textContent = whyNoSetup(it);
  renderCheck(it.checked);
  // ladder: always on the phone, on the desktop for watch items (signal items have their tags)
  $("ladder-box").hidden = !(mobile || (!trade && !f3));
  renderLadder(it);

  const row = (trade || f3) && state.journal.find((r) => r.date === it.date && r.symbol === it.symbol);
  $("decide").hidden = !(row && ((trade && it.status === "kandidat") || (f3 && it.status === "neu")));
  if (row) {
    $("d-cap").textContent = `Journal · ${it.name}` + (row.decision ? ` · ${DEC_LABEL[row.decision]}` : "");
    $("reason").value = row.reason || "";
    document.querySelectorAll("#decide [data-d]").forEach((b) => b.classList.toggle("on", b.dataset.d === row.decision));
  }
  $("risk").replaceChildren(...riskRows(f3 || trade ? it : null));
  $("turbo").hidden = f3Skip(it) || (!f3 && !(trade && it.status === "kandidat"));
  if (!$("turbo").hidden && typeof turbo === "function") { tFields(it); turbo(it); }
  document.querySelectorAll("[data-pick]").forEach((el) => el.classList.toggle("sel", el.dataset.pick === `${it.kind}:${it.symbol}`));
}

// ---------- single stock check ----------
function renderCheck(r) {
  const box = $("check");
  box.hidden = !r;
  if (!r) { box.replaceChildren(); return; }
  const mark = (ok) => (ok == null ? "–" : ok ? "✅" : "❌");
  const block = (title, part) => [
    h("div", { class: "cap", style: "margin-top:14px", text: title }),
    h("div", { class: "vd", text: part.text }),
    ...part.checks.map((c) => h("div", { class: "ck" }, h("span", { text: mark(c.ok) }), h("span", { text: c.label }), h("span", { class: "mu", text: c.value })))];
  box.replaceChildren(
    ...(r.in_universe ? [] : [h("div", { class: "tchk info", text: "Nicht im Universum: Die Backtest-Zahlen (Ø R, Profit-Faktor) gelten für das getestete Universum, für diesen Wert sind sie nicht belegt." })]),
    ...r.issues.map((i) => h("div", { class: "tchk info", text: i })),
    ...block("F3-Ausbruch · Backtest bestanden", r.f3),
    ...block("Dip · nur Beobachtung, Backtest durchgefallen", r.dip));
}

async function runCheck(raw) {
  const sym = raw.trim();
  if (!sym) return;
  const btn = $("q-go");
  btn.disabled = true; btn.textContent = "Lade …";
  try {
    const r = await api(`/api/check?symbol=${encodeURIComponent(sym)}`);
    const base = { symbol: r.symbol, name: r.name, currency: r.currency, earnings: r.earnings, earnings_warning: r.earnings_warning,
      levels: r.levels, bars: r.bars, profile: r.profile, sma30w: r.sma30w, checked: r };
    let it;
    if (r.f3.signal) it = { ...r.f3.signal, ...base, kind: "f3" };
    else if (r.dip.candidate) it = { ...r.dip.candidate, ...base, kind: "trade" };
    else it = { ...base, kind: "watch", close: r.close, dip_pct: r.dip_pct, rs: r.rs, stage: r.stage, sma30: r.sma30 };
    select(it);
    show("today");
  } catch (e) { toast(`Fehler: ${e.message}`); }
  finally { btn.disabled = false; btn.textContent = "Prüfen"; }
}
$("q").addEventListener("submit", (e) => { e.preventDefault(); runCheck($("q-in").value); });

function riskRows(c) {
  const r = state.snap.rules;
  const rows = [["Konto", `${de(r.account_eur, 0)} €`], ["Risiko je Trade", `${de(r.risk_per_trade_eur, 0)} €`],
    ["Max. Positionen", `${r.max_positions}`], ["Verlustgrenze", `${de(r.loss_limit_eur, 0)} €`]];
  if (c) {
    const cur = c.kind === "f3" || c.currency === "EUR" ? "€" : "$";  // F3 sizing is in EUR (USD via EURUSD)
    rows.push([`Stück ${c.symbol}`, c.shares ? `${c.shares}` : "0 (überspringen)"]);
    rows.push(["Risiko real", `${de(c.real_risk)} ${cur}`]);
    if (c.position_value != null) rows.push(["Positionswert", `${de(c.position_value, 0)} ${cur}`]);
  }
  return rows.map(([a, b]) => h("div", { class: "kv" }, h("span", { class: "mu", text: a }), h("span", { class: "num", text: b })));
}

function spark(values) {
  const svg = s("svg", { viewBox: "0 0 80 28", width: 80, height: 28, "aria-hidden": "true" });
  if (values.length < 2) return svg;
  const mn = Math.min(...values), mx = Math.max(...values);
  svg.append(s("polyline", { points: values.map((v, i) => `${(i / (values.length - 1)) * 80},${26 - ((v - mn) / (mx - mn || 1)) * 24}`).join(" "), fill: "none", stroke: "#3DDC97", "stroke-width": 1.5 }));
  return svg;
}

function select(it) {
  state.sel = it;
  renderSelected();
  if (matchMedia("(max-width:760px)").matches) $("chart").scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderToday() {
  const sn = state.snap;
  $("date").textContent = new Date(sn.date).toLocaleDateString("de-DE", { weekday: "short", day: "2-digit", month: "2-digit", year: "numeric" });
  const run = new Date(sn.generated_at);
  const stale = (Date.now() - run.getTime()) / 36e5 > 30;
  const warn = sn.issues.filter((i) => !/ignoriert/.test(i));
  $("run").replaceChildren(h("span", { class: "dot" + (stale || warn.length ? " warn" : "") }),
    `Lauf ${run.toLocaleString("de-DE", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}` + (sn.issues.length ? ` · ${sn.issues.length} Datenhinweis(e)` : ""));
  $("run").title = sn.issues.join("\n");

  const f3s = (sn.f3 || []).map(f3Item);
  const stCls = { neu: "neu", ausstieg: "aus", offen: "" };
  $("f3rows").replaceChildren(...(f3s.length ? f3s.map((c) =>
    h("tr", { "data-pick": `f3:${c.symbol}`, tabindex: 0, onclick: () => select(c), onkeydown: (e) => { if (e.key === "Enter") select(c); } },
      h("td", {}, h("b", { text: c.name }), " ", h("span", { class: "mu", text: c.symbol }),
        c.earnings_warning ? h("span", { class: "chip", title: c.earnings_warning, text: "Zahlen" }) : null),
      h("td", { class: "r", text: de(c.close) }), h("td", { class: "r rd", text: de(c.stop) }),
      h("td", { class: "r desk", text: de(c.exit_level) }), h("td", { class: "r desk", text: c.shares ? String(c.shares) : "–" }),
      h("td", {}, h("span", { class: `st ${f3Skip(c) ? "" : stCls[c.status]}`, text: f3Label(c) + (c.r_now != null ? ` ${c.r_now >= 0 ? "+" : ""}${de(c.r_now, 1)} R` : "") }))))
    : [h("tr", {}, h("td", { colspan: 6, class: "empty", text: "Kein Signal und keine Modellposition." }))]));

  const items = tradeItems();
  $("obs-n").textContent = `· ${sn.candidates.length} Kandidat(en)`;
  $("cands").replaceChildren(...(items.length ? items.map((c) =>
    h("tr", { "data-pick": `trade:${c.symbol}`, class: c.status === "kandidat" ? "" : "dim", tabindex: 0, onclick: () => select(c),
      onkeydown: (e) => { if (e.key === "Enter") select(c); } },
      h("td", {}, h("b", { text: c.name }), " ", h("span", { class: "mu", text: c.symbol }),
        c.earnings_warning ? h("span", { class: "chip", title: c.earnings_warning, text: "Zahlen" }) : null),
      h("td", { class: "r", text: de(c.close) }), h("td", { class: "r", text: de(c.zone_price) }),
      h("td", { class: "r rd", text: de(c.stop) }), h("td", { class: "r ac", text: de(c.target) }),
      h("td", { class: "r", text: de(c.crv, 1) }), h("td", { class: "mu", text: c.status === "kandidat" ? "Kandidat" : "knapp verfehlt" })))
    : [h("tr", {}, h("td", { colspan: 7, class: "empty", text: "Keine Kandidaten heute." }))]));

  $("funnel").replaceChildren(...Object.entries(sn.funnel).map(([k, v]) => h("div", {}, h("b", { text: String(v) }), h("span", { text: k }))));

  $("weekly").replaceChildren(...(sn.weekly.length ? sn.weekly.map((w) => {
    const it = watchItem(w);
    return h("button", { class: "wk", "data-pick": `watch:${w.symbol}`, onclick: () => select(it) },
      h("span", {}, w.name, w.earnings_warning ? h("span", { class: "chip", title: w.earnings_warning, text: "Zahlen" }) : null, h("small", { text: w.symbol })),
      h("span", { class: "ac num", text: w.rs == null ? "–" : sgn(w.rs * 100) }), spark(w.spark));
  }) : [h("div", { class: "empty", text: "Keine Phase-2-Werte." })]));

  const pool = [...f3s, ...items, ...sn.weekly.map(watchItem)];
  const keep = state.sel && pool.find((p) => p.kind === state.sel.kind && p.symbol === state.sel.symbol);
  state.sel = keep || f3s.find((c) => c.status === "neu") || f3s.find((c) => c.status === "ausstieg") || null;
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
  const st = $("jstrat").value;
  const rows = state.journal.filter((r) => st === "all" || (r.strategy || "dip") === st);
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
    h("td", { class: "full-m" }, h("b", { text: r.name }), " ", h("span", { class: "mu", text: r.symbol }),
      h("span", { class: "tagx", text: (r.strategy || "dip") === "f3" ? "F3" : "Dip" })),
    h("td", { class: "r", "data-label": "Kurs", text: csvNum(r.close) }), h("td", { class: "r rd", "data-label": "Stop", text: csvNum(r.stop) }),
    h("td", { class: "r ac", "data-label": "Ziel", text: r.strategy === "f3" ? "–" : csvNum(r.target) }),
    h("td", { class: "r", "data-label": "CRV", text: r.strategy === "f3" ? "–" : csvNum(r.crv, 1) }),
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
$("jstrat").addEventListener("change", renderJournal);
let rz; addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => state.sel && renderSelected(), 150); });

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

// ---------- turbo calculator ----------
// Long knock-out on the signal: entry = signal close, stop = signal stop, sizing for the fixed risk.
// Assumptions: delta 1, constant premium, stop executed at the level (gaps can be worse).
const T_KEY = "turbo-v1";
const T_DEF = { fee: "1", spread: "0,01", rate: "4", days: "14", fx: "1,16" };
let tStore = { global: { ...T_DEF }, sym: {} };
try { tStore = { ...tStore, ...JSON.parse(localStorage.getItem(T_KEY) || "{}") }; } catch (e) { /* storage unavailable */ }
if (tStore.global && tStore.global.rate === "6") tStore.global.rate = "4";  // old default; the RWE mini future adjusts at 4 % p.a.
const tSave = () => { try { localStorage.setItem(T_KEY, JSON.stringify(tStore)); } catch (e) { /* storage unavailable */ } };
const num = (v) => { const t = String(v || "").trim().replace(/\s/g, ""); if (!t) return NaN;
  const n = Number(t.includes(",") ? t.replace(/\./g, "").replace(",", ".") : t); return isFinite(n) ? n : NaN; };

function tFields(it) {
  const g = tStore.global, p = tStore.sym[it.symbol] || {};
  $("t-ko").value = p.ko || ""; $("t-ratio").value = p.ratio || ""; $("t-ask").value = p.ask || "";
  $("t-buy").value = p.buy || ""; $("t-qty").value = p.qty || ""; $("t-bid").value = p.bid || "";
  tMode = p.mode || (it.kind === "f3" && it.status !== "neu" ? "pos" : "plan");
  tModeUi();
  $("t-fee").value = g.fee; $("t-spread").value = g.spread; $("t-rate").value = g.rate; $("t-days").value = g.days; $("t-fx").value = g.fx;
  $("t-fx-l").hidden = it.currency === "EUR";
}

function turbo(it) {
  if (tMode === "pos") return turboPos(it);
  const box = $("t-out");
  const fx = it.currency === "EUR" ? 1 : num($("t-fx").value);
  const ko = num($("t-ko").value), ratio = num($("t-ratio").value);
  const fee = num($("t-fee").value) || 0, spr = num($("t-spread").value) || 0;
  const rate = (num($("t-rate").value) || 0) / 100, days = num($("t-days").value) || 0;
  const risk = state.snap.rules.risk_per_trade_eur, costCap = risk / 5;
  const entry = it.kind === "f3" && it.entry ? it.entry : it.close, stop = it.stop;
  const row = (a, b, cls) => h("div", { class: "kv" }, h("span", { class: "mu", text: a }), h("span", { class: cls || "", text: b }));
  const chk = (cls, text) => h("div", { class: `tchk ${cls}`, text });
  if (!(ko > 0) || !(ratio > 0) || !(fx > 0)) { box.replaceChildren(chk("info", "KO-Schwelle und Bezugsverhältnis eintragen, dann rechnet die Karte.")); return; }
  if (ko >= stop) { box.replaceChildren(chk("no", `Die KO-Schwelle (${de(ko)}) muss unter dem Stop (${de(stop)}) liegen, sonst ist das Produkt vor dem Stop wertlos.`)); return; }
  const fair = (entry - ko) * ratio / fx;
  const ask = num($("t-ask").value) > 0 ? num($("t-ask").value) : fair;
  const lossPer = (entry - stop) * ratio / fx + spr;                   // EUR per certificate at the stop
  const n = Math.max(0, Math.floor((risk - 2 * fee) / lossPer));
  const invest = n * ask + fee;
  const stopProd = ask - (entry - stop) * ratio / fx;
  const lossEur = n * lossPer + 2 * fee;
  const koDist = entry - ko, stopDist = entry - stop;
  const fin = n * ko * ratio / fx * rate * days / 365;                 // strike drifts up by the financing rate
  const costs = 2 * fee + n * spr + fin;
  const lev = ask > 0 ? entry * ratio / fx / ask : NaN;
  // comparison: the share itself, as a fraction
  const shareRisk = (entry - stop) / fx, frac = risk / shareRisk, fracVal = frac * entry / fx;
  if (n < 1) { box.replaceChildren(chk("no", `Ein Stück verliert am Stop schon ${de(lossPer + 2 * fee)} € inklusive Gebühren (Limit ${de(risk, 0)} €). Produkt mit kleinerem Bezugsverhältnis wählen.`)); return; }
  const out = [
    row("Stückzahl", String(n), "b"),
    row("Einsatz", `${de(invest)} €`),
    row("Hebel", `${de(lev, 1)}×`),
    row("Stop im Produkt", `${de(stopProd)} €`, "rd"),
    row("Verlust am Stop", `−${de(lossEur)} €`, "rd"),
    row("Worst Case (KO durch Kurslücke)", `−${de(invest)} €`, "rd"),
    row(`Kosten ${days} Tage`, `${de(costs)} €`),
    h("div", { class: "mu", style: "font-size:12px;text-align:right;margin-top:-4px", text: `Gebühren ${de(2 * fee)} · Spread ${de(n * spr)} · Finanzierung ${de(fin)}` }),
  ];
  out.push(koDist >= 2 * stopDist
    ? chk("ok", `KO ${de(koDist / entry * 100, 1)} % entfernt, Stop ${de(stopDist / entry * 100, 1)} %: genug Puffer für Kurslücken.`)
    : chk("info", `KO nur ${de(koDist / entry * 100, 1)} % entfernt bei Stop ${de(stopDist / entry * 100, 1)} %. Mindestens doppelter Stop-Abstand empfohlen, sonst droht bei einer Lücke der Totalverlust.`));
  out.push(costs <= costCap
    ? chk("ok", `Kosten ${de(costs)} € liegen unter deiner Grenze von ${de(costCap)} € (ein Fünftel des Risikos).`)
    : chk("no", `Kosten ${de(costs)} € über deiner Grenze von ${de(costCap)} € (ein Fünftel des Risikos).`));
  if (Math.abs(ask - fair) > 0.05 * fair) out.push(chk("info", `Briefkurs weicht ${de((ask / fair - 1) * 100, 1)} % vom rechnerischen Wert ${de(fair)} € ab. Stimmen KO und Bezugsverhältnis?`));
  out.push(h("div", { class: "mu", style: "font-size:12px;margin-top:8px", text:
    `Zum Vergleich als Aktie: ${de(frac, 2)} Stück ≈ ${de(fracVal, 0)} € Einsatz für dasselbe Risiko (nur mit Bruchstücken).` }));
  box.replaceChildren(...out);
}

function tSym() {
  const it = state.sel; if (!it) return;
  tStore.sym[it.symbol] = { ko: $("t-ko").value, ratio: $("t-ratio").value, ask: $("t-ask").value,
    buy: $("t-buy").value, qty: $("t-qty").value, bid: $("t-bid").value, mode: tMode };
  tSave(); turbo(it);
}
["t-ko", "t-ratio", "t-ask", "t-buy", "t-qty", "t-bid"].forEach((id) => $(id).addEventListener("input", tSym));
let tMode = "plan";
function tModeUi() {
  document.querySelectorAll("#t-mode button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.m === tMode)));
  document.querySelectorAll("#turbo .tm-plan").forEach((el) => { el.hidden = tMode !== "plan"; });
  document.querySelectorAll("#turbo .tm-pos").forEach((el) => { el.hidden = tMode !== "pos"; });
}
document.querySelectorAll("#t-mode button").forEach((b) => b.addEventListener("click", () => { tMode = b.dataset.m; tModeUi(); tSym(); }));

// running position: where are stop and exit line in product prices, what if I sell part now
function turboPos(it) {
  const box = $("t-out");
  const fx = it.currency === "EUR" ? 1 : num($("t-fx").value);
  const ko = num($("t-ko").value), ratio = num($("t-ratio").value);
  const buy = num($("t-buy").value), n = Math.round(num($("t-qty").value)), bid = num($("t-bid").value);
  const fee = num($("t-fee").value) || 0, spr = num($("t-spread").value) || 0;
  const risk = state.snap.rules.risk_per_trade_eur;
  const row = (a, b, cls) => h("div", { class: "kv" }, h("span", { class: "mu", text: a }), h("span", { class: cls || "", text: b }));
  const chk = (cls, text) => h("div", { class: `tchk ${cls}`, text });
  if (!(ko > 0 && ratio > 0 && fx > 0 && buy > 0 && n > 0 && bid >= 0)) {
    box.replaceChildren(chk("info", "KO, Bezugsverhältnis, Kaufkurs, Stückzahl und aktuellen Geldkurs eintragen.")); return;
  }
  const idxNow = ko + bid * fx / ratio;                  // underlying implied by the product price
  const at = (idx) => Math.max(bid + (idx - idxNow) * ratio / fx, 0);
  const exitIdx = it.kind === "f3" ? Math.max(it.stop, it.exit_level) : it.stop;
  const exitName = it.kind === "f3" && it.exit_level > it.stop ? "Ausstieg (20T-Tief, Schlusskurs)" : "Stop";
  const pStop = at(it.stop) - spr, pExit = at(exitIdx) - spr;
  const now = n * (bid - buy) - 2 * fee;
  const atExit = n * (pExit - buy) - 2 * fee;
  const pBE = buy + 2 * fee / n;
  const idxBE = idxNow + (pBE - bid) * fx / ratio;
  const fees = (k) => fee * (1 + (k > 0 ? 1 : 0) + (n - k > 0 ? 1 : 0));
  const worst = (k) => k * (bid - buy) + (n - k) * (pExit - buy) - fees(k);
  const out = [
    row("Ergebnis jetzt", `${now >= 0 ? "+" : ""}${de(now)} €`, now >= 0 ? "ac" : "rd"),
    row("Basiswert laut Produkt", `${de(idxNow)} (Schluss ${de(it.close)})`),
    row("Stop im Produkt", `${de(pStop)} € (Basiswert ${de(it.stop)})`, "rd"),
  ];
  if (exitIdx !== it.stop) out.push(row("Ausstieg im Produkt", `${de(pExit)} € (Basiswert ${de(exitIdx)})`));
  out.push(row(`Ergebnis bei ${exitIdx !== it.stop ? "Ausstieg" : "Stop"}`, `${atExit >= 0 ? "+" : ""}${de(atExit)} €`, atExit >= 0 ? "ac" : "rd"));
  out.push(row("Break-even", `${de(pBE)} € (Basiswert ${de(idxBE)})`));
  out.push(row("Hebel jetzt", bid > 0 ? `${de(idxNow * ratio / fx / bid, 1)}×` : "–"));
  if (Math.abs(idxNow / it.close - 1) > 0.03) out.push(chk("info", `Basiswert laut Produkt weicht ${de(pct(idxNow, it.close), 1)} % vom letzten Schluss ab. Normal, wenn sich der Kurs seitdem bewegt hat, sonst KO oder Bezugsverhältnis prüfen.`));
  const koDist = idxNow - ko, exitDist = idxNow - exitIdx;
  out.push(koDist >= 2 * exitDist ? chk("ok", `KO ${de(koDist / idxNow * 100, 1)} % entfernt, ${exitName} ${de(exitDist / idxNow * 100, 1)} %.`)
    : chk("info", `KO nur ${de(koDist / idxNow * 100, 1)} % entfernt, ${exitName} ${de(exitDist / idxNow * 100, 1)} %: wenig Puffer bei Kurslücken.`));
  out.push(atExit >= 0 ? chk("ok", `Gewinn abgesichert: Auch beim ${exitName.split(" (")[0]} bleiben +${de(atExit)} €.`)
    : atExit >= -risk ? chk("ok", `Schlimmstenfalls ${de(atExit)} € beim ${exitName.split(" (")[0]}, innerhalb deiner ${de(risk, 0)} €.`)
    : chk("no", `Beim ${exitName.split(" (")[0]} ${de(atExit)} €, mehr als deine ${de(risk, 0)} €.`));
  if (n > 1 && n <= 40) {
    let kMin = null;
    for (let k = 0; k <= n; k++) if (worst(k) >= -risk) { kMin = k; break; }
    const rows = [];
    for (let k = 0; k <= n; k++) {
      const w = worst(k), real = k * (bid - buy) - (k > 0 ? fee : 0);
      rows.push(h("tr", { class: k === kMin && kMin > 0 ? "hl" : "" }, h("td", { text: `${k} / ${n - k}` }),
        h("td", { class: real >= 0 ? "ac" : "rd", text: de(real) }), h("td", { class: w >= 0 ? "ac" : "rd", text: de(w) })));
    }
    out.push(h("div", { class: "cap", style: "margin-top:12px", text: "Teilverkauf jetzt: verkaufen / behalten" }));
    out.push(h("table", { class: "ttab num" }, h("thead", {}, h("tr", {}, h("th", { text: "Stück" }), h("th", { text: "Jetzt gesichert €" }), h("th", { text: `Schlimmstenfalls €` }))), h("tbody", {}, ...rows)));
    out.push(h("div", { class: "mu", style: "font-size:12px;margin-top:4px", text: "Rest läuft bis zum Ausstieg bzw. Stop. Gebühren je Order eingerechnet. Teilverkauf ist nicht Teil der getesteten F3-Regel." }));
  }
  box.replaceChildren(...out);
}
["t-fee", "t-spread", "t-rate", "t-days", "t-fx"].forEach((id) => $(id).addEventListener("input", () => {
  tStore.global = { fee: $("t-fee").value, spread: $("t-spread").value, rate: $("t-rate").value, days: $("t-days").value, fx: $("t-fx").value };
  tSave(); if (state.sel) turbo(state.sel);
}));
