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
    return {'name': name, 'title': '', 'levels': levels, 'labels': labels}


def parameter(name, prior='0.1', std='', asc=False):
    return {'name': name, 'prior': prior, 'std': std, 'asc': asc}


def design(**changes):
    return {'situations': '9', 'blocks': '', 'algorithm': 'swap', 'criterion': 'd', 'draws': '100', 'cost': '', 'wtp': [],
            'iterations': '10', 'noimprovement': '', 'minutes': '', 'seed': '1'} | changes


def small():
    return {'attributes': [attribute('a1'), attribute('a2')], 'parameters': [parameter('b')],
            'utilities': 'V1 = b*a1\nV2 = b*a2', 'alternatives': [], 'conditions': '', 'design': design()}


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
               'utilities': 'V1 = b_cost*cost_bus\nV2 = b_cost*cost_car + b_parking*parking\nV3 = 0',
               'alternatives': [], 'conditions': '', 'design': design(situations='6')}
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
    assert ('attributes', 'no_attributes') in found({'attributes': [], 'parameters': [], 'utilities': 'V1 = 0\nV2 = 0', 'alternatives': [], 'conditions': '', 'design': design()})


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


@pytest.mark.parametrize('text, problems', [
    ('a1 > a2', []), ('\n a1 > a2 \n\nif a1 == 1 then a2 < 3\n', []), ('a1 == 3 & a2 == 1', []),
    ('a1 > a2\na1 > b', [('condition_invalid', {'line': 2})]), ('a1 = a2', [('condition_invalid', {'line': 1})]),
    ('a1 > a2\n\na1 +\nif a1 > 1', [('condition_invalid', {'line': 3}), ('condition_invalid', {'line': 4})]),
    ('__import__("os") > 1', [('condition_invalid', {'line': 1})]),
    ('a1 > 3', [('conditions_impossible', {})]), ('a1 > a2\na2 > a1', [('conditions_impossible', {})])])
def test_conditions(text, problems):
    project = small()
    project['conditions'] = text
    built, found_, _ = model.check(project)
    assert [(p.code, p.values) for p in found_] == problems
    assert all(p.field == 'conditions' for p in found_)
    if not problems:
        assert built.conditions == [line.strip() for line in text.splitlines() if line.strip()]


def test_checking_conditions_does_not_change_the_random_numbers():
    project = small()
    project['conditions'] = 'a1 > a2'
    np.random.seed(5)
    expected = np.random.rand()
    np.random.seed(5)
    model.check(project)
    assert np.random.rand() == expected


@pytest.mark.parametrize('changes, problems', [
    ({'situations': ''}, [('situations', 'required')]), ({'situations': '1'}, [('situations', 'whole_invalid')]),
    ({'situations': '9.5'}, [('situations', 'whole_invalid')]), ({'situations': '10'}, [('situations', 'unbalanced')]),
    ({'iterations': ''}, [('iterations', 'limit_missing')]), ({'iterations': '0'}, [('iterations', 'whole_invalid')]),
    ({'iterations': '', 'noimprovement': '100'}, []), ({'noimprovement': '-1'}, [('noimprovement', 'whole_invalid')]),
    ({'minutes': '0,5'}, [('minutes', 'minutes_invalid')]), ({'minutes': '0'}, [('minutes', 'minutes_invalid')]),
    ({'iterations': '', 'minutes': '0.5'}, [('minutes', 'time_varies')]),
    ({'seed': ''}, [('seed', 'required')]), ({'seed': '4294967296'}, [('seed', 'whole_invalid')]), ({'seed': '4294967295'}, []),
    ({'criterion': 'db'}, [('criterion', 'std_missing')]), ({'criterion': 's'}, []), ({'criterion': 'a'}, []),
    ({'criterion': 'c'}, [('cost', 'required'), ('wtp', 'required')]),
    ({'criterion': 'c', 'cost': 'b', 'wtp': ['b']}, [('wtp', 'required')])])
def test_design(changes, problems):
    project = small()
    project['design'] |= changes
    built, found_, _ = model.check(project)
    assert [(p.field, p.code) for p in found_] == [(f'design.{name}', code) for name, code in problems]
    assert (built is None) == any(not p.warning for p in found_)


def test_options_for_the_package():
    project = copy.deepcopy(EXAMPLE)
    project['parameters'][3]['std'] = '0.05'
    project['design'] |= {'criterion': 'db', 'draws': '30', 'noimprovement': '200', 'minutes': '1.5', 'algorithm': 'rsc'}
    built, _, _ = model.check(project)
    assert built.situations == 18
    assert built.options == {'algorithm': 'rsc', 'criterion': 'd', 'bayes_draws': 30, 'iter_lim': 5000,
                             'noimprov_lim': 200, 'time_lim': 1.5, 'seed': 42}
    project['design']['criterion'] = 'c'
    options = model.check(project)[0].options
    assert options['cost_param'].name == 'b_cost' and [p.name for p in options['wtp_params']] == ['b_time']


