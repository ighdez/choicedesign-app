// Shows a result: the design, its summary and the choice sets. The values come from py/results.py.

import { fillTable, make } from "./html.js";
import { number, t } from "./i18n.js";

const $ = id => document.getElementById(id);

let shown = {};      // what is on the page: drawing it again on every event would be slow
let current = 0;     // position of the choice set being shown

export function drawResults(result) {
  const design = result?.design ?? null;
  const description = result?.description ?? null;
  if (design === shown.design && description === shown.description) return;
  shown = { design, description };
  drawDesign();
  $("description").hidden = !description;
  if (description) {
    drawSummary();
    drawChoiceSet();
  }
}

function drawDesign() {
  const { design, description } = shown;
  if (!design) return $("design").replaceChildren();
  const blocks = description?.blocks;
  fillTable($("design"),
    blocks ? [...design.columns, t("block")] : design.columns,
    blocks ? design.rows.map((row, i) => [...row, blocks[i]]) : design.rows);
}

function drawSummary() {
  const { balance, levels, samples, blocks } = shown.description;
  $("balance").textContent = t("balance", { value: number(balance, { maximumFractionDigits: 1 }) });

  fillTable($("levels"), [t("attribute"), t("levels_times"), t("levels_balanced")], levels.map(({ name, counts, balanced }) => [
    name, counts.map(([level, times]) => `${level}: ${times}`).join(" · "), balanced ? t("yes") : t("no")]));

  $("samples-blocks").hidden = !blocks;
  fillTable($("samples"), [t("parameter"), t("respondents")],
    samples.map(({ name, n }) => [name, n === null ? t("infinite") : number(n)]));
}

function drawChoiceSet() {
  const { choice_sets: sets, alternatives } = shown.description;
  current = Math.min(current, sets.length - 1);
  const { number: position, block, rows } = sets[current];
  const place = { number: position, total: sets.length, block };
  $("set-position").textContent = block === null ? t("set_position", place) : t("set_position_block", place);
  $("set-previous").disabled = current === 0;
  $("set-next").disabled = current === sets.length - 1;
  drawCards($("choice-set"), alternatives.map((name, i) => name ?? t("alternative", { number: i + 1 })), rows);
}

// One column per alternative, like the cards of a survey. On narrow screens the style sheet moves
// the name of each attribute above its values; the roles tell screen readers that it is still a table.
function drawCards(table, alternatives, rows) {
  table.style.setProperty("--alternatives", alternatives.length);
  table.setAttribute("role", "table");
  const part = (tag, trs) => {
    const element = document.createElement(tag);
    element.append(...trs.map(cells => {
      const tr = document.createElement("tr");
      tr.setAttribute("role", "row");
      tr.append(...cells);
      return tr;
    }));
    return element;
  };
  const cell = (tag, role, text) => {
    const element = make(tag, text);
    element.setAttribute("role", role);
    return element;
  };
  const choice = part("tfoot", [[make("th", t("your_choice")), ...alternatives.map(() => make("td", ""))]]);
  choice.setAttribute("aria-hidden", "true");   // only decoration: nothing can be chosen here
  table.replaceChildren(
    part("thead", [[cell("td", "cell", ""), ...alternatives.map(name => cell("th", "columnheader", name))]]),
    part("tbody", rows.map(({ title, values }) => [
      cell("th", "rowheader", title), ...values.map(value => cell("td", "cell", value ?? "–"))])),
    choice);
}

function move(step) {
  current += step;
  drawChoiceSet();
}

$("set-previous").addEventListener("click", () => move(-1));
$("set-next").addEventListener("click", () => move(1));
