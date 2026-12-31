"""Checks what the user wrote and builds the model with the choicedesign classes.

A project is a dict with text exactly as it was typed::

    {'attributes': [{'name': 'alt1_cost', 'title': 'Cost', 'levels': '0, 3, 5', 'labels': ''}, ...],
     'parameters': [{'name': 'b_cost', 'prior': '-0.1', 'std': '', 'asc': False}, ...],
     'utilities': 'V1 = b_cost * alt1_cost\\nV2 = b_cost * alt2_cost',
     'alternatives': ['Bus', ''],                      # names, by position; can be missing
     'conditions': 'alt1_cost > 0',                    # one per line, can be empty
     'design': {'situations': '18', 'blocks': '', 'algorithm': 'swap', 'criterion': 'd', 'draws': '100',
                'cost': 'b_cost', 'wtp': ['b_time'],   # only for the C criterion
                'iterations': '5000', 'noimprovement': '', 'minutes': '', 'seed': '42'}}

Each attribute is one column of the design. Nothing is assumed about which
alternatives it belongs to: that depends only on where the utilities use it.

It knows nothing about the browser, so it can be tested and used locally.
"""

import ast
import keyword
import math
import re
import unicodedata
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from choicedesign.design import EffDesign
from choicedesign.expressions import ASC, Attribute, Parameter
from choicedesign.parsing import parse_utility

MAX_NAME = 50
MAX_SITUATIONS = 10_000
MAX_SEED = 2**32 - 1            # limit of numpy
SLOW_CANDIDATES = 2_000         # Fedorov tries every candidate in each iteration
MAX_CONSTANTS = 10_000          # constants times alternatives: more are not checked, because of the memory
MAX_CANDIDATES = 500_000        # more could fill the memory of the browser
SAMPLE = 20_000                 # combinations tried to see if the conditions can be satisfied
ALGORITHMS = ('swap', 'rsc', 'federov')
CRITERIA = ('d', 'db', 'a', 'c', 's')   # 'db' is the Bayesian D-error
RESERVED = {'CS', 'Block', 'exp', 'log'}  # columns added by the package, and functions
_NUMBER = re.compile(r'[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?', re.ASCII)
_UTILITY = re.compile(r'\s*V(\d+)\s*=(?!=)', re.ASCII)         # start of a line
_JOINED = re.compile(r'\bV(\d+)\s*=(?!=)', re.ASCII)            # another utility in the same line


@dataclass
class Problem:
    """Something to fix. ``field`` says where, ``code`` is a key of the language files."""
    field: str        # e.g. 'attributes.0.name' or 'utilities'
    code: str
    values: dict = field(default_factory=dict)
    detail: str = ''  # message from choicedesign, in English
    warning: bool = False   # shown, but the model can be used


@dataclass
class Model:
    X: list
    parameters: list
    V: dict
    labels: dict      # {attribute name: {level: label}}
    titles: dict      # {attribute name: name shown to respondents}
    used: dict        # {alternative: names used in its utility}
    alternatives: list  # names of the alternatives, None if the user did not write one
    conditions: list  # texts
    situations: int
    blocks: int       # or None
    options: dict     # arguments for EffDesign.optimise


def check(project):
    """Return ``(model, problems, understood)``.

    The model is None if there is any problem. ``understood`` has the utilities as
    they were read, ``{'name': 'V1', 'text': '...'}``; the text is None if it was not possible.
    """
    problems = []
    names = _check_names(project, problems)
    X, labels = _read_attributes(project['attributes'], names, problems)
    parameters = _read_parameters(project['parameters'], names, problems)
    V, used, understood = _read_utilities(project['utilities'], names, X, parameters, problems)
    # Some checks need to know the levels
    levels_correct = not any(p.field.startswith('attributes') and p.field.endswith('levels') for p in problems)
    if levels_correct and not any(p.field == 'utilities' for p in problems):
        _check_constants(X, parameters, V, problems)
    titles = _read_titles(project['attributes'], names, used, problems)
    conditions = _read_conditions(project['conditions'], X, levels_correct, problems)
    situations, blocks, options = _read_design(project['design'], X, levels_correct, parameters, V, problems)
    model = None
    if all(problem.warning for problem in problems):
        written = [_visible(name) for name in project['alternatives']]
        alternatives = [name or None for name in (written + [''] * len(V))[:len(V)]]
        model = Model(list(X.values()), list(parameters.values()), V, labels, titles, used, alternatives,
                      conditions, situations, blocks, options)
    return model, problems, understood


