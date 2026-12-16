import json
import re
import time
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.persistence.auth import Auth, hashed
from app.persistence.store import Store

PASSWORD = 'test-only-password-123'


def csrf(response):
    return re.search(r'name="csrf" value="([^"]+)"', response.text)[1]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('DESK_DATABASE', str(tmp_path/'desk.sqlite'))
    with TestClient(app) as client:
        app.state.auth.configure(PASSWORD)
        yield client


def login(client):
    response = client.get('/analyst/login')
    return client.post('/analyst/login', data={'csrf':csrf(response), 'password':PASSWORD})


def test_auth_csrf_logout_and_expiry(client):
    assert client.get('/analyst').status_code == 401
    assert client.post('/analyst/login', data={'password':PASSWORD}).status_code == 403
    assert login(client).status_code == 200
    token = client.cookies.get('desk_analyst')
    assert token
    response = client.get('/analyst')
    assert response.headers['cache-control'] == 'no-store'
    assert client.post('/analyst/logout', data={'csrf':'wrong'}).status_code == 403
    client.post('/analyst/logout', data={'csrf':csrf(response)})
    assert not app.state.auth.valid(token)
    login(client)
    token = client.cookies.get('desk_analyst')
    with app.state.store.connect() as db:
        db.execute('UPDATE analyst_sessions SET expires=?', (time.time()-1,))
    assert not app.state.auth.valid(token)
    assert client.get('/analyst/status').status_code == 401


def test_throttle_reset_and_password_storage(client):
    auth = app.state.auth
    for _ in range(5):
        assert auth.login('wrong','test') is None
    assert auth.login(PASSWORD,'test') is None
    token = auth.login(PASSWORD,'different')
    assert token
    auth.configure('another-test-password')
    assert not auth.valid(token)
    with auth.store.connect() as db:
        assert PASSWORD not in str(tuple(db.execute('SELECT * FROM analyst_account').fetchone()))


def test_queue_review_close_history_and_access(client):
    store = app.state.store
    key = store.create('reporter','nonce','Synthetic <script>alert(1)</script>',app.state.definitions)
    row, case = store.get(key,'reporter')
    while case.state != 'CONFIRMATION':
        pending = next(d for d in case.decisions if d['question_id'] not in case.evidence)
        store.mutate(key,'reporter',row['revision'],'answer',pending['question_id'],False)
        row, case = store.get(key,'reporter')
    store.mutate(key,'reporter',row['revision'],'submit')
    assert client.get('/analyst/cases/'+key).status_code == 401
    login(client)
    response = client.get('/analyst/cases/'+key)
    assert '&lt;script&gt;' in response.text
    token = csrf(response)
    row, _ = store.get(key,'reporter')
    assert client.post('/analyst/cases/'+key+'/close',data={'csrf':token,'revision':row['revision']}).status_code == 422
    assert client.post('/analyst/cases/'+key+'/review',data={'csrf':token,'revision':row['revision']}).status_code == 200
    assert client.post('/analyst/cases/'+key+'/close',data={'csrf':token,'revision':row['revision']}).status_code == 409
    row, _ = store.get(key,'reporter')
    assert client.post('/analyst/cases/'+key+'/close',data={'csrf':token,'revision':row['revision']}).status_code == 200
    _, case = Store(store.path).get(key,'reporter')
    assert case.state == 'CLOSED'
    assert key in client.get('/analyst?show=closed').text
    assert key not in client.get('/analyst?show=open').text
    assert [e['action'] for e in case.history if e['event']=='analyst_action'] == ['review','close']
    assert client.get('/analyst/status').status_code == 200


