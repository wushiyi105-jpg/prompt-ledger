import difflib
import hashlib
import json
import re

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from prompt_ledger.domain.errors import DomainError


def variables(template):
    if not template.strip() or len(template) > 30000:
        raise DomainError('提示词模板需为1—30000字符')
    names = sorted(set(re.findall(r'\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}', template)))
    remainder = re.sub(r'\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}', '', template)
    if '{{' in remainder or '}}' in remainder:
        raise DomainError('只支持 {{ variable }} 占位符，不执行模板表达式')
    return names


def render(template, values):
    names = variables(template)
    if not isinstance(values, dict) or any(name not in values for name in names):
        raise DomainError('缺少模板所需变量：' + ', '.join(name for name in names if not isinstance(values, dict) or name not in values))
    return re.sub(r'\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}', lambda m: str(values[m.group(1)]), template)


def validate_cases(cases, template):
    if not isinstance(cases, list) or not 1 <= len(cases) <= 40:
        raise DomainError('用例集需包含1—40条用例')
    used = set()
    clean = []
    for i, raw in enumerate(cases):
        if not isinstance(raw, dict):
            raise DomainError('用例必须是对象')
        key = str(raw.get('id', f'case-{i+1}'))
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,60}', key) or key in used:
            raise DomainError('用例id需唯一，限英文字母/数字/下划线/短横线')
        used.add(key)
        values = raw.get('variables', {})
        render(template, values)
        text = str(raw.get('input', ''))
        if len(text) > 10000:
            raise DomainError('单条输入最长10000字符')
        checks = raw.get('checks', [])
        if not isinstance(checks, list) or len(checks) > 20:
            raise DomainError('checks需为最多20项的数组')
        for check in checks:
            if not isinstance(check, dict) or check.get('kind') not in ('contains', 'not_contains', 'starts_with', 'json_keys'):
                raise DomainError('检查类型仅支持contains/not_contains/starts_with/json_keys')
            if check['kind'] == 'json_keys' and not isinstance(check.get('value'), list):
                raise DomainError('json_keys检查的value需为字段名数组')
        clean.append({'id': key, 'name': str(raw.get('name', key))[:160], 'variables': values,
                      'input': text, 'checks': checks})
    return clean


def prepare_version(template, cases, schema=None):
    names = variables(template)
    cases = validate_cases(cases, template)
    if schema is not None:
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as exc:
            raise DomainError('输出JSON Schema无效：' + exc.message) from exc
    return {'template': template, 'variables': names, 'cases': cases, 'output_schema': schema,
            'template_sha256': hashlib.sha256(template.encode()).hexdigest()}


def score_output(case, output, schema=None):
    rows = []
    parsed = None
    try:
        parsed = json.loads(output)
    except (ValueError, TypeError):
        pass
    for check in case['checks']:
        value = check.get('value', '')
        kind = check['kind']
        if kind == 'contains':
            passed = str(value).casefold() in output.casefold()
        elif kind == 'not_contains':
            passed = str(value).casefold() not in output.casefold()
        elif kind == 'starts_with':
            passed = output.startswith(str(value))
        else:
            passed = isinstance(parsed, dict) and all(key in parsed for key in value)
        rows.append({'kind': kind, 'expected': value, 'passed': passed})
    if schema is not None:
        errors = list(Draft202012Validator(schema).iter_errors(parsed)) if parsed is not None else ['not JSON']
        rows.append({'kind': 'output_schema', 'passed': not errors,
                     'errors': [getattr(e, 'message', str(e)) for e in errors][:10]})
    return {'case_id': case['id'], 'case_name': case['name'], 'output': output,
            'checks': rows, 'passed': bool(rows) and all(r['passed'] for r in rows),
            'score': round(sum(r['passed'] for r in rows) / len(rows), 3) if rows else None,
            'boundary': '仅验证配置的确定性检查，不代表语义质量全面达标'}


def diff_versions(left, right):
    return '\n'.join(difflib.unified_diff(left.splitlines(), right.splitlines(), fromfile='before', tofile='after', lineterm=''))


def seed_cases():
    return [
        {'id':'billing','name':'Billing request','variables':{'audience':'support agent'},
         'input':'I was charged twice. Please help.', 'checks':[{'kind':'json_keys','value':['category','reply']},{'kind':'contains','value':'billing'}]},
        {'id':'delivery','name':'Delivery request','variables':{'audience':'support agent'},
         'input':'My parcel has not arrived.', 'checks':[{'kind':'json_keys','value':['category','reply']},{'kind':'contains','value':'delivery'}]}
    ]


SEED_TEMPLATE = 'You are a {{ audience }}. Classify the request and write a concise reply. Return JSON with category and reply. Never invent a refund or delivery promise.'
SEED_SCHEMA = {'type':'object','properties':{'category':{'type':'string'},'reply':{'type':'string'}},'required':['category','reply']}
