"""Combine local text signals, pinned network tables and deterministic question policy."""
from functools import lru_cache
import hashlib
import json
import logging
from app.domain.definitions import ROOT
from app.domain.workflow import record
from app.inference.classifier import Classifier
from app.inference.bayes import Bayesian, NetworkRegistry, fingerprint

logger=logging.getLogger('desk.triage')


@lru_cache(maxsize=16)
def network(serialized):
    return Bayesian(json.loads(serialized))


class Triage:
    def __init__(self, classifier, registry):
        self.classifier=classifier
        self.registry=registry
        self.model_version=hashlib.sha256(json.dumps(classifier.artifact,sort_keys=True).encode()).hexdigest()

    @classmethod
    def load(cls, database):
        artifact=json.loads((ROOT/'models/classifier.json').read_text())
        for path, expected in artifact['encoder']['files_sha256'].items():
            actual=hashlib.sha256((ROOT/'models/encoder'/path).read_bytes()).hexdigest()
            if actual!=expected:
                raise ValueError('Encoder checksum mismatch')
        registry=NetworkRegistry(database)
        if registry.active() is None:
            registry.publish(json.loads((ROOT/'models/network.json').read_text()),'initial-training')
        return cls(Classifier(artifact),registry)

    def begin(self, case):
        tables=self.registry.active()
        prediction=self.classifier.score(case.report)
        case.triage={'status':'ready','provisional':self.classifier.artifact['provisional'],
                     'model_version':self.model_version, 'network_version':fingerprint(tables),
                     'network':tables, 'text':prediction,
                     'text_prior':self.classifier.artifact['text_prior'], 'fusion_alpha':.5}

    def advance(self, case, engine):
        data=case.triage
        bn=network(json.dumps(data['network'],sort_keys=True))
        posterior=bn.posterior(case.evidence,data['text']['category'],data['text_prior'])
        data['posterior']=posterior
        data['status']='ready'
        record(case,'posterior_updated',posterior=posterior, model_version=data['model_version'],
               network_version=data['network_version'],evidence=dict(case.evidence),provisional=data['provisional'])
        if case.state=='REQUIRED_CHECKS':
            pending=engine.next_required_question(case)
            if pending is not None:
                pending.setdefault('posterior_before',posterior)
                pending.setdefault('model_version',data['model_version'])
                pending.setdefault('network_version',data['network_version'])
                return
            engine.transition(case,'checks_complete')
        existing=next((d for d in case.decisions if d['question_id'] not in case.evidence),None)
        if existing is not None:
            return  # Preserve the actual decision already presented to the reporter.
        ranking=bn.rank(engine.definitions.questions.questions,case.evidence,data['text']['category'],data['text_prior'])
        data['ranking']=ranking
        adaptive=sum(not q.required and q.id in case.evidence for q in engine.definitions.questions.questions)
        if not ranking or ranking[0]['score']<.01 or adaptive>=6:
            record(case,'adaptive_questions_complete',reason='No eligible question exceeds the information-gain threshold, or the question limit was reached.',ranking=ranking)
            case.questioning_complete=True
            engine.transition(case,'finish_questions')
            return
        chosen=next(q for q in engine.definitions.questions.questions if q.id==ranking[0]['question_id'])
        decision={'question_id':chosen.id,'text':chosen.text,'reason_type':'information_gain',
                  'reason':'Based on your answers so far, this follow-up should help us understand the type of incident and its impact.',
                  'score':ranking[0]['score'],'ranking':ranking, 'posterior_before':posterior,
                  'config_hash':engine.definitions.fingerprint, 'question_version':engine.definitions.questions.version,
                  'model_version':data['model_version'],'network_version':data['network_version'],
                  'evidence_at_ask':dict(case.evidence)}
        case.decisions.append(decision)
        record(case,'question_asked',decision=decision)
