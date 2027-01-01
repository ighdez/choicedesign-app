"""Steps, appearance and use with the keyboard."""

import re

import pytest
from playwright.sync_api import expect

from conftest import BROWSER, click, field, load_example, model_status, wait_status

STEPS = ['attributes', 'parameters', 'utilities', 'conditions', 'design', 'result']


def marks(page):
    return page.eval_on_selector_all('#steps .mark', 'marks => marks.map(m => m.dataset.kind)')


def visible_steps(page):
    return page.eval_on_selector_all('.step', 'steps => steps.filter(s => !s.hidden).map(s => s.id.replace("step-", ""))')


def test_move_between_steps(page):
    assert visible_steps(page) == ['attributes']
    for step in STEPS[1:]:
        page.click('#next-step')
        expect(page.locator(f'#step-{step}')).to_be_visible()
        assert visible_steps(page) == [step]
    expect(page.locator('#next-step')).to_be_hidden()
    page.go_back()
    expect(page.locator('#step-design')).to_be_visible()
    page.click('#previous-step')
    expect(page.locator('#step-conditions')).to_be_visible()
    page.get_by_role('link', name='Parameters').click()
    expect(page.locator('#step-parameters')).to_be_visible()
    expect(page.locator('#steps [aria-current=step]')).to_contain_text('Parameters')


def test_marks_of_the_steps(page):
    model_status(page, 'incomplete')
    assert marks(page) == ['pending'] * 6
    load_example(page)
    assert marks(page) == ['ok'] * 5 + ['pending']
    field(page, 'parameters.1.prior').fill('x')
    field(page, 'parameters.2.prior').fill('y')
    field(page, 'parameters.3.prior').fill('')
    model_status(page, 'incomplete')
    assert marks(page) == ['ok', 'wrong', 'ok', 'ok', 'ok', 'pending']
    expect(page.locator('#steps .count')).to_have_text('to fix: 2')
    for i, prior in ((1, '0.2'), (2, '-0.4'), (3, '-0.1')):
        field(page, f'parameters.{i}.prior').fill(prior)
    model_status(page, 'valid')
    click(page, '#run')
    wait_status(page, 'done')
    assert marks(page) == ['ok'] * 6
    field(page, 'design.seed').fill('9')
    assert marks(page)[-1] == 'pending'   # the result is from the previous version


def test_chart_grows_and_can_be_read(page):
    load_example(page)
    expect(page.locator('#chart')).to_be_hidden()
    field(page, 'design.iterations').fill('100000000')
    click(page, '#run')
    line = page.locator('#chart .line')
    expect(line).to_have_attribute('d', re.compile('H.*V.*H'))
    before = line.get_attribute('d')
    page.get_by_role('link', name='Design').click()   # the optimisation goes on in other steps
    page.wait_for_timeout(1500)
    assert line.get_attribute('d') != before
    click(page, '#stop')
    wait_status(page, 'stopped')

    drawing = page.locator('#chart svg')
    drawing.focus()
    last = page.locator('#current').text_content()
    expect(page.locator('#chart .tip')).to_contain_text(last)
    for _ in range(200):
        page.keyboard.press('ArrowLeft')
    initial = page.locator('#progress dd').first.text_content()
    expect(page.locator('#chart .tip')).to_have_text(f'Iteration 0: {initial}')


def test_tabs_and_steps_with_the_keyboard(page):
    load_example(page)
    page.get_by_role('link', name='Result').focus()
    page.keyboard.press('Enter')
    expect(page.locator('#step-result-title')).to_be_focused()   # continues from the new step
    page.keyboard.press('Alt+Tab' if BROWSER == 'webkit' else 'Tab')   # Safari skips the buttons with Tab, unless it is set up otherwise
    expect(page.locator('#run')).to_be_focused()
    page.keyboard.press('Enter')
    expect(page.locator('#panel-sets')).to_be_visible()
    page.locator('#tab-sets').focus()
    for name in ('levels', 'samples', 'matrix', 'sets'):
        page.keyboard.press('ArrowRight')
        expect(page.locator(f'#tab-{name}')).to_be_focused()
        assert page.locator('[role=tabpanel]:visible').get_attribute('id') == f'panel-{name}'


def test_theme_follows_the_computer_until_it_is_changed(page):
    background = lambda: page.evaluate('getComputedStyle(document.body).backgroundColor')
    page.emulate_media(color_scheme='light')
    light = background()
    page.emulate_media(color_scheme='dark')
    dark = background()
    assert light != dark
    expect(page.locator('#theme')).to_have_text('Light mode')
    page.click('#theme')
    assert background() == light
    page.reload()
    wait_status(page, 'ready')
    assert background() == light


# Text and its background, with the minimum contrast of WCAG 2.1 AA
CONTRAST = '''() => {
  const canvas = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgba = color => {
    canvas.clearRect(0, 0, 1, 1); canvas.fillStyle = color; canvas.fillRect(0, 0, 1, 1);
    return [...canvas.getImageData(0, 0, 1, 1).data];
  };
  const light = color => {
    const [r, g, b] = rgba(color).map(v => v / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
    return .2126 * r + .7152 * g + .0722 * b;
  };
  const wrong = [];
  for (const element of document.querySelectorAll("body *")) {
    const text = [...element.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) || element.matches("input, select, textarea");
    if (!text || !element.checkVisibility() || element.closest(":disabled, svg, .old")) continue;
    let back = element;
    while (rgba(getComputedStyle(back).backgroundColor)[3] < 255) back = back.parentElement;
    const [a, b] = [light(getComputedStyle(element).color), light(getComputedStyle(back).backgroundColor)].sort((x, y) => y - x);
    const contrast = (a + .05) / (b + .05);
    if (contrast < 4.5) wrong.push([element.id || element.textContent.slice(0, 30), contrast]);
  }
  return wrong;
}'''


@pytest.mark.parametrize('scheme', ['light', 'dark'])
@pytest.mark.parametrize('width', [390, 1280])
def test_nothing_is_cut_and_text_can_be_read(page, width, scheme):
    page.emulate_media(color_scheme=scheme, reduced_motion='reduce')
    load_example(page)
    click(page, '#run')
    expect(page.locator('#description')).to_be_visible()
    field(page, 'parameters.1.prior').fill('x')   # to have a mistake and a warning
    model_status(page, 'incomplete')
    page.set_viewport_size({'width': width, 'height': 800})
    for language in ('en', 'es'):
        page.evaluate('''language => { const s = document.getElementById("language"); s.value = language;
                         s.dispatchEvent(new Event("change")); }''', language)
        expect(page.locator('html')).to_have_attribute('lang', language)
        for step in STEPS:
            page.evaluate('step => { location.hash = `step-${step}`; }', step)
            expect(page.locator(f'#step-{step}')).to_be_visible()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), step
            assert page.evaluate(CONTRAST) == [], (step, language)
        # The three alternatives fit without moving the choice set
        assert page.evaluate('''() => { const box = document.getElementById("choice-set").parentElement;
                                return box.scrollWidth <= box.clientWidth; }''')


def test_menu_on_a_narrow_screen(page):
    page.set_viewport_size({'width': 390, 'height': 800})
    menu = page.locator('#menu')
    expect(menu).to_have_text('Step 1 of 6: Attributes')
    expect(page.locator('#steps')).to_be_hidden()
    menu.click()
    page.get_by_role('link', name='Design').click()
    expect(menu).to_have_text('Step 5 of 6: Design')
    expect(page.locator('#steps')).to_be_hidden()
    expect(page.locator('#step-design')).to_be_visible()
