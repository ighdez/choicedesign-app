"""What the page shows about a design. Everything that is computed comes from the package."""

import math

import numpy as np
import pandas as pd

from choicedesign.design import EffDesign


def describe(model, design):
    """Summary of a design, ready to be sent to the page.

    ``design`` is a DataFrame with the column CS and one column per attribute.
    """
    engine = EffDesign(X=model.X, ncs=len(design))
    blocks = add_blocks(engine, model, design)
    _, balance = engine.evaluate(design, model.V)
    return {
        'balance': float(balance),
        'levels': _count_levels(model, design),
        'samples': _sample_sizes(engine, model, design),
        'blocks': None if blocks is None else [int(block) for block in blocks],
        'choice_sets': _choice_sets(model, design, blocks),
        'alternatives': model.alternatives,
    }


def add_blocks(engine, model, design):
    """Block of each choice situation, or None. The seed makes them repeatable."""
    if not model.blocks:
        return None
    np.random.seed(model.options['seed'])
    blocked, _ = engine.gen_blocks(design.copy(), model.blocks)
    return blocked['Block']


def _text(model, name, level):
    """Label of a level, or the level itself: 1 instead of 1.0."""
    level = float(level)
    return model.labels.get(name, {}).get(level, f'{level:.15g}')


def _count_levels(model, design):
    rows = []
    for x in model.X:
        counts = [int((design[x.name] == level).sum()) for level in x.levels]
        rows.append({
            'name': x.name,
            'counts': [[_text(model, x.name, level), n] for level, n in zip(x.levels, counts)],
            'balanced': len(set(counts)) == 1,
        })
    return rows


def _sample_sizes(engine, model, design):
    """Respondents needed for each parameter; None if it is infinite.

    The package gives the times that the whole design has to be answered. With
    blocks, that takes one respondent per block.
    """
    if all(p.prior == 0 for p in model.parameters):
        return []
    return [{'name': name, 'n': math.ceil(size) * (model.blocks or 1) if math.isfinite(size) else None}
            for name, size in engine.sample_sizes(design, model.V).items()]


def _choice_sets(model, design, blocks):
    """The design as a respondent would see it: a row per attribute, a value per alternative."""
    titles = list(dict.fromkeys(model.titles[x.name] for x in model.X))   # without repetitions, in order
    # Column shown in each row and alternative. model.check() ensures that there is only one.
    cells = {title: [next((x.name for x in model.X if model.titles[x.name] == title and x.name in used), None)
                     for used in model.used.values()] for title in titles}
    sets = []
    for i, values in enumerate(design.to_dict('records')):
        sets.append({
            'number': int(values['CS']),
            'block': None if blocks is None else int(blocks.iloc[i]),
            'rows': [{'title': title, 'values': [None if name is None else _text(model, name, values[name]) for name in names]}
                     for title, names in cells.items()],
        })
    return sets


def read_design(data):
    """The design as the page has it, {'columns': [...], 'rows': [[...], ...]}."""
    return pd.DataFrame(data['rows'], columns=data['columns'])
