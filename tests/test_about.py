import json

import pytest
from playwright.sync_api import expect

from conftest import ROOT
from test_steps import CONTRAST

LOCK = json.loads((ROOT / 'site' / 'vendor.lock.json').read_text())['files']
VERSION = next(f['version'] for f in LOCK if f['name'].startswith('choicedesign-'))


@pytest.mark.parametrize('language, created, button, version', [
    ('en', 'Created by José Ignacio Hernández', 'About', f'version {VERSION}'),
    ('es', 'Creado por José Ignacio Hernández', 'Acerca de', f'versión {VERSION}')])
def test_author_and_about(page, language, created, button, version):
    page.select_option('#language', language)
    footer, about = page.locator('footer'), page.locator('#about')
    expect(footer).to_contain_text(created)
    expect(about).to_be_hidden()
    for place in (footer, page.locator('.tools')):
        opener = place.get_by_role('button', name=button, exact=True)
        opener.press('Enter')   # with a click, Safari would not remember the button
        expect(about).to_be_visible()
        expect(about.locator('#citation')).to_contain_text(version)
        expect(about.get_by_role('link', name='José Ignacio Hernández')).to_have_attribute('href', 'https://ighdez.cl')
        if place == footer:
            page.keyboard.press('Escape')
        else:
            about.locator('#close-about').click()
        expect(about).to_be_hidden()
        expect(opener).to_be_focused()


def test_about_keeps_the_model(page):
    name = page.locator('[id="attributes.0.name"]')
    name.fill('price')
    page.locator('footer .open-about').click()
    page.keyboard.press('Escape')
    expect(name).to_have_value('price')


@pytest.mark.parametrize('scheme', ['light', 'dark'])
@pytest.mark.parametrize('width', [390, 1280])
def test_about_fits_and_can_be_read(page, width, scheme):
    page.emulate_media(color_scheme=scheme, reduced_motion='reduce')
    page.set_viewport_size({'width': width, 'height': 700})
    page.locator('footer .open-about').click()
    box = page.locator('#about').bounding_box()
    assert box['x'] >= 0 and box['x'] + box['width'] <= width and box['y'] >= 0 and box['y'] + box['height'] <= 700
    assert page.evaluate('() => { const d = document.getElementById("about"); return d.scrollWidth <= d.clientWidth; }')
    # The change to dark is gradual: wait for the final colours
    page.evaluate('() => Promise.allSettled(document.getAnimations().map(a => a.finished))')
    assert page.evaluate(CONTRAST) == []
