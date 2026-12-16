from copy import deepcopy
import json
from types import SimpleNamespace
import numpy as np
import pytest
from app.domain.definitions import ROOT, load_bundle
from app.inference.bayes import Bayesian, NetworkRegistry, fit_tables, validate_tables
from app.inference.triage import Triage
from app.persistence.store import Store
from scripts.train_classifier import fit_temperature
from scipy.special import softmax
from sklearn.metrics import log_loss


@pytest.fixture
def toy():
    return {'states':{'category':['a','b'],'severity':['1','2'],'flag':['no','yes']},
            'parents':{'category':[],'severity':['category'],'flag':['category']},
            'probabilities':{'category':[[.6,.4]],'severity':[[.9,.1],[.2,.8]],'flag':[[.8,.2],[.1,.9]]}}


def test_posterior_matches_hand_calculation(toy):
    bn=Bayesian(toy)
    # P(b|yes)=.4*.9/(.6*.2+.4*.9)=.75; severe=.25*.1+.75*.8=.625
    after=bn.posterior({'flag':True})
    assert after['category']['b']==pytest.approx(.75)
    assert after['severity']['2']==pytest.approx(.625)
    assert bn.posterior({'flag':None})==bn.posterior({})
    assert bn.query('flag',{'flag':False})=={'no':1.,'yes':0.}


def test_text_prior_correction(toy):
    bn=Bayesian(toy)
    q={'a':.1,'b':.9}
    actual=bn.query('category',{},q,{'a':.6,'b':.4},alpha=1)
    assert actual['b']==pytest.approx(.9)


@pytest.mark.parametrize('row', [[.8,.8],[-.1,1.1],[float('nan'),0],[float('inf'),0],[True,False]])
def test_invalid_probability_edit_rejected(toy,tmp_path,row):
    registry=NetworkRegistry(tmp_path/'registry.sqlite')
    version=registry.publish(toy,'test-fixture')
    invalid=deepcopy(toy); invalid['probabilities']['category']=[row]
    with pytest.raises(ValueError): registry.publish(invalid,'test-fixture')
    assert registry.active()==toy
    assert NetworkRegistry(tmp_path/'registry.sqlite').active()==toy


def test_immutable_versions(toy,tmp_path):
    registry=NetworkRegistry(tmp_path/'registry.sqlite')
    first=registry.publish(toy,'test-fixture')
    edited=deepcopy(toy); edited['probabilities']['category']=[[.5,.5]]
    second=registry.publish(edited,'test-fixture')
    assert first!=second
    import sqlite3
    with sqlite3.connect(registry.path) as db:
        assert db.execute('SELECT count(*) FROM network_versions').fetchone()[0]==2


def test_expected_gain_and_tie_break(toy):
    bn=Bayesian(toy)
    q=SimpleNamespace(id='flag',required=False,eligible_when={})
    scores=bn.rank([q],{})
    assert scores[0]['score']>0
    assert bn.rank([q],{'flag':None})==[]
    assert bn.rank([SimpleNamespace(id='flag',required=True,eligible_when={})],{})==[]
    assert bn.rank([SimpleNamespace(id='flag',required=False,eligible_when={'other':True})],{})==[]
    duplicated=deepcopy(toy)
    duplicated['states']['another']=['no','yes']; duplicated['parents']['another']=['category']
    duplicated['probabilities']['another']=duplicated['probabilities']['flag']
    ranked=Bayesian(duplicated).rank([q,SimpleNamespace(id='another',required=False,eligible_when={})],{})
    assert ranked[0]['question_id']=='another'


def test_temperature_fit_uses_calibration_loss():
    logits=np.array([[8.,0.],[8.,0.],[0.,8.],[0.,8.]])
    labels=np.array([0,1,1,0])
    temperature=fit_temperature(logits,labels)
    assert temperature>1
    assert log_loss(labels,softmax(logits/temperature,axis=1))<log_loss(labels,softmax(logits,axis=1))


def uniform_tables():
    definitions=load_bundle()
    rows=[json.loads(s) for s in (ROOT/'data/incidents.jsonl').read_text().splitlines()]
    tables=fit_tables(definitions,[r for r in rows if r['split']=='train'])
    for node, probs in tables['probabilities'].items():
        tables['probabilities'][node]=[[1/len(row)]*len(row) for row in probs]
    tables['probabilities']['severity']=[[.997,.001,.001,.001] for row in tables['probabilities']['severity']]
    return tables


