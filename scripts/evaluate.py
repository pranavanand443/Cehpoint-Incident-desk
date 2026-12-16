"""Frozen, paired held-out comparison. Never fits models or updates parameters."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from app.domain.definitions import ROOT
from app.inference.classifier import Classifier
from app.inference.bayes import Bayesian
from scripts.validate_dataset import validate


def category_choice(distribution):
    return min(distribution, key=lambda k: (-distribution[k], k))


def severity_choice(distribution):
    """Lower posterior median minimizes expected absolute ordinal error."""
    cumulative = 0
    for label in sorted(distribution, key=int):
        cumulative += distribution[label]
        if cumulative >= .5:
            return int(label)
    return int(max(distribution, key=int))


def metrics(rows):
    errors = [abs(r['predicted_severity']-r['severity']) for r in rows]
    labels = sorted({r['category'] for r in rows})
    return {'count':len(rows),
            'category_accuracy':sum(r['predicted_category']==r['category'] for r in rows)/len(rows),
            'severity_mae':sum(errors)/len(rows),
            'severity_underestimates':sum(r['predicted_severity']<r['severity'] for r in rows),
            'per_category':{c:{'count':sum(r['category']==c for r in rows),
                'correct':sum(r['category']==c and r['predicted_category']==c for r in rows)} for c in labels},
            'confusion':{c:{p:sum(r['category']==c and r['predicted_category']==p for r in rows) for p in labels} for c in labels}}


def evaluate(provisional=False, output=None):
    status = validate(require_reviewed=not provisional)
    sources = ['data/incidents.jsonl','data/manifest.json','models/classifier.json',
               'models/network.json','models/encoder_manifest.json','scripts/evaluate.py']
    frozen = {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in sources}
    artifact = json.loads((ROOT/'models/classifier.json').read_text())
    if artifact['dataset_sha256'] != frozen['data/incidents.jsonl']:
        raise ValueError('Dataset differs from trained artifact. Reconcile before evaluation.')
    if artifact['provisional'] and not provisional:
        raise ValueError('Artifact is provisional; use --provisional or reviewed retraining.')
    # Verify the exact encoder weights, not just its manifest.
    for path, expected in artifact['encoder']['files_sha256'].items():
        if hashlib.sha256((ROOT/'models/encoder'/path).read_bytes()).hexdigest() != expected:
            raise ValueError('Encoder checksum mismatch')
    rows = [json.loads(line) for line in (ROOT/'data/incidents.jsonl').read_text().splitlines()]
    test = [r for r in rows if r['split']=='test']
    used = set(artifact['train_ids']) | set(artifact['calibration_ids'])
    if used & {r['id'] for r in test}:
        raise ValueError('Test ID leakage')
    classifier = Classifier(artifact)
    network = Bayesian(json.loads((ROOT/'models/network.json').read_text()))
    predictions = {name:[] for name in ('classifier','network','hybrid')}
    for row in test:
        text = classifier.score(row['report'])
        arms = {'classifier':text, 'network':network.posterior(row['evidence']),
                'hybrid':network.posterior(row['evidence'],text['category'],artifact['text_prior'])}
        for name, posterior in arms.items():
            predictions[name].append({'id':row['id'],'family':row['scenario_family'],
                'category':row['category'],'severity':row['severity'],
                'predicted_category':category_choice(posterior['category']),
                'predicted_severity':severity_choice(posterior['severity']), 'posterior':posterior})
    result = {'created_at':datetime.now(timezone.utc).isoformat(),
        'provisional':artifact['provisional'] or not status['checkpoint_complete'], 'frozen_sha256':frozen,
        'method':{'category':'argmax, lexical ties','severity':'lower posterior median, scale 1–4',
                  'structured_evidence':'Identical full available labeled evidence for network and hybrid; unknown omitted',
                  'fusion_alpha':.5,'hard_rules':'Excluded from all model metrics; separately tested as operational overrides',
                  'tuning':'No parameters fit or changed by this evaluator'},
        'test_count':len(test),'test_families':len({r['scenario_family'] for r in test}),
        'metrics':{name:metrics(values) for name,values in predictions.items()},'predictions':predictions}
    review_path=ROOT/'data/review/assistant-review.json'
    if review_path.exists():
        review=json.loads(review_path.read_text())
        if review['dataset_sha256']!=frozen['data/incidents.jsonl']:
            raise ValueError('Assistant review belongs to a different dataset')
        result['review']={'reviewer':review['reviewer'],'records_checked':review['records_checked'],
                         'candidate_review_status':review['candidate_review_status'],
                         'holdout_status':'Previously exposed split reused after policy-based data corrections; descriptive comparison, not a new blind test'}
    destination = Path(output) if output else ROOT/'docs/evidence/evaluation.json'
    destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_text(json.dumps(result,indent=2)+'\n')
    lines = ['# Held-out evaluation — provisional', '',
        'Candidate review of the synthetic dataset is pending. These results are engineering evidence, not real-world performance claims.', '',
        '| Arm | Cases | Category accuracy | Severity MAE (1–4) | Severity underestimates |',
        '| --- | ---: | ---: | ---: | ---: |']
    for name,m in result['metrics'].items():
        lines.append(f"| {name} | {m['count']} | {m['category_accuracy']:.1%} | {m['severity_mae']:.3f} | {m['severity_underestimates']} |")
    lines += ['', '## Method and limitations', '',
        'Training uses 180 reports and calibration uses 60; the held-out set has 60 reports from 12 scenario families. Five templated variants per family are correlated; the effective evaluation size is much smaller than 60 independent incidents. Related scenario groups stay in one split. Confidence intervals treating reports as independent would be misleading.', '',
        'The classifier predicts category and ordinal severity from text only. The network uses all available structured evidence. The hybrid uses exactly the same evidence plus the prior-corrected category text signal, tempered by 0.5. Missing evidence remains unknown. Category uses argmax with lexical ties; severity uses the lower posterior median, which minimizes expected absolute error. Hard escalation rules do not inflate these model metrics; they are verified independently in workflow tests.', '',
        'The report saves each prediction, confusion matrices, per-category errors and SHA-256 hashes of frozen inputs in `evidence/evaluation.json`. No test labels are used to train, calibrate or choose parameters. The evaluator is rerunnable and does not modify model artifacts. Test results are now exposed: future tuning requires a new untouched holdout for an unbiased final claim.', '',
        'Severity calibration previously reached its upper temperature bound and is weak. Synthetic labels and structured evidence reflect the same authoring assumptions as the network; results may favor structured-evidence methods and do not establish generalization. There is no promise that the hybrid beats either baseline.', '',
        '## Reproduce', '',
        '```sh', 'HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python -m scripts.evaluate --provisional', '```', '',
        'Complete candidate review before final assessed retraining. If review changes labels or reports, preserve this run and explicitly document the changed dataset and evaluation limitations.']
    if review_path.exists():
        lines[0]='# Post-review evaluation — provisional'
        lines[2]='Assistant review checked all 300 rendered records and corrected 25 records across five families. Candidate acceptance is still pending. The original test results were already inspected before these policy-based corrections: this is a descriptive rerun on the same frozen split, not a new blind held-out result. Original artifacts and scores are preserved under `evidence/baseline-v1/`. No hyperparameter or fusion-weight tuning was performed.'
    (ROOT/'docs/EVALUATION.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'provisional':result['provisional'],'metrics':result['metrics']},indent=2))

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--provisional',action='store_true')
    parser.add_argument('--output')
    args=parser.parse_args()
    evaluate(args.provisional,args.output)
