import json
import os
import shutil
from pathlib import Path

from prompt_ledger.app.model_tasks import fingerprint
from prompt_ledger.app.service import Service
from prompt_ledger.config import Settings
from prompt_ledger.domain.prompts import SEED_SCHEMA, SEED_TEMPLATE, seed_cases
from prompt_ledger.iface.shared import Workspace

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = Path(os.environ.get('PROMPT_LEDGER_ARTIFACTS', ROOT / 'artifacts')).resolve()


def main():
    ARTIFACTS.mkdir(exist_ok=True)
    for name in ('prompt-ledger.db', 'master.key'):
        path = ARTIFACTS / name
        if path.exists():
            path.unlink()
    shutil.rmtree(ARTIFACTS / 'ui', ignore_errors=True)
    ctx = Workspace(Settings(ARTIFACTS, ''), Service)
    ctx.store.save_config({
        'base_url': 'http://127.0.0.1:8766/v1',
        'model': 'mock-model',
        'cipher': ctx.secrets.encrypt('sk-mock'),
        'hint': '••••mock',
        'verified': False,
    })
    prompt = ctx.service.seed()
    v1 = ctx.service.version(prompt['data']['active_version_id'])
    manual = ctx.service.manual_evaluation(v1['id'], {
        'billing': '{"category":"billing","reply":"We will check the duplicate charge."}',
        'delivery': '{"category":"delivery","reply":"We will trace the parcel."}',
    })
    prompt = ctx.store.get(prompt['id'])
    v2 = ctx.service.new_version(prompt['id'], prompt['revision'], SEED_TEMPLATE + ' Use a calm, specific tone.',
                                 seed_cases(), SEED_SCHEMA, 'Add calm tone and explicit next step')
    prompt = ctx.store.get(prompt['id'])
    ctx.service.publish(prompt['id'], v2['id'], prompt['revision'], 'Candidate for the next support release')
    scope = ctx.service.default_scope(v2)
    confirmation = ctx.tasks.preview(v2['id'], '评估这个版本能否发布，并给出修订建议', scope)
    task_id = ctx.store.confirm(confirmation['id'], fingerprint(ctx.store.config()))
    ctx.tasks.run(task_id)
    task = ctx.store.task(task_id)
    result = ctx.store.get(task['result_id'])
    pending = ctx.tasks.preview(v1['id'], '回滚前复核 v1 的内容与评测证据', ctx.service.default_scope(v1))
    evidence_id = next(iter(result['data']['evidence']))
    demo = {
        'prompt_id': prompt['id'], 'version_id': v2['id'], 'old_version_id': v1['id'],
        'manual_evaluation_id': manual['id'], 'task_id': task_id, 'result_id': result['id'],
        'confirmation_id': pending['id'], 'evidence_id': evidence_id,
    }
    (ARTIFACTS / 'demo.json').write_text(json.dumps(demo, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'demo': demo, 'task_status': task['status'], 'calls': task['calls'],
                      'result_revision': result['revision'], 'events': len(result['data']['evaluations'])},
                     ensure_ascii=False))


if __name__ == '__main__':
    main()
