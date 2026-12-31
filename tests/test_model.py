"""Checks of py/model.py, without a browser."""

import copy
import json

import numpy as np
import pandas as pd
import pytest

import model
from choicedesign.expressions import ASC, Attribute, Parameter
from conftest import ROOT

EXAMPLE = json.loads((ROOT / 'site' / 'examples' / 'basic.json').read_text())


def attribute(name, levels='1, 2, 3', labels=''):
    return {'name': name, 'levels': levels, 'labels': labels}


def parameter(name, prior='0.1', std='', asc=False):
    return {'name': name, 'prior': prior, 'std': std, 'asc': asc}


def small():
    return {'attributes': [attribute('a1'), attribute('a2')], 'parameters': [parameter('b')],
            'utilities': 'V1 = b*a1\nV2 = b*a2'}


def found(project):
    return [(p.field, p.code) for p in model.check(project)[1]]


def test_example_gives_the_same_utilities_as_python():
    built, problems, _ = model.check(EXAMPLE)
    assert problems == []
    m1, c1, t1, m2, c2, t2 = X = [Attribute(f'alt{j}_{n}', levels) for j in (1, 2) for n, levels in (
        ('mode', [1, 2, 3]), ('cost', [0, 3, 5]), ('time', [10, 20, 30]))]
    none = ASC('asc_none', -1)
    b2, b3, bc, bt = (Parameter(n, v) for n, v in (
        ('b_mode2', .2), ('b_mode3', -.4), ('b_cost', -.1), ('b_time', -.02)))
    V = {1: b2 * (m1 == 2) + b3 * (m1 == 3) + bc * c1 + bt * t1,
         2: b2 * (m2 == 2) + b3 * (m2 == 3) + bc * c2 + bt * t2,
         3: none}
    rng = np.random.default_rng(1)
    data = pd.DataFrame({x.name: rng.choice(x.levels, 50) for x in X})
    assert [(x.name, x.levels) for x in built.X] == [(x.name, x.levels) for x in X]
    assert built.V.keys() == V.keys()
    for j in V:
        np.testing.assert_array_equal(built.V[j].evaluate(data), V[j].evaluate(data))
    assert [type(p) for p in built.parameters] == [ASC] + [Parameter] * 4
    assert built.labels == {f'alt{j}_mode': {1: 'Bus', 2: 'Metro', 3: 'Bicycle'} for j in (1, 2)}


def test_alternatives_can_have_different_attributes_and_levels():
    project = {'attributes': [attribute('cost_bus', '1, 2.5'), attribute('cost_car', '10, 20, 30'), attribute('parking', '5')],
               'parameters': [parameter('b_cost', '-.1', '0.02'), parameter('b_parking', '-1e-1')],
               'utilities': 'V1 = b_cost*cost_bus\nV2 = b_cost*cost_car + b_parking*parking\nV3 = 0'}
    built, problems, _ = model.check(project)
    assert problems == []
    assert [x.levels for x in built.X] == [[1, 2.5], [10, 20, 30], [5]]
    assert [(p.prior, p.prior_std) for p in built.parameters] == [(-.1, .02), (-.1, None)]
    row = pd.DataFrame({'cost_bus': [2.5], 'cost_car': [20], 'parking': [5]})
    assert [float(np.squeeze(built.V[j].evaluate(row))) for j in (1, 2, 3)] == pytest.approx([-.25, -2.5, 0])


@pytest.mark.parametrize('name, code', [
    ('', 'required'), ('a b', 'name_invalid'), ('a-b', 'name_invalid'), ('1a', 'name_invalid'), ('ﬁ', 'name_invalid'),
    ('<b>', 'name_invalid'), ('x' * 51, 'name_long'), ('CS', 'name_reserved'), ('Block', 'name_reserved'),
    ('exp', 'name_reserved'), ('if', 'name_reserved'), ('a2', 'name_repeated'), ('b', 'name_repeated')])
def test_names(name, code):
    project = small()
    project['attributes'].append(attribute(name))
    if name == 'b':
        assert ('parameters.0.name', code) in found(project)
    else:
        assert ('attributes.2.name', code) in found(project)


def test_names_accept_accents():
    project = json.loads(json.dumps(small()).replace('a1', 'tamaño_1'))
    assert found(project) == []


@pytest.mark.parametrize('field, value, code', [
    ('levels', '', 'required'), ('levels', '1, x', 'level_invalid'), ('levels', '1,,2', 'level_invalid'),
    ('levels', '1 2', 'level_invalid'), ('levels', 'nan', 'level_invalid'), ('levels', '1e999', 'level_invalid'),
    ('levels', '1_0', 'level_invalid'), ('levels', '1, 1.0', 'level_repeated'), ('levels', '0,5, 0,7', 'level_repeated'),
    ('labels', 'a, b', 'labels_count'), ('labels', 'a, , c', 'label_empty')])
