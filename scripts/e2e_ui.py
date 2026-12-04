"""Real browser E2E for Prompt Ledger against the production HttpModel path."""
import json
import os
import sqlite3
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get('PROMPT_LEDGER_BASE', 'http://127.0.0.1:8044').rstrip('/')
DB = Path(os.environ.get('PROMPT_LEDGER_DB', ROOT / 'artifacts' / 'prompt-ledger.db'))
REQUESTS = Path(os.environ.get('MOCK_REQUESTS', ROOT / 'artifacts' / 'mock-requests.jsonl'))
ARTIFACTS = Path(os.environ.get('PROMPT_LEDGER_ARTIFACTS', ROOT / 'artifacts')).resolve()

CASES = [
    {'id': 'billing', 'name': 'Duplicate charge', 'variables': {'input': 'I was charged twice. Please help.'},
     'input': 'I was charged twice. Please help.',
     'checks': [{'kind': 'json_keys', 'value': ['category', 'reply']}, {'kind': 'contains', 'value': 'billing'}]},
    {'id': 'delivery', 'name': 'Parcel delay', 'variables': {'input': 'My parcel has not arrived.'},
     'input': 'My parcel has not arrived.',
     'checks': [{'kind': 'json_keys', 'value': ['category', 'reply']}, {'kind': 'contains', 'value': 'delivery'}]},
]
SCHEMA = {'type': 'object', 'required': ['category', 'reply'],
          'properties': {'category': {'type': 'string'}, 'reply': {'type': 'string'}}}
TEMPLATE = 'You are a support agent. Reply with JSON containing category and reply. Input: {{ input }}'


def calls():
    import urllib.request
    with urllib.request.urlopen(BASE.replace(':8044', ':8766') + '/health', timeout=10) as response:
        return json.load(response)['calls']


def record(key):
    with sqlite3.connect(DB) as conn:
        row = conn.execute('select data from records where id=?', (key,)).fetchone()
    return json.loads(row[0]) if row else None


def task_row(key):
    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute('select * from tasks where id=?', (key,)).fetchone()
    return dict(row) if row else None


def request_log():
    return [json.loads(line) for line in REQUESTS.read_text(encoding='utf-8').splitlines() if line.strip()]


