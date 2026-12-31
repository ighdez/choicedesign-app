// The page: connects the form with the engine and shows what comes back.
// Everything shown depends on `state`; after changing it, call render().

import { Engine } from "./engine.js";
import { Form } from "./form.js";
import { language, savedLanguage, setLanguage, t } from "./i18n.js";

const $ = id => document.getElementById(id);

const state = {
  status: "loading",   // loading, ready, running, done, failed, stopping, stopped or error
  error: "",           // technical detail, as sent by the engine
  versions: {},
  problems: null,      // what the user should look at; null = the model has not been checked yet
  utilities: [],       // [{name, text}], as Python understood them
  summary: null,       // {alternatives, attributes, parameters}; null if the model cannot be used
  result: null,        // the last optimisation, see run()
};

const engine = new Engine(event => {
  if (event.event === "ready") {
    state.versions = event.versions;
    state.status = state.status === "stopping" ? "stopped" : "ready";
    checkModel();
  } else if (event.event === "checked") {
    if (event.id !== lastCheck) return;   // the form changed after this was sent
    state.problems = event.problems;
    state.summary = event.summary;
    state.utilities = event.utilities;
    form.showProblems(event.problems);
  } else if (event.event === "error") {
    engine.stop();
    state.status = "error";
    state.error = event.message;
  } else if (event.event === "failed") {
    state.status = "failed";
    state.error = event.message;
  } else {
    // start, improvement, progress or done
    const { result } = state;
    if (event.event === "start") result.initial = event.perf;
    if (event.event === "done") state.status = "done";
    result.current = event.perf;
    result.iteration = event.iteration;
    result.elapsed = event.elapsed;
    if (event.design) result.design = event.design;
  }
  render();
});

// Asks Python to check the model. Each request has a number, to recognise old answers.
let lastCheck = 0;
function checkModel() {
  lastCheck += 1;
  if (["loading", "stopping", "error"].includes(state.status)) return;   // checked when ready
  engine.send({ type: "check", id: lastCheck, project: form.project });
}

let timer;
const form = new Form(() => {
  state.problems = state.summary = null;
  lastCheck += 1;
  clearTimeout(timer);
  timer = setTimeout(checkModel, 250);   // wait for a pause in the typing
  render();
});

async function loadExample() {
  if (!form.isEmpty() && !confirm(t("replace_model"))) return;
  form.load(await (await fetch("examples/basic.json")).json());
}

function modelStatus() {
  if (!state.problems) return ["checking", state.status === "running" ? t("model_waiting") : t("model_checking")];
  if (state.summary) return ["valid", t("model_valid", state.summary)];
  return ["incomplete", t("model_incomplete", { count: state.problems.filter(problem => !problem.warning).length })];
}

const number = (value, options) => new Intl.NumberFormat(language, options).format(value);

// Value of the criterion. The engine sends null when it is infinite.
const criterionValue = value => value === null
  ? t("infinite") : number(value, { minimumSignificantDigits: 6, maximumSignificantDigits: 6 });

// What the user should know about the result: [kind, text], or null.
function resultNote() {
  const { result, status } = state;
  if (status === "failed") return ["failed", t("result_failed")];
  if (!result || result.initial === undefined) return null;
  if (JSON.stringify(form.project) !== result.project) return ["outdated", t("result_outdated")];
  if (result.current === null && ["done", "stopped"].includes(status)) return ["infinite", t("result_infinite")];
  return null;
}

function make(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}

// Fills a <dl> with [name, value] pairs.
function fillList(list, pairs) {
  list.replaceChildren(...pairs.flatMap(([name, value]) => [make("dt", name), make("dd", value)]));
}

function render() {
  const { status } = state;
  $("status").textContent = t(`status_${status}`);
  $("status").dataset.status = status;
  const [model, text] = modelStatus();
  $("model-status").textContent = text;
  $("model-status").dataset.status = model;
  // While something is being checked, the previous reading stays there, dimmed.
  $("understood").classList.toggle("old", !state.problems);
  $("understood-box").hidden = state.utilities.length === 0;
  fillList($("understood"), state.utilities.map(({ name, text }) => [`${name} =`, text ?? t("understood_not")]));
  $("error").textContent = state.error;
  $("error").hidden = !$("error").textContent;
  $("retry").hidden = status !== "error";
  $("run").disabled = !state.summary || !["ready", "done", "failed", "stopped"].includes(status);
  $("stop").disabled = status !== "running";
  fillList($("versions"), Object.entries(state.versions));

  const note = resultNote();
  $("result-note").hidden = !note;
  $("result-note").dataset.kind = note?.[0] ?? "";
  $("result-note").textContent = note?.[1] ?? "";

  const { result } = state;
  const criterion = result && { criterion: t(`error_${result.criterion}`) };
  fillList($("progress"), !result || result.initial === undefined ? [] : [
    [t("initial_error", criterion), criterionValue(result.initial)],
    [t("current_error", criterion), criterionValue(result.current)],
    [t("iteration"), number(result.iteration)],
    [t("elapsed"), number(result.elapsed, { style: "unit", unit: "second", maximumFractionDigits: 1 })],
  ]);
  renderDesign(result?.design ?? null);
}

let shownDesign = null;
function renderDesign(design) {
  if (design === shownDesign) return;   // rebuilding the table is the slow part
  shownDesign = design;
  if (!shownDesign) return $("design").replaceChildren();
  const row = (tag, values) => {
    const tr = document.createElement("tr");
    tr.append(...values.map(value => make(tag, value)));
    return tr;
  };
  $("design").replaceChildren(
    row("th", shownDesign.columns),
    ...shownDesign.rows.map(values => row("td", values)),
  );
}

function run() {
  state.status = "running";
  state.error = "";
  state.result = {
    project: JSON.stringify(form.project),   // to know later if the form has changed
    criterion: form.project.design.criterion,
    initial: undefined,   // values of the criterion: undefined = none yet, null = infinite
    current: undefined,
    iteration: 0,
    elapsed: 0,
    design: null,         // {columns: [...], rows: [[...], ...]}
  };
  engine.send({ type: "optimise", project: form.project });
  render();
}

function stop() {
  engine.stop();
  state.status = "stopping";
  render();
  engine.start();
}

function retry() {
  Object.assign(state, { status: "loading", error: "" });
  render();
  engine.start();
}

async function changeLanguage(code) {
  await setLanguage(code);
  $("language").value = code;
  form.draw();
  render();
}

$("example").addEventListener("click", loadExample);
$("run").addEventListener("click", run);
$("stop").addEventListener("click", stop);
$("retry").addEventListener("click", retry);
$("language").addEventListener("change", () => changeLanguage($("language").value));

engine.start();
await changeLanguage(savedLanguage());
