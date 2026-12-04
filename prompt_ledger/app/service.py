import json

from prompt_ledger.domain.errors import DomainError
from prompt_ledger.domain.prompts import SEED_SCHEMA, SEED_TEMPLATE, diff_versions, prepare_version, render, score_output, seed_cases
from prompt_ledger.ports.contracts import Storage


class Service:
    subject_kind = 'prompt_version'
    navigation = [('/app','版本台'),('/app/prompts','提示词库'),('/app/prompts/new','新建'),('/app/evaluations','评测记录')]
    assistant_title = '评测并改进这个提示词版本'
    default_goal = '用所选用例实际运行当前提示词，判断失败与改进方向，解释依据，生成修订模板和发布检查。'
    instruction = 'Review actual rendered prompt versions, case inputs, model outputs and deterministic scores. Judge release risks, explain the failed checks, generate a concrete revised prompt template plus release notes. Distinguish recorded checks from unverified semantic quality.'
    help_text = '创建提示词和用例，每次编辑保存不可变版本；发布/回滚只切换发布指针。无模型可核对变量、提供输出做确定性评分；BYOK评测会真实请求你的模型，每任务最多2条用例。'
    tools = [{'name':'inspect_version','description':'读取当前模板、变量与已选用例'},
             {'name':'read_evaluations','description':'读取本次实际模型输出和检查结果'},
             {'name':'read_version_diff','description':'对比前一版本模板，必须确认两个模板'}]

    def __init__(self, store: Storage):
        self.store = store

    def subjects(self):
        return self.store.list('prompt_version')

    def create(self, name, template, cases, schema=None):
        data = prepare_version(template, cases, schema)
        if not name.strip():
            raise DomainError('填写提示词名称')
        prompt = self.store.create('prompt', name.strip(), {'version_ids': [], 'active_version_id': ''})
        version = self.store.create('prompt_version', name.strip() + ' · v1',
                       {**data, 'prompt_id': prompt['id'], 'number': 1, 'previous_id': '', 'note': 'Initial version'})
        self.store.update(prompt['id'], 1, {'version_ids': [version['id']], 'active_version_id': version['id']})
        return self.store.get(prompt['id'])

    def seed(self):
        return self.create('Support reply contract', SEED_TEMPLATE, seed_cases(), SEED_SCHEMA)

    def version(self, key):
        v = self.store.get(key)
        if not v or v['kind'] != 'prompt_version':
            raise DomainError('提示词版本不存在')
        return v

    def prompt(self, key):
        p = self.store.get(key)
        if not p or p['kind'] != 'prompt':
            raise DomainError('提示词不存在')
        return p

    def versions(self, prompt_id):
        return sorted([v for v in self.subjects() if v['data']['prompt_id'] == prompt_id],
                      key=lambda v: (v['data']['number'], v['created']), reverse=True)

    def new_version(self, prompt_id, expected_revision, template, cases, schema, note):
        prompt = self.prompt(prompt_id)
        if prompt['revision'] != expected_revision:
            raise DomainError('提示词目录版本变化，请刷新后保存；没有覆盖已有版本')
        data = prepare_version(template, cases, schema)
        number = max(v['data']['number'] for v in self.versions(prompt_id)) + 1
        v = self.store.create('prompt_version', prompt['title'] + ' · v' + str(number),
                             {**data, 'prompt_id': prompt_id, 'number': number,
                              'previous_id': prompt['data']['active_version_id'], 'note': note[:1000]})
        self.store.update(prompt_id, expected_revision,
                          {**prompt['data'], 'version_ids': [*prompt['data']['version_ids'], v['id']]})
        return v

    def publish(self, prompt_id, version_id, revision, reason):
        prompt = self.prompt(prompt_id)
        v = self.version(version_id)
        if v['data']['prompt_id'] != prompt_id:
            raise DomainError('不能发布其他提示词的版本')
        old = prompt['data']['active_version_id']
        self.store.update(prompt_id, revision, {**prompt['data'], 'active_version_id': version_id})
        return self.store.create('release', prompt['title'], {'prompt_id': prompt_id, 'from': old,
                                 'to': version_id, 'reason': reason[:1000]})

    def catalog(self, subject):
        d = subject['data']
        rows = [{'id':'template','label':'当前模板 v' + str(d['number']), 'text':d['template'], 'source':d['template_sha256']}]
        rows += [{'id':'case-' + c['id'], 'label':c['name'], 'text':json.dumps(c, ensure_ascii=False, indent=2),
                  'source':subject['id']} for c in d['cases']]
        if d.get('previous_id'):
            prev = self.version(d['previous_id'])
            rows.append({'id':'previous-template','label':'前一发布模板', 'text':prev['data']['template'],
                         'source':prev['data']['template_sha256']})
        return rows

    def default_scope(self, subject):
        ids = ['template'] + ['case-' + c['id'] for c in subject['data']['cases'][:2]]
        if subject['data'].get('previous_id'):
            ids.append('previous-template')
        return ids

    def evaluation_requests(self, subject, scope):
        cases = [c for c in subject['data']['cases'] if 'case-' + c['id'] in scope]
        if 'template' not in scope:
            return []
        if len(cases) > 2:
            raise DomainError('每任务最多实际评测2条用例，请分批选择，以保留工具规划与判断预算')
        return [{'case_id': c['id'], 'system': render(subject['data']['template'], c['variables']),
                 'user': c['input']} for c in cases]

    def score_evaluation(self, subject, request, response):
        c = next(c for c in subject['data']['cases'] if c['id'] == request['case_id'])
        return score_output(c, response['text'], subject['data']['output_schema'])

    def execute(self, subject, scope, name, args, evaluations):
        rows = [r for r in self.catalog(subject) if r['id'] in scope]
        if name == 'inspect_version':
            return {'evidence':rows, 'evidence_ids':[r['id'] for r in rows]}
        if name == 'read_evaluations':
            allowed = [e for e in evaluations if 'case-' + e['case_id'] in scope]
            return {'outputs':allowed, 'evidence_ids':['case-' + e['case_id'] for e in allowed]}
        if name == 'read_version_diff':
            if 'template' not in scope or 'previous-template' not in scope:
                raise DomainError('先确认当前与前一模板范围，才可读取差异')
            prev = self.version(subject['data']['previous_id'])
            return {'diff':diff_versions(prev['data']['template'], subject['data']['template']),
                    'evidence_ids':['template','previous-template']}
        raise DomainError('未登记工具：' + name)

    def ground_result(self, subject, result):
        if result['evaluations']:
            self.store.create('evaluation', subject['title'] + ' · model evaluation',
                              {'version_id':subject['id'], 'results':result['evaluations'],
                               'origin':'model task', 'task_id':result['task_id']}, 'eval_' + result['task_id'])
        return result

    def manual_evaluation(self, version_id, outputs):
        v = self.version(version_id)
        rows = [score_output(c, str(outputs.get(c['id'], '')), v['data']['output_schema']) for c in v['data']['cases']]
        return self.store.create('evaluation', v['title'] + ' · supplied outputs',
                                 {'version_id':version_id, 'results':rows, 'origin':'user-supplied; no model call'})

    def evaluations(self, prompt_id=''):
        versions = {v['id'] for v in self.versions(prompt_id)} if prompt_id else None
        return [e for e in self.store.list('evaluation') if versions is None or e['data']['version_id'] in versions]
