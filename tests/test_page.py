import copy
import http.server
import json
import threading
import urllib.request

import pytest
from playwright.sync_api import expect

import model
import optimise
import results
from conftest import ROOT, field, load_example, wait_status

EXAMPLE = json.loads((ROOT / 'site' / 'examples' / 'basic.json').read_text())


def table(page):
    return page.eval_on_selector_all('#design tr', 'rows => rows.map(r => [...r.cells].map(c => c.textContent))')


def test_nothing_is_requested_from_other_sites(context, base_url):
    requests = []
    context.on('request', lambda r: requests.append(r.url))
    page = context.new_page()
    page.goto(base_url)
    wait_status(page, 'ready')
    load_example(page)
    page.click('#run')
    wait_status(page, 'done')
    assert any(url.endswith('pyodide.asm.wasm') for url in requests)  # the worker is being watched too
    assert [url for url in requests if not url.startswith((base_url, f'blob:{base_url}'))] == []


@pytest.fixture
def other_site():
    """Another site that accepts requests from anywhere and records them."""
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            self.send_response(200)
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{server.server_port}/', seen
    server.shutdown()


def test_security_policy_blocks_other_sites(context, base_url, other_site):
    url, seen = other_site
    urllib.request.urlopen(url + 'control').close()
    page = context.new_page()
    page.goto(base_url)
    wait_status(page, 'ready')
    attempt = 'url => fetch(url).then(() => "allowed", () => "blocked")'
    assert page.evaluate(attempt, url + 'page') == 'blocked'
    assert page.workers[0].evaluate(attempt, url + 'worker') == 'blocked'
    assert seen == ['/control']


def local(**changes):
    project = copy.deepcopy(EXAMPLE)
    project['design'] |= changes
    return optimise.run(model.check(project)[0])


def test_optimise_shows_the_result(page):
    expect(page.locator('#run')).to_be_disabled()   # there is no model yet
    load_example(page)
    page.click('#run')
    wait_status(page, 'done')
    design, perf, n_iter = local()
    initial, current, iteration, _ = page.locator('#progress dd').all_inner_texts()
    assert float(current) == pytest.approx(perf, rel=1e-5) and float(current) < float(initial)
    assert iteration == f'{n_iter:,}'
    assert page.locator('#progress dt').first.inner_text() == 'Initial D-error'
    expect(page.locator('#description')).to_be_visible()
    header, *rows = table(page)
    assert header == [*design.columns, 'Block']
    assert [[float(x) for x in row[:-1]] for row in rows] == design.to_numpy().tolist()

    # Changing the form marks the result, and undoing the change removes the mark
    note = page.locator('#result-note')
    expect(note).to_be_hidden()
    field(page, 'design.seed').fill('43')
    expect(note).to_have_attribute('data-kind', 'outdated')
    field(page, 'design.seed').fill('42')
    expect(note).to_be_hidden()


@pytest.mark.parametrize('algorithm', ['swap', 'rsc', 'federov'])
def test_stop_keeps_the_design_and_python_comes_back(page, algorithm):
    load_example(page)
    field(page, 'design.algorithm').select_option(algorithm)
    field(page, 'design.blocks').fill('')   # they would add a column to the table after stopping
    field(page, 'design.iterations').fill('100000000')
    page.click('#run')
    expect(page.locator('#design tr')).to_have_count(19)
    page.wait_for_timeout(1500)
    expect(page.locator('#status')).to_have_attribute('data-status', 'running')
    # Read in the same instant as the click, so no event can arrive in between.
    before, after = page.evaluate('''() => {
      const read = () => document.getElementById("progress").textContent + document.getElementById("design").textContent;
      const before = read(); document.getElementById("stop").click(); return [before, read()]; }''')
    assert before == after
    expect(page.locator('#status')).to_have_attribute('data-status', 'stopping')
    wait_status(page, 'stopped')
    assert page.evaluate('() => document.getElementById("progress").textContent + document.getElementById("design").textContent') == before

    field(page, 'design.iterations').fill('5')
    page.click('#run')
    wait_status(page, 'done')
    assert page.locator('#progress dd').nth(2).inner_text() == str(local(algorithm=algorithm, iterations='5')[2])


def choice_set(page):
    return page.eval_on_selector_all('#choice-set tr', 'rows => rows.map(r => [...r.cells].map(c => c.textContent))')


