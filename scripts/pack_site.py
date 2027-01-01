"""Prepare in dist/ what is published: python scripts/pack_site.py

Browsers keep each file for some minutes. After an update they could mix the new page with
old code, so each version has its own folder, named after its content:

    index.html           the newest version; points to its folder
    site-1a2b3c4d5e/     css, js, py... of that version
    site-...             the same for the previous versions, for pages that are still open
    vendor-6f7a8b9c0d/   Pyodide and the packages; only changes when one of them is updated
"""

import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import fetch_vendor

ROOT = Path(__file__).resolve().parent.parent
TOP = ['index.html', 'favicon.svg', 'THIRD_PARTY.txt']   # files with a fixed address
PREVIOUS = 5   # versions kept besides the newest


def pack(sites, out):
    """Write in the folder out the versions of the site, from the newest to the oldest."""
    for site in sites:
        add_version(site, out)
    newest = sites[0]
    for name in TOP[1:]:
        shutil.copy(newest / name, out / name)
    html = (newest / 'index.html').read_text(encoding='utf-8')
    for old in ('href="css/style.css"', 'src="js/main.js"'):
        if html.count(old) != 1:
            raise ValueError(f'index.html must have {old} once')
        html = html.replace(old, old.replace('="', f'="{version_name(newest)}/'))
    (out / 'index.html').write_text(html, encoding='utf-8')


def add_version(site, out):
    folder = out / version_name(site)
    for path in version_files(site):
        target = folder / path.relative_to(site)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, target)

    lock = json.loads((site / 'vendor.lock.json').read_text())
    vendor = out / f"vendor-{digest([json.dumps(lock['files']).encode()])}"
    if not vendor.exists():
        if (site / 'vendor').exists():
            shutil.copytree(site / 'vendor', vendor)
        else:   # a previous version, which used other packages
            fetch_vendor.fetch(lock['files'], vendor)
        fetch_vendor.check(lock['files'], vendor)
    # js/worker.js reads here where the packages are
    (folder / 'vendor.lock.json').write_text(json.dumps(lock | {'folder': f'../{vendor.name}/'}, indent=2) + '\n')


def version_files(site):
    return sorted(p for p in site.rglob('*') if p.is_file()
                  and p.relative_to(site).parts[0] not in [*TOP, 'vendor'] and '__pycache__' not in p.parts)


def version_name(site):
    return 'site-' + digest(part for p in version_files(site) for part in (p.relative_to(site).as_posix().encode(), p.read_bytes()))


def digest(parts):
    """Short code that changes if any of the parts changes."""
    return hashlib.sha256(b''.join(hashlib.sha256(part).digest() for part in parts)).hexdigest()[:10]


def previous_sites(folder):
    """The site as it was in the last commits that changed it, each one in its own folder."""
    if git('rev-parse', '--is-shallow-repository').strip() == b'true':
        raise ValueError('the previous versions are missing: get the whole history of the repository')
    sites = []
    for commit in git('log', f'-{PREVIOUS + 1}', '--format=%H', '--', 'site').decode().split():
        with tarfile.open(fileobj=io.BytesIO(git('archive', commit, 'site'))) as files:
            files.extractall(folder / commit, filter='data')
        site = folder / commit / 'site'
        if 'folder' in json.loads((site / 'vendor.lock.json').read_text()):   # older ones had no folders
            sites.append(site)
    return sites


def git(*command):
    return subprocess.run(['git', *command], cwd=ROOT, check=True, capture_output=True).stdout


if __name__ == '__main__':
    out = ROOT / 'dist'
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    try:
        with tempfile.TemporaryDirectory() as folder:
            pack([ROOT / 'site', *previous_sites(Path(folder))], out)
    except (ValueError, OSError, fetch_vendor.VendorError) as error:
        sys.exit(f'ERROR: {error}')
    print('\n'.join(sorted(p.name for p in out.iterdir())))
