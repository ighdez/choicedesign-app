import json
import re
from html.parser import HTMLParser

from playwright.sync_api import expect

from conftest import ROOT, wait_status

SITE = ROOT / 'site'
TEXTS = {code: json.loads((SITE / 'i18n' / f'{code}.json').read_text()) for code in ('en', 'es')}


def test_languages_have_the_same_keys_and_no_empty_text():
    assert TEXTS['en'].keys() == TEXTS['es'].keys()
    assert all(text.strip() for texts in TEXTS.values() for text in texts.values())


def test_every_key_is_used_and_exists():
    html = (SITE / 'index.html').read_text()
    scripts = ''.join(path.read_text() for path in (SITE / 'js').glob('*.js'))
    main = (SITE / 'js' / 'main.js').read_text()
    used = set(re.findall(r'data-i18n(?:-href)?="(\w+)"', html)) | set(re.findall(r'\bt\("(\w+)"', scripts))
    # Names of fields, in form.js, and of problems, in model.py
    for group, fields in re.findall(r'(\w+): \{\s+fields: \[(.*?)\]', scripts):
        used |= {f'{group}_{name}' for name in re.findall(r'"(\w+)"', fields)}
    used |= {f'problem_{code}' for code in re.findall(r"[Pp]roblem\((?:f?'[^']*'|where), '(\w+)'", (SITE / 'py' / 'model.py').read_text())}
    used |= {f'problem_{code}' for code in re.findall(r"problem\(name, '(\w+)'", (SITE / 'py' / 'model.py').read_text())}
    used |= set(re.findall(r"(?:Rejected\(|code=)'(\w+)'", (SITE / 'py' / 'files.py').read_text()))
    used |= {f'error_{criterion}' for criterion in re.findall(r'data-i18n="criterion_(\w+)"', html)}
    used |= {f'step_{step}' for step in re.findall(r'id="step-(\w+)"', html)}
    used |= {f'mark_{kind}' for kind in ('ok', 'pending', 'wrong')}
    status = {k for k in TEXTS['en'] if k.startswith('status_')}
    assert used | status == TEXTS['en'].keys()
    assert {f'status_{s}' for s in re.findall(r'(?<!data-)status(?:: | = |.*\? |.*: )"(\w+)"', main)} <= status


def test_languages_use_the_same_values():
    for key, text in TEXTS['en'].items():
        assert sorted(re.findall(r'\{\w+\}', text)) == sorted(re.findall(r'\{\w+\}', TEXTS['es'][key])), key


def test_html_has_no_text_outside_the_language_files():
    class Reader(HTMLParser):
        stack, found = [], set()

        def handle_starttag(self, tag, attrs):
            self.stack.append(tag)

        def handle_endtag(self, tag):
            while self.stack and self.stack.pop() != tag:
                pass

        def handle_data(self, data):
            if data.strip():
                self.found.add((self.stack[-1], data.strip()))

    reader = Reader()
    reader.feed((SITE / 'index.html').read_text())
    assert reader.found == {('title', 'ChoiceDesign'), ('span', 'ChoiceDesign'), ('option', 'English'),
                            ('option', 'Español'), ('a', 'José Ignacio Hernández'), ('noscript', 'This page needs JavaScript.')}


def test_language_switch_is_remembered(page):
    expect(page.locator('html')).to_have_attribute('lang', 'en')
    expect(page.locator('#run')).to_have_text('Optimise')
    page.select_option('#language', 'es')
    expect(page.locator('#run')).to_have_text('Optimizar')
    expect(page.locator('#status')).to_have_text('Listo')
    page.reload()
    wait_status(page, 'ready')
    expect(page.locator('html')).to_have_attribute('lang', 'es')
    expect(page.locator('#language')).to_have_value('es')
    expect(page.locator('#run')).to_have_text('Optimizar')
