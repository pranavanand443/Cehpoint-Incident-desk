"""Reporter routes: scoped browser sessions, CSRF checks and bounded form inputs."""
import hashlib
import secrets
from urllib.parse import parse_qs
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from app.domain.definitions import ROOT
from app.domain.workflow import WorkflowError, answer_text
from app.persistence.store import Conflict

router = APIRouter()
templates = Jinja2Templates(directory=ROOT / 'app/web/templates')
templates.env.globals['answer_text'] = answer_text
COOKIE = 'desk_reporter'


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def session(request):
    token = request.cookies.get(COOKIE, '')
    if len(token) != 64:
        raise HTTPException(403, 'Open the report page to start a browser session.')
    return token, digest(token)


def render(request, **context):
    token, _ = session(request)
    return templates.TemplateResponse(request=request, name='intake.html', context={'csrf': digest(token + ':csrf'), **context})


async def form(request):
    token, owner = session(request)
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 40000:
            raise HTTPException(413, 'The submitted form is too large.')
    if request.headers.get('content-type', '').split(';')[0] != 'application/x-www-form-urlencoded':
        raise HTTPException(415, 'Use the report form to submit answers.')
    try:
        parsed = parse_qs(body.decode('utf-8'), keep_blank_values=True, max_num_fields=10)
    except (ValueError, UnicodeError):
        raise HTTPException(400, 'Invalid form encoding.')
    if any(len(v) != 1 for v in parsed.values()):
        raise HTTPException(400, 'Duplicate form fields are not allowed.')
    fields = {k: v[0] for k, v in parsed.items()}
    if not fields.get('csrf', '').isascii() or not secrets.compare_digest(fields.get('csrf', ''), digest(token + ':csrf')):
        raise HTTPException(403, 'This form expired. Reload the page and try again.')
    return owner, fields


@router.get('/intake')
def start(request: Request):
    token = request.cookies.get(COOKIE, '')
    if len(token) != 64:
        token = secrets.token_hex(32)
    response = templates.TemplateResponse(request=request, name='intake.html', context={
        'csrf': digest(token + ':csrf'), 'request_id': secrets.token_hex(16),
        'owned': request.app.state.store.list_owned(digest(token)), 'case': None})
    response.set_cookie(COOKIE, token, httponly=True, samesite='strict', max_age=86400*30,
                        secure=request.url.scheme == 'https')
    response.headers['Cache-Control'] = 'no-store'
    return response


@router.post('/intake')
async def create(request: Request):
    owner, fields = await form(request)
    report, nonce = fields.get('report', '').strip(), fields.get('request_id', '')
    if not report or len(report) > 10000 or len(nonce) != 32:
        raise HTTPException(422, 'Enter a report of 1–10,000 characters using a fresh form.')
    key = request.app.state.store.create(owner, nonce, report, request.app.state.definitions)
    return RedirectResponse(f'/cases/{key}', status_code=303)


@router.get('/cases/{key}')
def show(request: Request, key: str):
    _, owner = session(request)
    try:
        row, case = request.app.state.store.get(key, owner)
    except LookupError:
        raise HTTPException(404, 'Case not found in this browser session.')
    pending = next((d for d in case.decisions if d['question_id'] not in case.evidence), None)
    from app.domain.definitions import Bundle
    with request.app.state.store.connect() as db:
        definitions=Bundle.model_validate_json(db.execute('SELECT definition_json FROM configuration_versions WHERE fingerprint=?',(row['config_hash'],)).fetchone()[0])
    can_correct = case.state in {'REQUIRED_CHECKS','ADAPTIVE_QUESTIONS'} or (case.state=='CONFIRMATION' and any(e.event=='revise' for e in definitions.workflow.transitions))
    correctable={q.id for q in definitions.questions.questions if q.id in case.evidence and all(case.evidence.get(k) is v for k,v in q.eligible_when.items())}
    response = render(request, case=case, row=row, pending=pending, can_correct=can_correct, correctable=correctable)
    response.headers['Cache-Control'] = 'no-store'
    return response


@router.post('/cases/{key}/{action}')
async def change(request: Request, key: str, action: str):
    owner, fields = await form(request)
    try:
        revision = int(fields.get('revision', ''))
        if action in ('answer','correct') and fields.get('answer') not in ('yes', 'no', 'unknown'):
            raise WorkflowError('Choose Yes, No or Not sure.')
        if action == 'submit' and fields.get('confirmed') != 'yes':
            raise WorkflowError('Confirm that you have reviewed your report.')
        request.app.state.store.mutate(key, owner, revision, action, fields.get('question_id'),
                                      {'yes': True, 'no': False, 'unknown': None}.get(fields.get('answer')))
    except Conflict as exc:
        raise HTTPException(409, str(exc))
    except (ValueError, WorkflowError) as exc:
        raise HTTPException(422, str(exc))
    except LookupError:
        raise HTTPException(404, 'Case not found in this browser session.')
    return RedirectResponse(f'/cases/{key}', status_code=303)
