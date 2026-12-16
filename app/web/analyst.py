"""Authenticated, CSRF-protected analyst views and immutable probability edits."""
from dataclasses import asdict
from datetime import datetime, timezone
import json
import itertools
import secrets
from urllib.parse import parse_qs
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from app.domain.definitions import ROOT, Bundle
from app.domain.workflow import Case, Engine, WorkflowError, record, answer_text
from app.persistence.auth import hashed
from app.domain.response_targets import response_status

router = APIRouter(prefix='/analyst')
templates = Jinja2Templates(directory=ROOT / 'app/web/templates')
templates.env.globals['answer_text'] = answer_text
COOKIE = 'desk_analyst'
LOGIN_COOKIE = 'desk_login'


def require(request):
    token = request.cookies.get(COOKIE, '')
    if not request.app.state.auth.valid(token):
        raise HTTPException(401, 'Sign in at /analyst/login to continue.')
    return token


async def fields(request, token, max_fields=12):
    if request.headers.get('content-type', '').split(';')[0] != 'application/x-www-form-urlencoded':
        raise HTTPException(415, 'Submit using the form.')
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 100000:
            raise HTTPException(413, 'Form is too large.')
    try:
        values = parse_qs(body.decode(), keep_blank_values=True, max_num_fields=max_fields)
        if any(len(v) != 1 for v in values.values()):
            raise ValueError()
    except (ValueError, UnicodeError):
        raise HTTPException(400, 'Invalid form encoding.')
    result = {k:v[0] for k,v in values.items()}
    if not token or not result.get('csrf', '').isascii() or not secrets.compare_digest(result.get('csrf', ''), hashed(token+':csrf')):
        raise HTTPException(403, 'Form expired. Reload and try again.')
    return result


def page(request, view, token=None, **context):
    token = token or require(request)
    return templates.TemplateResponse(request=request, name='analyst.html', context={
        'view':view, 'csrf':hashed(token+':csrf'), 'node_views':table_views(context['tables']) if view=='probabilities' else [], **context})


@router.get('/login')
def login_page(request: Request):
    token = secrets.token_hex(32)
    response = page(request, 'login', token)
    response.set_cookie(LOGIN_COOKIE, token, httponly=True, samesite='strict', secure=request.url.scheme=='https', max_age=900)
    return response


@router.post('/login')
async def login(request: Request):
    values = await fields(request, request.cookies.get(LOGIN_COOKIE, ''))
    token = request.app.state.auth.login(values.get('password',''), request.client.host if request.client else 'local')
    if not token:
        raise HTTPException(401, 'Sign-in failed. Check your password and setup. After five failures, wait 15 minutes.')
    response = RedirectResponse('/analyst', status_code=303)
    response.set_cookie(COOKIE, token, httponly=True, samesite='strict', secure=request.url.scheme=='https', max_age=28800)
    response.delete_cookie(LOGIN_COOKIE)
    return response


@router.post('/logout')
async def logout(request: Request):
    token = require(request)
    await fields(request, token)
    request.app.state.auth.logout(token)
    response = RedirectResponse('/analyst/login', status_code=303)
    response.delete_cookie(COOKIE)
    return response


@router.get('')
def queue(request: Request):
    require(request)
    with request.app.state.store.connect() as db:
        rows=[]
        for row in db.execute('SELECT * FROM cases ORDER BY updated_at DESC'):
            case=Case(**json.loads(row['snapshot_json']))
            if not case.escalations and case.state not in {'SUBMITTED','IN_REVIEW','CLOSED'}:
                continue
            rows.append({**dict(row), 'severity_floor':case.severity_floor,
                         'response':response_status(case,request.app.state.ack_targets)})
        rows.sort(key=lambda r:(r['state']=='CLOSED',not r['response']['overdue'],-r['response']['severity']))
    groups = {'all': rows, 'open': [], 'overdue': [], 'closed': []}
    for item in rows:
        if item['state'] == 'CLOSED':
            groups['closed'].append(item)
        else:
            groups['open'].append(item)
            if item['response']['overdue']:
                groups['overdue'].append(item)
    show = request.query_params.get('show', 'all')
    if show not in groups:
        show = 'all'
    return page(request, 'queue', rows=groups[show], show=show,
                counts={key: len(items) for key, items in groups.items()})


@router.get('/cases/{key}')
def case_page(request: Request, key: str):
    require(request)
    with request.app.state.store.connect() as db:
        row = db.execute('SELECT * FROM cases WHERE id=?', (key,)).fetchone()
    if row is None:
        raise HTTPException(404, 'Case not found.')
    case=Case(**json.loads(row['snapshot_json']))
    return page(request, 'case', row=dict(row), case=case, response=response_status(case,request.app.state.ack_targets))


