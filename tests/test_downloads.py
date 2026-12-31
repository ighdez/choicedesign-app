"""Downloads and projects, in the browser."""

import json
import subprocess
import sys

import openpyxl
import pytest
from playwright.sync_api import expect

from conftest import click, field, load_example, model_status, ROOT, show, wait_status

TEXTS = json.loads((ROOT / 'site' / 'i18n' / 'en.json').read_text())


def table(page):
    return page.eval_on_selector_all('#design tr', 'rows => rows.map(r => [...r.cells].map(c => c.textContent))')


def everything(page):
    """What the page shows about the form and the result."""
    return page.evaluate('''() => [
      [...document.querySelectorAll("main input, main select, main textarea")].map(e => [e.id, e.type === "checkbox" ? e.checked : e.value]),
      ...["status", "current", "progress", "chart", "description", "design", "model-status", "result-note"].map(id => document.getElementById(id).textContent)]''')


def optimise(page, **design):
    load_example(page)
    for name, value in design.items():
        field(page, f'design.{name}').fill(value)
    model_status(page, 'valid')
    click(page, '#run')


def save(page, selector, path):
    with page.expect_download() as info:
        page.click(selector)
    info.value.save_as(path)
    return info.value.suggested_filename


def test_downloaded_script_and_excel_have_the_design_of_the_page(page, tmp_path):
    optimise(page, iterations='2000', blocks='3')
    expect(page.locator('#description')).to_be_visible()
    assert save(page, '#download-script', tmp_path / 'design.py') == 'choicedesign-design.py'
    assert save(page, '#download-excel', tmp_path / 'design.xlsx') == 'choicedesign-design.xlsx'
    shown = [[float(x) for x in row] for row in table(page)[1:]]

    subprocess.run([sys.executable, 'design.py'], cwd=tmp_path, check=True, capture_output=True, timeout=60)
    for path, sheet in ((tmp_path / 'design_matrix.xlsx', 0), (tmp_path / 'design.xlsx', 0)):
        header, *rows = openpyxl.load_workbook(path).worksheets[sheet].iter_rows(values_only=True)
        assert [list(row) for row in rows] == shown
        assert header[-1] == 'Block'
    assert openpyxl.load_workbook(tmp_path / 'design.xlsx').sheetnames == ['Matrix', 'Block 1', 'Block 2', 'Block 3']


def test_script_of_a_stopped_design_includes_it(page, tmp_path):
    optimise(page, iterations='100000000')
    expect(page.locator('#design tr')).to_have_count(19)
    page.wait_for_timeout(300)
    click(page, '#stop')
    expect(page.locator('#description')).to_be_visible(timeout=60_000)
    save(page, '#download-script', tmp_path / 'design.py')
    assert 'design.optimise(' not in (tmp_path / 'design.py').read_text()
    subprocess.run([sys.executable, 'design.py'], cwd=tmp_path, check=True, capture_output=True, timeout=60)
    _, *rows = openpyxl.load_workbook(tmp_path / 'design_matrix.xlsx').active.iter_rows(values_only=True)
    assert [list(row) for row in rows] == [[float(x) for x in row] for row in table(page)[1:]]


def test_project_is_the_same_after_saving_and_opening(page, context, base_url, tmp_path):
    optimise(page, iterations='500')
    expect(page.locator('#description')).to_be_visible()
    field(page, 'alternatives.0').fill('Señal "ñ" <b>')
    model_status(page, 'valid')
    expect(page.locator('#choice-set')).to_contain_text('Señal')
    before = everything(page)
    assert save(page, '#save', tmp_path / 'p.json') == 'choicedesign-project.json'

    other = context.new_page()
    other.goto(base_url)
    wait_status(other, 'ready')
    show(other, '#description')
    other.set_input_files('#file', tmp_path / 'p.json')
    expect(other.locator('#description')).to_be_visible()
    model_status(other, 'valid')
    assert everything(other) == before
    save(other, '#save', tmp_path / 'again.json')
    assert (tmp_path / 'again.json').read_text() == (tmp_path / 'p.json').read_text()


def test_bad_file_is_explained_and_changes_nothing(page, tmp_path):
    load_example(page)
    before = everything(page)
    problem = page.locator('#file-problem')
    (tmp_path / 'bad.json').write_text('{"app": "choicedesign", "format": 1, "project": {"attributes": "<img src=x>"}}')
    page.set_input_files('#file', tmp_path / 'bad.json')
    expect(problem).to_have_text(TEXTS['file_unreadable'])
    (tmp_path / 'large.json').write_text(' ' * 5_000_001)
    page.set_input_files('#file', tmp_path / 'large.json')
    expect(problem).to_have_text(TEXTS['file_large'])
    model_status(page, 'valid')
    assert everything(page) == before


@pytest.mark.parametrize('change', ['none', 'saved', 'unsaved'])
def test_closing_asks_only_if_something_would_be_lost(page, tmp_path, change):
    load_example(page)
    if change != 'none':
        field(page, 'design.seed').fill('7')
    if change == 'saved':
        save(page, '#save', tmp_path / 'p.json')
    questions = []
    page.on('dialog', lambda d: (questions.append(d.type), d.accept()))
    page.reload()
    wait_status(page, 'ready')
    assert questions == (['beforeunload'] if change == 'unsaved' else [])


def test_opening_asks_before_losing_changes(page, tmp_path):
    load_example(page)
    save(page, '#save', tmp_path / 'p.json')
    field(page, 'design.seed').fill('7')
    page.once('dialog', lambda d: d.dismiss())
    page.set_input_files('#file', tmp_path / 'p.json')
    page.wait_for_timeout(500)
    expect(field(page, 'design.seed')).to_have_value('7')
    page.once('dialog', lambda d: d.accept())
    page.set_input_files('#file', tmp_path / 'p.json')
    expect(field(page, 'design.seed')).to_have_value('42')
