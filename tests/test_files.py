"""Checks of py/files.py, without a browser: the code must repeat the design, and bad files are rejected."""

import contextlib
import copy
import io
import json

import openpyxl
import pandas as pd
import pytest

import files
import model
import optimise
import results
from choicedesign.design import EffDesign
from conftest import ROOT

EXAMPLE = json.loads((ROOT / 'site' / 'examples' / 'basic.json').read_text())


def example(**design):
    project = copy.deepcopy(EXAMPLE)
    project['design'] |= {'iterations': '300'} | design
    return project


def solve(project):
    """Model, utilities as understood, design and blocks, as the page has them."""
    built, problems, understood = model.check(project)
    assert built, problems
    design = optimise.run(built)[0]
    return built, understood, design, results.add_blocks(EffDesign(X=built.X, ncs=len(design)), built, design)


def run_script(text, folder, monkeypatch):
    monkeypatch.chdir(folder)
    space = {'__name__': '__main__'}
    with contextlib.redirect_stdout(io.StringIO()):
        exec(compile(text, 'design.py', 'exec'), space)
    return space['optimal_design']


def assert_repeats(project, folder, monkeypatch, repeatable=True):
    built, understood, design, blocks = solve(project)
    text = files.script(built, understood, design, repeatable)
    again = run_script(text, folder, monkeypatch)
    assert again[design.columns].to_numpy().tolist() == design.to_numpy().tolist()
    if blocks is not None:
        assert again['Block'].tolist() == blocks.tolist()
    return text


@pytest.mark.parametrize('algorithm', ['swap', 'rsc', 'federov'])
@pytest.mark.parametrize('criterion', ['d', 'db', 'a', 'c', 's'])
def test_script_repeats_the_design(algorithm, criterion, tmp_path, monkeypatch):
    project = example(algorithm=algorithm, criterion=criterion, draws='10', noimprovement='200',
                      iterations='3' if algorithm == 'federov' else '100')
    project['parameters'][3]['std'] = '0.05'
    text = assert_repeats(project, tmp_path, monkeypatch)
    assert 'parse_utility' not in text and 'pd.DataFrame' not in text


def test_script_includes_a_design_that_cannot_be_repeated(tmp_path, monkeypatch):
    text = assert_repeats(example(), tmp_path, monkeypatch, repeatable=False)
    assert 'design.optimise(' not in text and 'pd.DataFrame(' in text


def test_script_with_names_that_it_uses_itself_and_unusual_utilities(tmp_path, monkeypatch):
    names = {'alt1_cost': 'design', 'alt2_cost': 'np', 'alt1_time': 'V1', 'b_cost': 'print', 'b_time': 'Attribute', 'asc_none': 'tamaño'}
    text = json.dumps(example(), ensure_ascii=False)
    for old, new in names.items():
        text = text.replace(old, new)
    project = json.loads(text)
    lines = project['utilities'].splitlines()
    lines[0] += ' + -print*(+design)/2**2 + 0*exp(design/10)*log(V1)*Attribute'
    lines[2] = 'V3 = tamaño*(1 == 1)'
    project['utilities'] = '\n'.join([*lines, 'V4 = -(1 + 2)/3', 'V5 = exp(0)'])
    project['alternatives'] = []
    text = assert_repeats(project, tmp_path, monkeypatch)
    assert 'V4 = Constant(-1.0)' in text and "design_ = Attribute('design'" in text


def test_text_of_the_user_cannot_become_code(tmp_path, monkeypatch):
    attack = "'); raise SystemExit #\n\"\"\"\\"
    project = example()
    for i in (0, 3):
        project['attributes'][i]['title'] = attack
        project['attributes'][i]['labels'] = f'{attack}, b, c'
    project['alternatives'] = [attack] * 3
    text = assert_repeats(project, tmp_path, monkeypatch)
    compile(text, 'design.py', 'exec')


def test_excel_of_the_page_and_of_the_script_have_the_same_choice_sets(tmp_path, monkeypatch):
    project = example()
    built, understood, design, blocks = solve(project)
    run_script(files.script(built, understood, design, True), tmp_path, monkeypatch)
    page = openpyxl.load_workbook(io.BytesIO(files.excel(built, design)))
    local = openpyxl.load_workbook(tmp_path / 'choice_sets.xlsx')
    assert page.sheetnames == ['Matrix', 'Block 1', 'Block 2'] and local.sheetnames == page.sheetnames[1:]
    for name in local.sheetnames:
        mine, theirs = ([list(row) for row in book[name].iter_rows(values_only=True)] for book in (page, local))
        assert mine[0] == ['Attribute', 'Trip A', 'Trip B', 'Neither'] and theirs[0][-1] == 'Opt-out'
        assert mine[1:] == theirs[1:]
    header, *rows = page['Matrix'].iter_rows(values_only=True)
    assert list(header) == [*design.columns, 'Block']
    assert [list(row) for row in rows] == [[*row, block] for row, block in zip(design.to_numpy().tolist(), blocks)]


