from contextlib import asynccontextmanager
import os
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from app.domain.definitions import ROOT, load_bundle
from app.domain.workflow import example_trace
from app.persistence.store import Store
from app.web.intake import router
from app.web.analyst import router as analyst_router
from app.persistence.auth import Auth


@asynccontextmanager
async def lifespan(app):
    app.state.definitions = load_bundle()  # Fail startup on invalid configuration.
    app.state.store = Store(os.environ.get('DESK_DATABASE', str(ROOT / '.runtime/desk.sqlite')))
    app.state.inference_error = None
    if os.environ.get('DESK_INFERENCE', '1') != '0':
        try:
            from app.inference.triage import Triage
            app.state.store.triage = Triage.load(app.state.store.path)
        except Exception as exc:
            import logging
            app.state.inference_error = type(exc).__name__
            logging.getLogger('desk.triage').warning('inference_startup_unavailable type=%s', type(exc).__name__)

    from app.domain.response_targets import targets
    app.state.ack_targets = targets()
    app.state.auth = Auth(app.state.store)
    from app.inference.bayes import NetworkRegistry
    import json
    app.state.network_registry = NetworkRegistry(app.state.store.path)
    if app.state.network_registry.active() is None:
        app.state.network_registry.publish(json.loads((ROOT / "models/network.json").read_text()), "initial-model")
    yield


app = FastAPI(title='Incident Desk', version='0.2.0-rc6', lifespan=lifespan)
app.include_router(router)
app.include_router(analyst_router)
app.mount('/static', StaticFiles(directory=ROOT / 'app/web/static'), name='static')
templates = Jinja2Templates(directory=ROOT / 'app/web/templates')


@app.get('/', response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request=request, name='index.html', context={
        'bundle': request.app.state.definitions,
        'trace': example_trace(request.app.state.definitions)})


@app.get('/health')
def health(request: Request):
    with request.app.state.store.connect() as db:
        db.execute('SELECT 1').fetchone()
    return {'status': 'ok', 'milestone': '3C', 'intake_ready': True, 'inference_ready': request.app.state.store.triage is not None}


@app.middleware('http')
async def security_headers(request, call_next):
    response = await call_next(request)
    if response.status_code >= 400:
        import logging
        route = request.scope.get('route')
        logging.getLogger('uvicorn.error').warning(
            'Request rejected: route=%s status=%s', getattr(route, 'path', 'unmatched'), response.status_code
        )
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'none'; style-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
    return response


from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.exception_handlers import http_exception_handler

@app.exception_handler(StarletteHTTPException)
async def friendly_error(request, exc):
    if 'text/html' in request.headers.get('accept', ''):
        return templates.TemplateResponse(request=request, name='error.html',
            context={'status':exc.status_code,'message':exc.detail}, status_code=exc.status_code,
            headers=exc.headers)
    return await http_exception_handler(request, exc)
