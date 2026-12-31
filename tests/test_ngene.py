"""The errors computed in the browser, compared with results published for Ngene.

Sources: Ngene 1.4 User Manual (ChoiceMetrics, 2024), figures 7.5 and 7.13, and the reply by
M. Bliemer of 30 October 2023 in https://forum.choice-metrics.com/viewtopic.php?p=4267
"""

import json
import math

import pytest

NAMES = ['alt1_a', 'alt1_b', 'alt2_a', 'alt2_c']
EFFECTS = ['training', 'monitoring', 'he', 'typing']


def project(names, design, parameters, utilities):
    """What the page would send if the user wrote this model."""
    columns = list(zip(*design))
    return {
        'attributes': [{'name': n, 'title': '', 'levels': ', '.join(map(str, sorted(set(c)))), 'labels': ''}
                       for n, c in zip(names, columns)],
        'parameters': [{'name': n, 'prior': str(v), 'std': '', 'asc': n.startswith('asc')} for n, v in parameters.items()],
        'utilities': '\n'.join(f'V{i} = {u}' for i, u in enumerate(utilities, start=1)),
        'alternatives': [], 'conditions': '',
        'design': {'situations': str(len(design)), 'blocks': '', 'algorithm': 'swap', 'criterion': 'd', 'draws': '', 'cost': '',
                   'wtp': [], 'iterations': '1', 'noimprovement': '', 'minutes': '', 'seed': '1'}}


def digits(text):
    return [[int(x) for x in row] for row in text.split()]


def effects(alternative):
    """Effects coding, with level 1 as the base."""
    return ' + '.join(f'{a}_{i} * (({alternative}_{a} == {level}) - ({alternative}_{a} == 1))'
                      for a in EFFECTS for i, level in enumerate((3, 2)))


CONSTANT = digits('2002 0018 1028 1014 2104 0028 2004 1116 0122 1122 0116 2106')
DUMMY = digits('1104 0022 2016 1006 2104 0014 2112 1128 0118 0128 2006 1022')
FORUM = digits('33331211 21323313 31212212 23313122 11223233 33222111 33122233 22131331 '
               '23323223 21133221 32312323 32122121 23221113 12322311 31322221 33112222')

# Model, D-error, A-error, utility balance and sample size of each parameter, in the order of Ngene
CASES = {
    'constant': (
        project(NAMES, CONSTANT, {'asc1': -.2, 'b2': 1.2, 'b3': 2.5, 'b4': 1.1},
                ['asc1 + b2*alt1_a + b3*alt1_b', 'b2*alt2_a + b4*alt2_c']),
        CONSTANT, 1.418835, 4.119322, 33.160931, {'b2': 3.056877, 'b3': 6.177532, 'b4': 3.688332}),
    'dummy': (
        project(NAMES, DUMMY, {'asc1': -.2, 'asc2': .3, 'd0': 1.2, 'd1': .8, 'b3': 2.5, 'b4': .4},
                ['asc1 + d0*(alt1_a==0) + d1*(alt1_a==1) + b3*alt1_b', 'asc2 + d0*(alt2_a==0) + d1*(alt2_a==1) + b4*alt2_c', '0']),
        DUMMY, .708842, 1.721431, 21.493617, {'d0': 4.145925, 'd1': 7.046154, 'b3': 2.476458, 'b4': 3.091652}),
    'effects': (
        project([f'{alt}_{a}' for alt in ('A', 'B') for a in EFFECTS], FORUM,
                {'training_0': -.53152, 'training_1': -.82365, 'monitoring_0': .38913, 'monitoring_1': -.00841,
                 'he_0': .01499, 'he_1': -.49564, 'typing_0': .34457, 'typing_1': -.18257, 'asc_none': -1.70901},
                [effects('A'), effects('B'), 'asc_none']),
        FORUM, .232158, .272145, 45.615398,
        {'training_0': 4.023322, 'training_1': 1.790586, 'monitoring_0': 6.883134, 'monitoring_1': 11599.016977,
         'he_0': 4119.106287, 'he_1': 3.82947, 'typing_0': 11.044698, 'typing_1': 29.16586}),
}

PYTHON = '''
import json, model, results
from choicedesign.design import EffDesign

def measure(text):
    request = json.loads(text)
    built, problems, _ = model.check(request['project'])
    if built is None:
        raise ValueError(str(problems))
    names = [x.name for x in built.X]
    rows = [[i, *row] for i, row in enumerate(request['design'], start=1)]
    design = results.read_design({'columns': ['CS', *names], 'rows': rows})
    engine = EffDesign(X=built.X, ncs=len(design))
    (d, balance), (a, _), (s, _) = [engine.evaluate(design, built.V, criterion=c) for c in 'das']
    return json.dumps({'d': float(d), 'a': float(a), 's': float(s), 'balance': float(balance),
                       'sizes': {k: float(v) for k, v in engine.sample_sizes(design, built.V).items()},
                       'shown': results.describe(built, design)['samples']})
'''


@pytest.fixture(scope='module')
def measure(browser, base_url):
    """Python in the browser, loaded with the files of the page but without its worker."""
    page = browser.new_page()
    page.goto(base_url)
    page.evaluate('''async code => {
      const { loadPyodide } = await import("/vendor/pyodide.mjs");
      const python = await loadPyodide({ indexURL: "/vendor/" });
      const lock = await (await fetch("/vendor.lock.json")).json();
      const wheels = lock.files.filter(file => file.install).map(file => `/vendor/${file.name}`);
      await python.loadPackage(["pandas", ...wheels]);
      for (const name of ["model.py", "results.py"])
        python.FS.writeFile(`/home/pyodide/${name}`, await (await fetch(`/py/${name}`)).text());
      python.runPython(code);
      window.measure = python.globals.get("measure");
    }''', PYTHON)
    yield lambda request: json.loads(page.evaluate('text => window.measure(text)', json.dumps(request)))
    page.close()


@pytest.mark.parametrize('case', CASES)
def test_measures_match_ngene(measure, case):
    model, design, d_error, a_error, balance, sizes = CASES[case]
    result = measure({'project': model, 'design': design})
    assert result['d'] == pytest.approx(d_error, abs=1e-6)
    assert result['a'] == pytest.approx(a_error, abs=1e-6)
    assert result['balance'] == pytest.approx(balance, abs=1e-6)
    assert result['sizes'] == pytest.approx(sizes, rel=1e-6)
    assert result['s'] == pytest.approx(max(sizes.values()), rel=1e-6)
    # The page shows whole respondents
    assert {s['name']: s['n'] for s in result['shown']} == {name: math.ceil(n) for name, n in sizes.items()}