def test_excel_with_formulas_control_characters_and_two_alternatives_without_attributes():
    project = example(blocks='')
    project['utilities'] += '\nV4 = 0'
    project['alternatives'] = ['=1+1', '', '', 'Stay\x07 home']
    for i in (1, 4):
        project['attributes'][i]['title'] = '=HYPERLINK("http://x")'
    built, _, design, _ = solve(project)
    book = openpyxl.load_workbook(io.BytesIO(files.excel(built, design)))
    assert book.sheetnames == ['Matrix', 'Design']
    rows = list(book['Design'].iter_rows())
    assert [cell.value for cell in rows[0]] == ['Attribute', '=1+1', 'Alt 2', 'Opt-out', 'Stay  home']
    assert [cell.value for cell in rows[3]][0] == '=HYPERLINK("http://x")'
    assert [cell.value for cell in rows[3]][3:] == ['-', '-']
    assert all(cell.data_type != 'f' for sheet in book for row in sheet.iter_rows() for cell in row)


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------

@pytest.fixture(scope='module')
def saved():
    project = example()
    _, _, design, _ = solve(project)
    result = {'project': copy.deepcopy(project), 'ended': 'done', 'initial': None, 'current': 0.05, 'iteration': 300, 'elapsed': 1.5,
              'trace': [[0, None], [3, 0.07], [120, 0.05]],
              'design': {'columns': list(design.columns), 'rows': design.to_numpy().tolist()}}
    return {'app': 'choicedesign', 'format': 1, 'project': project, 'result': result}


def test_open_returns_what_was_saved(saved):
    assert files.open_project(json.dumps(saved)) == {'project': saved['project'], 'result': saved['result']}
    assert files.open_project(json.dumps(saved | {'result': None})) == {'project': saved['project'], 'result': None}


def test_files_without_the_chart_can_be_opened(saved):
    data = copy.deepcopy(saved)
    del data['result']['trace']   # the first version did not save it
    assert files.open_project(json.dumps(data))['result'] == saved['result'] | {'trace': []}


def test_an_incomplete_model_can_be_saved(saved):
    project = copy.deepcopy(saved['project'])
    project['utilities'] = 'V1 = <script>alert(1)</script>'
    assert files.open_project(json.dumps(saved | {'project': project}))['project'] == project


def test_unknown_keys_are_ignored(saved):
    data = copy.deepcopy(saved)
    data['project']['other'] = data['project']['attributes'][0]['__proto__'] = 1
    assert files.open_project(json.dumps(data))['project'] == saved['project']


def rejected(text):
    with pytest.raises(files.Rejected) as error:
        files.open_project(text)
    return error.value.code


@pytest.mark.parametrize('text', ['', 'x', '[]', 'null', '1', '{}', '{"app": "choicedesign"}', '[' * 100_000,
                                  '{"app": "choicedesign", "format": 1, "project": {}}', '{"app": "choicedesign", "format": true}'])
def test_other_files_are_rejected(text):
    assert rejected(text) == 'file_unreadable'


def test_large_and_newer_files_are_rejected(saved):
    assert rejected(' ' * (files.MAX_FILE + 1)) == 'file_large'
    assert rejected(json.dumps(saved | {'format': 2})) == 'file_newer'


@pytest.mark.parametrize('path, value', [
    (('project', 'utilities'), 5), (('project', 'attributes'), {}), (('project', 'attributes', 0, 'name'), None),
    (('project', 'parameters', 0, 'asc'), 'yes'), (('project', 'alternatives'), [1]), (('project', 'design', 'algorithm'), 'other'),
    (('project', 'design', 'criterion'), ['d']), (('project', 'design', 'wtp'), 'b'),
    (('result', 'ended'), 'x'), (('result', 'current'), '1'), (('result', 'current'), True), (('result', 'iteration'), None),
    (('result', 'current'), float('nan')), (('result', 'project', 'utilities'), 'V1 = 0'),
    (('result', 'trace'), [[1]]), (('result', 'trace'), [[5, .1], [2, .1]]), (('result', 'trace'), [[None, .1]]), (('result', 'trace'), 'x'),
    (('result', 'design', 'rows'), []), (('result', 'design', 'rows', 0), [1, 2]), (('result', 'design', 'rows', 0, 0), 7),
    (('result', 'design', 'rows', 0, 1), 99), (('result', 'design', 'rows', 0, 1), None), (('result', 'design', 'columns', 1), 'x')])
def test_damaged_files_are_rejected(saved, path, value):
    data = copy.deepcopy(saved)
    *start, last = path
    target = data
    for key in start:
        target = target[key]
    target[last] = value
    assert rejected(json.dumps(data)) == 'file_unreadable'


def test_design_that_breaks_the_conditions_is_rejected(saved):
    data = copy.deepcopy(saved)
    data['result']['design']['rows'][0][1:3] = [3, 5]   # by bicycle, the cost must be 0
    assert rejected(json.dumps(data)) == 'file_unreadable'