class ContradictoryClassifier:
    def __init__(self, uniform=False):
        categories=load_bundle().taxonomy.categories
        self.artifact={'provisional':True,'text_prior':{c:1/6 for c in categories}}
        self.uniform=uniform
    def score(self, report):
        cats=load_bundle().taxonomy.categories
        return {'category':{c:1/6 if self.uniform else float(c=='other') for c in cats},
                'severity':{'1':.997,'2':.001,'3':.001,'4':.001}}


@pytest.mark.parametrize('low_confidence',[True,False])
def test_hard_rule_wins_against_both_models_and_persists(tmp_path,low_confidence):
    registry=NetworkRegistry(tmp_path/'network.sqlite'); registry.publish(uniform_tables(),'test')
    triage=Triage(ContradictoryClassifier(low_confidence),registry)
    store=Store(tmp_path/'cases.sqlite',triage=triage)
    key=store.create('owner','nonce','Synthetic benign-looking report.',load_bundle())
    row,case=store.get(key,'owner')
    assert case.decisions[0]['reason_type']=='workflow_required'
    store.mutate(key,'owner',row['revision'],'answer','ransom_locked_files',True)
    row,case=store.get(key,'owner')
    assert case.triage['posterior']['severity']['1']>.99
    assert case.severity_floor==4
    assert 'HR-01' in case.escalations
    assert Store(tmp_path/'cases.sqlite').get(key,'owner')[1].escalations==case.escalations
    old_version=case.triage['network_version']
    edited=uniform_tables(); edited['probabilities']['category'][0]=[.5,.1,.1,.1,.1,.1]
    registry.publish(edited,'edited')
    store.mutate(key,'owner',row['revision'],'answer','exposed_information',False)
    assert store.get(key,'owner')[1].triage['network_version']==old_version


def test_inference_failure_does_not_lose_answer_or_rule(tmp_path):
    registry=NetworkRegistry(tmp_path/'network.sqlite'); registry.publish(uniform_tables(),'test')
    triage=Triage(ContradictoryClassifier(),registry)
    store=Store(tmp_path/'cases.sqlite',triage=triage)
    key=store.create('owner','nonce','Synthetic incident.',load_bundle())
    def fail(*args): raise RuntimeError('synthetic model failure')
    triage.advance=fail
    store.mutate(key,'owner',0,'answer','ransom_locked_files',True)
    row,case=store.get(key,'owner')
    assert case.evidence['ransom_locked_files'] is True and case.severity_floor==4
    assert case.triage['status']=='unavailable'


def test_real_local_inference_flow_and_saved_decisions(tmp_path):
    if not (ROOT/'models/encoder/model.safetensors').exists():
        pytest.skip('Acquire the pinned local encoder to run the integration test')
    store=Store(tmp_path/'live.sqlite')
    store.triage=Triage.load(store.path)
    key=store.create('owner','nonce','Synthetic report: something unexpected happened on my computer.',load_bundle())
    asked=[]; adaptive=0
    for _ in range(16):
        row,case=store.get(key,'owner')
        assert case.triage['status']=='ready'
        for probabilities in case.triage['posterior'].values():
            assert sum(probabilities.values())==pytest.approx(1)
        if case.state=='CONFIRMATION':
            store.mutate(key,'owner',row['revision'],'submit')
            break
        decision=next(d for d in case.decisions if d['question_id'] not in case.evidence)
        assert decision['question_id'] not in asked
        asked.append(decision['question_id'])
        saved=deepcopy(decision)
        assert Store(store.path).get(key,'owner')[1].decisions[-1]==saved
        if decision['reason_type']=='information_gain':
            adaptive+=1
            assert decision['question_id']==decision['ranking'][0]['question_id']
            assert decision['score']>=.01
            answer=None
        else:
            answer=decision['question_id']=='issue_ongoing'
        store.mutate(key,'owner',row['revision'],'answer',decision['question_id'],answer)
    else:
        pytest.fail('Intake did not terminate')
    assert adaptive>0
    assert Store(store.path).get(key,'owner')[1].state=='SUBMITTED'


def test_impossible_evidence_is_reported(toy):
    invalid_for_answer=deepcopy(toy)
    invalid_for_answer['probabilities']['flag']=[[1.,0.],[1.,0.]]
    with pytest.raises(ValueError,match='impossible'):
        Bayesian(invalid_for_answer).posterior({'flag':True})
