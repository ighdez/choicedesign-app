import json
import re

import pytest
from playwright.sync_api import expect

from conftest import ROOT

WORKFLOW = (ROOT / '.github' / 'workflows' / 'publish.yml').read_text()


def test_actions_are_fixed_by_hash():
    """A tag such as v7 can be moved to other code; a commit hash cannot."""
    actions = re.findall(r'uses: (.*)', WORKFLOW)
    assert len(actions) == 6
    for action in actions:
        assert re.fullmatch(r'actions/[\w-]+@[0-9a-f]{40}  # v\d+\.\d+\.\d+', action), action


def test_publishing_needs_the_tests_main_and_the_variable():
    condition = "if: github.ref == 'refs/heads/main' && vars.PUBLISH == 'true'"
    before, deploy = WORKFLOW.split('\n  deploy:\n')
    pack = before.split('\n  pack:\n')[1]
    assert pack.count(condition) == deploy.count(condition) == 1
    assert 'needs: [test, pack]\n' in deploy
    assert 'write' not in before   # only deploy can publish


def test_github_runs_every_group_and_every_file():
    script = (ROOT / 'scripts' / 'test_all.sh').read_text()
    groups = re.findall(r'^run (\w+) ', script, re.M)
    assert re.search(r'groups=\$\{\*:-(.*)\}', script)[1].split() == groups
    assert re.search(r'group: \[(.*)\]', WORKFLOW)[1].split(', ') == groups
    assert set(re.findall(r'tests/(test_\w+\.py)', script)) == {p.name for p in (ROOT / 'tests').glob('test_*.py')}


def test_citation_and_test_tools_use_the_version_of_the_engine():
    files = json.loads((ROOT / 'site' / 'vendor.lock.json').read_text())['files']
    version = next(f['version'] for f in files if f['name'].startswith('choicedesign-'))
    assert f'\nversion: {version}\n' in (ROOT / 'CITATION.cff').read_text()
    assert f'choicedesign=={version}\n' in (ROOT / 'requirements-dev.txt').read_text()


def test_page_has_a_description_for_search_engines():
    html = (ROOT / 'site' / 'index.html').read_text()
    description, shared = (re.search(rf'<meta {name} content="([^"]+)">', html)[1]
                           for name in ('name="description"', 'property="og:description"'))
    assert description == shared and 50 < len(description) < 160


@pytest.mark.parametrize('language, yours, source, report', [
    ('en', 'The designs you create are yours.', 'Source code', 'Report a problem'),
    ('es', 'Los diseños que generas son tuyos.', 'Código fuente', 'Informar un problema')])
def test_footer(page, language, yours, source, report):
    page.select_option('#language', language)
    footer = page.locator('footer')
    expect(footer).to_contain_text(yours)
    for name, address in [(source, 'https://github.com/ighdez/choicedesign-app'),
                          (report, 'https://github.com/ighdez/choicedesign-app/issues')]:
        link = footer.get_by_role('link', name=name)
        expect(link).to_have_attribute('href', address)
        expect(link).to_have_attribute('target', '_blank')   # the page stays open, with the user's model


@pytest.mark.parametrize('language', ['en', 'es'])
def test_manual_opens_in_the_language_of_the_page(page, language):
    page.select_option('#language', language)
    for place in ('footer', '.tools'):
        link = page.locator(place).get_by_role('link', name='Manual', exact=True)
        expect(link).to_have_attribute('href', f'https://docs.choicedesign.app/{language}/latest/')
        expect(link).to_have_attribute('target', '_blank')
