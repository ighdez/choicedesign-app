"""Checks what the user wrote and builds the model with the choicedesign classes.

A project is a dict with text exactly as it was typed::

    {'attributes': [{'name': 'alt1_cost', 'levels': '0, 3, 5', 'labels': ''}, ...],
     'parameters': [{'name': 'b_cost', 'prior': '-0.1', 'std': '', 'asc': False}, ...],
     'utilities': 'V1 = b_cost * alt1_cost\\nV2 = b_cost * alt2_cost'}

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

from choicedesign.expressions import ASC, Attribute, Parameter
from choicedesign.parsing import parse_utility

MAX_NAME = 50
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


@dataclass
class Model:
    X: list
    parameters: list
    V: dict
    labels: dict      # {attribute name: {level: label}}


def check(project):
    """Return ``(model, problems, understood)``.

    The model is None if there is any problem. ``understood`` has the utilities as
    they were read, ``{'name': 'V1', 'text': '...'}``; the text is None if it was not possible.
    """
    problems = []
    names = _check_names(project, problems)
    X, labels = _read_attributes(project['attributes'], names, problems)
    parameters = _read_parameters(project['parameters'], names, problems)
    V, understood = _read_utilities(project['utilities'], names, X, parameters, problems)
    model = None if problems else Model(list(X.values()), list(parameters.values()), V, labels)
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

        words = [text.strip() for text in item['labels'].split(',')]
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
    """Return the expressions, and the text of each utility as it was understood."""
    texts = _split_utilities(text, problems) or {}
    V, used = {}, set()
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
        used |= {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    if len(V) == len(texts) >= 2:  # otherwise the names may be in what is missing
        for where, name in names.items():
            if name not in used:
                problems.append(Problem(f'{where}.name', 'unused', {'name': name}))
    return V, understood
