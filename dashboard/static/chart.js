"use strict";

const price = (n) =>
  n == null ? "–" : n.toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const dateLabel = (d, year = false) =>
  d
    ? new Date(d + "T12:00:00").toLocaleDateString("de-DE", {
        day: "2-digit",
        month: "short",
        year: year ? "numeric" : undefined,
      })
    : "–";
const timeLabel = (d) =>
  d
    ? new Date(d).toLocaleString("de-DE", {
        day: "2-digit",
        month: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "–";

function spark(asset) {
  const points = asset.bars.slice(-64).map((b) => b[4]);
  const lo = Math.min(...points);
  const span = Math.max(...points) - lo || 1;
  const path = points
    .map(
      (p, i) =>
        (i ? "L" : "M") +
        ((i * 112) / (points.length - 1 || 1)).toFixed(1) +
        " " +
        (31 - (28 * (p - lo)) / span).toFixed(1),
    )
    .join("");
  const color = asset.performance >= 0 ? "up" : "down";
  return `<svg class="spark ${color}" viewBox="0 0 112 36" preserveAspectRatio="none" aria-hidden="true">
        <path d="${path}V36H0Z" fill="url(#${color})"/>
        <path d="${path}" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>`;
}

function drawChart(el, asset, days, line) {
  const bars = asset.bars.slice(-days);
  const label = asset.intraday ? timeLabel : dateLabel;
  const w = el.clientWidth,
    h = el.clientHeight;
  if (!w) return;
  const boxes = (asset.boxes || [])
    .map((p) => ({ ...p, start: bars.findIndex((b) => b[0] === p.day) }))
    .filter((p) => p.start >= 0);
  const slots = Math.max(bars.length, ...boxes.map((p) => p.start + 16));
  const right = w - 55,
    bottom = h - 62,
    dx = right / (slots + 1);
  const z = asset.zone;
  const hi = Math.max(
    ...boxes.map((p) => p.target),
    ...bars.map((b) => b[2]),
    z?.poc ?? -Infinity,
    z?.top ?? -Infinity,
  );
  const lo = Math.min(...boxes.map((p) => p.stop), ...bars.map((b) => b[3]), z?.bottom ?? Infinity);
  const span = hi - lo || 1;
  const y = (v) => 14 + ((hi - v) * (bottom - 27)) / span;
  const x = (i) => dx * (i + 0.75);
  const maxVol = Math.max(...bars.map((b) => b[5]), 1);
  const pillar = (cx, top, height, color, opacity = 1) =>
    `<rect x="${cx - dx * 0.33}" y="${top}" width="${Math.max(dx * 0.66, 0.8)}" height="${Math.max(height, 1)}" fill="${color}" opacity="${opacity}" rx=".45"/>`;
  let svg = "";
  for (let i = 0; i < 5; i++) {
    const level = hi - (i * span) / 4;
    const cy = y(level);
    svg += `<path class="gridline" d="M0 ${cy}H${right}"/>`;
    if (Math.abs(cy - y(asset.price)) > 18)
      svg += `<text x="${w - 2}" y="${cy + 4}" text-anchor="end">${price(level)}</text>`;
  }
  const ticks = Math.min(bars.length, asset.intraday ? (w < 430 ? 2 : 4) : w < 420 ? 4 : 5);
  const inset = asset.intraday ? 42 : 21;
  for (let i = 0; i < ticks; i++) {
    const j = Math.round((i * (bars.length - 1)) / Math.max(1, ticks - 1));
    const left = Math.min(right - inset, Math.max(inset, x(j)));
    svg += `<text x="${left}" y="${h - 4}" text-anchor="middle">${label(bars[j][0])}</text>`;
  }
  if (z) {
    svg += `<rect x="0" width="${right}" y="${y(z.top)}" height="${y(z.bottom) - y(z.top)}" fill="#549dfc" fill-opacity=".15"/>
        <path d="M0 ${y(z.top)}H${right} M0 ${y(z.bottom)}H${right}" stroke="var(--c-70a6fa)" opacity=".58"/>
        <path d="M0 ${y(z.val)}H${right}" stroke="var(--c-70a6fa)" stroke-dasharray="3 4"/>
        <path d="M0 ${y(z.poc)}H${right}" stroke="var(--c-edbd70)" stroke-dasharray="5 4"/>`;
  }
  for (const p of boxes) {
    const left = x(p.start),
      width = 15 * dx;
    for (const [top, base, paint] of [
      [p.target, p.entry, "var(--up)"],
      [p.entry, p.stop, "var(--down)"],
    ]) {
      svg += `<rect x="${left}" y="${y(top)}" width="${width}" height="${y(base) - y(top)}" fill="${paint}" fill-opacity=".16" stroke="${paint}" stroke-opacity=".65"/>`;
    }
    if (p.maximum != null)
      svg += `<path d="M${left} ${y(p.maximum)}h${width}" stroke="var(--c-ffc36a)" stroke-dasharray="3 3"/>`;
  }
  if (line) {
    const path = bars.map((b, i) => (i ? "L" : "M") + x(i) + " " + y(b[4])).join("");
    svg += `<path d="${path}V${bottom}H0Z" fill="url(#up)" opacity=".55"/>
        <path d="${path}" stroke="var(--green)" stroke-width="2" fill="none" stroke-linejoin="round"/>`;
  }
  bars.forEach(([date, o, high, low, c, v, rev, confirmed], i) => {
    const color = c >= o ? "var(--up)" : "var(--down)";
    if (!line) {
      svg += `<path d="M${x(i)} ${y(high)}V${y(low)}" stroke="${color}" stroke-width="1"/>`;
      svg += pillar(x(i), y(Math.max(o, c)), Math.abs(y(o) - y(c)), color);
    }
    const vh = (34 * v) / maxVol;
    svg += pillar(x(i), h - 24 - vh, vh, color, 0.45);
    if (rev || confirmed)
      svg += `<path d="M${x(i)} ${y(low) + 3}l4 7h-8Z" fill="${confirmed ? "var(--green)" : "var(--c-edbd70)"}"/>`;
  });
  const py = y(asset.price);
  const paint = bars.at(-1)[4] >= bars.at(-1)[1] ? "var(--up)" : "var(--down)";
  el.innerHTML = `<svg width="${w}" height="${h}" role="img" aria-label="${asset.intraday ? "Intraday-Chart" : "Tageschart"} mit Volumen für ${bars.length} Kerzen">
        ${svg}<path d="M0 ${py}H${right}" stroke="${paint}" opacity=".7" stroke-dasharray="2 3"/>
        <rect x="${right}" width="55" y="${py - 10}" height="20" rx="4" fill="${paint}"/>
        <text x="${right + 27.5}" y="${py + 4}" text-anchor="middle" class="tag">${price(asset.price)}</text>
        <path id="cross" stroke="var(--muted)" opacity=".65" stroke-dasharray="3 4"/></svg><div id="quote" hidden></div>`;
  const box = el.querySelector("#quote"),
    cross = el.querySelector("#cross");
  function show(i) {
    const [date, o, high, low, c, v, rev, confirmed] = bars[i];
    cross.setAttribute("d", `M${x(i)} 0V${h - 24}`);
    box.hidden = false;
    box.style.left = (x(i) > right / 2 ? 3 : w - box.offsetWidth - 3) + "px";
    const plan = boxes.find((p) => p.start === i);
    box.textContent =
      `${asset.intraday ? timeLabel(date) : dateLabel(date, true)}\nEröffnung  ${price(o)}\nHoch  ${price(high)}\nTief  ${price(low)}\nSchluss  ${price(c)}\nVolumen  ${v.toLocaleString("de-DE")}` +
      (rev ? "\n" + rev : confirmed ? "\nUmkehr bestätigt" : "") +
      (plan ? `\nStopp  ${price(plan.stop)}\nZiel  ${price(plan.target)}\nCRV  ${price(plan.crv)} : 1` : "");
  }
  function hide() {
    box.hidden = true;
    cross.removeAttribute("d");
  }
  let position = bars.length - 1;
  el.onpointermove = el.onpointerdown = (e) => {
    position = Math.min(
      bars.length - 1,
      Math.max(0, Math.round((e.clientX - el.getBoundingClientRect().left) / dx - 0.75)),
    );
    show(position);
  };
  el.onpointerleave = el.onblur = hide;
  el.onkeydown = (e) => {
    if (e.key === "Escape") hide();
    if (["ArrowLeft", "ArrowRight"].includes(e.key)) {
      e.preventDefault();
      position = Math.min(bars.length - 1, Math.max(0, position + (e.key === "ArrowLeft" ? -1 : 1)));
      show(position);
    }
  };
}
