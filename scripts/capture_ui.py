import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / 'artifacts'
BASE = os.environ.get('PROMPT_LEDGER_BASE', 'http://127.0.0.1:8044').rstrip('/')
WIDTHS = [1280, 768, 390, 360]


def main():
    demo = json.loads((ARTIFACTS / 'demo.json').read_text(encoding='utf-8'))
    prompt_id = demo['prompt_id']
    version_id = demo['version_id']
    old_version_id = demo['old_version_id']
    task_id = demo['task_id']
    result_id = demo['result_id']
    evidence_id = demo['evidence_id']
    pages = [
        ('landing', '/'),
        ('dashboard', '/app'),
        ('prompts', '/app/prompts'),
        ('new-prompt', '/app/prompts/new'),
        ('prompt', f'/app/prompts/{prompt_id}?version={version_id}'),
        ('prompt-old', f'/app/prompts/{prompt_id}?version={old_version_id}'),
        ('version-editor', f'/app/prompts/{prompt_id}/versions/new'),
        ('evaluate', f'/app/versions/{version_id}/evaluate'),
        ('evaluations', '/app/evaluations'),
        ('evaluation', f'/app/evaluations/{demo["manual_evaluation_id"]}'),
        ('assistant', f'/app/assistant?subject_id={version_id}'),
        ('confirmation', f'/app/assistant/confirm/{demo["confirmation_id"]}'),
        ('tasks', '/app/tasks'),
        ('task', f'/app/tasks/{task_id}'),
        ('results', '/app/results'),
        ('result', f'/app/results/{result_id}'),
        ('evidence', f'/app/results/{result_id}/evidence/{evidence_id}'),
        ('ai-settings', '/app/settings/ai'),
        ('settings', '/app/settings'),
        ('profile', '/app/me'),
        ('help', '/help'),
    ]
    out = ARTIFACTS / 'ui'
    out.mkdir(parents=True, exist_ok=True)
    flow = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in WIDTHS:
            context = browser.new_context(viewport={'width': width, 'height': 900}, device_scale_factor=1)
            page = context.new_page()
            for name, path in pages:
                errors = []

                def handler(exc):
                    errors.append(str(exc))

                page.on('pageerror', handler)
                response = page.goto(BASE + path, wait_until='networkidle', timeout=30000)
                status = response.status if response else 0
                title = page.title()
                overflow = page.evaluate('document.documentElement.scrollWidth > window.innerWidth + 2')
                page.screenshot(path=str(out / f'{name}-{width}.png'), full_page=True)
                flow.append({'name': name, 'width': width, 'path': path, 'status': status,
                             'title': title, 'overflow': overflow, 'pageerrors': errors})
                page.remove_listener('pageerror', handler)
            context.close()
        browser.close()
    (ARTIFACTS / 'ui-flow.json').write_text(json.dumps(flow, ensure_ascii=False, indent=2), encoding='utf-8')
    bad = [item for item in flow if item['status'] >= 400 or item['overflow'] or item['pageerrors']]
    print(f'captured {len(flow)} pages in {out}')
    if bad:
        print(json.dumps(bad, ensure_ascii=False, indent=2))
        raise SystemExit(1)


if __name__ == '__main__':
    main()
