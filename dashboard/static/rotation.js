"use strict";

const pointsLabel = (n) => (n > 0 ? "+" : "") + price(n);
const phaseColor = (phase) =>
  ({
    Führend: "var(--green)",
    Aufholend: "var(--c-70a6fa)",
    Nachlassend: "var(--c-edbd70)",
    Schwach: "var(--down)",
  })[phase] || "var(--muted)";

function rotationCaption(value) {
  if (!value) return "Vergleich mit SPY fehlt";
  return `${value.phase} · zuletzt ${pointsLabel(value.lead)} Pp.<br>Vorher ${pointsLabel(value.lead - value.change)} Pp.`;
}

// The quadrant compares two 21-session periods. The last arrow compares two snapshots five sessions apart.
function sectorInsight(value) {
  if (!value) return "Für den Vergleich mit SPY fehlen aktuelle gemeinsame Kurse.";
  const { lead, change, path } = value;
  const gap = Math.abs(lead).toFixed(2).replace(".", ",");
  const position =
    lead === 0 ? "gleichauf mit SPY" : `${gap} Prozentpunkte ${lead > 0 ? "vor" : "hinter"} SPY`;
  const current = `Über 21 Handelstage liegt der Sektor ${position}.`;
  if (path.length < 2) return current + " Für den letzten Pfeil fehlen ältere Kurse.";

  const [previousLead, previousChange] = path.at(-2);
  let movement;
  if (lead === previousLead) movement = "ist der Abstand zu SPY gleich geblieben";
  else if (lead === 0) movement = "hat der Sektor mit SPY gleichgezogen";
  else if (lead > 0 && previousLead <= 0) movement = "hat der Sektor SPY überholt";
  else if (lead < 0 && previousLead >= 0) movement = "ist der Sektor hinter SPY zurückgefallen";
  else if (lead > 0)
    movement = lead > previousLead ? "ist der Vorsprung gewachsen" : "ist der Vorsprung geschrumpft";
  else movement = lead > previousLead ? "ist der Rückstand geschrumpft" : "ist der Rückstand gewachsen";
  const momentum =
    change === previousChange ? "blieb gleich" : change > previousChange ? "nahm zu" : "ließ nach";
  return `${current} Seit dem Messpunkt vor 5 Handelstagen ${movement}. Die Dynamik ${momentum}.`;
}

if (typeof module !== "undefined") module.exports = { sectorInsight };

// Keep the plotted values fixed and move only overlapping rank labels.
function spaceRanks(plot) {
  const buttons = [...plot.querySelectorAll("button")];
  if (!buttons.length) return;
  const gap = buttons[0].offsetWidth + 5;
  const w = plot.clientWidth,
    h = plot.clientHeight;
  const labels = [];
  for (const button of buttons) {
    const x = (w * parseFloat(button.style.left)) / 100;
    const y = (h * parseFloat(button.style.top)) / 100;
    let dx = 0,
      dy = 0;
    search: for (let ring = 0; ring <= 4; ring++) {
      const steps = Math.max(1, ring * 8);
      for (let i = 0; i < steps; i++) {
        const angle = (2 * Math.PI * i) / steps;
        const u = x + ring * gap * Math.cos(angle),
          v = y + ring * gap * Math.sin(angle);
        if (u < gap / 2 || u > w - gap / 2 || v < gap || v > h - gap) continue;
        if ((u - w / 2) * (x - w / 2) < 0 || (v - h / 2) * (y - h / 2) < 0) continue;
        if (labels.some(([a, b]) => Math.hypot(u - a, v - b) < gap - 0.1)) continue;
        dx = u - x;
        dy = v - y;
        break search;
      }
    }
    labels.push([x + dx, y + dy]);
    button.style.translate = dx + "px " + dy + "px";
    button.style.setProperty("--length", Math.hypot(dx, dy) + "px");
    button.style.setProperty("--angle", Math.atan2(-dy, -dx) + "rad");
  }
}