def test_probability_edits_valid_invalid_stale(client):
    login(client)
    response = client.get('/analyst/probabilities')
    token = csrf(response)
    from app.inference.bayes import fingerprint, NetworkRegistry
    tables = app.state.network_registry.active()
    version = fingerprint(tables)
    bad = json.loads(json.dumps(tables))
    bad['probabilities']['category'][0][0] = 2
    assert client.post('/analyst/probabilities',data={'csrf':token,'version':version,'tables':json.dumps(bad)}).status_code == 422
    assert fingerprint(app.state.network_registry.active()) == version
    tables['probabilities']['category'][0] = [1/6]*6
    # Ensure a different version even if the original prior is uniform.
    tables['probabilities']['category'][0][0] += .01
    tables['probabilities']['category'][0][1] -= .01
    assert client.post('/analyst/probabilities',data={'csrf':token,'version':version,'tables':json.dumps(tables)}).status_code == 200
    assert NetworkRegistry(app.state.store.path).active() == tables
    assert client.post('/analyst/probabilities',data={'csrf':token,'version':version,'tables':json.dumps(tables)}).status_code == 422
    assert client.post('/analyst/probabilities',data={'csrf':token,'version':version,'tables':'[]'}).status_code == 422


def test_urgent_draft_acknowledgment_and_normal_draft_visibility(client):
    store=app.state.store
    normal=store.create('owner','normal','Synthetic ordinary draft.',app.state.definitions)
    urgent=store.create('owner','urgent','Synthetic ransom draft.',app.state.definitions)
    row,_=store.get(urgent,'owner')
    store.mutate(urgent,'owner',row['revision'],'answer','ransom_locked_files',True)
    login(client)
    queue=client.get('/analyst')
    assert urgent in queue.text and normal not in queue.text
    assert urgent in client.get('/analyst?show=open').text
    assert urgent not in client.get('/analyst?show=closed').text
    assert urgent in client.get('/analyst?show=invalid').text
    response=client.get('/analyst/cases/'+urgent)
    row,_=store.get(urgent,'owner')
    response=client.post('/analyst/cases/'+urgent+'/acknowledge',data={'csrf':csrf(response),'revision':row['revision']})
    assert response.status_code==200 and 'Acknowledged' in response.text
    _,case=store.get(urgent,'owner')
    assert case.state=='REQUIRED_CHECKS'
    assert any(e['event']=='acknowledged' for e in case.history)


def test_labeled_probability_form_rejects_bad_row_and_preserves_other_nodes(client):
    from app.inference.bayes import fingerprint
    login(client)
    page=client.get('/analyst/probabilities')
    assert 'Save Category probabilities' in page.text
    tables=app.state.network_registry.active()
    values={'csrf':csrf(page),'version':fingerprint(tables)}
    values.update({f'p_0_{j}':v for j,v in enumerate(tables['probabilities']['category'][0])})
    invalid={**values,'p_0_0':'0.999'}
    assert client.post('/analyst/probabilities/category',data=invalid).status_code==422
    assert app.state.network_registry.active()==tables
    values['p_0_0']+=.01; values['p_0_1']-=.01
    assert client.post('/analyst/probabilities/category',data=values).status_code==200
    updated=app.state.network_registry.active()
    assert updated['probabilities']['severity']==tables['probabilities']['severity']
    assert updated['probabilities']['category'][0][0]==values['p_0_0']
    assert client.post('/analyst/probabilities/category',data=values).status_code==422


def test_overdue_filter_and_acknowledgment(client, monkeypatch):
    from datetime import datetime, timezone
    import app.web.analyst as analyst
    original = analyst.response_status
    store = app.state.store
    key = store.create('owner', 'late', 'Synthetic locked files', app.state.definitions)
    row, _ = store.get(key, 'owner')
    store.mutate(key, 'owner', row['revision'], 'answer', 'ransom_locked_files', True)
    monkeypatch.setattr(analyst, 'response_status',
                        lambda case, minutes: original(case, minutes, now=datetime(2100, 1, 1, tzinfo=timezone.utc)))
    assert client.get('/analyst?show=overdue').status_code == 401
    login(client)
    assert key in client.get('/analyst?show=overdue').text
    row, _ = store.get(key, 'owner')
    url = '/analyst/cases/' + key
    client.post(url + '/acknowledge', data={'csrf': csrf(client.get(url)), 'revision': row['revision']})
    assert key not in client.get('/analyst?show=overdue').text
    assert key in client.get('/analyst?show=open').text
