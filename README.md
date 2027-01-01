<img src="brand/logo.svg" alt="" width="64">

# ChoiceDesign app

Free web interface for building efficient designs for discrete choice experiments.
It runs the [choicedesign](https://github.com/ighdez/choicedesign) Python package inside the browser,
with [Pyodide](https://pyodide.org): there is no server, and the data never leaves the user's computer.

**Use it at [choicedesign.app](https://choicedesign.app).** Write a model (attributes, parameters,
utilities and conditions), which is checked as you type, optimise it, see the choice sets and download
the design in Excel or as Python code. Projects are saved as files. The designs you create are yours.

Found a problem? [Tell us here](https://github.com/ighdez/choicedesign-app/issues).

## How to cite

> Hernández, J. I. (2026). *ChoiceDesign* (version 1.4.0) [Computer software]. https://choicedesign.app

The version is that of the `choicedesign` package, shown at the bottom of the page. The same data is in `CITATION.cff`.

## Run it locally

Needs Python 3.14, and Chrome for the tests. There is nothing to compile.

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python scripts/fetch_vendor.py   # downloads Pyodide and the packages, checking each hash
.venv/bin/python scripts/serve.py          # http://127.0.0.1:8000/
.venv/bin/python scripts/serve.py --wifi   # also for other devices in the same network, e.g. a phone
scripts/test_all.sh                         # every test, about a minute, in Chrome
BROWSER=firefox scripts/test_all.sh         # or webkit, the engine of Safari. First: .venv/bin/playwright install firefox webkit
```

## How it is organised

- `site/` is the page. To publish it, `scripts/pack_site.py` puts each version in its own folder, so that a
  browser never mixes files of two versions, and keeps the last ones for pages that are still open.
  - `index.html`, `css/`: the page.
  - `js/main.js`: connects everything. `js/form.js`: the model form. `js/results.js`: the results.
    `js/files.js`: downloads. `js/steps.js`, `js/tabs.js`, `js/theme.js` and `js/chart.js`: what their names say. `js/engine.js`: starts and stops Python. `js/worker.js`: loads Python
    in a background thread. `js/i18n.js`: languages.
  - `py/model.py`: checks the model and builds it with `choicedesign`. `py/bridge.py`: messages between
    the page and Python. `py/optimise.py`: one call to the package.
    `py/results.py`: summary, blocks and choice sets. `py/files.py`: Excel, Python code and projects.
  - `examples/`: example models.
  - `i18n/`: interface texts, one file per language, with the same keys.
  - `vendor.lock.json`: version, source and SHA-256 of every third-party file.
  - `vendor/`: those files. Not in git; created by `fetch_vendor.py`.
- `brand/`: the logo, in colour, for dark backgrounds and in one colour.
- `scripts/`: download, local server, tests and publication.
- `tests/`: includes a mirror test, which compares designs from the browser with the package run locally.

All calculations belong in `choicedesign`; JavaScript only handles the page.

## How it is published

`.github/workflows/publish.yml` runs every test on GitHub after each change. If they all pass on `main`,
`scripts/pack_site.py` prepares `dist/`, which is published on GitHub Pages. This only happens while the repository variable `PUBLISH` is `true`.
When the engine is updated, change its version in `site/vendor.lock.json`, `requirements-dev.txt`,
`CITATION.cff` and the citation above.

## Licence

GNU GPL, version 3 or later. See `LICENSE` and, for included software, `site/THIRD_PARTY.txt`.