def main():
    ARTIFACTS.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={'width': 1280, 'height': 900}, accept_downloads=True)
        page = context.new_page()
        baseline = calls()
        page.goto(BASE + '/app/settings/ai', wait_until='networkidle')
        page.fill('input[name=base_url]', 'http://127.0.0.1:8766/v1')
        page.fill('input[name=model]', 'mock-model')
        page.fill('input[name=api_key]', 'sk-e2e-prompt')
        page.click('button:has-text("加密保存")')
        page.wait_for_load_state('networkidle')
        assert calls() == baseline, 'saving model settings must not call the model'

        page.goto(BASE + '/app/prompts/new', wait_until='networkidle')
        page.fill('input[name=name]', 'E2E Support Reply')
        page.fill('textarea[name=template]', TEMPLATE)
        page.fill('textarea[name=cases]', json.dumps(CASES, ensure_ascii=False))
        page.fill('textarea[name=output_schema]', json.dumps(SCHEMA, ensure_ascii=False))
        page.click('button:has-text("创建第一版")')
        page.wait_for_load_state('networkidle')
        prompt_id = page.url.rstrip('/').split('/')[-1]
        assert prompt_id.startswith('prompt_')
        prompt = record(prompt_id)
        v1 = prompt['active_version_id']

        page.goto(BASE + f'/app/prompts/{prompt_id}/versions/new', wait_until='networkidle')
        page.fill('input[name=note]', 'E2E calm tone revision')
        page.fill('textarea[name=template]', TEMPLATE + ' Keep a calm, specific tone.')
        page.click('button:has-text("保存新版本")')
        page.wait_for_load_state('networkidle')
        v2 = parse_qs(urlparse(page.url).query)['version'][0]
        assert v2 != v1

        page.fill('input[name=reason]', 'E2E publish candidate')
        page.click('button:has-text("发布 v")')
        page.wait_for_load_state('networkidle')
        assert record(prompt_id)['active_version_id'] == v2

        page.goto(BASE + f'/app/prompts/{prompt_id}?version={v1}', wait_until='networkidle')
        page.fill('input[name=reason]', 'E2E rollback to previous release')
        page.click('button:has-text("发布 v")')
        page.wait_for_load_state('networkidle')
        assert record(prompt_id)['active_version_id'] == v1

        page.goto(BASE + f'/app/versions/{v2}/evaluate', wait_until='networkidle')
        outputs = page.locator('textarea[name=output]')
        assert outputs.count() == 2
        outputs.nth(0).fill('{"category":"billing","reply":"We will check the duplicate charge."}')
        outputs.nth(1).fill('{"category":"delivery","reply":"We will trace the parcel."}')
        page.click('button:has-text("保存检查结果")')
        page.wait_for_load_state('networkidle')
        evaluation_id = page.url.rstrip('/').split('/')[-1]
        assert evaluation_id.startswith('evaluation_')
        assert page.content().count('PASS') == 2

        page.goto(BASE + f'/app/assistant?subject_id={v2}', wait_until='networkidle')
        page.fill('textarea[name=goal]', '评估这个版本能否发布，并给出修订建议')
        assert page.locator('input[name=scope]:checked').count() > 0
        page.click('button:has-text("预览将发送的内容")')
        page.wait_for_load_state('networkidle')
        confirmation_id = page.get_attribute('form[action^="/app/assistant/confirm/"]', 'action').rstrip('/').split('/')[-1]
        assert confirmation_id.startswith('confirmation_')
        page.check('input[name=confirm_send]')
        page.click('button:has-text("确认并创建/恢复任务")')
        page.wait_for_load_state('networkidle')
        task_id = page.url.rstrip('/').split('/')[-1]
        assert task_id.startswith('task_')

        page.wait_for_selector('a[href^="/app/results/"]', timeout=90000)
        result_href = page.get_attribute('a[href^="/app/results/"]', 'href')
        result_id = result_href.rstrip('/').split('/')[-1]
        page.goto(BASE + result_href, wait_until='networkidle')
        content = page.content()
        assert '实际评测输出与确定性检查' in content
        assert 'billing' in content and 'delivery' in content

        page.fill('textarea[name=summary]', 'E2E 编辑后的摘要')
        page.fill('textarea[name=item_body]', 'E2E 编辑后的正文：先核对低分用例，再决定发布。')
        page.click('button:has-text("保存新修订")')
        page.wait_for_load_state('networkidle')
        page.reload(wait_until='networkidle')
        assert 'E2E 编辑后的正文' in page.content()

        with page.expect_download() as download_info:
            page.click(f'a[href="/app/results/{result_id}/export"]')
        download = download_info.value
        markdown = Path(download.path()).read_text(encoding='utf-8')
        assert '- 状态：needs_review' in markdown
        assert 'E2E 编辑后的正文' in markdown

        response = page.request.get(BASE + f'/app/results/{result_id}/export?format=json')
        assert response.ok
        exported = response.json()
        assert exported['data']['reports']['generate']['items'][0]['status'] == 'needs_review'
        assert exported['data']['reports']['generate']['items'][0]['body'].startswith('E2E 编辑后的正文')

        task = task_row(task_id)
        confirmation = record(confirmation_id)
        assert task['status'] == 'done'
        assert confirmation['used'] is True
        assert confirmation['subject_id'] == v2
        scope = task['scope'] if isinstance(task['scope'], list) else json.loads(task['scope'])
        entries = [item for item in request_log() if item['headers'].get('x-prompt-ledger-task') == task_id]
        assert entries, 'no model request bound to the confirmed task'
        assert all(item['headers'].get('x-prompt-ledger-subject') == v2 for item in entries)
        assert all(item['headers'].get('x-prompt-ledger-scope') == ','.join(scope) for item in entries)
        if os.environ.get('GITHUB_SHA'):
            assert all(item['headers'].get('x-github-sha') == os.environ['GITHUB_SHA'] for item in entries)

        summary = {'prompt_id': prompt_id, 'v1': v1, 'v2': v2, 'evaluation_id': evaluation_id,
                   'confirmation_id': confirmation_id, 'task_id': task_id, 'result_id': result_id,
                   'task_status': task['status'], 'model_calls': len(entries),
                   'active_after_rollback': record(prompt_id)['active_version_id'],
                   'github_sha': os.environ.get('GITHUB_SHA', ''),
                   'download': {'status': 'needs_review', 'edited': True, 'lines': len(markdown.splitlines())}}
        (ARTIFACTS / 'e2e-flow.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(summary, ensure_ascii=False))
        context.close()
        browser.close()


if __name__ == '__main__':
    main()
