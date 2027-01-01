// The model form: attributes, parameters, utilities, conditions and options of the design.
// `project` holds the text exactly as typed; py/model.py is what checks and understands it.

import { t } from "./i18n.js";

const $ = id => document.getElementById(id);

// What each table asks for. `make` creates an empty row.
const TABLES = {
  attributes: {
    fields: ["name", "title", "levels", "labels"],
    make: () => ({ name: "", title: "", levels: "", labels: "" }),
  },
  parameters: {
    fields: ["name", "prior", "std", "asc"],
    make: () => ({ name: "", prior: "", std: "", asc: false }),
  },
};

// Iterations suggested for each algorithm: one of Fedorov is thousands of times slower.
const ITERATIONS = { swap: "5000", rsc: "5000", federov: "50" };

export const emptyProject = () => ({
  attributes: [TABLES.attributes.make()],
  parameters: [TABLES.parameters.make()],
  utilities: "",
  alternatives: [],
  conditions: "",
  design: {
    situations: "", blocks: "", algorithm: "swap", criterion: "d", draws: "200", cost: "", wtp: [],
    iterations: ITERATIONS.swap, noimprovement: "", minutes: "", seed: "42",
  },
});

const TEXTS = ["utilities", "conditions"];   // text boxes with one item per line

// The part of a project that determines the design, as text. The rest (visible names, labels
// and blocks) can change without having to optimise again.
export function technicalPart(project) {
  const { attributes, alternatives, design, ...rest } = project;
  const { blocks, ...options } = design;
  return JSON.stringify([attributes.map(({ name, levels }) => [name, levels]), rest, options]);
}

export class Form {
  project = emptyProject();
  #problems = [];
  #utilities = [];   // names of the utilities: V1, V2...
  #onChange;

  constructor(onChange) {
    this.#onChange = onChange;
    for (const group of Object.keys(TABLES)) {
      $(`add-${group}`).addEventListener("click", () => {
        this.project[group].push(TABLES[group].make());
        this.#changedRows(group);
        this.#input(group, this.project[group].length - 1, "name").focus();
      });
    }
    for (const name of TEXTS) {
      $(name).addEventListener("input", () => {
        this.project[name] = $(name).value;
        this.#onChange();
      });
    }
    for (const input of this.#designInputs()) {
      input.addEventListener("input", () => this.#changeDesign(input));
    }
  }

  load(project) {
    this.project = project;
    this.draw();
    this.#onChange();
  }

  // Is there anything the user would lose?
  isEmpty() {
    return JSON.stringify(this.project) === JSON.stringify(emptyProject());
  }

  // Builds everything again. Needed when rows or the language change, not while typing:
  // replacing an input would take the cursor out of it.
  draw() {
    for (const group of Object.keys(TABLES)) this.#drawRows(group);
    for (const name of TEXTS) $(name).value = this.project[name];
    this.#drawNames();
    this.#drawDesign();
    this.#drawAlternatives();
    this.showProblems(this.#problems);
  }

  // Text boxes and lists of project.design. The options for the C criterion are drawn apart.
  #designInputs() {
    return document.querySelectorAll('input[id^="design."], select[id^="design."]');
  }

  #changeDesign(input) {
    const { design } = this.project;
    const field = input.id.replace("design.", "");
    // Change the suggested number of iterations, unless the user wrote another one
    const suggested = field === "algorithm" && design.iterations === ITERATIONS[design.algorithm];
    design[field] = input.value;
    if (suggested) design.iterations = ITERATIONS[design.algorithm];
    this.#drawDesign();
    this.#onChange();
  }

  #drawDesign() {
    const { design, parameters } = this.project;
    const names = parameters.filter(item => !item.asc && item.name.trim()).map(item => item.name.trim());

    const cost = $("design.cost");
    cost.replaceChildren(...["", ...names].map(name => new Option(name, name)));
    if (!names.includes(design.cost)) design.cost = "";
    design.wtp = design.wtp.filter(name => names.includes(name) && name !== design.cost);

    $("wtp-options").replaceChildren(...names.filter(name => name !== design.cost).map(name => {
      const label = document.createElement("label");
      const box = document.createElement("input");
      box.type = "checkbox";
      box.checked = design.wtp.includes(name);
      box.addEventListener("change", () => {
        design.wtp = box.checked ? [...design.wtp, name] : design.wtp.filter(other => other !== name);
        this.#onChange();
      });
      label.append(box, ` ${name}`);
      return label;
    }));

