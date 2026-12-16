from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import json
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.domain.definitions import ROOT, load_bundle
from app.domain.workflow import Case, record
from app.domain.response_targets import response_status, targets
from app.persistence.store import Store
from app.inference.bayes import NetworkRegistry
from app.inference.triage import Triage


class FixtureClassifier:
    artifact={'provisional':True,'text_prior':{c:1/6 for c in load_bundle().taxonomy.categories}}
    def score(self, report):
        return {'category':self.artifact['text_prior'],'severity':{'1':.25,'2':.25,'3':.25,'4':.25}}


def test_correction_preserves_ask_decision_and_escalation(tmp_path):
    store=Store(tmp_path/'desk.sqlite')
    registry=NetworkRegistry(store.path)
    registry.publish(json.loads((ROOT/'models/network.json').read_text()),'fixture')
    store.triage=Triage(FixtureClassifier(),registry)
    key=store.create('owner','nonce','Synthetic normal-looking report.',load_bundle())
    row,case=store.get(key,'owner')
    store.mutate(key,'owner',row['revision'],'answer','ransom_locked_files',False)
    row,case=store.get(key,'owner')
    decision=deepcopy(case.decisions[-1])
    store.mutate(key,'owner',row['revision'],'correct','ransom_locked_files',True)
    row,case=store.get(key,'owner')
    assert case.decisions[-1]==decision
    assert case.severity_floor==4
    while case.state != 'CONFIRMATION':
        pending=next(d for d in case.decisions if d['question_id'] not in case.evidence)
        store.mutate(key,'owner',row['revision'],'answer',pending['question_id'],False)
        row,case=store.get(key,'owner')
    store.mutate(key,'owner',row['revision'],'correct','ransom_locked_files',False)
    row,case=store.get(key,'owner')
    assert case.severity_floor==4
    assert any(e['event']=='revise' for e in case.history)
    assert case.state=='CONFIRMATION'
    store.mutate(key,'owner',row['revision'],'submit')
    row,case=store.get(key,'owner')
    with pytest.raises(ValueError):
        store.mutate(key,'owner',row['revision'],'correct','ransom_locked_files',True)


def test_correcting_parent_withdraws_dependent_evidence(tmp_path):
    store=Store(tmp_path/'desk.sqlite')
    key=store.create('owner','nonce','Synthetic report.',load_bundle())
    row,case=store.get(key,'owner')
    while case.state != 'CONFIRMATION':
        pending=next(d for d in case.decisions if d['question_id'] not in case.evidence)
        store.mutate(key,'owner',row['revision'],'answer',pending['question_id'],False)
        row,case=store.get(key,'owner')
    # Fixture represents an eligible follow-up already asked and answered.
    for q in ['clicked_suspicious_link','entered_credentials']:
        case.decisions.append({'question_id':q,'text':q,'reason':'fixture'})
        case.evidence[q]=True
    with store.connect() as db:
        db.execute('UPDATE cases SET snapshot_json=? WHERE id=?',(json.dumps(asdict(case)),key))
    store.mutate(key,'owner',row['revision'],'correct','clicked_suspicious_link',False)
    _,case=store.get(key,'owner')
    assert case.evidence['entered_credentials'] is None
    assert any(e['event']=='answer_invalidated' for e in case.history)


def test_acknowledgment_clock_and_configuration(monkeypatch):
    case=Case('Synthetic')
    case.escalations={'HR-01':{'severity_floor':4}}
    start=datetime(2026,12,11,tzinfo=timezone.utc)
    case.history=[{'event':'escalated','at':start.isoformat()}]
    assert response_status(case,targets(),start+timedelta(minutes=16))['overdue']
    case.history.append({'event':'acknowledged','at':(start+timedelta(minutes=10)).isoformat()})
    assert not response_status(case,targets(),start+timedelta(minutes=20))['overdue']
    monkeypatch.setenv('DESK_ACK_MINUTES','{"1":-1}')
    with pytest.raises(ValueError): targets()
