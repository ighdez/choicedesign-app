import http.server
import threading
import urllib.request

import pytest
from playwright.sync_api import expect

import control
from conftest import wait_status


def table(page):
    return page.eval_on_selector_all('#design tr', 'rows => rows.map(r => [...r.cells].map(c => c.textContent))')


def test_nothing_is_requested_from_other_sites(context, base_url):
    requests = []
    context.on('request', lambda r: requests.append(r.url))
    page = context.new_page()
    page.goto(base_url)
    wait_status(page, 'ready')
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


def test_optimise_shows_the_result(page):
    page.click('#run')
    wait_status(page, 'done')
    design, perf, n_iter = control.run('swap', 5000, 42)
    initial, current, iteration = page.locator('#progress dd').all_inner_texts()
    assert float(current) == round(perf, 5) < float(initial)
    assert iteration == f'{n_iter:,}'
    header, *rows = table(page)
    assert header == list(design.columns)
    assert [[float(x) for x in row] for row in rows] == design.to_numpy().tolist()


@pytest.mark.parametrize('algorithm', ['swap', 'rsc', 'federov'])
def test_stop_keeps_the_design_and_python_comes_back(page, algorithm):
    page.select_option('#algorithm', algorithm)
    page.fill('#iterations', '100000000')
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

    page.fill('#iterations', '5')
    page.click('#run')
    wait_status(page, 'done')
    assert page.locator('#progress dd').nth(2).inner_text() == str(control.run(algorithm, 5, 42)[2])


@pytest.mark.parametrize('field, value', [('iterations', '0'), ('iterations', '1.5'), ('iterations', ''),
                                          ('seed', '-1'), ('seed', '4294967296')])
def test_invalid_numbers_are_explained(page, field, value):
    page.fill(f'#{field}', value)
    page.click('#run')
    expect(page.locator('#error')).to_contain_text('whole number')
    expect(page.locator('#status')).to_have_attribute('data-status', 'ready')
    page.fill('#iterations', '5')
    page.fill('#seed', '1')
    page.click('#run')
    wait_status(page, 'done')
    expect(page.locator('#error')).to_be_hidden()


@pytest.mark.parametrize('missing', ['vendor/pyodide.mjs', 'vendor/choicedesign*', 'py/control.py'])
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