def test_choice_sets_follow_the_form_without_optimising_again(page):
    load_example(page)
    page.click('#run')
    expect(page.locator('#description')).to_be_visible()
    built = model.check(EXAMPLE)[0]
    sets = results.describe(built, local()[0])['choice_sets']

    def expected(i, titles={}, names=('Trip A', 'Trip B', 'Neither')):
        return [['', *names]] + [[titles.get(row['title'], row['title']), *(v or '–' for v in row['values'])] for row in sets[i]['rows']]

    position = page.locator('#set-position')
    expect(position).to_have_text(f"Choice situation 1 of 18, block {sets[0]['block']}")
    assert choice_set(page) == expected(0)
    expect(page.locator('#set-previous')).to_be_disabled()
    for _ in range(17):
        page.click('#set-next')
    expect(page.locator('#set-next')).to_be_disabled()
    assert choice_set(page) == expected(17)

    # Names, labels and blocks change what is shown, and the result is still up to date
    before = table(page)
    for i in (1, 4):
        field(page, f'attributes.{i}.title').fill('Price')
    field(page, 'alternatives.0').fill('<b>Plane</b>')
    field(page, 'design.blocks').fill('')
    expect(position).to_have_text('Choice situation 18 of 18')
    assert choice_set(page) == expected(17, {'Cost': 'Price'}, ('<b>Plane</b>', 'Trip B', 'Neither'))
    assert table(page) == [row[:-1] for row in before]
    expect(page.locator('#result-note')).to_be_hidden()

    page.select_option('#language', 'es')
    expect(position).to_have_text('Situación de elección 18 de 18')
    # A change in the model does not touch the result
    field(page, 'attributes.1.levels').fill('0, 1, 2')
    expect(page.locator('#result-note')).to_have_attribute('data-kind', 'outdated')
    page.wait_for_timeout(600)
    assert choice_set(page) == expected(17, {'Cost': 'Price'}, ('<b>Plane</b>', 'Trip B', 'Neither'))


def test_stopped_design_is_described_and_changes_while_running_are_safe(page):
    load_example(page)
    field(page, 'design.iterations').fill('100000000')
    page.click('#run')
    expect(page.locator('#design tr')).to_have_count(19)
    expect(page.locator('#description')).to_be_hidden()
    field(page, 'attributes.0.labels').fill('only one')   # wrong while it runs
    page.click('#stop')
    wait_status(page, 'stopped')
    expect(field(page, 'attributes.0.labels.problem')).to_contain_text('one label per level')
    expect(page.locator('#description')).to_be_hidden()
    field(page, 'attributes.0.labels').fill('X, Y, Z')
    expect(page.locator('#description')).to_be_visible()
    expect(page.locator('#levels tr').nth(1)).to_contain_text('X: ')
    expect(page.locator('#status')).to_have_attribute('data-status', 'stopped')


def test_infinite_error_is_explained(page):
    load_example(page)
    # Two parameters with the same effect cannot be told apart
    page.fill('#utilities', 'V1 = b_mode2*alt1_mode + b_mode3*alt1_mode + b_cost*alt1_cost + b_time*alt1_time\n'
                            'V2 = b_mode2*alt2_mode + b_mode3*alt2_mode + b_cost*alt2_cost + b_time*alt2_time\nV3 = asc_none')
    field(page, 'design.iterations').fill('200')
    page.click('#run')
    wait_status(page, 'done')
    assert page.locator('#progress dd').all_inner_texts()[:2] == ['infinite', 'infinite']
    expect(page.locator('#result-note')).to_have_attribute('data-kind', 'infinite')


def test_failure_of_the_engine_is_shown_and_the_page_still_works(page):
    # One combination in 59 049 satisfies this: it exists, but choicedesign may not find it by chance
    load_example(page)
    page.evaluate('''() => {
      const levels = "1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30";
      for (const i of [0, 1, 2]) {
        const box = document.getElementById(`attributes.${i}.levels`);
        box.value = levels; box.dispatchEvent(new Event("input"));
      }
      const labels = document.getElementById("attributes.0.labels");
      labels.value = ""; labels.dispatchEvent(new Event("input"));
    }''')
    page.fill('#conditions', 'alt1_mode == 1 & alt1_cost == 1 & alt1_time < 3')
    page.click('#run')
    wait_status(page, 'failed')
    expect(page.locator('#error')).to_contain_text('Could not satisfy all conditions')
    expect(page.locator('#result-note')).to_have_attribute('data-kind', 'failed')
    page.fill('#conditions', '')
    page.click('#run')
    wait_status(page, 'done')
    expect(page.locator('#error')).to_be_hidden()


@pytest.mark.parametrize('missing', ['vendor/pyodide.mjs', 'vendor/choicedesign*', 'py/model.py'])
def test_failed_load_is_shown_and_can_be_retried(context, base_url, missing):
    context.route(f'{base_url}{missing}', lambda route: route.fulfill(status=404))
    page = context.new_page()
    page.goto(base_url)
    wait_status(page, 'error')
    expect(page.locator('#error')).to_be_visible()
    context.unroute(f'{base_url}{missing}')
    page.click('#retry')
    wait_status(page, 'ready')
    expect(page.locator('#error')).to_be_hidden()
