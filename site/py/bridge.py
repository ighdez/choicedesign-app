"""Connects the page with the engine: requests and events travel as JSON text."""

import json
import math
import platform
from dataclasses import asdict
from importlib.metadata import version

import control
import model

PACKAGES = ('choicedesign', 'numpy', 'pandas', 'openpyxl')


def _event(name, perf, iteration, design=None):
    return {
        'event': name,
        'perf': float(perf) if math.isfinite(perf) else None,  # JSON has no infinity
        'iteration': int(iteration),
        'design': None if design is None else {
            'columns': list(design.columns), 'rows': design.to_numpy().tolist()},
    }


def ready(send):
    """Tell the page that Python is loaded, and with which versions."""
    versions = {name: version(name) for name in PACKAGES} | {'Python': platform.python_version()}
    send(json.dumps({'event': 'ready', 'versions': versions}))


def _check(request, send):
    built, problems, understood = model.check(request['project'])
    send(json.dumps({
        'event': 'checked',
        'id': request['id'],
        'problems': [asdict(problem) for problem in problems],
        'utilities': understood,
        'summary': None if built is None else {
            'alternatives': len(built.V), 'attributes': len(built.X), 'parameters': len(built.parameters)},
    }))


def _control(request, send):
    def notify(info):
        send(json.dumps(_event(info['event'], info['perf'], info['iteration'], info['design'])))

    design, perf, n_iter = control.run(
        request['algorithm'], request['iterations'], request['seed'], notify)
    send(json.dumps(_event('done', perf, n_iter, design)))


REQUESTS = {'check': _check, 'control': _control}


def handle(text, send):
    """Answer one request with one or more events."""
    try:
        request = json.loads(text)
        REQUESTS[request['type']](request, send)
    except Exception as error:
        send(json.dumps({'event': 'error', 'message': f'{type(error).__name__}: {error}'}))
