import pytest

from prompt_ledger.domain.errors import DomainError
from prompt_ledger.domain.prompts import (
    SEED_SCHEMA, SEED_TEMPLATE, diff_versions, prepare_version, render, score_output, seed_cases, validate_cases, variables,
)


def test_variables_and_render_are_explicit_and_strict():
    assert variables('Hello {{ audience }} / {{audience}}') == ['audience']
    assert render('Hi {{ name }}', {'name': 'Ada'}) == 'Hi Ada'
    with pytest.raises(DomainError, match='未闭合|只支持'):
        variables('Hello {{ name ')
    with pytest.raises(DomainError, match='缺少模板所需变量'):
        render('Hi {{ name }}', {})
    with pytest.raises(DomainError, match='缺少模板所需变量'):
        render('Hi {{ name }}', [])


def test_validate_cases_rejects_duplicates_and_bad_checks():
    with pytest.raises(DomainError, match='用例id需唯一'):
        validate_cases([{'id': 'a', 'variables': {'x': 1}}, {'id': 'a', 'variables': {'x': 1}}], '{{ x }}')
    with pytest.raises(DomainError, match='检查类型'):
        validate_cases([{'id': 'a', 'variables': {'x': 1}, 'checks': [{'kind': 'regex'}]}], '{{ x }}')
    with pytest.raises(DomainError, match='json_keys'):
        validate_cases([{'id': 'a', 'variables': {'x': 1}, 'checks': [{'kind': 'json_keys', 'value': 'x'}]}], '{{ x }}')
    with pytest.raises(DomainError, match='缺少模板所需变量'):
        validate_cases([{'id': 'a'}], '{{ missing }}')


def test_prepare_version_checks_schema_and_is_immutable_input():
    prepared = prepare_version(SEED_TEMPLATE, seed_cases(), SEED_SCHEMA)
    assert prepared['variables'] == ['audience']
    assert prepared['template_sha256']
    with pytest.raises(DomainError, match='输出JSON Schema无效'):
        prepare_version(SEED_TEMPLATE, seed_cases(), {'type': 'not-a-type'})


def test_score_output_checks_text_json_keys_and_schema():
    case = {'id': 'billing', 'name': 'Billing', 'checks': [
        {'kind': 'contains', 'value': 'billing'},
        {'kind': 'json_keys', 'value': ['category', 'reply']},
    ]}
    ok = score_output(case, '{"category":"billing","reply":"ok"}')
    assert ok['passed'] is True
    assert ok['score'] == 1.0
    bad = score_output(case, 'not json')
    assert bad['passed'] is False
    schema = {'type': 'object', 'required': ['category']}
    invalid = score_output({'id': 'x', 'name': 'X', 'checks': []}, '{"category":"billing"}', schema)
    assert invalid['checks'][0]['kind'] == 'output_schema'
    assert invalid['passed'] is True


def test_diff_versions_is_readable():
    result = diff_versions('one\ntwo', 'one\nthree')
    assert '-two' in result
    assert '+three' in result
