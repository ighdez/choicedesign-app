// The page: connects the form with the engine and shows what comes back.
// Everything shown depends on `state`; after changing it, call render().

import { Engine } from "./engine.js";
import { Form } from "./form.js";
import { language, savedLanguage, setLanguage, t } from "./i18n.js";

const $ = id => document.getElementById(id);

const state = {
  status: "loading",   // loading, ready, running, done, stopping, stopped or error
  error: "",           // technical detail, as sent by the engine
  invalid: false,      // the form has values that cannot be used
  versions: {},
  initial: undefined,  // D-errors: undefined = none yet, null = infinite
  current: undefined,
  iteration: undefined,
  design: null,        // {columns: [...], rows: [[...], ...]}
  problems: null,      // what has to be fixed in the model; null = not checked yet
  utilities: [],       // [{name, text}], as Python understood them
  summary: null,       // {alternatives, attributes, parameters} of a valid model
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
  } else {
    if (event.event === "start") state.initial = event.perf;
    if (event.event === "done") state.status = "done";
    state.current = event.perf;
    state.iteration = event.iteration;
    if (event.design) state.design = event.design;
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
  if (!state.problems) return ["checking", t("model_checking")];
  if (state.problems.length) return ["incomplete", t("model_incomplete", { count: state.problems.length })];
  return ["valid", t("model_valid", state.summary)];
}

function number(value, digits = 0) {
  if (value === null) return t("infinite");
  return new Intl.NumberFormat(language, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value);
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
  $("error").textContent = state.invalid ? t("error_input") : state.error;
  $("error").hidden = !$("error").textContent;
  $("retry").hidden = status !== "error";
  $("run").disabled = !["ready", "done", "stopped"].includes(status);
  $("stop").disabled = status !== "running";
  fillList($("versions"), Object.entries(state.versions));

  fillList($("progress"), state.initial === undefined ? [] : [
    [t("initial_error"), number(state.initial, 5)],
    [t("current_error"), number(state.current, 5)],
    [t("iteration"), number(state.iteration)],
  ]);
  renderDesign();
}

let shownDesign = null;
function renderDesign() {
  if (state.design === shownDesign) return;   // rebuilding the table is the slow part
  shownDesign = state.design;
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
  const iterations = $("iterations").valueAsNumber;
  const seed = $("seed").valueAsNumber;
  state.invalid = !(Number.isSafeInteger(iterations) && iterations >= 1
    && Number.isInteger(seed) && seed >= 0 && seed <= 4294967295);
  if (!state.invalid) {
    Object.assign(state, { status: "running", error: "", initial: undefined, design: null });
    engine.send({ type: "control", algorithm: $("algorithm").value, iterations, seed });
  }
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
// Fedorov takes about half a second per iteration, so it starts from a much lower number.
$("algorithm").addEventListener("change", () => {
  $("iterations").value = $("algorithm").value === "federov" ? 10 : 5000;
});

engine.start();
await changeLanguage(savedLanguage());
