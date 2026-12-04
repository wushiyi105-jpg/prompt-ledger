import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from prompt_ledger.adapters.db import Record
from prompt_ledger.app.model_tasks import export_result, fingerprint
from prompt_ledger.config import Settings
from prompt_ledger.domain.errors import Conflict, DomainError
from prompt_ledger.iface.web import create_app


def make_task(workspace, prompt, version, goal='评估版本并给出发布建议'):
    scope = workspace.service.default_scope(version)
    confirmation = workspace.tasks.preview(version['id'], goal, scope)
    task_id = workspace.store.confirm(confirmation['id'], fingerprint(workspace.store.config()))
    return scope, confirmation, task_id


def test_task_runs_two_evaluations_and_four_capabilities(workspace, prompt_version):
    prompt, version = prompt_version
    scope, confirmation, task_id = make_task(workspace, prompt, version, '判断这个版本能否发布')
    workspace.tasks.run(task_id)

    task = workspace.store.task(task_id)
    assert task['status'] == 'done'
    assert task['calls'] == 7
    assert task['result_id'] == 'result_' + task_id
    result = workspace.store.get(task['result_id'])
    assert result['kind'] == 'result'
    assert len(result['data']['evaluations']) == 2
    assert result['data']['reports']['judge']['items'][0]['refs']
    assert result['data']['evidence']
    text = export_result(result)
    assert text.count('- 状态：') == sum(len(report['items']) for report in result['data']['reports'].values())
    assert workspace.store.get('eval_' + task_id)['kind'] == 'evaluation'


def test_config_change_pauses_before_evaluation(workspace, prompt_version):
    prompt, version = prompt_version
    _, _, task_id = make_task(workspace, prompt, version)
    workspace.store.save_config({
        'base_url': 'http://127.0.0.1:9998/v1',
        'model': 'changed-model',
        'cipher': workspace.secrets.encrypt('sk-other'),
        'hint': '••••ther',
        'verified': False,
    })
    workspace.tasks.run(task_id)
    task = workspace.store.task(task_id)
    assert task['status'] == 'needs_confirmation'
    assert '配置变化' in task['error']
    assert task['calls'] == 0


def test_source_revision_change_marks_stale(workspace, prompt_version):
    prompt, version = prompt_version
    _, _, task_id = make_task(workspace, prompt, version)
    workspace.store.update(version['id'], version['revision'], {**version['data'], 'note': 'edited outside task'})
    workspace.tasks.run(task_id)
    task = workspace.store.task(task_id)
    assert task['status'] == 'stale'
    assert '来源版本变化' in task['error']
    assert task['calls'] == 0


def test_cancel_prevents_late_result(workspace, prompt_version):
    prompt, version = prompt_version
    _, _, task_id = make_task(workspace, prompt, version)
    workspace.store.cancel(task_id)
    workspace.tasks.run(task_id)
    task = workspace.store.task(task_id)
    assert task['status'] == 'cancelled'
    assert task['cancelled'] is True


def test_budget_and_lease_are_bounded(workspace, prompt_version):
    prompt, version = prompt_version
    _, _, task_id = make_task(workspace, prompt, version)
    assert workspace.store.acquire(task_id, 'owner-1') is True
    for _ in range(8):
        assert workspace.store.reserve(task_id, 'owner-1', 8) is True
    assert workspace.store.reserve(task_id, 'owner-1', 8) is False


def test_confirmation_rejects_changed_config(workspace, prompt_version):
    prompt, version = prompt_version
    scope = workspace.service.default_scope(version)
    confirmation = workspace.tasks.preview(version['id'], '判断', scope)
    old = workspace.store.config()
    workspace.store.save_config({**old, 'model': 'changed'})
    with pytest.raises(Conflict):
        workspace.store.confirm(confirmation['id'], fingerprint(workspace.store.config()))


def test_publish_and_rollback_keep_versions(workspace, prompt_version):
    prompt, version = prompt_version
    old_template = version['data']['template']
    prompt = workspace.store.get(prompt['id'])
    new = workspace.service.new_version(prompt['id'], prompt['revision'], old_template + '\nBe concise.',
                                        version['data']['cases'], None, 'Concise revision')
    assert workspace.service.version(version['id'])['data']['template'] == old_template
    prompt = workspace.store.get(prompt['id'])
    workspace.service.publish(prompt['id'], new['id'], prompt['revision'], 'release v2')
    prompt = workspace.store.get(prompt['id'])
    assert prompt['data']['active_version_id'] == new['id']
    workspace.service.publish(prompt['id'], version['id'], prompt['revision'], 'rollback v1')
    assert workspace.store.get(prompt['id'])['data']['active_version_id'] == version['id']


def test_concurrent_new_version_allocates_one_number(workspace, prompt_version):
    prompt, version = prompt_version
    barrier = threading.Barrier(2)

    def make_version(note):
        barrier.wait()
        try:
            return workspace.service.new_version(
                prompt['id'], prompt['revision'], version['data']['template'],
                version['data']['cases'], None, note,
            )
        except Conflict as exc:
            return exc

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(make_version, ['first', 'second']))
    successes = [item for item in results if isinstance(item, dict)]
    failures = [item for item in results if isinstance(item, Conflict)]
    assert len(successes) == 1
    assert len(failures) == 1
    versions = workspace.service.versions(prompt['id'])
    numbers = [item['data']['number'] for item in versions]
    assert len(versions) == 2
    assert len(numbers) == len(set(numbers))


