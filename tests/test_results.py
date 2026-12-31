"""Checks of py/results.py against the package, without a browser."""

import copy
import json
import math

import numpy as np
import openpyxl
import pytest

import model
import optimise
import results
from choicedesign.design import EffDesign
from conftest import ROOT

EXAMPLE = json.loads((ROOT / 'site' / 'examples' / 'basic.json').read_text())


def solve(project):
    built, problems, _ = model.check(project)
    assert built, problems
    design = optimise.run(built)[0]
    return built, design, results.describe(built, design)


@pytest.fixture(scope='module')
def solved():
    project = copy.deepcopy(EXAMPLE)
    # An attribute that only exists in the second alternative
    project['attributes'].append({'name': 'alt2_wifi', 'title': 'Wi-Fi', 'levels': '0, 1', 'labels': 'No, Yes'})
    project['parameters'].append({'name': 'b_wifi', 'prior': '0.3', 'std': '', 'asc': False})
    project['utilities'] = project['utilities'].replace('b_time*alt2_time', 'b_time*alt2_time + b_wifi*alt2_wifi')
    project['design'] |= {'blocks': '3', 'iterations': '300'}
    return solve(project)


def test_choice_sets_are_those_of_the_excel_of_the_package(solved, tmp_path):
    built, design, summary = solved
    engine = EffDesign(X=built.X, ncs=18)
    np.random.seed(42)
    blocked, _ = engine.gen_blocks(design.copy(), 3)
    assert summary['blocks'] == blocked['Block'].tolist()

    engine.export_design(blocked, built.titles, tmp_path / 'x.xlsx', V=built.V, level_names=built.labels,
                         alt_names=built.alternatives[:2])
    book = openpyxl.load_workbook(tmp_path / 'x.xlsx')
    excel = {}
    for sheet in book:
        header, *rows = sheet.iter_rows(values_only=True)
        assert list(header[1:]) == summary['alternatives'][:2]
        for row in rows:
            if str(row[0]).startswith('Choice situation'):
                number = int(row[0].split()[-1])
                excel[number] = (int(sheet.title.split()[-1]), [])
            elif row[0]:
                excel[number][1].append([row[0], *(None if v is None else str(v).removesuffix('.0') for v in row[1:])])
    page = {s['number']: (s['block'], [[r['title'], *r['values'][:2]] for r in s['rows']]) for s in summary['choice_sets']}
    assert page == excel and len(page) == 18
    assert all(r['values'][2] is None for s in summary['choice_sets'] for r in s['rows'])   # the opt-out
    assert summary['choice_sets'][0]['rows'][-1]['title'] == 'Wi-Fi'
    assert summary['choice_sets'][0]['rows'][-1]['values'][0] is None


def test_levels_are_counted(solved):
    _, design, summary = solved
    for row in summary['levels']:
        times = [n for _, n in row['counts']]
        assert sum(times) == 18
        assert row['balanced'] == (len(set(times)) == 1)
    first = summary['levels'][0]
    assert first['name'] == 'alt1_mode'
    assert first['counts'] == [[label, int((design.alt1_mode == level).sum())]
                               for level, label in ((1, 'Bus'), (2, 'Metro'), (3, 'Bicycle'))]
    assert [level for level, _ in summary['levels'][1]['counts']] == ['0', '3', '5']   # not 0.0


def test_sample_sizes_and_balance(solved):
    built, design, summary = solved
    engine = EffDesign(X=built.X, ncs=18)
    sizes = engine.sample_sizes(design, built.V)
    assert summary['samples'] == [{'name': name, 'n': math.ceil(n) * 3} for name, n in sizes.items()]
    assert 'asc_none' not in sizes
    assert summary['balance'] == engine.evaluate(design, built.V)[1]


@pytest.mark.parametrize('priors', [{'b_cost': '0'}, {'b_cost': '0', 'b_time': '0', 'b_mode2': '0', 'b_mode3': '0'}])
def test_priors_equal_to_zero_need_infinite_samples(priors):
    project = copy.deepcopy(EXAMPLE)
    for item in project['parameters']:
        item['prior'] = priors.get(item['name'], item['prior'])
    project['design']['iterations'] = '50'
    summary = solve(project)[2]
    assert {s['name'] for s in summary['samples'] if s['n'] is None} == set(priors)
    json.dumps(summary, allow_nan=False)


def test_infinite_error_can_be_described():
    project = copy.deepcopy(EXAMPLE)
    project['utilities'] = ('V1 = b_mode2*alt1_mode + b_mode3*alt1_mode + b_cost*alt1_cost + b_time*alt1_time\n'
                            'V2 = b_mode2*alt2_mode + b_mode3*alt2_mode + b_cost*alt2_cost + b_time*alt2_time\nV3 = asc_none')
    project['design']['iterations'] = '20'
    summary = solve(project)[2]
    assert all(s['n'] is None for s in summary['samples'])
    json.dumps(summary, allow_nan=False)


def test_without_blocks():
    project = copy.deepcopy(EXAMPLE)
    project['design'] |= {'blocks': '', 'iterations': '50'}
    summary = solve(project)[2]
    assert summary['blocks'] is None and all(s['block'] is None for s in summary['choice_sets'])
