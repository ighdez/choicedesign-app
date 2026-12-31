"""Download Pyodide and the Python packages into site/vendor, checking every hash.

    python scripts/fetch_vendor.py           download what is missing
    python scripts/fetch_vendor.py --check   only check what is there

Files, sources and hashes are fixed in site/vendor.lock.json.
"""

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / 'site'


class VendorError(Exception):
    pass


def read_lock(site=SITE):
    return json.loads((site / 'vendor.lock.json').read_text())['files']


def check(files, folder):
    """Raise VendorError unless the folder holds exactly the listed files, unaltered."""
    present = {p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()} if folder.exists() else set()
    names = {f['name'] for f in files}
    problems = [f'missing: {n}' for n in sorted(names - present)]
    problems += [f'not in the lock file: {n}' for n in sorted(present - names)]
    problems += [f"wrong hash: {f['name']}" for f in files
                 if f['name'] in present and _sha256((folder / f['name']).read_bytes()) != f['sha256']]
    if problems:
        raise VendorError('\n'.join(problems))


def fetch(files, folder):
    """Download missing or altered files. Nothing is written unless its hash matches."""
    folder.mkdir(parents=True, exist_ok=True)
    for f in files:
        target = folder / f['name']
        if target.exists() and _sha256(target.read_bytes()) == f['sha256']:
            continue
        print(f"downloading {f['name']}")
        with urllib.request.urlopen(f['url'], timeout=60) as response:
            data = response.read()
        if _sha256(data) != f['sha256']:
            raise VendorError(f"wrong hash: {f['name']} from {f['url']}")
        target.write_bytes(data)


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


if __name__ == '__main__':
    try:
        files = read_lock()
        if '--check' not in sys.argv:
            fetch(files, SITE / 'vendor')
        check(files, SITE / 'vendor')
        print(f'{len(files)} files checked')
    except (VendorError, OSError) as error:
        sys.exit(f'ERROR: {error}')
