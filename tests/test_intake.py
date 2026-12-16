from html.parser import HTMLParser
import json
import subprocess
from dataclasses import asdict
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.domain.definitions import load_bundle
from app.persistence.store import Store, Conflict


class Fields(HTMLParser):
    def __init__(self, text):
        super().__init__(); self.fields = {}; self.feed(text)
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=='input' and a.get('type')=='hidden': self.fields[a['name']]=a['value']


def fields(response): return Fields(response.text).fields


def test_report_submit_restart_and_isolation(tmp_path, monkeypatch):
    path = tmp_path / 'cases.sqlite'
    monkeypatch.setenv('DESK_DATABASE', str(path))
    with TestClient(app) as client:
        form = fields(client.get('/intake'))
        payload = {**form, 'report': 'Fresh synthetic case: encrypted files and a payment demand.'}
        created = client.post('/intake', data=payload)
        url = str(created.url).replace('http://testserver','')
        assert created.status_code == 200
        duplicate = client.post('/intake', data=payload)
        assert str(duplicate.url) == str(created.url)
        initial = fields(created)
        for answer in ['yes','no','unknown','no','yes','no']:
            page = client.get(url)
            result = client.post(url+'/answer', data={**fields(page), 'answer': answer})
            assert result.status_code == 200, result.text
        assert 'Review your report.' in result.text
        stale = client.post(url+'/answer', data={**initial, 'answer':'no'})
        assert stale.status_code == 409
        submitted = client.post(url+'/submit', data={**fields(result), 'confirmed':'yes'})
        assert 'Your report is saved.' in submitted.text
        assert 'Flagged for urgent review' in submitted.text
        assert client.post(url+'/submit', data={**fields(result), 'confirmed':'yes'}).status_code == 200
        cookies = dict(client.cookies)
        key=url.rsplit('/',1)[-1]
        from app.web.intake import digest
        owner=digest(cookies['desk_reporter'])
        before=asdict(app.state.store.get(key,owner)[1])
    # Independent Python process, new store connection, same disk database.
    code='from app.persistence.store import Store; from dataclasses import asdict; import json,sys; print(json.dumps(asdict(Store(sys.argv[1]).get(sys.argv[2],sys.argv[3])[1])))'
    import sys
    out=subprocess.check_output([sys.executable,'-c',code,str(path),key,owner],text=True)
    assert json.loads(out)==before
    with TestClient(app) as restarted:
        restarted.cookies.update(cookies)
        assert 'Your report is saved.' in restarted.get(url).text
        assert asdict(app.state.store.get(key,owner)[1])==before
    with TestClient(app) as stranger:
        stranger.get('/intake')
        assert stranger.get(url).status_code == 404
        f=fields(stranger.get('/intake'))
        assert stranger.post(url+'/submit',data={**f,'confirmed':'yes','revision':'6'}).status_code==404


def test_validation_and_csrf(tmp_path, monkeypatch):
    monkeypatch.setenv('DESK_DATABASE',str(tmp_path/'test.sqlite'))
    with TestClient(app) as client:
        f=fields(client.get('/intake'))
        assert client.post('/intake',data={**f,'report':' '}).status_code==422
        assert client.post('/intake',data={**f,'csrf':'forged','report':'test'}).status_code==403
        assert client.post('/intake',data={**f,'report':'x'*10001}).status_code==422
        page=client.post('/intake',data={**f,'report':'A synthetic report.'})
        url=str(page.url).replace('http://testserver','')
        original=fields(page)
        assert client.post(url+'/answer',data={**original,'answer':'maybe'}).status_code==422
        assert client.post(url+'/submit',data={**original,'confirmed':'yes'}).status_code==422
        assert fields(client.get(url))==original


def test_pinned_config_and_atomic_failure(tmp_path):
    store=Store(tmp_path/'test.sqlite'); bundle=load_bundle()
    key=store.create('owner','nonce','A synthetic report.',bundle)
    original=store.get(key,'owner')
    with pytest.raises(ValueError): store.mutate(key,'owner',0,'answer','unasked',True)
    assert store.get(key,'owner')==original
    changed=bundle.model_copy(deep=True)
    changed.questions.questions[1].text='A changed question for future cases only?'
    store.create('owner','nonce2','Another synthetic report.',changed)
    store.mutate(key,'owner',0,'answer','ransom_locked_files',True)
    case=store.get(key,'owner')[1]
    assert case.decisions[-1]['text']==bundle.questions.questions[1].text
    with store.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM escalations WHERE case_id=?',(key,)).fetchone()[0]==1
        assert db.execute('SELECT COUNT(*) FROM events WHERE case_id=?',(key,)).fetchone()[0]==len(case.history)


def test_http_intake_with_real_adaptive_model(tmp_path, monkeypatch):
    from app.domain.definitions import ROOT
    if not (ROOT/'models/encoder/model.safetensors').exists():
        pytest.skip('Acquire the encoder for the real-model HTTP test')
    monkeypatch.setenv('DESK_DATABASE',str(tmp_path/'model-http.sqlite'))
    monkeypatch.setenv('DESK_INFERENCE','1')
    with TestClient(app) as client:
        assert client.get('/health').json()['inference_ready'] is True
        f=fields(client.get('/intake'))
        page=client.post('/intake',data={**f,'report':'Synthetic report: something unexpected happened on my computer.'})
        assert 'Provisional model' in page.text
        url=str(page.url).replace('http://testserver','')
        seen=set(); optional=0
        for _ in range(16):
            values=fields(page)
            if 'question_id' not in values:
                break
            question=values['question_id']
            assert question not in seen
            seen.add(question)
            if 'Follow-up question' in page.text:
                optional+=1
                assert 'help us understand the type of incident' in page.text
                answer='unknown'
            else:
                answer='yes' if question=='issue_ongoing' else 'no'
            page=client.post(url+'/answer',data={**values,'answer':answer})
            assert page.status_code==200
        assert optional>0 and 'Review your report.' in page.text
        result=client.post(url+'/submit',data={**fields(page),'confirmed':'yes'})
        assert 'Your report is saved.' in result.text
        assert 'Provisional model' in client.get(url).text