def test_new_version_failure_rolls_back_prompt_revision(workspace, prompt_version):
    prompt, version = prompt_version
    before = workspace.store.get(prompt['id'])
    before_versions = workspace.service.versions(prompt['id'])

    def fail_version_insert(mapper, connection, target):
        if target.kind == 'prompt_version':
            raise RuntimeError('prompt version insert failed')

    event.listen(Record, 'before_insert', fail_version_insert)
    try:
        with pytest.raises(RuntimeError):
            workspace.service.new_version(
                prompt['id'], prompt['revision'], version['data']['template'] + '\nbroken',
                version['data']['cases'], None, 'must rollback',
            )
    finally:
        event.remove(Record, 'before_insert', fail_version_insert)

    after = workspace.store.get(prompt['id'])
    assert after['revision'] == before['revision']
    assert after['data'] == before['data']
    assert len(workspace.service.versions(prompt['id'])) == len(before_versions)


def test_publish_failure_rolls_back_pointer_and_release(workspace, prompt_version):
    prompt, version = prompt_version
    new = workspace.service.new_version(
        prompt['id'], workspace.store.get(prompt['id'])['revision'],
        version['data']['template'] + '\nCandidate', version['data']['cases'], None, 'candidate',
    )
    prompt = workspace.store.get(prompt['id'])
    before_active = prompt['data']['active_version_id']
    before_revision = prompt['revision']
    before_releases = [item for item in workspace.store.list('release')
                       if item['data'].get('prompt_id') == prompt['id']]

    def fail_release_insert(mapper, connection, target):
        if target.kind == 'release':
            raise RuntimeError('release audit insert failed')

    event.listen(Record, 'before_insert', fail_release_insert)
    try:
        with pytest.raises(RuntimeError):
            workspace.service.publish(prompt['id'], new['id'], prompt['revision'], 'must rollback')
    finally:
        event.remove(Record, 'before_insert', fail_release_insert)

    after = workspace.store.get(prompt['id'])
    assert after['data']['active_version_id'] == before_active
    assert after['revision'] == before_revision
    assert len([item for item in workspace.store.list('release')
                if item['data'].get('prompt_id') == prompt['id']]) == len(before_releases)


def test_result_edit_keeps_refs_and_rejects_missing_keys(tmp_path):
    app = create_app(settings=Settings(tmp_path, ''))
    store = app.state.workspace.store
    result = {
        'title': 'prompt report', 'task_id': 'task-x', 'subject_id': 'ver-x', 'subject_revision': 1,
        'reports': {k: {'summary': '', 'items': [], 'unknowns': []} for k in ('judge', 'explain', 'generate')},
        'evidence': {'template': {'id': 'template', 'label': 'template', 'text': 'hello'}},
        'observations': [], 'evaluations': [],
    }
    result['reports']['generate']['items'] = [{
        'title': 'old', 'body': 'body', 'refs': ['template'], 'unverified': ['missing'], 'status': 'review',
    }]
    record = store.create('result', 'prompt report', result)
    with TestClient(app) as client:
        assert client.get('/app/results/' + record['id']).status_code == 200
        saved = client.post('/app/results/' + record['id'] + '/save', data={
            'revision': record['revision'], 'summary': 'new summary', 'item_key': '0',
            'item_title': 'new title', 'item_body': 'new body',
        })
        assert saved.status_code == 200
        updated = store.get(record['id'])
        assert updated['data']['reports']['generate']['items'][0]['refs'] == ['template']
        assert updated['data']['reports']['generate']['items'][0]['unverified'] == ['missing']
        assert client.get('/app/results/' + record['id'] + '/export').status_code == 200
        assert client.get('/app/results/' + record['id'] + '/export?format=json').status_code == 200
        bad = client.post('/app/results/' + record['id'] + '/save', data={
            'revision': updated['revision'], 'summary': 'x', 'item_title': 'x', 'item_body': 'x',
        })
        assert bad.status_code == 409
        assert store.get(record['id'])['revision'] == 2


def test_confirmation_get_page_is_readable(workspace, prompt_version):
    prompt, version = prompt_version
    scope = workspace.service.default_scope(version)
    confirmation = workspace.tasks.preview(version['id'], '判断', scope)
    app = create_app(settings=workspace.settings, model=workspace.model)
    with TestClient(app) as client:
        response = client.get('/app/assistant/confirm/' + confirmation['id'])
        assert response.status_code == 200
        assert '确认' in response.text


def test_preview_rejects_too_many_evaluation_cases(workspace, prompt_version):
    prompt, version = prompt_version
    cases = version['data']['cases'] + [{'id': 'third', 'name': 'Third', 'variables': {'audience': 'x'},
                                          'input': 'third', 'checks': []}]
    workspace.store.update(version['id'], version['revision'], {**version['data'], 'cases': cases})
    version = workspace.store.get(version['id'])
    scope = ['template'] + ['case-' + c['id'] for c in cases]
    with pytest.raises(DomainError, match='最多实际评测2条'):
        workspace.tasks.preview(version['id'], 'judge', scope)
