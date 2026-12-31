"""Files the user can download or open: Excel, Python code and projects."""

import ast
import builtins
import io
import json
import math
from importlib.metadata import version

import numpy as np
import openpyxl
from openpyxl.styles import Alignment, Font

import model as models
from choicedesign.design import EffDesign
from results import add_blocks

FORMAT = 1                    # version of the project files; increase it if their structure changes
MAX_FILE = 5_000_000          # characters


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------

def _export_options(model):
    """Arguments for EffDesign.export_design, except the design and the file."""
    names = {x.name for x in model.X}
    # The package shows the alternatives with attributes, and one more without them (opt-out)
    shown = [(number, name) for (number, used), name in zip(model.used.items(), model.alternatives) if used & names]
    options = {'attr_names': {x.name: model.titles[x.name] for x in model.X}}
    if any(name for _, name in shown):
        options['alt_names'] = [name or f'Alt {number}' for number, name in shown]
    if len(shown) < len(model.V):
        options['opt_out'] = True
    if model.labels:
        options['level_names'] = model.labels
    return options


def excel(model, design):
    """Bytes of a workbook with the design matrix and the choice sets."""
    engine = EffDesign(X=model.X, ncs=len(design))
    blocks = add_blocks(engine, model, design)
    design = design.copy()
    if blocks is not None:
        design['Block'] = blocks
    file = io.BytesIO()
    engine.export_design(design, filepath=file, V=model.V, **_export_options(model))
    book = openpyxl.load_workbook(file)

    names = {x.name for x in model.X}
    without = [name for used, name in zip(model.used.values(), model.alternatives) if not used & names]
    for sheet in book:
        _name_alternatives(sheet, without)

    matrix = book.create_sheet('Matrix', 0)
    matrix.append(list(design.columns))
    for row in design.to_numpy().tolist():
        matrix.append(row)
    for cell in matrix[1]:
        cell.font = Font(bold=True)
        matrix.column_dimensions[cell.column_letter].width = max(len(cell.value) + 2, 8)
    matrix.freeze_panes = 'A2'

    for sheet in book:
        for row in sheet.iter_rows():
            for cell in row:
                if cell.data_type == 'f':   # text of the user that starts with '=' is not a formula
                    cell.data_type = 's'
    file = io.BytesIO()
    book.save(file)
    return file.getvalue()


def _name_alternatives(sheet, names):
    """Name the opt-out column, and add one for each other alternative without attributes."""
    first = sheet.max_column
    for i, name in enumerate(names):
        column = first + i
        if i or name:
            cell = sheet.cell(row=1, column=column, value=name or 'Opt-out')
            cell.font, cell.alignment = Font(bold=True), Alignment(horizontal='center')
        for row in range(2, sheet.max_row + 1 if i else 2):
            if sheet.cell(row=row, column=first).value == '-':
                sheet.cell(row=row, column=column, value='-')


# ---------------------------------------------------------------------------
# Python code
# ---------------------------------------------------------------------------

_OWN = {'np', 'pd', 'EffDesign', 'ASC', 'Attribute', 'Constant', 'Parameter', 'V', 'X', 'design', 'conditions',
        'initial_design', 'optimal_design', 'initial_error', 'final_error', 'n_iter', 'utility_balance',
        'history', 'attr_names', 'level_names'} | set(dir(builtins))


class _Rename(ast.NodeTransformer):
    """Use the variables of the script, and remove '+x', which the package does not accept in Python."""

    def __init__(self, variables):
        self.variables = variables

    def visit_Name(self, node):
        node.id = self.variables.get(node.id, node.id)
        return node

    def visit_UnaryOp(self, node):
        self.generic_visit(node)
        return node.operand if isinstance(node.op, ast.UAdd) else node


def _variables(model):
    """Name of the variable for each attribute and parameter: its own name, unless the script uses it."""
    names = [item.name for item in [*model.X, *model.parameters]]
    taken = _OWN | {f'V{number}' for number in model.V} | set(names)
    variables = {}
    for name in names:
        variable = name
        if name in _OWN or name in {f'V{number}' for number in model.V}:
            while variable in taken:
                variable += '_'
        taken.add(variable)
        variables[name] = variable
    return variables


def _call(function, arguments, indent='    '):
    """A call with one argument per line."""
    return f'{function}(\n' + ''.join(f'{indent}{argument},\n' for argument in arguments) + ')'


