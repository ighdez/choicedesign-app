"""The model form, in the browser."""

import json

import numpy as np
import pandas as pd
import pytest
from playwright.sync_api import expect

import model
from conftest import click, field, load_example, model_status, ROOT, show, wait_status, write

EXAMPLE = json.loads((ROOT / 'site' / 'examples' / 'basic.json').read_text())
TEXTS = {code: json.loads((ROOT / 'site' / 'i18n' / f'{code}.json').read_text()) for code in ('en', 'es')}


def write_example(page):
    """Type the example by hand, instead of loading it."""
    for group in ('attributes', 'parameters'):
        for i, item in enumerate(EXAMPLE[group]):
            if i:
                click(page, f'#add-{group}')
            for key, value in item.items():
                box = field(page, f'{group}.{i}.{key}')
                if key == 'asc':
                    box.set_checked(value)
                elif value:
                    box.fill(value)
    write(page, '#utilities', EXAMPLE['utilities'])
    for i, name in enumerate(EXAMPLE['alternatives']):   # they appear when the utilities are understood
        field(page, f'alternatives.{i}').fill(name)
    write(page, '#conditions', EXAMPLE['conditions'])
    field(page, 'design.criterion').select_option('c')   # shows the options for this criterion
    field(page, 'design.cost').select_option(EXAMPLE['design']['cost'])
    for name in EXAMPLE['design']['wtp']:
        page.get_by_label(name, exact=True).check()
    for key, value in EXAMPLE['design'].items():
        if key in ('algorithm', 'criterion'):
            field(page, f'design.{key}').select_option(value)
        elif key not in ('cost', 'wtp') and field(page, f'design.{key}').is_visible():
            field(page, f'design.{key}').fill(value)


def test_start_asks_for_what_is_missing_without_marking_mistakes(page):
    model_status(page, 'incomplete')
    expect(field(page, 'attributes.0.name.problem')).to_have_text(TEXTS['en']['problem_required'])
    expect(page.locator('.problem.wrong')).to_have_count(0)


def test_model_written_by_hand_gives_the_utilities_of_python(context, base_url):
    # Adds to the real bridge a request that returns the values of the utilities
    extra = '''
import pandas as pd
def _values(request, send):
    built, _, _ = model.check(request['project'])
    data = pd.DataFrame(request['data'])
    send(json.dumps({'event': 'values', 'V': {j: (v.evaluate(data) * pd.Series(1.0, data.index)).tolist() for j, v in built.V.items()}}))
REQUESTS['values'] = _values
'''
    context.route('**/py/bridge.py', lambda route: route.fulfill(body=route.fetch().text() + extra))
    sent = []
    context.expose_function('recordRequest', sent.append)
    # Records what the page sends to Python
    context.add_init_script('''const post = Worker.prototype.postMessage;
      Worker.prototype.postMessage = function (text) { recordRequest(text); return post.call(this, text); };''')
    page = context.new_page()
    page.goto(base_url)
    wait_status(page, 'ready')
    write_example(page)
    model_status(page, 'valid')
    project = json.loads(sent[-1])['project']
    assert project == EXAMPLE

    rng = np.random.default_rng(3)
    data = {a['name']: [float(x) for x in rng.choice([float(x) for x in a['levels'].split(',')], 20)] for a in EXAMPLE['attributes']}
    values = page.evaluate('''request => new Promise(async (resolve, reject) => {
      const { Engine } = await import("/js/engine.js");
      const engine = new Engine(event => {
        if (event.event === "ready") return engine.send(request);
        engine.stop();
        event.event === "values" ? resolve(event.V) : reject(new Error(event.message));
      });
      engine.start();
    })''', {'type': 'values', 'project': project, 'data': data})
    frame = pd.DataFrame(data)
    for j, utility in model.check(EXAMPLE)[0].V.items():
        np.testing.assert_allclose(values[str(j)], utility.evaluate(frame) * np.ones(20), rtol=1e-14)


