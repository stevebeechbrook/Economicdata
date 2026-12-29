"use strict";

const DAY = 864e5, YEAR = 365.25 * DAY;
const time = iso => Date.parse(iso + "T00:00:00Z");
let years = 5;
const redraws = [];

function el(tag, attrs = {}, ...children) {
  const svg = ["svg", "g", "path", "line", "text", "circle", "clipPath", "rect"].includes(tag);
  const node = svg ? document.createElementNS("http://www.w3.org/2000/svg", tag)
                   : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  node.append(...children);
  return node;
}

function show(value, ind) {
  const n = Math.abs(value).toFixed(ind.decimals);
  const sign = value < 0 && Number(n) !== 0 ? "\u2212" : "";
  return ind.unit === "£" ? `${sign}£${n}` : `${sign}${n}%`;
}

function when(ms, period) {
  const d = new Date(ms);
  if (period === "quarter") return `Q${Math.floor(d.getUTCMonth() / 3) + 1} ${d.getUTCFullYear()}`;
  const options = { month: "short", year: "numeric", timeZone: "UTC" };
  if (period === "day") options.day = "numeric";
  return d.toLocaleDateString("en-GB", options);
}

/* ---------- opening sentences, written from the data ---------- */

function pair(data, id) {
  const ind = data.indicators.find(i => i.id === id);
  if (!ind || ind.series.some(s => !s.points.length)) return null;
  const [uk, ea] = ind.series.map(s => s.points.at(-1)[1]);
  return { ind, uk, ea, UK: show(uk, ind), EA: show(ea, ind) };
}

function writeLead(data) {
  const uk = t => el("span", { class: "uk" }, t), ea = t => el("span", { class: "ea" }, t);
  const p = pair(data, "inflation");
  if (p) {
    const word = p.UK === p.EA ? "the same as" : p.uk > p.ea ? "higher than" : "lower than";
    document.getElementById("lead").replaceChildren(
      uk(`UK inflation is ${p.UK}`), `, ${word} `, ea(`the euro area’s ${p.EA}`));
  }
  const r = pair(data, "policy-rate");
  if (r) document.getElementById("second").replaceChildren(
    "The Bank of England’s main rate is ", uk(r.UK),
    ". The European Central Bank’s is ", ea(r.EA), ".");
}

/* ---------- charts ---------- */

function ticks(min, max, count) {
  const raw = (max - min) / count, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw);
  const out = [];
  for (let i = Math.floor(min / step); i <= Math.ceil(max / step); i++) out.push(i * step);
  return { out, digits: Math.max(0, -Math.floor(Math.log10(step) + 1e-9), step / mag === 2.5 ? 1 - Math.log10(mag) : 0) };
}

function valueAt(points, t) {
  let found = null;
  for (const p of points) { if (p.t > t) break; found = p; }
  return found;
}

