"""Connects the page with the engine: requests and events travel as JSON text."""

import json
import math
import platform
from importlib.metadata import version

import control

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


def handle(text, send):
    """Run one request, sending an event for the start, each improvement and the end."""
    def notify(info):
        send(json.dumps(_event(info['event'], info['perf'], info['iteration'], info['design'])))

    try:
        request = json.loads(text)
        design, perf, n_iter = control.run(
            request['algorithm'], request['iterations'], request['seed'], notify)
        send(json.dumps(_event('done', perf, n_iter, design)))
    except Exception as error:
        send(json.dumps({'event': 'error', 'message': f'{type(error).__name__}: {error}'}))