def _check_names(project, problems):
    """Return {field prefix: name} with the names that can be used."""
    valid, seen = {}, set()
    for group in ('attributes', 'parameters'):
        for i, item in enumerate(project[group]):
            name, where = item['name'].strip(), f'{group}.{i}.name'
            if not name:
                problems.append(Problem(where, 'required'))
            elif len(name) > MAX_NAME:
                problems.append(Problem(where, 'name_long', {'max': MAX_NAME}))
            elif name in RESERVED or keyword.iskeyword(name):
                problems.append(Problem(where, 'name_reserved', {'name': name}))
            elif not name.isidentifier() or unicodedata.normalize('NFKC', name) != name:
                problems.append(Problem(where, 'name_invalid'))
            elif name in seen:
                problems.append(Problem(where, 'name_repeated', {'name': name}))
            else:
                seen.add(name)
                valid[f'{group}.{i}'] = name
    return valid


def _visible(text):
    """Text to show, without control characters: Excel does not accept them."""
    return ''.join(' ' if unicodedata.category(c) in ('Cc', 'Cs') else c for c in text).strip()


def _number(text):
    """Number written with a decimal point, or None."""
    if not _NUMBER.fullmatch(text):
        return None
    value = float(text)
    if not math.isfinite(value):
        return None
    return int(text) if re.fullmatch(r'[+-]?\d{1,15}', text) else value


def _read_attributes(items, names, problems):
    if not items:
        problems.append(Problem('attributes', 'no_attributes'))
    X, labels = {}, {}
    for i, item in enumerate(items):
        where = f'attributes.{i}'
        texts = [text.strip() for text in item['levels'].split(',')]
        levels = [_number(text) for text in texts]
        if texts == ['']:
            problems.append(Problem(f'{where}.levels', 'required'))
        elif None in levels:
            problems.append(Problem(f'{where}.levels', 'level_invalid', {'text': texts[levels.index(None)]}))
        elif len(set(levels)) < len(levels):
            problems.append(Problem(f'{where}.levels', 'level_repeated'))

        words = [_visible(text) for text in item['labels'].split(',')]
        if words != ['']:
            if len(words) != len(levels):
                problems.append(Problem(f'{where}.labels', 'labels_count', {'labels': len(words), 'levels': len(levels)}))
            elif '' in words:
                problems.append(Problem(f'{where}.labels', 'label_empty'))
            elif where in names:
                labels[names[where]] = dict(zip(levels, words))
        # An attribute with a wrong level still exists, so the utilities can be read
        if where in names:
            X[where] = Attribute(names[where], levels)
    return X, labels


def _read_parameters(items, names, problems):
    parameters = {}
    for i, item in enumerate(items):
        where = f'parameters.{i}'
        prior, std = _number(item['prior'].strip()), None
        if not item['prior'].strip():
            problems.append(Problem(f'{where}.prior', 'required'))
        elif prior is None:
            problems.append(Problem(f'{where}.prior', 'number_invalid'))
        if item['std'].strip() and not item['asc']:  # an ASC has no standard deviation
            std = _number(item['std'].strip())
            if std is None or std <= 0:
                problems.append(Problem(f'{where}.std', 'std_invalid'))
        if where in names:
            name = names[where]
            parameters[where] = ASC(name, prior) if item['asc'] else Parameter(name, prior, std)
    if all(item['asc'] for item in items):
        problems.append(Problem('parameters', 'no_parameters'))
    return parameters


def _split_utilities(text, problems):
    """Split the text into {1: '...', 2: '...'}: one utility per line. None if it cannot be done."""
    if not text.strip():
        problems.append(Problem('utilities', 'required'))
        return None
    found, correct = [], True
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        start = _UTILITY.match(line)
        if not start:
            problems.append(Problem('utilities', 'utility_start', {'line': number}))
            correct = False
            continue
        formula = line[start.end():].strip()
        found.append((int(start[1]), formula))
        joined = _JOINED.search(formula)
        if joined:
            problems.append(Problem('utilities', 'utility_joined', {'utility': f'V{start[1]}', 'other': f'V{joined[1]}'}))
            correct = False
    if not correct:
        return None
    numbers = [number for number, _ in found]
    if numbers != list(range(1, len(numbers) + 1)):
        problems.append(Problem('utilities', 'utility_order', {'found': ', '.join(f'V{n}' for n in numbers)}))
        return None
    if len(numbers) < 2:
        problems.append(Problem('utilities', 'utility_few'))
    return dict(found)


