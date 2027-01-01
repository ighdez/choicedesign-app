import json
import re

import pytest
from playwright.sync_api import expect

from conftest import ROOT

WORKFLOW = (ROOT / '.github' / 'workflows' / 'publish.yml').read_text()


def test_actions_are_fixed_by_hash():
    """A tag such as v7 can be moved to other code; a commit hash cannot."""
    actions = re.findall(r'uses: (.*)', WORKFLOW)
    assert len(actions) == 4
    for action in actions:
        assert re.fullmatch(r'actions/[\w-]+@[0-9a-f]{40}  # v\d+\.\d+\.\d+', action), action


def test_publishing_needs_the_tests_main_and_the_variable():
    condition = "if: github.ref == 'refs/heads/main' && vars.PUBLISH == 'true'"
    test, deploy = WORKFLOW.split('\n  deploy:\n')
    assert test.count(condition) == deploy.count(condition) == 1
    assert 'needs: test\n' in deploy
    assert 'write' not in test   # only deploy can publish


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
