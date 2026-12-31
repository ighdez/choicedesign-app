"""Connects the page with the engine: requests and events travel as JSON text."""

import base64
import json
import math
import platform
import time
from dataclasses import asdict
from importlib.metadata import version

import files
import model
import optimise
import results

PACKAGES = ('choicedesign', 'numpy', 'pandas', 'openpyxl')


def _event(name, perf, iteration, elapsed, design=None):
    return {
        'event': name,
        'perf': float(perf) if math.isfinite(perf) else None,  # JSON has no infinity
        'iteration': int(iteration),
        'elapsed': float(elapsed),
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


def _optimise(request, send):
    def notify(info):
        send(json.dumps(_event(info['event'], info['perf'], info['iteration'], info['elapsed'], info['design'])))

    built, _, _ = model.check(request['project'])
    if built is None:
        raise ValueError('The model has problems')   # the page does not allow this
    start = time.time()
    try:
        design, perf, n_iter = optimise.run(built, notify)
    except ValueError as error:   # e.g. no rows that satisfy the conditions were found
        send(json.dumps({'event': 'failed', 'message': str(error)}))
        return
    send(json.dumps(_event('done', perf, n_iter, time.time() - start, design)))


def _results(request, send):
    built, _, _ = model.check(request['project'])
    if built is None:
        raise ValueError('The model has problems')   # the page does not allow this
    summary = results.describe(built, results.read_design(request['design']))
    send(json.dumps({'event': 'results', 'id': request['id'], 'results': summary}))


def _download(request, send):
    built, _, understood = model.check(request['project'])
    if built is None:
        raise ValueError('The model has problems')   # the page does not allow this
    design = results.read_design(request['design'])
    if request['kind'] == 'excel':
        content = files.excel(built, design)
    else:
        repeatable = request['ended'] == 'done' and built.options['time_lim'] is None
        content = files.script(built, understood, design, repeatable).encode()
    send(json.dumps({'event': 'file', 'kind': request['kind'], 'content': base64.b64encode(content).decode()}))


def _open(request, send):
    try:
        opened = files.open_project(request['text'])
    except files.Rejected as error:
        send(json.dumps({'event': 'rejected', 'code': error.code}))
        return
    send(json.dumps({'event': 'opened', **opened}))


REQUESTS = {'check': _check, 'optimise': _optimise, 'results': _results, 'download': _download, 'open': _open}


def handle(text, send):
    """Answer one request with one or more events."""
    try:
        request = json.loads(text)
        REQUESTS[request['type']](request, send)
    except Exception as error:
        send(json.dumps({'event': 'error', 'message': f'{type(error).__name__}: {error}'}))