function chart(ind, holder, readout) {
  const series = ind.series.filter(s => s.points.length)
    .map(s => ({ ...s, pts: s.points.map(([d, v]) => ({ t: time(d), v })) }));

  function draw() {
    const W = Math.max(300, holder.clientWidth), H = W < 500 ? 240 : 320;
    const m = { t: 10, r: 12, b: 28, l: 48 };
    const end = Math.max(...series.map(s => s.pts.at(-1).t));
    const start = years ? end - years * YEAR : Math.min(...series.map(s => s.pts[0].t));
    // One earlier point lets lines run in from the left edge.
    const visible = series.map(s => {
      const i = s.pts.findIndex(p => p.t >= start);
      return { ...s, pts: i < 0 ? s.pts.slice(-1) : s.pts.slice(Math.max(0, i - 1)) };
    });
    const vals = visible.flatMap(s => s.pts.map(p => p.v));
    let lo = Math.min(...vals), hi = Math.max(...vals);
    if (ind.unit === "%") { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
    if (lo === hi) { lo -= 1; hi += 1; }
    const y0 = ticks(lo, hi, 5);
    lo = y0.out[0]; hi = y0.out.at(-1);
    const x = t => m.l + (t - start) / (end - start) * (W - m.l - m.r);
    const y = v => H - m.b - (v - lo) / (hi - lo) * (H - m.t - m.b);

    const latest = series.map(s => `${s.label} ${show(s.pts.at(-1).v, ind)}`).join(", ");
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, tabindex: 0, role: "img",
      "aria-label": `${ind.title} chart. Latest: ${latest}. Use the left and right arrow keys to read earlier figures.` });
    for (const v of y0.out) {
      svg.append(el("line", { class: Math.abs(v) < 1e-9 ? "zero" : "grid", x1: m.l, x2: W - m.r, y1: y(v), y2: y(v) }));
      const label = Math.abs(v).toFixed(y0.digits);
      svg.append(el("text", { x: m.l - 8, y: y(v) + 5, "text-anchor": "end" },
        (v < -1e-9 ? "\u2212" : "") + (ind.unit === "£" ? "£" + label : label + "%")));
    }
    const firstYear = new Date(start).getUTCFullYear() + 1, lastYear = new Date(end).getUTCFullYear();
    const every = Math.ceil((lastYear - firstYear + 1) / (W < 500 ? 5 : 10));
    for (let yr = firstYear; yr <= lastYear; yr += every) {
      const px = x(Date.UTC(yr, 0, 1));
      if (px > W - 20) continue;
      svg.append(el("line", { class: "grid", x1: px, x2: px, y1: H - m.b, y2: H - m.b + 6 }));
      svg.append(el("text", { x: px, y: H - 6, "text-anchor": "middle" }, String(yr)));
    }
    const clip = `clip-${ind.id}`;
    svg.append(el("clipPath", { id: clip }, el("rect", { x: m.l, y: 0, width: W - m.l, height: H })));
    const lines = el("g", { "clip-path": `url(#${clip})` });
    for (const s of visible) {
      let d = "";
      s.pts.forEach((p, i) => {
        if (!i) d += `M${x(p.t)},${y(p.v)}`;
        else if (ind.step) d += `H${x(p.t)}V${y(p.v)}`;
        else d += `L${x(p.t)},${y(p.v)}`;
      });
      if (ind.step) d += `H${x(end)}`;
      const last = s.pts.at(-1);
      lines.append(el("path", { class: `line ${s.id}`, d }),
        el("circle", { class: s.id, fill: "currentColor", cx: x(last.t), cy: y(last.v), r: 4 }));
    }
    svg.append(lines);

    const cursor = el("line", { class: "cursor", y1: m.t, y2: H - m.b, visibility: "hidden" });
    svg.append(cursor);
    const dates = [...new Set(visible.flatMap(s => s.pts.map(p => p.t)))]
      .filter(t => t >= start).sort((a, b) => a - b);
    let at = dates.length - 1;

    function rest() {
      cursor.setAttribute("visibility", "hidden");
      readout.replaceChildren(...series.map(s => el("span", { class: s.id }, s.label)));
      at = dates.length - 1;
    }
    function point(i) {
      at = Math.min(dates.length - 1, Math.max(0, i));
      const t = dates[at];
      cursor.setAttribute("x1", x(t)); cursor.setAttribute("x2", x(t));
      cursor.setAttribute("visibility", "visible");
      const parts = [el("span", {}, when(t, ind.period))];
      for (const s of series) {
        const p = valueAt(s.pts, t);
        const isOld = p && t > s.pts.at(-1).t && !ind.step;
        parts.push(el("span", { class: s.id }, `${s.label} ${p && !isOld ? show(p.v, ind) : "not yet published"}`));
      }
      readout.replaceChildren(...parts);
    }
    const follow = e => {
      const box = svg.getBoundingClientRect();
      const t = start + ((e.clientX - box.left) / box.width * W - m.l) / (W - m.l - m.r) * (end - start);
      let best = 0;
      dates.forEach((d, i) => { if (Math.abs(d - t) < Math.abs(dates[best] - t)) best = i; });
      point(best);
    };
    svg.addEventListener("pointermove", follow);
    svg.addEventListener("pointerdown", follow);
    svg.addEventListener("pointerleave", rest);
    svg.addEventListener("blur", rest);
    svg.addEventListener("keydown", e => {
      const move = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (move) { e.preventDefault(); point(at + move); }
    });
    holder.replaceChildren(svg);
    rest();
  }
  redraws.push(draw);
  draw();
}

function section(ind) {
  const id = `h-${ind.id}`, figures = el("dl", { class: "figures" });
  for (const s of ind.series) {
    const last = s.points.at(-1);
    figures.append(el("div", {},
      el("dt", { class: s.id }, s.label),
      el("dd", { class: "value" }, last ? show(last[1], ind) : "No data"),
      el("dd", { class: "when" }, last ? when(time(last[0]), ind.period) : "Source could not be reached")));
  }
  const sources = el("p", { class: "sources" }, "Source: ");
  ind.series.forEach((s, i) => sources.append(i ? ", " : "", el("a", { href: s.source_url }, s.source)));
  const readout = el("p", { class: "readout" }), holder = el("div", { class: "chart" });
  const text = el("div", {}, el("h2", { id }, ind.title), el("p", {}, ind.description), figures,
    el("p", { class: "note" }, ind.note), sources);
  document.getElementById("indicators").append(
    el("section", { class: "indicator", "aria-labelledby": id }, text, el("div", {}, readout, holder)));
  if (ind.series.some(s => s.points.length)) chart(ind, holder, readout);
}

/* ---------- start ---------- */

document.querySelectorAll("[data-years]").forEach(b => b.addEventListener("click", () => {
  years = Number(b.dataset.years);
  document.querySelectorAll("[data-years]").forEach(o => o.setAttribute("aria-pressed", String(o === b)));
  redraws.forEach(f => f());
}));
let lastWidth = innerWidth;
addEventListener("resize", () => {
  if (innerWidth !== lastWidth) { lastWidth = innerWidth; redraws.forEach(f => f()); }
});

const status = document.getElementById("status");
fetch("data/indicators.json", { cache: "no-cache" })
  .then(r => { if (!r.ok) throw new Error("missing"); return r.json(); })
  .then(data => {
    writeLead(data);
    data.indicators.forEach(section);
    status.textContent = data.updated
      ? `Last checked for new figures on ${when(Date.parse(data.updated), "day")}.`
      : "None of the sources could be reached. Check the latest workflow run on GitHub.";
  })
  .catch(() => {
    status.textContent = "There are no figures yet. On GitHub, open Actions, choose “Update data and publish site” and select “Run workflow”.";
  });