def _dict(name, values):
    return f'{name} = {{\n' + ''.join(f'    {key!r}: {value!r},\n' for key, value in values.items()) + '}'


def script(model, understood, design, repeatable):
    """Python code that gives the same design.

    If it cannot be repeated, because it depended on time, the design is included.
    """
    variables = _variables(model)
    used_functions, constant, utilities = set(), False, []
    for utility, (number, expression) in zip(understood, model.V.items()):
        tree = ast.parse(utility['text'], mode='eval')
        used_functions |= {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call)}
        if model.used[number] - {'exp', 'log'}:
            text = ast.unparse(_Rename(variables).visit(tree))
        else:   # only numbers: Python would not create an expression
            constant = True
            text = f'Constant({float(expression.evaluate())!r})'
        utilities.append(f'V{number} = {text}')

    classes = ['Attribute', 'Parameter']
    classes += ['ASC'] if any(isinstance(p, models.ASC) for p in model.parameters) else []
    classes += ['Constant'] if constant else []
    lines = [
        '"""Design made with the ChoiceDesign app.', '',
        f"Install the package with: pip install choicedesign=={version('choicedesign')}", '"""', '']
    if model.blocks:
        lines.append('import numpy as np')
    if not repeatable:
        lines.append('import pandas as pd')
    lines += [
        'from choicedesign.design import EffDesign',
        f"from choicedesign.expressions import {', '.join(sorted(classes) + sorted(used_functions))}", '',
        '# Attributes: name and levels']
    lines += [f'{variables[x.name]} = Attribute({x.name!r}, {x.levels!r})' for x in model.X]
    lines += ['', '# Parameters: name, prior and, for Bayesian designs, standard deviation']
    for p in model.parameters:
        kind = 'ASC' if isinstance(p, models.ASC) else 'Parameter'
        std = f', {p.prior_std!r}' if kind == 'Parameter' and p.prior_std else ''
        lines.append(f'{variables[p.name]} = {kind}({p.name!r}, {p.prior!r}{std})')
    lines += ['', '# Utility of each alternative', *utilities,
              f"V = {{{', '.join(f'{number}: V{number}' for number in model.V)}}}", '',
              f"design = EffDesign(X=[{', '.join(variables[x.name] for x in model.X)}], ncs={model.situations})"]

    if repeatable:
        lines += _optimisation(model, variables)
    else:
        lines += [
            '', '# The optimisation was stopped by hand or had a time limit, so running it again would give',
            '# another design. This is the one that was obtained.',
            'optimal_design = pd.DataFrame(', f'    columns={list(design.columns)!r},', '    data=[',
            *(f'        {row!r},' for row in _whole(design)), '    ])']
    if model.blocks:
        lines += ['', '# Blocks', f"np.random.seed({model.options['seed']})",
                  f'optimal_design, history = design.gen_blocks(optimal_design, n_blocks={model.blocks})']
    lines += ['', 'print(optimal_design.to_string(index=False))', '',
              '# Times that the whole design has to be answered for each parameter to be significant',
              'print(design.sample_sizes(optimal_design, V))', '',
              "# Excel files: the design matrix and the choice sets",
              "optimal_design.to_excel('design_matrix.xlsx', index=False)"]
    options = _export_options(model)
    lines.append(_dict('attr_names', options.pop('attr_names')))
    arguments = ['optimal_design', 'attr_names', "'choice_sets.xlsx'", 'V=V']
    if 'level_names' in options:
        lines.append(_dict('level_names', options.pop('level_names')))
        arguments.append('level_names=level_names')
    arguments += [f'{key}={value!r}' for key, value in options.items()]
    lines.append(_call('design.export_design', arguments))
    return '\n'.join(lines) + '\n'


def _whole(design):
    """Rows of the design, with 1 instead of 1.0."""
    return [[int(value) if float(value).is_integer() else float(value) for value in row]
            for row in design.to_numpy().tolist()]


def _optimisation(model, variables):
    seed = model.options['seed']
    lines = []
    condition = ''
    if model.conditions:
        lines += ['', '# Conditions that every choice situation satisfies', 'conditions = [',
                  *(f'    {text!r},' for text in model.conditions), ']']
        condition = 'cond=conditions, '
    arguments = ['initial_design', 'V']
    for key, value in model.options.items():
        if value is None:
            continue
        if key == 'cost_param':
            value = variables[value.name]
        elif key == 'wtp_params':
            value = f"[{', '.join(variables[p.name] for p in value)}]"
        else:
            value = repr(value)
        arguments.append(f'{key}={value}')
    return lines + [
        '', '# Optimisation', f'initial_design = design.gen_initdesign({condition}seed={seed})',
        _call('optimal_design, initial_error, final_error, n_iter, utility_balance = design.optimise', arguments),
        "print(f'Error: {initial_error:.6g} (initial), {final_error:.6g} (final). Iterations: {n_iter}')"]


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------