let plotResize;
let focusedSector;
function rotationBoard(etfs, values) {
  plotResize ??= new ResizeObserver(([entry]) => spaceRanks(entry.target));
  plotResize.disconnect();
  const panel = $("#rotation-board");
  const lead = (a) => values[a.symbol]?.lead ?? -Infinity;
  const ordered = [...etfs].sort((a, b) => lead(b) - lead(a) || a.symbol.localeCompare(b.symbol));
  if (!ordered.length) return;
  if (!ordered.some((a) => a.symbol === focusedSector)) focusedSector = ordered[0].symbol;
  const paths = ordered.flatMap((a) => values[a.symbol]?.path ?? []);
  const bound = (i) => Math.max(1, ...paths.map((pair) => Math.abs(pair[i])));
  const xMax = bound(0),
    yMax = bound(1);
  const x = (n) => 50 + (42 * n) / xMax;
  const y = (n) => 50 - (37 * n) / yMax;
  panel.innerHTML = `
    <p class="rotation-intro">Rechts liegen Sektoren, die besser liefen als SPY. Oben stehen Sektoren, die ihren Vorsprung ausbauen oder aufholen. Wähle eine Zahl oder einen Sektor. Jeder Pfeil zeigt einen Schritt von 5 Handelstagen.</p>
    <div class="rotation-layout">
      <section class="panel rotation-plot">
        <div class="section"><h2>Stärke und Dynamik</h2><small id="trail-name"></small></div>
        <div class="quadrants" role="group" aria-label="Sektoren im Vergleich mit SPY">
          ${["Aufholend", "Führend", "Schwach", "Nachlassend"].map((q) => `<span style="--phase:${phaseColor(q)}">${q}</span>`).join("")}
          <svg id="trails" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"></svg>
          ${ordered
            .map((a, i) => {
              const r = values[a.symbol];
              if (!r) return "";
              const title = escapeText(a.name + " · " + r.phase + " · " + pointsLabel(r.lead) + " Pp.");
              return `<button data-sector="${escapeText(a.symbol)}" title="${title}" aria-label="${title}" style="left:${x(r.lead)}%;top:${y(r.change)}%;--phase:${phaseColor(r.phase)}">${i + 1}</button>`;
            })
            .join("")}
        </div>
        <div class="section rotation-axis"><span>Hinter SPY</span><span>0</span><span>Vor SPY</span></div>
        <div class="sector-insight" aria-live="polite" aria-atomic="true">
          <strong id="insight-title"></strong>
          <p id="trail-info"></p>
          <button type="button" data-show-stocks>Aktien im Sektor ansehen ↓</button>
        </div>
      </section>
      <section class="panel sector-ranks"><div class="section"><h2>Rangliste</h2><small>Vorsprung in Pp.</small></div>
      ${ordered
        .map((a, i) => {
          const r = values[a.symbol];
          return `<button data-sector="${escapeText(a.symbol)}" style="--phase:${phaseColor(r?.phase)}"><b>${r ? i + 1 : "–"}</b>
          <span>${escapeText(a.name)}</span><span>${r?.phase ?? "Offen"}</span><strong>${r ? pointsLabel(r.lead) : "–"}</strong></button>`;
        })
        .join("")}</section>
    </div>
    <section class="panel sector-detail" aria-live="polite"></section>
    <p class="rotation-intro">Pp. = Prozentpunkte. Verglichen werden die ETF-Rendite und SPY über 21 gemeinsame Handelstage. Die Dynamik misst die Veränderung gegenüber den 21 Tagen davor. Die Rotation sperrt keine Signale.</p>`;
  function select(symbol) {
    focusedSector = symbol;
    panel
      .querySelectorAll("[data-sector]")
      .forEach((b) => b.setAttribute("aria-pressed", b.dataset.sector === symbol));
    const a = ordered.find((item) => item.symbol === symbol);
    const r = values[symbol];
    const path = r?.path ?? [];
    $("#trail-name").textContent = a.name + " · 21 Handelstage";
    $(".sector-insight").style.setProperty("--phase", phaseColor(r?.phase));
    $("#insight-title").textContent = a.name + " · " + (r?.phase ?? "Offen");
    $("#trail-info").textContent = sectorInsight(r);
    const coords = path.map(([u, v]) => [x(u), y(v)]);
    const trail = $("#trails");
    trail.innerHTML =
      coords.length < 2
        ? ""
        : `<defs><marker id="move" markerWidth="5" markerHeight="5" refX="4" refY="2.5" orient="auto"><path d="M0 0L5 2.5L0 5Z" fill="currentColor"/></marker></defs>
      ${coords
        .slice(1)
        .map(([u, v], i) => {
          const [p, q] = coords[i];
          return `<path d="M${p} ${q}L${(p + u) / 2} ${(q + v) / 2}L${u} ${v}" stroke="currentColor" stroke-width=".75" marker-mid="url(#move)" opacity="${(i + 1) / (coords.length - 1)}" />`;
        })
        .join("")}`;
    const stocks = list(1).filter((t) => t.etf === symbol);
    const now = Date.now();
    const eligible = candidates(stocks, now);
    const rest = stocks
      .filter((t) => !eligible.includes(t) && recentQuote(t, now) && Number.isFinite(t.performance))
      .sort((a, b) => b.performance - a.performance);
    const watch = eligible.concat(rest).slice(0, 3);
    $(".sector-detail").innerHTML = `
      <div class="section">
        <h2>${escapeText(a.name)} · ${escapeText(symbol)}</h2>
        <button data-open="${escapeText(symbol)}">ETF-Chart →</button>
      </div>
      <p>${r ? `<strong style="color:${phaseColor(r.phase)}">${r.phase}</strong> · Vorsprung ${pointsLabel(r.lead)} Pp. · Veränderung ${pointsLabel(r.change)} Pp.` : "Zu wenig gemeinsame Daten für eine Einordnung."}</p>
      <div class="watch-trio">${watch.map((t) => `<button data-open="${escapeText(t.symbol)}">${badge(t)}<span><strong>${escapeText(t.symbol)}</strong><small>${eligible.includes(t) ? stageLabels[stage(t)] : "Nur beobachten"}</small></span><span class="${color(t.performance)}">${pct(t.performance)}</span></button>`).join("") || "Keine aktuellen Aktienkurse."}</div>
      <small>Die Prozentwerte zeigen die Rendite über 3 Monate. Passende Aktien stehen zuerst, weitere folgen nach Rendite. „Nur beobachten“ bedeutet, dass die Auswahlregeln aktuell nicht erfüllt sind.</small>`;
  }
  plotResize.observe($(".quadrants"));
  panel.onclick = (e) => {
    if (e.target.closest("[data-show-stocks]")) {
      $(".sector-detail").scrollIntoView({ block: "start" });
      return;
    }
    const button = e.target.closest("[data-sector]");
    if (!button) return;
    select(button.dataset.sector);
    if (matchMedia("(max-width: 950px)").matches) $(".sector-insight").scrollIntoView({ block: "nearest" });
  };
  select(focusedSector);
}
