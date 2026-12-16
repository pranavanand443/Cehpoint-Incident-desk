import json
from concurrent.futures import ThreadPoolExecutor
from app.domain.definitions import ROOT, load_bundle
from app.domain.dataset import validate_records, record_hash
from app.inference.bayes import Bayesian
from scripts.validate_dataset import validate
import pytest


def test_assistant_review_is_complete_and_not_candidate_acceptance():
    review=json.loads((ROOT/'data/review/assistant-review.json').read_text())
    records=validate_records([json.loads(s) for s in (ROOT/'data/incidents.jsonl').read_text().splitlines()],load_bundle())
    assert review['records_checked']==300 and review['families_checked']==60
    assert len(review['changes'])==25
    assert {r.id:record_hash(r) for r in records}=={r['id']:r['sha256'] for r in review['decisions']}
    assert not any(r['candidate_acceptance'] for r in review['decisions'])
    with pytest.raises(ValueError,match='Candidate acceptance is incomplete'):
        validate(require_reviewed=True)


def test_virtual_evidence_queries_are_isolated_between_threads():
    tables={'states':{'category':['a','b'],'severity':['1','2'],'flag':['no','yes']},
            'parents':{'category':[],'severity':['category'],'flag':['category']},
            'probabilities':{'category':[[.6,.4]],'severity':[[.9,.1],[.2,.8]],'flag':[[.8,.2],[.1,.9]]}}
    network=Bayesian(tables)
    def query(i):
        signal={'a':.1,'b':.9} if i%2 else {'a':.9,'b':.1}
        return network.query('category',{},signal,{'a':.6,'b':.4},alpha=1)['b']
    with ThreadPoolExecutor(max_workers=4) as executor:
        results=list(executor.map(query,range(24)))
    assert results==pytest.approx([.9 if i%2 else .1 for i in range(24)])


def test_withdrawn_answer_is_not_presented_as_reporter_uncertainty():
    from app.domain.workflow import Case, answer_text
    case=Case('Synthetic',evidence={'entered_credentials':None})
    case.history=[{'event':'answer_invalidated','question_id':'entered_credentials'}]
    assert answer_text(case,'entered_credentials')=='No longer applicable after correction'
    case.history.append({'event':'answer_accepted','question_id':'entered_credentials'})
    assert answer_text(case,'entered_credentials')=='Not sure'