    for (const input of this.#designInputs()) {
      const value = design[input.id.replace("design.", "")];
      if (input.value !== value) input.value = value;   // writing the same value would move the cursor
    }
    for (const part of document.querySelectorAll("[data-criterion]")) {
      part.hidden = part.dataset.criterion !== design.criterion;
    }
  }

  // Keep the parameters chosen for the C criterion while their name is being changed.
  #rename(before, after) {
    const { design } = this.project;
    if (design.cost === before) design.cost = after;
    design.wtp = design.wtp.map(name => name === before ? after : name);
  }

  #changedRows(group) {
    this.#problems = [];   // they point to rows by position, which may have changed
    this.#drawRows(group);
    this.#drawNames();
    this.#drawDesign();
    this.#onChange();
  }

  #input(group, row, field) {
    return $(`${group}.${row}.${field}`);
  }

  #drawRows(group) {
    $(group).replaceChildren(...this.project[group].map((item, row) => {
      const tr = document.createElement("tr");
      for (const field of TABLES[group].fields) tr.append(this.#cell(group, item, row, field));

      const remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = t("remove");
      remove.setAttribute("aria-label", t("remove_row", { number: row + 1 }));
      remove.addEventListener("click", () => {
        this.project[group].splice(row, 1);
        this.#changedRows(group);
        $(`add-${group}`).focus();
      });
      const last = document.createElement("td");
      last.append(remove);
      tr.append(last);
      return tr;
    }));
  }

  #cell(group, item, row, field) {
    const td = document.createElement("td");
    const label = t(`${group}_${field}`);
    td.dataset.label = label;   // shown by the style sheet on narrow screens
    const input = document.createElement("input");
    input.id = `${group}.${row}.${field}`;
    input.setAttribute("aria-label", `${label} ${row + 1}`);

    if (field === "asc") {
      input.type = "checkbox";
      input.checked = item.asc;
      input.addEventListener("change", () => {
        item.asc = input.checked;
        this.#input(group, row, "std").disabled = item.asc;
        this.#drawDesign();
        this.#onChange();
      });
    } else {
      input.type = "text";
      input.value = item[field];
      input.autocomplete = "off";
      input.spellcheck = ["title", "labels"].includes(field);
      input.disabled = field === "std" && item.asc;
      input.addEventListener("input", () => {
        if (field === "name" && group === "parameters") this.#rename(item.name.trim(), input.value.trim());
        item[field] = input.value;
        if (field === "name") {
          this.#drawNames();
          this.#drawDesign();
        }
        this.#onChange();
      });
    }
    td.append(input, this.#problemBox(input));
    return td;
  }

  #problemBox(input) {
    const box = document.createElement("p");
    box.id = `${input.id}.problem`;
    box.className = "problem";
    box.hidden = true;
    input.setAttribute("aria-describedby", box.id);
    return box;
  }

  // An input for the name of each alternative: as many as utilities.
  showUtilities(names) {
    if (names.join() === this.#utilities.join()) return;
    this.#utilities = names;
    this.#drawAlternatives();
  }

  #drawAlternatives() {
    const { alternatives } = this.project;
    $("alternatives-box").hidden = this.#utilities.length === 0;
    $("alternatives").replaceChildren(...this.#utilities.map((name, i) => {
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.id = `alternatives.${i}`;
      input.type = "text";
      input.autocomplete = "off";
      input.placeholder = t("alternative", { number: i + 1 });
      input.value = alternatives[i] ?? "";
      input.addEventListener("input", () => {
        while (alternatives.length < i) alternatives.push("");
        alternatives[i] = input.value;
        this.#onChange();
      });
      label.append(name, input);
      return label;
    }));
  }

  // Buttons that write a name in the utilities, where the cursor is.
  #drawNames() {
    for (const group of Object.keys(TABLES)) {
      const names = this.project[group].map(item => item.name.trim()).filter(name => name);
      $(`names-${group}`).replaceChildren(...names.map(name => {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = name;
        button.addEventListener("click", () => {
          const box = $("utilities");
          box.setRangeText(name, box.selectionStart, box.selectionEnd, "end");
          box.focus();
          box.dispatchEvent(new Event("input"));
        });
        return button;
      }));
    }
  }

  // Each problem is {field, code, values, detail, warning}; `field` is the id of the input.
  showProblems(problems) {
    this.#problems = problems;
    for (const box of document.querySelectorAll(".problem")) {
      const field = box.id.replace(/\.problem$/, "");
      const own = problems.filter(problem => problem.field === field);
      box.hidden = own.length === 0;
      box.replaceChildren(...own.flatMap(({ code, values, detail }) => {
        const message = document.createElement("span");
        message.textContent = t(`problem_${code}`, values);
        if (!detail) return [message];
        const more = document.createElement("small");
        more.lang = "en";
        more.textContent = detail;
        return [message, more];
      }));
      // A warning, or something not written yet, is not a mistake.
      const wrong = own.some(problem => !problem.warning && problem.code !== "required");
      box.classList.toggle("wrong", wrong);
      $(field)?.setAttribute("aria-invalid", String(wrong));
    }
  }
}
