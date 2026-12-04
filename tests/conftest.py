import pytest

from prompt_ledger.adapters.model import MockModel
from prompt_ledger.app.model_tasks import fingerprint
from prompt_ledger.app.service import Service
from prompt_ledger.config import Settings
from prompt_ledger.iface.shared import Workspace


@pytest.fixture
def workspace(tmp_path):
    ctx = Workspace(Settings(tmp_path, ''), Service, MockModel())
    ctx.store.save_config({
        'base_url': 'http://127.0.0.1:8766/v1',
        'model': 'mock-model',
        'cipher': ctx.secrets.encrypt('sk-test'),
        'hint': '••••test',
        'verified': False,
    })
    return ctx


@pytest.fixture
def prompt_version(workspace):
    prompt = workspace.service.seed()
    version = workspace.service.version(prompt['data']['active_version_id'])
    return prompt, version


def make_task(workspace, prompt, version, goal='评估版本并给出发布建议'):
    scope = workspace.service.default_scope(version)
    confirmation = workspace.tasks.preview(version['id'], goal, scope)
    task_id = workspace.store.confirm(confirmation['id'], fingerprint(workspace.store.config()))
    return scope, confirmation, task_id
