"""Fit on training families, calibrate on calibration families; never score test reports."""
import argparse
import hashlib
import json
import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import softmax
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from app.domain.definitions import ROOT
from app.inference.classifier import Encoder
from scripts.validate_dataset import validate


def fit_temperature(logits, y):
    objective = lambda log_t: log_loss(y, softmax(logits / np.exp(log_t), axis=1), labels=list(range(logits.shape[1])))
    result = minimize_scalar(objective, bounds=(-3, 3), method='bounded')
    if not result.success:
        raise ValueError('Temperature calibration failed')
    return float(np.exp(result.x))


def diagnostics(probs, y):
    onehot = np.eye(probs.shape[1])[y]
    bins = []
    confidence = probs.max(axis=1)
    correct = probs.argmax(axis=1) == y
    for low in np.arange(0, 1, .2):
        mask = (confidence >= low) & (confidence < low+.2 if low < .8 else confidence <= 1)
        bins.append({'lower': float(low), 'count': int(mask.sum()),
                     'confidence': float(confidence[mask].mean()) if mask.any() else None,
                     'accuracy': float(correct[mask].mean()) if mask.any() else None})
    return {'log_loss': float(log_loss(y, probs, labels=list(range(probs.shape[1])))),
            'multiclass_brier': float(np.mean(np.sum((probs-onehot)**2, axis=1))), 'reliability_bins': bins}


def train(provisional=False):
    status = validate(require_reviewed=not provisional)
    rows = [json.loads(s) for s in (ROOT/'data/incidents.jsonl').read_text().splitlines()]
    train = [r for r in rows if r['split']=='train']
    calibration = [r for r in rows if r['split']=='calibration']
    encoder = Encoder()
    x = encoder.encode([r['report'] for r in train])
    xc = encoder.encode([r['report'] for r in calibration])
    heads, metrics = {}, {}
    for name in ['category', 'severity']:
        model = LogisticRegression(C=1.0, max_iter=2000, random_state=42)
        model.fit(x, [r[name] for r in train])
        labels = model.classes_.tolist()
        logits = model.decision_function(xc)
        y = np.array([labels.index(r[name]) for r in calibration])
        temperature = fit_temperature(logits, y)
        heads[name] = {'classes': [str(c) for c in labels], 'coefficients': model.coef_.tolist(),
                       'intercepts': model.intercept_.tolist(), 'temperature': temperature}
        metrics[name] = {'before': diagnostics(softmax(logits,axis=1), y),
                         'after': diagnostics(softmax(logits/temperature,axis=1), y)}
    artifact = {'version': 'linear-embedding-v1', 'provisional': not status['checkpoint_complete'],
                'encoder': json.loads((ROOT/'models/encoder_manifest.json').read_text()),
                'dataset_sha256': hashlib.sha256((ROOT/'data/incidents.jsonl').read_bytes()).hexdigest(),
                'preprocessing': 'wordpiece chunks of 224, no overlap; unit vectors averaged and renormalized',
                'train_ids': [r['id'] for r in train], 'calibration_ids': [r['id'] for r in calibration],
                'text_prior': {c: sum(r['category']==c for r in train)/len(train) for c in heads['category']['classes']},
                'heads': heads, 'calibration_fit_diagnostics': metrics}
    (ROOT/'models/classifier.json').write_text(json.dumps(artifact,indent=2)+'\n')
    print(json.dumps({'provisional': artifact['provisional'], 'train':len(train), 'calibration':len(calibration),
                     'temperatures': {k:v['temperature'] for k,v in heads.items()}, 'test_scored':0},indent=2))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--provisional',action='store_true')
    train(parser.parse_args().provisional)