def test_priors_equal_to_zero():
    project = small()
    project['parameters'][0]['prior'] = '0'
    project['design']['criterion'] = 's'
    assert found(project) == [('design.criterion', 'priors_zero')]
    project = copy.deepcopy(EXAMPLE)
    project['parameters'][3]['prior'] = '0'
    project['design']['criterion'] = 'c'
    assert found(project) == [('design.cost', 'cost_zero')]


def test_too_few_situations_for_the_parameters():
    project = copy.deepcopy(EXAMPLE)   # 5 parameters, counting the ASC, and 3 alternatives
    project['design'] |= {'situations': '2', 'blocks': ''}
    assert ('design.situations', 'situations_few') in found(project)
    project['design']['situations'] = '3'
    assert found(project) == []


@pytest.mark.parametrize('utilities, correct', [
    ('V1 = c1 + b*a1\nV2 = c2 + b*a2', False),              # one constant in each alternative
    ('V1 = c1 + c2 + b*a1\nV2 = b*a2', False),              # two constants with the same effect
    ('V1 = c1 + b*a1\nV2 = c1 + b*a2\nV3 = c2', False),     # every alternative has one
    ('V1 = c1 + b*a1\nV2 = c1 + b*a2\nV3 = 0*c2 + c2 - c2', False),
    ('V1 = c1 + b*a1\nV2 = b*a2\nV3 = c2', True),
    ('V1 = c1 + b*a1\nV2 = c1 + b*a2\nV3 = c1 + c2', False),
    ('V1 = c1 + b*a1\nV2 = c2 + b*a2\nV3 = 0', True),
    ('V1 = c1 + b*a1\nV2 = c2*a2 + b*a2**2', True),         # its effect depends on the design
])
def test_constants_that_cannot_be_estimated(utilities, correct):
    project = small()
    project['parameters'] += [parameter('c1', asc=True), parameter('c2', asc=True)]
    project['utilities'] = utilities
    assert found(project) == ([] if correct else [('parameters', 'constants_many')])


def test_wrong_utilities_do_not_blame_the_constants():
    project = small()
    project['parameters'] += [parameter('c1', asc=True), parameter('c2', asc=True)]
    project['utilities'] = 'V1 = c1 + b*a1\nV2 = c2 + b*a2\nV3 = other'
    assert found(project) == [('utilities', 'utility_invalid')]


@pytest.mark.parametrize('levels, code', [(5, None), (50, 'candidates_slow'), (800, 'candidates_many')])
def test_candidates_of_fedorov(levels, code):
    project = small()
    for item in project['attributes']:
        item['levels'] = ', '.join(str(i) for i in range(levels))
    project['design'] |= {'algorithm': 'federov', 'situations': str(levels)}
    assert found(project) == ([('design.algorithm', code)] if code else [])
    project['design']['algorithm'] = 'swap'
    assert found(project) == []


def test_visible_names():
    built = model.check(EXAMPLE)[0]
    assert built.titles == {f'alt{j}_{n}': title for j in (1, 2) for n, title in (
        ('mode', 'Mode'), ('cost', 'Cost'), ('time', 'Travel time'))}
    assert built.alternatives == ['Trip A', 'Trip B', 'Neither']
    built = model.check(small() | {'alternatives': ['', ' Car ', 'left over']})[0]
    assert built.titles == {'a1': 'a1', 'a2': 'a2'} and built.alternatives == [None, 'Car']

    project = copy.deepcopy(EXAMPLE)
    project['attributes'][5]['title'] = 'Cost'
    problem, = model.check(project)[1]
    assert (problem.field, problem.code, problem.values) == (
        'attributes.5.title', 'title_repeated', {'title': 'Cost', 'utility': 'V2'})


@pytest.mark.parametrize('blocks, value, code', [
    ('', None, None), ('1', None, None), ('3', 3, None), ('9', 9, None),
    ('2', None, 'blocks_uneven'), ('18', None, 'blocks_uneven'), ('0', None, 'whole_invalid'), ('x', None, 'whole_invalid')])
def test_blocks(blocks, value, code):
    project = small()
    project['design']['blocks'] = blocks
    built, _, _ = model.check(project)
    assert found(project) == ([('design.blocks', code)] if code else [])
    if not code:
        assert built.blocks == value


def test_a_huge_number_of_constants_does_not_fill_the_memory(monkeypatch):
    def fail(*args):
        raise AssertionError('checked')
    project = small()
    project['parameters'] += [parameter(f'c{i}', asc=True) for i in range(300)]
    project['utilities'] = '\n'.join(['V1 = b*a1 + b*a2', *(f'V{i + 2} = c{i}' for i in range(300))])
    monkeypatch.setattr(np.linalg, 'matrix_rank', fail)
    assert found(project) == []
