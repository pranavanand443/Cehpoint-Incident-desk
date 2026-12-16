"""Reproducible local evidence: fresh score, posterior update, ranking and rejection."""
import json
import tempfile
from copy import deepcopy
from pathlib import Path
from app.domain.definitions import ROOT, load_bundle
from app.inference.classifier import Classifier
from app.inference.bayes import Bayesian, NetworkRegistry

if __name__=='__main__':
    classifier=Classifier(json.loads((ROOT/'models/classifier.json').read_text()))
    report='Synthetic example: I opened a strange invoice link and entered my work password. New messages are being sent from my account without my permission.'
    scored=classifier.score(report)
    bn=Bayesian(json.loads((ROOT/'models/network.json').read_text()))
    prior=classifier.artifact['text_prior']
    before=bn.posterior({},scored['category'],prior)
    evidence={'ransom_locked_files':False,'exposed_information':None,'unauthorized_account_activity':True,
              'important_service_unavailable':False,'issue_ongoing':True,'multiple_people_affected':False}
    after=bn.posterior(evidence,scored['category'],prior)
    ranking=bn.rank(load_bundle().questions.questions,evidence,scored['category'],prior)
    with tempfile.TemporaryDirectory() as directory:
        registry=NetworkRegistry(Path(directory)/'tables.sqlite'); registry.publish(bn.tables,'demo')
        invalid=deepcopy(bn.tables); invalid['probabilities']['category'][0]=[.5]*6
        try:
            registry.publish(invalid,'demo-invalid')
            raise AssertionError('Invalid table was accepted')
        except ValueError as exc:
            rejected=str(exc)
    result={'fresh_report':report,'provisional':classifier.artifact['provisional'],'text_prediction':scored,
            'posterior_before':before,'evidence':evidence,'posterior_after':after,'ranking':ranking,
            'invalid_edit_rejected':rejected,'network_version':bn.version,'test_set_used':False}
    print(json.dumps(result,indent=2))
