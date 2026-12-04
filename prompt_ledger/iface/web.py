import json

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from prompt_ledger.app.service import Service
from prompt_ledger.domain.errors import DomainError
from prompt_ledger.domain.prompts import diff_versions, render, seed_cases, SEED_TEMPLATE
from prompt_ledger.iface.shared import build_workspace


def json_value(text, default):
    if not str(text).strip():
        return default
    try:
        return json.loads(str(text))
    except ValueError as exc:
        raise DomainError('用例/Schema JSON格式无效') from exc


def create_app(settings=None, model=None):
    app, ctx = build_workspace(Service, settings, model)

    @app.get('/', response_class=HTMLResponse)
    def landing(request: Request):
        return ctx.render(request, 'landing.html')

    @app.get('/app', response_class=HTMLResponse)
    def dashboard(request: Request):
        prompts = ctx.store.list('prompt')
        evaluations = ctx.service.evaluations()
        total = sum(len(e['data']['results']) for e in evaluations)
        passed = sum(r['passed'] for e in evaluations for r in e['data']['results'])
        return ctx.render(request, 'dashboard.html', prompts=prompts, evaluations=evaluations[:5],
                          total=total, passed=passed, versions=ctx.service.subjects())

    @app.get('/app/prompts', response_class=HTMLResponse)
    def prompts(request: Request, q: str = ''):
        return ctx.render(request, 'prompts.html', prompts=[p for p in ctx.store.list('prompt') if q.casefold() in p['title'].casefold()], q=q)

    @app.get('/app/prompts/new', response_class=HTMLResponse)
    def new_prompt(request: Request):
        return ctx.render(request, 'new_prompt.html', seed_template=SEED_TEMPLATE, seed_cases=seed_cases())

    @app.post('/app/prompts/new')
    async def create_prompt(request: Request):
        form = await request.form()
        p = ctx.service.create(str(form.get('name', '')), str(form.get('template', '')),
                    json_value(form.get('cases', ''), []), json_value(form.get('output_schema', ''), None))
        return RedirectResponse('/app/prompts/' + p['id'], 303)

    @app.post('/app/seed')
    def seed():
        p = ctx.service.seed()
        return RedirectResponse('/app/prompts/' + p['id'], 303)

    @app.get('/app/prompts/{key}', response_class=HTMLResponse)
    def prompt_detail(request: Request, key: str, version: str = ''):
        p = ctx.service.prompt(key)
        v = ctx.service.version(version or p['data']['active_version_id'])
        if v['data']['prompt_id'] != key:
            raise DomainError('版本不属于当前提示词')
        versions = ctx.service.versions(key)
        previous = ctx.service.version(v['data']['previous_id']) if v['data'].get('previous_id') else None
        diff = diff_versions(previous['data']['template'], v['data']['template']) if previous else ''
        rendered = [(c, render(v['data']['template'], c['variables'])) for c in v['data']['cases']]
        return ctx.render(request, 'prompt.html', prompt=p, version=v, versions=versions, diff=diff,
                          rendered=rendered, evaluations=ctx.service.evaluations(key),
                          releases=[r for r in ctx.store.list('release') if r['data']['prompt_id']==key])

    @app.get('/app/prompts/{key}/versions/new', response_class=HTMLResponse)
    def version_editor(request: Request, key: str):
        p = ctx.service.prompt(key)
        return ctx.render(request, 'version_editor.html', prompt=p,
                          version=ctx.service.version(p['data']['active_version_id']))

    @app.post('/app/prompts/{key}/versions/new')
    async def save_version(request: Request, key: str):
        form = await request.form()
        v = ctx.service.new_version(key, int(form.get('revision', 0)), str(form.get('template', '')),
                json_value(form.get('cases', ''), []), json_value(form.get('output_schema', ''), None), str(form.get('note', '')))
        return RedirectResponse('/app/prompts/' + key + '?version=' + v['id'], 303)

    @app.post('/app/prompts/{key}/publish')
    async def publish(request: Request, key: str):
        form = await request.form()
        ctx.service.publish(key, str(form.get('version_id', '')), int(form.get('revision', 0)), str(form.get('reason', '')))
        return RedirectResponse('/app/prompts/' + key, 303)

    @app.get('/app/versions/{key}/evaluate', response_class=HTMLResponse)
    def evaluate_page(request: Request, key: str):
        return ctx.render(request, 'evaluate.html', version=ctx.service.version(key))

    @app.post('/app/versions/{key}/evaluate')
    async def evaluate_supplied(request: Request, key: str):
        form = await request.form()
        outputs = dict(zip([str(x) for x in form.getlist('case_id')], [str(x)[:30000] for x in form.getlist('output')]))
        e = ctx.service.manual_evaluation(key, outputs)
        return RedirectResponse('/app/evaluations/' + e['id'], 303)

    @app.get('/app/evaluations', response_class=HTMLResponse)
    def evaluations(request: Request):
        return ctx.render(request, 'evaluations.html', evaluations=ctx.service.evaluations(), versions=ctx.service.subjects())

    @app.get('/app/evaluations/{key}', response_class=HTMLResponse)
    def evaluation_detail(request: Request, key: str):
        e = ctx.store.get(key)
        if not e or e['kind'] != 'evaluation':
            raise DomainError('评测不存在')
        return ctx.render(request, 'evaluation.html', evaluation=e, version=ctx.service.version(e['data']['version_id']))

    @app.get('/app/versions/{key}/export')
    def export_version(key: str):
        v = ctx.service.version(key)
        return Response(json.dumps(v, ensure_ascii=False, indent=2), media_type='application/json',
                        headers={'Content-Disposition': f'attachment; filename="{key}.json"'})

    return app
