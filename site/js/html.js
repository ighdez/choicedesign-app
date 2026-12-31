// Small functions to create parts of the page. Texts are always inserted as text, never as HTML.

export function make(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}

// Fills a <dl> with [name, value] pairs.
export function fillList(list, pairs) {
  list.replaceChildren(...pairs.flatMap(([name, value]) => [make("dt", name), make("dd", value)]));
}

// Fills a <table> with a row of headers and rows of values.
export function fillTable(table, headers, rows) {
  const row = (tag, values) => {
    const tr = document.createElement("tr");
    tr.append(...values.map(value => make(tag, value)));
    return tr;
  };
  table.replaceChildren(row("th", headers), ...rows.map(values => row("td", values)));
}
