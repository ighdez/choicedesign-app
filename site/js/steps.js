// The six steps: which one is shown, and the mark of each one in the menu.
// The address of the page keeps the step (#step-design), so the Back button works.

import { make } from "./html.js";
import { t } from "./i18n.js";

const $ = id => document.getElementById(id);
const STEPS = ["attributes", "parameters", "utilities", "conditions", "design", "result"];

const fromAddress = () => Math.max(0, STEPS.indexOf(location.hash.replace("#step-", "")));
let marks = {};
let drawn = "";

function show(focus) {
  const current = fromAddress();
  STEPS.forEach((step, i) => { $(`step-${step}`).hidden = i !== current; });
  $("menu-content").classList.remove("open");
  $("menu").setAttribute("aria-expanded", "false");
  drawn = "";
  drawSteps(marks);
  if (focus) {
    // Keyboard and screen readers continue from the new step, not from the button that was used
    $(`step-${STEPS[current]}-title`).focus({ preventScroll: true });
    scrollTo(0, 0);
  }
}

const go = step => { location.hash = `step-${STEPS[step]}`; };

// marks: {attributes: {kind: "ok" | "pending" | "wrong", count}, ...}
export function drawSteps(newMarks) {
  marks = newMarks;
  const current = fromAddress();
  const key = JSON.stringify([marks, current, t("step_result")]);
  if (key === drawn) return;   // drawing them again would take the focus out of a link
  drawn = key;

  $("steps-nav").setAttribute("aria-label", t("steps"));
  $("steps").replaceChildren(...STEPS.map((step, i) => {
    const { kind, count } = marks[step] ?? { kind: "pending" };
    const link = document.createElement("a");
    link.href = `#step-${step}`;
    if (i === current) link.setAttribute("aria-current", "step");
    const mark = make("span", { ok: "✓", wrong: "!", pending: i + 1 }[kind]);
    mark.className = "mark";
    mark.dataset.kind = kind;
    mark.setAttribute("aria-hidden", "true");
    // Read by screen readers; the count is also visible
    const meaning = make("span", t(`mark_${kind}`, { count }));
    meaning.className = kind === "wrong" ? "count" : "hidden-text";
    link.append(mark, make("span", t(`step_${step}`)), " ", meaning);
    const item = document.createElement("li");
    item.append(link);
    return item;
  }));

  $("menu").textContent = t("step_position", { number: current + 1, total: STEPS.length, step: t(`step_${STEPS[current]}`) });
  $("previous-step").hidden = current === 0;
  $("next-step").hidden = current === STEPS.length - 1;
  $("previous-step").textContent = t("previous");
  $("next-step").textContent = current < STEPS.length - 1 ? t("next_step", { step: t(`step_${STEPS[current + 1]}`) }) : "";
}

$("previous-step").addEventListener("click", () => go(fromAddress() - 1));
$("next-step").addEventListener("click", () => go(fromAddress() + 1));
$("menu").addEventListener("click", () => {
  const open = $("menu-content").classList.toggle("open");
  $("menu").setAttribute("aria-expanded", String(open));
});
window.addEventListener("hashchange", () => show(true));
show(false);
