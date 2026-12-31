"""Project files made to run code in the page or to block it."""

import json

import pytest
from playwright.sync_api import expect

from test_model import attribute, parameter, small

CODE = '<img src=x onerror="window.hacked=1"><script>window.hacked=1</script>'


def with_code():
    project = small()
    project['attributes'][0] |= {'title': CODE, 'labels': f'{CODE}, b, c'}
    project['alternatives'] = [CODE, CODE]
    return project


def with_many_utilities():
    return small() | {'utilities': '\n'.join(f'V{i} = b*a1' for i in range(1, 20_001))}


def with_many_errors():
    return small() | {'utilities': 'x\n' * 50_000}


def with_many_constants():
    project = small()
    project['parameters'] += [parameter(f'c{i}', asc=True) for i in range(500)]
    project['utilities'] = '\n'.join(['V1 = b*a1 + b*a2', *(f'V{i + 2} = c{i}' for i in range(500))])
    return project


def with_many_attributes():
    return small() | {'attributes': [attribute(f'a{i}') for i in range(2_000)]}


@pytest.mark.parametrize('build, status', [
    (with_code, 'valid'), (with_many_utilities, 'incomplete'), (with_many_errors, 'incomplete'),
    (with_many_constants, 'valid'), (with_many_attributes, 'incomplete')])
def test_page_survives(page, base_url, build, status):
    outside = []
    page.on('request', lambda r: outside.append(r.url) if not r.url.startswith((base_url, f'blob:{base_url}')) else None)
    text = json.dumps({'app': 'choicedesign', 'format': 1, 'project': build(), 'result': None})
    page.locator('#file').set_input_files({'name': 'project.json', 'mimeType': 'application/json', 'buffer': text.encode()})
    expect(page.locator('#model-status')).to_have_attribute('data-status', status, timeout=15_000)
    page.click('#example')   # the page still works
    expect(page.locator('[id="attributes.0.name"]')).to_have_value('alt1_mode', timeout=15_000)
    assert page.evaluate('window.hacked') is None
    assert outside == []