def test_problems_appear_in_their_field_and_language(page):
    load_example(page)
    expect(page.locator('.problem:not([hidden])')).to_have_count(0)

    field(page, 'attributes.1.name').fill('alt1 cost')
    field(page, 'attributes.2.levels').fill('10, x')
    field(page, 'parameters.3.prior').fill('0,1')
    model_status(page, 'incomplete')
    for code in ('en', 'es'):
        page.select_option('#language', code)
        texts = TEXTS[code]
        expect(field(page, 'attributes.1.name.problem')).to_have_text(texts['problem_name_invalid'])
        expect(field(page, 'attributes.2.levels.problem')).to_have_text(texts['problem_level_invalid'].replace('{text}', 'x'))
        expect(field(page, 'parameters.3.prior.problem')).to_have_text(texts['problem_number_invalid'])
        expect(page.locator('[id="utilities.problem"] span')).to_have_text(texts['problem_utility_invalid'].replace('{utility}', 'V1'))
        expect(page.locator('[id="utilities.problem"] small')).to_contain_text("Unknown name 'alt1_cost'")
        expect(field(page, 'attributes.1.name')).to_have_attribute('aria-invalid', 'true')
        # The conditions of the example also use the attribute that lost its name
        expect(page.locator('[id="conditions.problem"] small').first).to_contain_text('alt1_cost')
        expect(page.locator('.problem.wrong')).to_have_count(5)

    field(page, 'attributes.1.name').fill('alt1_cost')
    field(page, 'attributes.2.levels').fill('10, 20')
    field(page, 'parameters.3.prior').fill('-0.1')
    model_status(page, 'valid')
    expect(page.locator('.problem:not([hidden])')).to_have_count(0)


def test_what_was_understood_is_shown(page):
    expect(page.locator('#understood')).to_be_hidden()
    load_example(page)
    expect(page.locator('#understood dt')).to_have_text(['V1 =', 'V2 =', 'V3 ='])
    expect(page.locator('#understood dd').nth(2)).to_have_text('asc_none')
    write(page, '#utilities', 'V1 = b_cost*alt1_cost /\nV2 = b_cost*alt2_cost/2')
    expect(page.locator('#understood dd')).to_have_text(['(cannot be read)', 'b_cost * alt2_cost / 2'])
    expect(page.locator('[id="utilities.problem"]')).to_contain_text('V1 ends with “/”')


def test_unused_names_block_the_model(page):
    load_example(page)
    click(page, '#add-attributes')
    field(page, 'attributes.6.name').fill('extra')
    field(page, 'attributes.6.levels').fill('1, 2')
    model_status(page, 'incomplete')
    expect(field(page, 'attributes.6.name.problem')).to_contain_text('not used')
    show(page, '#attributes')
    page.locator('#attributes tr').nth(6).get_by_role('button').click()
    model_status(page, 'valid')


def test_removing_a_row_keeps_the_others(page):
    load_example(page)
    show(page, '#attributes')
    page.locator('#attributes tr').nth(0).get_by_role('button').click()
    names = page.eval_on_selector_all('#attributes input[id$=name]', 'inputs => inputs.map(i => i.value)')
    assert names == [a['name'] for a in EXAMPLE['attributes'][1:]]
    model_status(page, 'incomplete')


def test_names_are_inserted_at_the_cursor(page):
    load_example(page)
    write(page, '#utilities', 'V1 = *2')
    page.evaluate('document.getElementById("utilities").setSelectionRange(5, 5)')
    show(page, '#utilities')
    page.locator('#names-parameters').get_by_role('button', name='b_cost').click()
    expect(page.locator('#utilities')).to_have_value('V1 = b_cost*2')
    page.keyboard.type('1')
    expect(page.locator('#utilities')).to_have_value('V1 = b_cost1*2')


def test_asc_has_no_standard_deviation(page):
    load_example(page)
    expect(field(page, 'parameters.0.std')).to_be_disabled()
    field(page, 'parameters.0.asc').uncheck()
    expect(field(page, 'parameters.0.std')).to_be_enabled()


def test_typing_keeps_the_cursor_while_the_model_is_checked(page):
    load_example(page)
    box = field(page, 'attributes.0.name')
    box.evaluate('box => { box.focus(); box.setSelectionRange(99, 99); }')
    page.keyboard.type('_abc', delay=300)   # slower than the pause that starts a check
    expect(box).to_have_value('alt1_mode_abc')
    expect(box).to_be_focused()


def test_language_change_keeps_what_was_written(page):
    load_example(page)
    field(page, 'attributes.0.levels').fill('7, 8, 9')
    page.select_option('#language', 'es')
    expect(page.locator('#add-attributes')).to_have_text(TEXTS['es']['add_attribute'])
    expect(field(page, 'attributes.0.levels')).to_have_value('7, 8, 9')
    expect(page.locator('#utilities')).to_have_value(EXAMPLE['utilities'])


