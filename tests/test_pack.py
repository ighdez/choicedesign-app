import json
import re
import shutil
import threading

import pytest
from playwright.sync_api import expect

from conftest import ROOT, click, field, load_example, wait_status
from pack_site import pack, version_name
from serve import make_server

SITE = ROOT / 'site'


@pytest.fixture(scope='module')
def older(tmp_path_factory):
    """A version of the site with another text."""
    site = tmp_path_factory.mktemp('older') / 'site'
    shutil.copytree(SITE, site, ignore=shutil.ignore_patterns('vendor', '__pycache__'))
    text = site / 'i18n' / 'en.json'
    text.write_text(text.read_text().replace('"Stop"', '"Stop now"'))
    shutil.copytree(SITE / 'vendor', site / 'vendor')
    return site


@pytest.fixture
def published(older, tmp_path):
    """The older version published, and a function that publishes an update."""
    out = tmp_path / 'dist'

    def publish(*sites):
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir()
        pack(list(sites), out)
    publish(older)
    server = make_server(site=out)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{server.server_port}/', out, lambda: publish(SITE, older)
    server.shutdown()


def test_folders_follow_the_content(older, published):
    _, out, update = published
    update()
    assert version_name(SITE) != version_name(older)
    vendor = [p.name for p in out.glob('vendor-*')]
    assert len(vendor) == 1   # the same packages are not published twice
    for site in (SITE, older):
        lock = json.loads((out / version_name(site) / 'vendor.lock.json').read_text())
        assert lock['folder'] == f'../{vendor[0]}/'
        assert lock['files'] == json.loads((site / 'vendor.lock.json').read_text())['files']
    assert re.findall(r'(?:href|src)="(site-\w+)/', (out / 'index.html').read_text()) == [version_name(SITE)] * 2
    assert {p.name for p in out.iterdir()} == {
        'index.html', 'favicon.svg', 'THIRD_PARTY.txt', vendor[0], version_name(SITE), version_name(older)}


def test_open_page_keeps_working_after_an_update(context, published):
    address, _, update = published
    failed = []
    context.on('response', lambda r: failed.append(r.url) if r.status >= 400 else None)
    page = context.new_page()
    page.goto(address)
    wait_status(page, 'ready')
    load_example(page)
    update()
    # Stopping loads Python again, and the other language had not been loaded: both from the older version
    field(page, 'design.iterations').fill('100000000')
    click(page, '#run')
    expect(page.locator('#stop')).to_be_enabled()
    expect(page.locator('#stop')).to_have_text('Stop now')
    click(page, '#stop')
    wait_status(page, 'stopped')
    page.select_option('#language', 'es')
    expect(page.locator('#stop')).to_have_text('Detener')

    other = context.new_page()
    other.goto(address)
    wait_status(other, 'ready')
    other.select_option('#language', 'en')
    expect(other.locator('#stop')).to_have_text('Stop')
    assert failed == []
