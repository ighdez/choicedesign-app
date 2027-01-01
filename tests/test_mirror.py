"""The browser must give the same design as a script written with the package on this computer."""

import contextlib
import copy
import io
import json

import pandas as pd
import pytest

from choicedesign.design import EffDesign
from choicedesign.expressions import ASC, Attribute, Parameter
from conftest import ROOT, wait_status

EXAMPLE = json.loads((ROOT / 'site' / 'examples' / 'basic.json').read_text())
CONDITIONS = ['if alt1_mode == 3 then alt1_cost == 0', 'if alt2_mode == 3 then alt2_cost == 0']
STD = 0.05


def example(std=None):
    """Attributes, utilities and some parameters of the example, without using the code of the page."""
    m1, c1, t1, m2, c2, t2 = X = [
        Attribute('alt1_mode', [1, 2, 3]), Attribute('alt1_cost', [0, 3, 5]), Attribute('alt1_time', [10, 20, 30]),
        Attribute('alt2_mode', [1, 2, 3]), Attribute('alt2_cost', [0, 3, 5]), Attribute('alt2_time', [10, 20, 30])]
    none = ASC('asc_none', -1)
    b2, b3 = Parameter('b_mode2', .2), Parameter('b_mode3', -.4)
    bc, bt = Parameter('b_cost', -.1, std), Parameter('b_time', -.02)
    V = {1: b2 * (m1 == 2) + b3 * (m1 == 3) + bc * c1 + bt * t1,
         2: b2 * (m2 == 2) + b3 * (m2 == 3) + bc * c2 + bt * t2,
         3: none}
    return X, V, bc, bt, b2


def script(algorithm, criterion, conditions, iterations, seed):
    """The example as a user would write it in Python."""
    X, V, bc, bt, b2 = example(STD if criterion == 'db' else None)
    options = {'d': {}, 'db': {'bayes_draws': 20}, 'a': {'criterion': 'a'}, 's': {'criterion': 's'},
               'c': {'criterion': 'c', 'cost_param': bc, 'wtp_params': [bt, b2]}}[criterion]
    steps = []
    design = EffDesign(X=X, ncs=18)
    with contextlib.redirect_stdout(io.StringIO()):
        initial = design.gen_initdesign(cond=CONDITIONS if conditions else None, seed=seed)
        optimal, _, final, n_iter, _ = design.optimise(
            initial, V, algorithm=algorithm, iter_lim=iterations, seed=seed, callback=steps.append, **options)
    return optimal, final, n_iter, [
        (s['event'], s['iteration'], s['design'].to_numpy().tolist()) for s in steps if s['event'] != 'progress']


def project(algorithm, criterion, conditions, iterations, seed):
    """The same, as the page would send it."""
    p = copy.deepcopy(EXAMPLE)
    if not conditions:
        p['conditions'] = ''
    if criterion == 'db':
        p['parameters'][3]['std'] = str(STD)
    p['design'] |= {'algorithm': algorithm, 'criterion': criterion, 'draws': '20', 'cost': 'b_cost',
                    'wtp': ['b_time', 'b_mode2'], 'iterations': str(iterations), 'seed': str(seed)}
    return p


@pytest.fixture(scope='module')
def ask(browser, base_url):
    """Sends requests to one engine of the page, to get the numbers before they are rounded."""
    page = browser.new_page()
    page.goto(base_url)
    wait_status(page, 'ready')
    page.evaluate('''async () => {
      // Next to main.js: once published, both are in the folder of the version
      const { Engine } = await import(new URL("engine.js", document.querySelector("script[src]").src).href);
      await new Promise(ready => {
        window.engine = new Engine(event => event.event === "ready" ? ready() : window.receive(event));
        window.engine.start();
      });
    }''')
    yield lambda request: page.evaluate('''request => new Promise((resolve, reject) => {
      const events = [];
      window.receive = event => {
        if (["error", "failed"].includes(event.event)) return reject(new Error(event.message));
        if (event.event !== "progress") events.push(event);
        if (event.event === "done") resolve(events);
      };
      window.engine.send(request);
    })''', request)
    page.close()


CASES = [(criterion, True, 42) for criterion in ('d', 'db', 'a', 'c', 's')] + [('d', False, 1), ('d', True, 2026), ('s', False, 7)]


@pytest.mark.parametrize('criterion, conditions, seed', CASES)
@pytest.mark.parametrize('algorithm', ['swap', 'rsc', 'federov'])
def test_same_design_as_the_package(ask, algorithm, criterion, conditions, seed):
    iterations = {'swap': 3000, 'rsc': 3000, 'federov': 12}[algorithm]
    if criterion == 'db':
        iterations = {'swap': 300, 'rsc': 300, 'federov': 3}[algorithm]
    case = (algorithm, criterion, conditions, iterations, seed)
    design, perf, n_iter, local = script(*case)

    *steps, done = ask({'type': 'optimise', 'project': project(*case)})

    assert done['design'] == {'columns': list(design.columns), 'rows': design.to_numpy().tolist()}
    assert done['iteration'] == n_iter
    assert done['perf'] == pytest.approx(perf, rel=1e-9)
    assert len(local) > 2   # there was something to compare
    # Not only the end: every improvement happens at the same iteration, with the same design.
    assert [(s['event'], s['iteration'], s['design']['rows']) for s in steps] == local


def test_bayesian_error_is_the_one_of_the_final_design(ask):
    """Every design is compared with the same draws, so the package obtains the same error later."""
    *_, done = ask({'type': 'optimise', 'project': project('swap', 'db', True, 300, 42)})
    X, V, *_ = example(STD)
    design = pd.DataFrame(done['design']['rows'], columns=done['design']['columns'])
    error, _ = EffDesign(X=X, ncs=18).evaluate(design, V, bayes_draws=20, seed=42)
    assert done['perf'] == pytest.approx(error, rel=1e-9)