@pytest.mark.parametrize('accept', [True, False])
def test_example_asks_before_replacing(page, accept):
    field(page, 'attributes.0.name').fill('mine')
    page.on('dialog', lambda d: d.accept() if accept else d.dismiss())
    page.click('#example')
    expect(field(page, 'attributes.0.name')).to_have_value('alt1_mode' if accept else 'mine')


def test_html_is_shown_as_text(page):
    attack = '<img src=x onerror="window.attacked=1">'
    load_example(page)
    field(page, 'attributes.0.name').fill(attack)
    field(page, 'attributes.1.levels').fill(attack)
    write(page, '#utilities', f'V1 = {attack}\nV2 = 0')
    expect(field(page, 'attributes.1.levels.problem')).to_contain_text(attack)
    expect(page.locator('#names-attributes button').first).to_have_text(attack)
    expect(page.locator('[id="utilities.problem"] small')).to_contain_text('Cannot parse')
    assert page.locator('img').count() == 0
    assert page.evaluate('window.attacked') is None


def test_model_is_checked_after_stopping(page):
    load_example(page)
    field(page, 'design.iterations').fill('100000000')
    click(page, '#run')
    wait_status(page, 'running')
    field(page, 'attributes.0.levels').fill('1, 2')
    model_status(page, 'checking')   # Python is busy
    expect(page.locator('#model-status')).to_have_text(TEXTS['en']['model_waiting'])
    click(page, '#stop')
    wait_status(page, 'stopped')
    model_status(page, 'incomplete')   # there are three labels for two levels
    expect(field(page, 'attributes.0.labels.problem')).to_contain_text('one label per level')


def test_condition_problems_show_the_line(page):
    load_example(page)
    write(page, '#conditions', 'alt1_cost >= alt2_cost\n\nalt1_cots > 0')
    problem = field(page, 'conditions.problem')
    expect(problem.locator('span')).to_contain_text('line 3')
    expect(problem.locator('small')).to_contain_text("Did you mean 'alt1_cost'")
    write(page, '#conditions', 'alt1_cost > 100')
    expect(problem).to_have_text(TEXTS['en']['problem_conditions_impossible'])
    expect(page.locator('#run')).to_be_disabled()
    write(page, '#conditions', '')
    model_status(page, 'valid')


def test_warnings_do_not_block(page):
    load_example(page)
    field(page, 'design.situations').fill('20')
    problem = field(page, 'design.situations.problem')
    expect(problem).to_contain_text('alt1_mode')
    expect(problem).not_to_have_class('problem wrong')
    model_status(page, 'valid')
    expect(page.locator('#run')).to_be_enabled()


def test_options_of_each_criterion(page):
    load_example(page)
    draws, cost = field(page, 'design.draws'), field(page, 'design.cost')
    expect(draws).to_be_hidden()
    field(page, 'design.criterion').select_option('db')
    expect(draws).to_be_visible()
    expect(draws).to_have_value('200')
    expect(field(page, 'design.criterion.problem')).to_have_text(TEXTS['en']['problem_std_missing'])
    field(page, 'parameters.3.std').fill('0.05')
    model_status(page, 'valid')

    field(page, 'design.criterion').select_option('c')
    expect(draws).to_be_hidden()
    expect(cost.locator('option')).to_have_text(['', 'b_mode2', 'b_mode3', 'b_cost', 'b_time'])   # without the ASC
    expect(page.locator('#wtp-options label')).to_have_text(['b_mode2', 'b_mode3', 'b_time'])     # without the cost
    page.get_by_label('b_time', exact=True).uncheck()
    expect(field(page, 'design.wtp.problem')).to_have_text(TEXTS['en']['problem_required'])
    page.get_by_label('b_time', exact=True).check()
    model_status(page, 'valid')
    # A new name for the parameter keeps it chosen
    field(page, 'parameters.3.name').fill('b_price')
    expect(cost).to_have_value('b_price')


def test_iterations_suggested_for_each_algorithm(page):
    load_example(page)
    algorithm, iterations = field(page, 'design.algorithm'), field(page, 'design.iterations')
    algorithm.select_option('federov')
    expect(iterations).to_have_value('50')
    algorithm.select_option('rsc')
    expect(iterations).to_have_value('5000')
    iterations.fill('123')
    algorithm.select_option('federov')
    expect(iterations).to_have_value('123')   # written by the user
