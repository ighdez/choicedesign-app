# ChoiceDesign app

Free web interface for building efficient designs for discrete choice experiments.
It runs the [choicedesign](https://github.com/ighdez/choicedesign) Python package inside the browser,
with [Pyodide](https://pyodide.org): there is no server, and the data never leaves the user's computer.

**Under construction.** For now it loads the engine and runs a control calculation.

## Run it locally

Needs Python 3.14, and Chrome for the tests. There is nothing to compile.

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python scripts/fetch_vendor.py   # downloads Pyodide and the packages, checking each hash
.venv/bin/python scripts/serve.py          # http://127.0.0.1:8000/
.venv/bin/python -m pytest
```

## How it is organised

- `site/` is exactly what gets published.
  - `index.html`, `css/`: the page.
  - `js/main.js`: form and results. `js/engine.js`: starts and stops Python. `js/worker.js`: loads Python
    in a background thread. `js/i18n.js`: languages.
  - `py/`: Python code that connects the page with `choicedesign`.
  - `i18n/`: interface texts, one file per language, with the same keys.
  - `vendor.lock.json`: version, source and SHA-256 of every third-party file.
  - `vendor/`: those files. Not in git; created by `fetch_vendor.py`.
- `scripts/`: download and local server.
- `tests/`: includes a mirror test, which compares designs from the browser with the package run locally.

All calculations belong in `choicedesign`; JavaScript only handles the page.

## Licence

GNU GPL, version 3 or later. See `LICENSE` and, for included software, `site/THIRD_PARTY.txt`.
