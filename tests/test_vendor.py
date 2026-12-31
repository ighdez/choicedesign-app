import json

import pytest

import fetch_vendor
from fetch_vendor import SITE, VendorError


def test_vendor_matches_the_lock_file():
    fetch_vendor.check(fetch_vendor.read_lock(), SITE / 'vendor')


@pytest.fixture
def small(tmp_path):
    source = tmp_path / 'source.txt'
    source.write_bytes(b'good')
    files = [{'name': 'a.txt', 'url': source.as_uri(), 'sha256': fetch_vendor._sha256(b'good')}]
    return source, files, tmp_path / 'vendor'


def test_fetch_downloads_and_repairs(small):
    _, files, folder = small
    fetch_vendor.fetch(files, folder)
    (folder / 'a.txt').write_bytes(b'altered')
    with pytest.raises(VendorError, match='wrong hash: a.txt'):
        fetch_vendor.check(files, folder)
    fetch_vendor.fetch(files, folder)
    fetch_vendor.check(files, folder)


def test_altered_download_is_rejected_and_not_saved(small):
    source, files, folder = small
    source.write_bytes(b'altered')
    with pytest.raises(VendorError, match='wrong hash'):
        fetch_vendor.fetch(files, folder)
    assert not (folder / 'a.txt').exists()


def test_check_finds_missing_and_unlisted_files(small):
    _, files, folder = small
    folder.mkdir()
    (folder / 'other.txt').write_text('x')
    with pytest.raises(VendorError, match='(?s)missing: a.txt.*not in the lock file: other.txt'):
        fetch_vendor.check(files, folder)


def test_browser_loads_the_fixed_versions(page):
    lock = {f['name'].split('-')[0]: f['version'] for f in fetch_vendor.read_lock()}
    shown = dict(zip(page.locator('#versions dt').all_text_contents(), page.locator('#versions dd').all_text_contents()))
    pyodide_lock = json.loads((SITE / 'vendor' / 'pyodide-lock.json').read_text())
    assert shown == {name: lock[name] for name in ('choicedesign', 'numpy', 'pandas', 'openpyxl')} | {
        'Python': pyodide_lock['info']['python']}
