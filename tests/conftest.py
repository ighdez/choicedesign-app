import os
import re
import sys
import threading
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'site' / 'py')]

from serve import make_server  # noqa: E402

READY = 60_000  # ms allowed for Python to load
BROWSER = os.environ.get('BROWSER', 'chrome')   # chrome, firefox or webkit (the engine of Safari)


@pytest.fixture(scope='session')
def base_url():
    server = make_server()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{server.server_port}/'
    server.shutdown()


@pytest.fixture(scope='session')
def browser(tmp_path_factory):
    with sync_playwright() as p:
        # The installed Chrome, or the browsers of 'playwright install firefox webkit'
        if BROWSER == 'chrome':
            browser = p.chromium.launch(channel='chrome')
        elif BROWSER == 'firefox':   # on a Mac where Firefox was never used, it needs a home folder
            home = tmp_path_factory.mktemp('home')
            (home / 'Library' / 'Application Support').mkdir(parents=True)
            browser = p.firefox.launch(env=os.environ | {'CFFIXED_USER_HOME': str(home)})
        else:
            browser = p.webkit.launch()
        yield browser
        browser.close()


@pytest.fixture
def context(browser):
    context = browser.new_context()
    yield context
    context.close()


@pytest.fixture
def page(context, base_url):
    """The page with Python loaded. Fails if the browser console shows an error."""
    page = context.new_page()
    errors = []
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(base_url)
    wait_status(page, 'ready')
    yield page
    assert errors == []


def wait_status(page, status, timeout=READY):
    """Wait for a status. If the engine fails instead, say why at once."""
    box = page.locator('#status')
    expect(box).to_have_attribute('data-status', re.compile(f'^({status}|error)$'), timeout=timeout)
    if status != 'error':
        assert box.get_attribute('data-status') != 'error', page.locator('#error').inner_text()


def model_status(page, status):
    expect(page.locator('#model-status')).to_have_attribute('data-status', status)


def show(page, selector):
    """Go to the step that has this element, as the links of the menu do."""
    page.locator(selector).wait_for(state='attached')
    page.evaluate('''selector => {
      const step = document.querySelector(selector).closest(".step");
      if (step && step.hidden) location.hash = step.id;
    }''', selector)


def click(page, selector):
    show(page, selector)
    page.click(selector)


def write(page, selector, text):
    show(page, selector)
    page.fill(selector, text)


def field(page, name):
    """The input for a field of the project, e.g. 'design.seed'. The dots prevent using '#'."""
    selector = f'[id="{name}"]'
    show(page, selector)
    return page.locator(selector)


def values(page):
    """Initial and current error, iterations and time, as they are shown."""
    first, *others = page.locator('#progress dd').all_text_contents()
    return [first, page.locator('#current').text_content(), *others]


def load_example(page):
    page.click('#example')
    model_status(page, 'valid')