def _read_utilities(text, names, X, parameters, problems):
    """Return the expressions, the names in each one, and their text as it was understood."""
    texts = _split_utilities(text, problems) or {}
    V, used = {}, {}
    understood = [{'name': f'V{number}', 'text': None} for number in texts]
    for shown, (number, formula) in zip(understood, texts.items()):
        utility = {'utility': shown['name']}
        if not formula:
            problems.append(Problem('utilities', 'utility_empty', utility))
            continue
        if formula[-1] in '/;':  # Ngene and other languages end each utility with a mark
            problems.append(Problem('utilities', 'utility_end', utility | {'mark': formula[-1]}))
            continue
        try:
            V[number] = parse_utility(formula, list(X.values()), list(parameters.values()))
        except ValueError as error:
            problems.append(Problem('utilities', 'utility_invalid', utility, str(error)))
            continue
        # Already accepted by parse_utility, so this only rewrites it and lists its names
        tree = ast.parse(formula, mode='eval')
        shown['text'] = ast.unparse(tree)
        used[number] = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    if len(V) == len(texts) >= 2:  # otherwise the names may be in what is missing
        for where, name in names.items():
            if not any(name in inside for inside in used.values()):
                problems.append(Problem(f'{where}.name', 'unused', {'name': name}))
    return V, used, understood


def _check_constants(X, parameters, V, problems):
    """Only differences between alternatives can be estimated, e.g. not one constant in each of them.

    Otherwise the error is infinite for any design.
    """
    constants = [p for p in parameters.values() if isinstance(p, ASC)]
    if not constants or len(V) < 2 or len(V) * len(constants) > MAX_CONSTANTS:
        return
    rng = np.random.default_rng(0)   # its own generator: does not affect the seed of the design
    rows = pd.DataFrame({x.name: rng.choice(x.levels, 200) for x in X.values()}, index=range(200))
    effects = np.empty((len(V), 200, len(constants)))   # of each constant on each utility
    with np.errstate(all='ignore'):
        for j, utility in enumerate(V.values()):
            for k, constant in enumerate(constants):
                effects[j, :, k] = utility.differentiate(constant).evaluate(rows)
    differences = (effects[1:] - effects[0]).reshape(-1, len(constants))
    if np.isfinite(differences).all() and np.linalg.matrix_rank(differences) < len(constants):
        problems.append(Problem('parameters', 'constants_many', {'names': ', '.join(p.name for p in constants)}))


def _read_titles(items, names, used, problems):
    """Names shown to respondents. Attributes of several alternatives share the same one."""
    titles = {}
    for i, item in enumerate(items):
        name = names.get(f'attributes.{i}')
        if name is None:
            continue
        title = _visible(item['title']) or name
        for number, inside in used.items():
            if name in inside and any(titles[other] == title for other in titles if other in inside):
                problems.append(Problem(f'attributes.{i}.title', 'title_repeated', {'title': title, 'utility': f'V{number}'}))
                break
        titles[name] = title
    return titles


def _read_conditions(text, X, levels_correct, problems):
    """Return the conditions, one per line."""
    conditions, correct = [], True
    attributes = list(X.values())
    for number, line in enumerate(text.splitlines(), start=1):
        condition = line.strip()
        if not condition:
            continue
        try:
            compile_conditions([condition], attributes)
        except ValueError as error:
            problems.append(Problem('conditions', 'condition_invalid', {'line': number}, str(error)))
            correct = False
        conditions.append(condition)
    if conditions and correct and levels_correct and not _can_be_satisfied(conditions, attributes):
        problems.append(Problem('conditions', 'conditions_impossible'))
    return conditions


def compile_conditions(conditions, attributes):
    """Conditions as functions of the design. With no rows, nothing else is generated."""
    empty = EffDesign(X=attributes, ncs=0)
    empty.gen_initdesign(cond=conditions)
    return empty.cond_callables


def _can_be_satisfied(conditions, attributes):
    """Try every combination of levels or, if there are too many, a sample of them."""
    sizes = [len(x.levels) for x in attributes]
    total = math.prod(sizes)
    if total <= SAMPLE:
        positions = np.unravel_index(np.arange(total), sizes)
    else:
        rng = np.random.default_rng(0)   # its own generator: does not affect the seed of the design
        positions = [rng.integers(size, size=SAMPLE) for size in sizes]
    rows = np.column_stack([np.array(x.levels)[i] for x, i in zip(attributes, positions)])
    with np.errstate(all='ignore'):      # e.g. a division by a level equal to 0
        return bool(np.all([check(rows) for check in compile_conditions(conditions, attributes)], axis=0).any())