def test_levels_and_labels(field, value, code):
    project = small()
    project['attributes'][1][field] = value
    assert found(project) == [(f'attributes.1.{field}', code)]


@pytest.mark.parametrize('field, value, code', [
    ('prior', '', 'required'), ('prior', '0,5', 'number_invalid'), ('prior', 'inf', 'number_invalid'),
    ('std', '0', 'std_invalid'), ('std', '-1', 'std_invalid'), ('std', 'x', 'std_invalid')])
def test_parameters(field, value, code):
    project = small()
    project['parameters'][0][field] = value
    assert found(project) == [(f'parameters.0.{field}', code)]


def test_at_least_one_attribute_and_one_parameter_that_is_not_an_asc():
    project = small()
    project['parameters'][0]['asc'] = True
    assert found(project) == [('parameters', 'no_parameters')]
    assert ('attributes', 'no_attributes') in found({'attributes': [], 'parameters': [], 'utilities': 'V1 = 0\nV2 = 0'})


@pytest.mark.parametrize('text, code', [
    ('', 'required'), ('b*a1', 'utility_start'), ('b*a1\nV1 = b*a2', 'utility_start'), ('V1 = b*a1 + b*a2', 'utility_few'),
    ('V1 = b*a1\n  + b*a2\nV2 = 0', 'utility_start'), ('V1 = b*a1\nV3 = b*a2', 'utility_order'),
    ('V1 = b*a1\nV1 = b*a2', 'utility_order'), ('V1 =\nV2 = b*a1 + b*a2', 'utility_empty'),
    ('V1 = b*a1\nV2 = b*zz', 'utility_invalid'), ('V1 = b*a1\nV2 = b*a2 +', 'utility_invalid'),
    ('V1 = b*a1 V2 = b*a2', 'utility_joined'), ('V1 = b*a1; V2 = b*a2', 'utility_joined'),
    ('V1 = b*a1\nV2 = b*a2 /', 'utility_end'), ('V1 = b*a1\nV2 = b*a2;', 'utility_end')])
def test_utilities(text, code):
    project = small()
    project['utilities'] = text
    assert found(project) == [('utilities', code)]


def test_blank_lines_spaces_and_windows_line_ends_are_ignored():
    project = small()
    project['utilities'] = '\r\n  V1=b*a1  \r\n\r\nV2 = b*a2/2\r\n'
    model_, problems, understood = model.check(project)
    assert problems == []
    assert understood == [{'name': 'V1', 'text': 'b * a1'}, {'name': 'V2', 'text': 'b * a2 / 2'}]


def test_what_was_understood_is_equivalent_and_shows_what_was_not():
    _, _, understood = model.check(EXAMPLE)
    again = EXAMPLE | {'utilities': '\n'.join(f"{u['name']} = {u['text']}" for u in understood)}
    data = pd.DataFrame({a['name']: [float(x) for x in a['levels'].split(',')] for a in EXAMPLE['attributes']})
    first, second = model.check(EXAMPLE)[0].V, model.check(again)[0].V
    for j in first:
        np.testing.assert_array_equal(first[j].evaluate(data), second[j].evaluate(data))

    project = small()
    project['utilities'] = 'V1 = b*a1 +\nV2 = b*a2'
    assert model.check(project)[2] == [{'name': 'V1', 'text': None}, {'name': 'V2', 'text': 'b * a2'}]


def test_unused_attributes_and_parameters_are_problems():
    project = small()
    project['attributes'].append(attribute('a3'))
    project['parameters'].append(parameter('c'))
    assert found(project) == [('attributes.2.name', 'unused'), ('parameters.1.name', 'unused')]
    # A name inside another one does not count as used
    project['utilities'] = 'V1 = b*a1 + c\nV2 = b*a2 + a31'
    assert found(project) == [('utilities', 'utility_invalid')]


@pytest.mark.parametrize('code', ['__import__("os").system("x")', 'a1.__class__', '(lambda: 1)()', '[a1][0]', 'open("x")'])
def test_code_in_a_utility_is_rejected(code):
    project = small()
    project['utilities'] = f'V1 = b*a1\nV2 = b*a2 + {code}'
    built, problems, _ = model.check(project)
    assert built is None and [p.code for p in problems] == ['utility_invalid']


def test_check_does_not_change_the_project():
    project = copy.deepcopy(EXAMPLE)
    model.check(project)
    assert project == EXAMPLE
