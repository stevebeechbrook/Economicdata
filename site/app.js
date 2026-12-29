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