def _whole(text, low, high):
    """Whole number between two limits, or None."""
    text = text.strip()
    value = int(text) if re.fullmatch(r'\d{1,15}', text, re.ASCII) else -1
    return value if low <= value <= high else None


def _read_design(design, X, levels_correct, parameters, V, problems):
    """Return the choice situations, the blocks and the arguments for EffDesign.optimise."""
    def problem(name, code, values=None, warning=False):
        problems.append(Problem(f'design.{name}', code, values or {}, warning=warning))

    def whole(name, low, high, required=True):
        if not design[name].strip():
            if required:
                problem(name, 'required')
            return None
        value = _whole(design[name], low, high)
        if value is None:
            problem(name, 'whole_invalid', {'min': low, 'max': high})
        return value

    situations = whole('situations', 2, MAX_SITUATIONS)
    estimated = [p for p in parameters.values() if not isinstance(p, ASC)]
    if situations:
        _check_size(situations, X if levels_correct else {}, len(parameters), V, problem)

    blocks = None
    if design['blocks'].strip():
        blocks = whole('blocks', 1, MAX_SITUATIONS)
        if blocks and situations and situations % blocks:
            problem('blocks', 'blocks_uneven', {'situations': situations})

    options = {'algorithm': design['algorithm'], 'criterion': design['criterion']}
    if options['algorithm'] not in ALGORITHMS or options['criterion'] not in CRITERIA:
        raise ValueError('Unknown algorithm or criterion')   # the page never sends this
    if options['algorithm'] == 'federov':
        candidates = math.prod(len(x.levels) for x in X.values())
        if candidates > MAX_CANDIDATES:
            problem('algorithm', 'candidates_many', {'candidates': candidates, 'max': MAX_CANDIDATES})
        elif candidates > SLOW_CANDIDATES:
            problem('algorithm', 'candidates_slow', {'candidates': candidates}, warning=True)

    if options['criterion'] == 'db':
        options |= {'criterion': 'd', 'bayes_draws': whole('draws', 1, 100_000)}
        if not any(p.prior_std for p in estimated):
            problem('criterion', 'std_missing')
    elif options['criterion'] == 'c':
        options |= _read_wtp(design, estimated, problem)
    elif options['criterion'] == 's' and estimated and all(p.prior == 0 for p in estimated):
        problem('criterion', 'priors_zero')

    options['iter_lim'] = whole('iterations', 1, 10**12, required=False)
    options['noimprov_lim'] = whole('noimprovement', 1, 10**12, required=False)
    options['time_lim'] = _number(design['minutes'].strip())
    if design['minutes'].strip():
        if options['time_lim'] is None or options['time_lim'] <= 0:
            problem('minutes', 'minutes_invalid')
        else:
            problem('minutes', 'time_varies', warning=True)
    if not any(design[name].strip() for name in ('iterations', 'noimprovement', 'minutes')):
        problem('iterations', 'limit_missing')
    options['seed'] = whole('seed', 0, MAX_SEED)
    return situations, None if blocks == 1 else blocks, options


def _check_size(situations, X, n_parameters, V, problem):
    # Each choice situation gives as many comparisons as alternatives minus one.
    # With fewer comparisons than parameters, including the ASCs, the error is infinite for any design.
    if V and len(V) > 1:
        least = max(2, math.ceil(n_parameters / (len(V) - 1)))
        if situations < least:
            return problem('situations', 'situations_few', {'min': least})
    unbalanced = [x.name for x in X.values() if situations % len(x.levels)]
    if unbalanced:
        problem('situations', 'unbalanced', {'names': ', '.join(unbalanced)}, warning=True)


def _read_wtp(design, estimated, problem):
    by_name = {p.name: p for p in estimated}
    cost = by_name.get(design['cost'])
    others = [by_name[name] for name in design['wtp'] if name in by_name and name != design['cost']]
    if cost is None:
        problem('cost', 'required')
    elif cost.prior == 0:
        problem('cost', 'cost_zero')
    if not others:
        problem('wtp', 'required')
    return {'cost_param': cost, 'wtp_params': others}
