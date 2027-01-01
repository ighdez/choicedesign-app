// The page: connects the form with the engine and shows what comes back.
// Everything shown depends on `state`; after changing it, call render().

import { Engine } from "./engine.js";
import { MAX_FILE, bytes, download, projectText } from "./files.js";
import { Form, technicalPart } from "./form.js";
import { number, savedLanguage, setLanguage, t } from "./i18n.js";
import { fillList } from "./html.js";
import { drawChart } from "./chart.js";
import { drawResults } from "./results.js";
import { drawSteps } from "./steps.js";
import { drawTheme } from "./theme.js";
import "./tabs.js";

const $ = id => document.getElementById(id);

const state = {
  status: "loading",   // loading, ready, running, done, failed, stopping, stopped or error
  error: "",           // technical detail, as sent by the engine
  versions: {},
  problems: null,      // what the user should look at; null = the model has not been checked yet
  lastProblems: null,  // the same, but kept while a change is being checked
  utilities: [],       // [{name, text}], as Python understood them
  summary: null,       // {alternatives, attributes, parameters}; null if the model cannot be used
  result: null,        // the last optimisation, see run()
  fileProblem: null,   // why a file could not be opened: a key of the texts
};

const engine = new Engine(event => {
  if (event.event === "ready") {
    state.versions = event.versions;
    state.status = state.status === "stopping" ? "stopped" : "ready";
    checkModel();
  } else if (event.event === "checked") {
    if (event.id !== lastCheck) return;   // the form changed after this was sent
    state.problems = state.lastProblems = event.problems;
    state.summary = event.summary;
    state.utilities = event.utilities;
    form.showUtilities(event.utilities.map(utility => utility.name));
    form.showProblems(event.problems);
    describe();
  } else if (event.event === "results") {
    if (event.id === lastDescription) state.result.description = event.results;
  } else if (event.event === "file") {
    download(event.kind, bytes(event.content));
  } else if (event.event === "rejected") {
    state.fileProblem = event.code;
  } else if (event.event === "opened") {
    showOpened(event);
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
    if (event.event === "start" || event.event === "improvement") result.trace.push([event.iteration, event.perf]);
    result.current = event.perf;
    result.iteration = event.iteration;
    result.elapsed = event.elapsed;
    if (event.design) result.design = withNumbers(event.design);
    if (event.event === "done") {
      state.status = result.ended = "done";
      describe();
    }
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

// Asks Python for the summary and the choice sets of the last design. It uses the names, labels
// and blocks that are now in the form, unless the model has changed since the optimisation.
let lastDescription = 0;
function describe() {
  const { result, status } = state;
  if (!result?.design || !["done", "stopped"].includes(status)) return;
  const outdated = technicalPart(form.project) !== technicalPart(result.project);
  if (!outdated && !state.summary) return;   // called again when the form is checked and correct
  if (outdated && result.description) return;
  lastDescription += 1;
  result.shown = structuredClone(outdated ? result.project : form.project);   // also used for the downloads
  engine.send({ type: "results", id: lastDescription, project: result.shown, design: result.design });
}

// While it runs, the engine sends the design without the column CS.
function withNumbers({ columns, rows }) {
  if (columns[0] === "CS") return { columns, rows };
  return { columns: ["CS", ...columns], rows: rows.map((row, i) => [i + 1, ...row]) };
}

let timer;
const form = new Form(() => {
  state.problems = state.summary = null;
  lastCheck += 1;
  clearTimeout(timer);
  timer = setTimeout(checkModel, 250);   // wait for a pause in the typing
  render();
});

// What the project file had when it was last saved or opened, to know if something would be lost.
let saved = null;
const unsaved = () => !(form.isEmpty() && !state.result) && projectText(form.project, state.result) !== saved;

async function loadExample() {
  if (unsaved() && !confirm(t("replace_model"))) return;
  form.load(await (await fetch(new URL("../examples/basic.json", import.meta.url))).json());
  saved = projectText(form.project, state.result);
}

function saveProject() {
  saved = projectText(form.project, state.result);
  download("project", saved);
}

async function openProject(file) {
  state.fileProblem = null;
  if (file.size > MAX_FILE) state.fileProblem = "file_large";
  else if (!unsaved() || confirm(t("replace_model"))) engine.send({ type: "open", text: await file.text() });
  render();
}

// The file is correct: Python has checked it.
function showOpened({ project, result }) {
  lastDescription += 1;
  state.result = result && { ...result, criterion: result.project.design.criterion, description: null };
  state.status = result ? result.ended : "ready";
  state.error = "";
  form.load(project);
  saved = projectText(form.project, state.result);
}

function downloadResult(kind) {
  const { shown, design, ended } = state.result;
  engine.send({ type: "download", kind, project: shown, design, ended });
}

function modelStatus() {
  if (!state.problems) return ["checking", state.status === "running" ? t("model_waiting") : t("model_checking")];
  if (state.summary) return ["valid", t("model_valid", state.summary)];
  return ["incomplete", t("model_incomplete", { count: state.problems.filter(problem => !problem.warning).length })];
}

// Value of the criterion. The engine sends null when it is infinite.
const criterionValue = value => value === null
  ? t("infinite") : number(value, { minimumSignificantDigits: 6, maximumSignificantDigits: 6 });

// What the user should know about the result: [kind, text], or null.
function resultNote() {
  const { result, status } = state;
  if (status === "failed") return ["failed", t("result_failed")];
  if (!result || result.initial === undefined) return null;
  if (technicalPart(form.project) !== technicalPart(result.project)) return ["outdated", t("result_outdated")];
  if (result.current === null && ["done", "stopped"].includes(status)) return ["infinite", t("result_infinite")];
  return null;
}

// The mark of each step in the menu.
function stepMarks() {
  const marks = {};
  for (const step of ["attributes", "parameters", "utilities", "conditions", "design"]) {
    const own = state.lastProblems?.filter(({ field, warning }) => field.split(".")[0] === step && !warning);
    const wrong = own?.filter(problem => problem.code !== "required").length;
    if (wrong) marks[step] = { kind: "wrong", count: wrong };
    else marks[step] = { kind: own?.length === 0 ? "ok" : "pending" };
  }
  // Having no conditions is correct, but at the beginning it would look as if it was already done
  if (!form.project.conditions.trim() && form.isEmpty()) marks.conditions = { kind: "pending" };
  const { result } = state;
  const current = result?.ended && technicalPart(form.project) === technicalPart(result.project);
  marks.result = { kind: current ? "ok" : "pending" };
  return marks;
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
  const idle = ["ready", "done", "failed", "stopped"].includes(status);
  $("open").disabled = !idle;
  $("save").disabled = status === "running";
  $("file-problem").hidden = !state.fileProblem;
  $("file-problem").textContent = state.fileProblem ? t(state.fileProblem) : "";
  for (const kind of ["excel", "script"]) $(`download-${kind}`).disabled = !idle;
  $("run").disabled = !state.summary || !idle;
  $("run-help").hidden = !state.problems || Boolean(state.summary);
  drawSteps(stepMarks());
  $("stop").disabled = status !== "running";
  fillList($("versions"), Object.entries(state.versions));
  $("citation").textContent = t("about_citation", { version: state.versions.choicedesign ?? "…" });

  const note = resultNote();
  $("result-note").hidden = !note;
  $("result-note").dataset.kind = note?.[0] ?? "";
  $("result-note").textContent = note?.[1] ?? "";

  const { result } = state;
  const criterion = result && { criterion: t(`error_${result.criterion}`) };
  const started = result && result.initial !== undefined;
  $("current-label").textContent = started ? t("current_error", criterion) : "";
  $("current").textContent = started ? criterionValue(result.current) : "";
  drawChart(started ? result.trace : [], result?.iteration ?? 0, criterionValue);
  fillList($("progress"), !started ? [] : [
    [t("initial_error", criterion), criterionValue(result.initial)],
    [t("iteration"), number(result.iteration)],
    [t("elapsed"), number(result.elapsed, { style: "unit", unit: "second", maximumFractionDigits: 1 })],
  ]);
  drawResults(result);
}

function run() {
  lastDescription += 1;   // ignore a summary of the previous design that has not arrived yet
  state.status = "running";
  state.error = "";
  state.result = {
    project: structuredClone(form.project),   // a copy, to know later if the form has changed
    criterion: form.project.design.criterion,
    initial: undefined,   // values of the criterion: undefined = none yet, null = infinite
    current: undefined,
    iteration: 0,
    elapsed: 0,
    trace: [],            // [[iteration, value], ...]: the first design and each improvement
    design: null,         // {columns: [...], rows: [[...], ...]}
    ended: null,          // "done" or "stopped"
    shown: null,          // form used for the description: names, labels and blocks can change later
    description: null,    // see describe() in py/results.py
  };
  engine.send({ type: "optimise", project: form.project });
  render();
}

function stop() {
  engine.stop();
  state.status = "stopping";
  state.result.ended = "stopped";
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
  drawTheme();
  drawResults(null);   // to draw them again in the new language
  render();
}

$("example").addEventListener("click", loadExample);
$("save").addEventListener("click", saveProject);
$("open").addEventListener("click", () => $("file").click());
$("file").addEventListener("change", () => {
  const [file] = $("file").files;
  if (file) openProject(file);
  $("file").value = "";   // so that choosing the same file again is also a change
});
for (const kind of ["excel", "script"]) {
  $(`download-${kind}`).addEventListener("click", () => downloadResult(kind));
}
// The browser asks before closing or reloading the page.
window.addEventListener("beforeunload", event => { if (unsaved()) event.preventDefault(); });
$("run").addEventListener("click", run);
$("stop").addEventListener("click", stop);
$("retry").addEventListener("click", retry);
for (const button of document.querySelectorAll(".open-about")) {
  button.addEventListener("click", () => $("about").showModal());
}
$("close-about").addEventListener("click", () => $("about").close());
$("language").addEventListener("change", () => changeLanguage($("language").value));

engine.start();
await changeLanguage(savedLanguage());
