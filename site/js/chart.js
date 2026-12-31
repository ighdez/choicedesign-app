// Chart of the error against the iterations: a line of steps, because the error only changes
// when a better design is found. With the mouse or the arrow keys, it shows the values.

import { make } from "./html.js";
import { number, t } from "./i18n.js";

const WIDTH = 600, HEIGHT = 120, MARGIN = 6;   // units of the drawing, which stretches to fit
const box = document.getElementById("chart");
let points = [];      // [[iteration, value], ...], without infinite values
let last = 0;         // last iteration
let format = String;
let shown = null;     // iteration being read, or null

function svg(tag, attributes) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  return element;
}

const x = iteration => iteration / Math.max(last, 1) * WIDTH;

const drawing = svg("svg", { viewBox: `0 0 ${WIDTH} ${HEIGHT}`, preserveAspectRatio: "none", role: "img", tabindex: "0" });
const base = svg("path", { class: "base", d: `M0 ${HEIGHT}H${WIDTH}` });
const line = svg("path", { class: "line" });
const reading = svg("path", { class: "reading" });
drawing.append(base, line, reading);
const axis = make("p", "");
axis.className = "axis";
const tip = make("p", "");
tip.className = "tip";
tip.setAttribute("role", "status");
box.append(drawing, axis, tip);

export function drawChart(trace, iteration, formatValue) {
  points = trace.filter(([, value]) => value !== null);
  last = iteration;
  format = formatValue;
  box.hidden = points.length < 2;
  if (box.hidden) return;
  const high = points[0][1], low = points.at(-1)[1];
  const y = value => MARGIN + (high - value) / (high - low || 1) * (HEIGHT - 2 * MARGIN);
  const steps = points.slice(1).map(([i, value]) => `H${x(i)}V${y(value)}`).join("");
  line.setAttribute("d", `M${x(points[0][0])} ${y(high)}${steps}H${WIDTH}`);
  drawing.setAttribute("aria-label", t("chart", { first: format(high), last: format(low), iterations: number(last) }));
  axis.replaceChildren(make("span", t("chart_start")), make("span", number(last)));
  read(shown);
}

function read(iteration) {
  shown = iteration;
  tip.hidden = iteration === null;
  if (iteration === null) return reading.removeAttribute("d");
  shown = Math.min(last, Math.max(points[0][0], iteration));
  const [, value] = points.findLast(([i]) => i <= shown);
  tip.textContent = t("chart_reading", { iteration: number(shown), value: format(value) });
  reading.setAttribute("d", `M${x(shown)} 0V${HEIGHT}`);
  // Keep the text inside the chart
  const half = tip.offsetWidth / 2;
  const left = x(shown) / WIDTH * box.clientWidth;
  tip.style.left = `${Math.min(box.clientWidth - half, Math.max(half, left))}px`;
}

drawing.addEventListener("pointermove", event => {
  const { left, width } = drawing.getBoundingClientRect();
  read(Math.round((event.clientX - left) / width * last));
});
drawing.addEventListener("pointerleave", () => read(null));
drawing.addEventListener("focus", () => read(last));
drawing.addEventListener("blur", () => read(null));
drawing.addEventListener("keydown", event => {
  // The arrows go to the next or previous improvement
  if (event.key === "ArrowLeft") read(points.findLast(([i]) => i < shown)?.[0] ?? points[0][0]);
  else if (event.key === "ArrowRight") read(points.find(([i]) => i > shown)?.[0] ?? last);
  else return;
  event.preventDefault();
});
read(null);
