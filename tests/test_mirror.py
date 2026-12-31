"""The browser must give the same design as the package on this computer."""

import pytest

import control

# Uses the page's own engine.js, to get the numbers before they are rounded for display.
RUN = '''request => new Promise(async (resolve, reject) => {
  const { Engine } = await import("/js/engine.js");
  const events = [];
  const engine = new Engine(event => {
    if (event.event === "ready") return engine.send(request);
    if (event.event === "error") { engine.stop(); return reject(new Error(event.message)); }
    if (event.event !== "progress") events.push(event);
    if (event.event === "done") { engine.stop(); resolve(events); }
  });
  engine.start();
})'''


@pytest.mark.parametrize('seed', [1, 42, 2026])
@pytest.mark.parametrize('algorithm, iterations', [('swap', 5000), ('rsc', 5000), ('federov', 10)])
def test_same_design_as_the_package(page, algorithm, iterations, seed):
    local = []
    design, perf, n_iter = control.run(algorithm, iterations, seed, lambda i: local.append(i))
    local = [i for i in local if i['event'] != 'progress']

    *steps, done = page.evaluate(RUN, dict(type='control', algorithm=algorithm, iterations=iterations, seed=seed))

    assert done['design'] == {'columns': list(design.columns), 'rows': design.to_numpy().tolist()}
    assert done['iteration'] == n_iter
    assert done['perf'] == pytest.approx(perf, rel=1e-9)
    # Not only the end: every improvement happens at the same iteration, with the same design.
    assert [(s['event'], s['iteration'], s['design']['rows']) for s in steps] == [
        (i['event'], i['iteration'], i['design'].to_numpy().tolist()) for i in local]