class Rejected(Exception):
    """The file cannot be opened. ``code`` is a key of the language files."""
    def __init__(self, code='file_unreadable'):
        super().__init__(code)
        self.code = code


_ATTRIBUTE = {'name': str, 'title': str, 'levels': str, 'labels': str}
_PARAMETER = {'name': str, 'prior': str, 'std': str, 'asc': bool}
_PROJECT = {
    'attributes': [_ATTRIBUTE], 'parameters': [_PARAMETER], 'utilities': str, 'alternatives': [str], 'conditions': str,
    'design': {'situations': str, 'blocks': str, 'algorithm': models.ALGORITHMS, 'criterion': models.CRITERIA,
               'draws': str, 'cost': str, 'wtp': [str], 'iterations': str, 'noimprovement': str, 'minutes': str, 'seed': str},
}
_NUMBER = (int, float)
_RESULT = {'project': _PROJECT, 'ended': ('done', 'stopped'), 'initial': _NUMBER, 'current': _NUMBER, 'iteration': _NUMBER,
           'elapsed': _NUMBER, 'trace': [[_NUMBER]], 'design': {'columns': [str], 'rows': [[_NUMBER]]}}


def _follow(shape, value):
    """Copy of a value with only what its shape describes. Anything else is rejected."""
    if isinstance(shape, dict):
        if not isinstance(value, dict) or not shape.keys() <= value.keys():
            raise Rejected
        return {key: _follow(inside, value[key]) for key, inside in shape.items()}
    if isinstance(shape, list):
        if not isinstance(value, list):
            raise Rejected
        return [_follow(shape[0], item) for item in value]
    if shape is _NUMBER:
        # type() and not isinstance(): True is also an int. None is an infinite error.
        if value is not None and (type(value) not in _NUMBER or not math.isfinite(value)):
            raise Rejected
        return value
    if isinstance(shape, tuple):
        if not isinstance(value, str) or value not in shape:
            raise Rejected
        return value
    if type(value) is not shape:
        raise Rejected
    return value


def _no_constants(text):
    raise ValueError(f'{text} is not JSON')   # json.loads accepts NaN and Infinity


def open_project(text):
    """Return ``{'project': ..., 'result': ...}`` from the text of a file. The result can be None."""
    if len(text) > MAX_FILE:
        raise Rejected('file_large')
    try:
        data = json.loads(text, parse_constant=_no_constants)
    except (ValueError, RecursionError):
        raise Rejected from None
    if not isinstance(data, dict) or data.get('app') != 'choicedesign' or type(data.get('format')) is not int:
        raise Rejected
    if data['format'] > FORMAT:
        raise Rejected('file_newer')
    project = _follow(_PROJECT, data.get('project'))
    if data.get('result') is None:
        return {'project': project, 'result': None}
    if isinstance(data['result'], dict):
        data['result'].setdefault('trace', [])   # the first files did not have it
    result = _follow(_RESULT, data['result'])
    _check_result(result)
    return {'project': project, 'result': result}


def _check_result(result):
    """The design must be one that its model can give."""
    built, _, _ = models.check(result['project'])
    design = result['design']
    # Pairs of iteration and value, in order
    iterations = [point[0] for point in result['trace'] if len(point) == 2 and type(point[0]) is int]
    if len(iterations) != len(result['trace']) or iterations != sorted(iterations):
        raise Rejected
    if built is None or result['iteration'] is None or result['elapsed'] is None:
        raise Rejected
    if design['columns'] != ['CS', *(x.name for x in built.X)] or len(design['rows']) != built.situations:
        raise Rejected
    allowed = [set(x.levels) for x in built.X]
    for number, row in enumerate(design['rows'], start=1):
        if len(row) != len(design['columns']) or row[0] != number:
            raise Rejected
        if any(value not in levels for value, levels in zip(row[1:], allowed)):
            raise Rejected
    if built.conditions:
        rows = np.array([row[1:] for row in design['rows']], dtype=float)
        if not all(np.all(check(rows)) for check in models.compile_conditions(built.conditions, built.X)):
            raise Rejected