@router.post('/cases/{key}/{action}')
async def case_action(request: Request, key: str, action: str):
    token = require(request)
    values = await fields(request, token)
    if action not in ('review','close','acknowledge'):
        raise HTTPException(422, 'Unknown action.')
    try:
        revision = int(values.get('revision',''))
        with request.app.state.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM cases WHERE id=?', (key,)).fetchone()
            if row is None:
                raise HTTPException(404, 'Case not found.')
            if row['revision'] != revision:
                raise HTTPException(409, 'Another update occurred. Reload the case.')
            case = Case(**json.loads(row['snapshot_json']))
            definitions = Bundle.model_validate_json(db.execute('SELECT definition_json FROM configuration_versions WHERE fingerprint=?', (row['config_hash'],)).fetchone()[0])
            before = len(case.history)
            if action == 'acknowledge':
                if not case.escalations and case.state not in {'SUBMITTED','IN_REVIEW','CLOSED'}:
                    raise WorkflowError('This draft is not awaiting analyst acknowledgment.')
                if not any(e['event'] in {'acknowledged','review'} for e in case.history):
                    record(case, 'acknowledged', actor='local-analyst')
            else:
                Engine(definitions).transition(case, action, analyst_authenticated=True)
            record(case, 'analyst_action', action=action, actor='local-analyst')
            request.app.state.store.append_events(db, key, case, before)
            db.execute('UPDATE cases SET state=?,revision=revision+1,updated_at=?,snapshot_json=? WHERE id=?',
                (case.state,datetime.now(timezone.utc).isoformat(),json.dumps(asdict(case)),key))
    except (ValueError, WorkflowError) as exc:
        raise HTTPException(422, str(exc))
    return RedirectResponse('/analyst/cases/'+key, status_code=303)


@router.get('/probabilities')
def probabilities(request: Request):
    require(request)
    from app.inference.bayes import fingerprint
    tables = request.app.state.network_registry.active()
    return page(request, 'probabilities', tables=tables, version=fingerprint(tables), error=None)


@router.post('/probabilities')
async def edit_probabilities(request: Request):
    token = require(request)
    values = await fields(request, token)
    from app.inference.bayes import fingerprint
    registry = request.app.state.network_registry
    current = registry.active()
    try:
        tables = json.loads(values.get('tables',''))
        registry.publish(tables, 'local-analyst', expected_version=values.get('version',''))
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        # Render trusted current tables, never interpolate attacker-supplied JSON into markup.
        response = page(request, 'probabilities', tables=current, version=fingerprint(current),
                        error='Edit rejected: '+str(exc))
        response.status_code = 422
        return response
    return RedirectResponse('/analyst/probabilities', status_code=303)


@router.get('/status')
def status(request: Request):
    require(request)
    with request.app.state.store.connect() as db:
        check = db.execute('PRAGMA quick_check').fetchone()[0]
    return page(request, 'status', database=check, ready=request.app.state.store.triage is not None,
                error=request.app.state.inference_error, bundle=request.app.state.definitions)


def table_views(tables):
    result=[]
    for node, labels in tables['states'].items():
        parents=tables['parents'][node]
        combinations=itertools.product(*(tables['states'][p] for p in parents))
        rows=[]
        for index, combination in enumerate(combinations):
            condition=', '.join(f'{p.replace("_"," ")}: {v}' for p,v in zip(parents,combination)) or 'Prior (no parent condition)'
            rows.append({'index':index,'condition':condition,'values':tables['probabilities'][node][index]})
        result.append({'id':node,'label':node.replace('_',' ').title(),'states':labels,'rows':rows})
    return result


@router.post('/probabilities/{node}')
async def edit_probability_node(request: Request, node: str):
    token=require(request)
    values=await fields(request,token,max_fields=128)
    from app.inference.bayes import fingerprint
    registry=request.app.state.network_registry
    tables=registry.active()
    if node not in tables['states']:
        raise HTTPException(404,'Probability table not found.')
    original=json.loads(json.dumps(tables))
    expected={'csrf','version'} | {f'p_{i}_{j}' for i,row in enumerate(tables['probabilities'][node]) for j in range(len(row))}
    try:
        if set(values)!=expected:
            raise ValueError('Every probability cell must be supplied exactly once.')
        tables['probabilities'][node]=[[float(values[f'p_{i}_{j}']) for j in range(len(row))]
                                      for i,row in enumerate(tables['probabilities'][node])]
        registry.publish(tables,'local-analyst',expected_version=values['version'])
    except (ValueError,TypeError,OverflowError) as exc:
        response=page(request,'probabilities',tables=original,version=fingerprint(original),error='Edit rejected: '+str(exc))
        response.status_code=422
        return response
    return RedirectResponse('/analyst/probabilities',status_code=303)
