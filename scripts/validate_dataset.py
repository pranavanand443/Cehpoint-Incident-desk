"""Validate generated data, provenance hashes, split manifest and candidate review."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
from app.domain.definitions import ROOT, load_bundle
from app.domain.dataset import validate_records, summary, record_hash


def validate_review(payload, records, dataset_hash):
    if set(payload) != {'dataset_sha256', 'decisions'} or payload['dataset_sha256'] != dataset_hash:
        raise ValueError('Review belongs to a different dataset version')
    by_id = {r.id: r for r in records}
    seen = set()
    for item in payload['decisions']:
        if set(item) != {'id', 'sha256', 'decision', 'note'}:
            raise ValueError('Invalid review fields')
        key = item['id']
        if key not in by_id or key in seen:
            raise ValueError('Unknown or duplicate reviewed ID')
        seen.add(key)
        if item['sha256'] != record_hash(by_id[key]):
            raise ValueError('Reviewed record changed; review again')
        if item['decision'] not in ('accepted', 'needs_changes'):
            raise ValueError('Invalid review decision')
        if not isinstance(item['note'], str) or len(item['note']) > 2000:
            raise ValueError('Invalid review note')
        if item['decision'] == 'needs_changes' and not item['note'].strip():
            raise ValueError('Requested changes need a note')
    return {kind: sum(d['decision'] == kind for d in payload['decisions'])
            for kind in ('accepted', 'needs_changes')}


def validate(directory=ROOT / 'data', require_reviewed=False):
    definitions = load_bundle()
    content = (directory / 'incidents.jsonl').read_bytes()
    records = validate_records([json.loads(line) for line in content.splitlines()], definitions)
    manifest = json.loads((directory / 'manifest.json').read_text())
    digest = sha256(content).hexdigest()
    if manifest['dataset_sha256'] != digest:
        raise ValueError('Dataset checksum differs from manifest; rebuild after intentional source edits')
    if manifest['config_hash'] != definitions.fingerprint:
        raise ValueError('Configuration changed since dataset generation')
    if manifest['source_sha256'] != sha256((directory / 'source/scenarios.json').read_bytes()).hexdigest():
        raise ValueError('Authored source changed; rebuild and review')
    expected = {r.id: {'sha256': record_hash(r), 'split': r.split,
                      'family': r.scenario_family, 'group': r.leakage_group} for r in records}
    if manifest['records'] != expected or manifest['counts'] != summary(records):
        raise ValueError('Manifest metadata does not match dataset')
    counts = summary(records)
    reviews = {'accepted': 0, 'needs_changes': 0}
    path = directory / 'review/candidate-decisions.json'
    if path.exists():
        reviews = validate_review(json.loads(path.read_text()), records, digest)
    counts['candidate_reviewed'] = reviews['accepted'] + reviews['needs_changes']
    counts['review'] = {**reviews, 'pending': len(records) - counts['candidate_reviewed']}
    counts['technical_validation'] = 'passed'
    counts['checkpoint_complete'] = reviews['accepted'] == len(records)
    if require_reviewed and not counts['checkpoint_complete']:
        raise ValueError('Candidate acceptance is incomplete; do not mark checkpoint passed or train a final model')
    return counts


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--require-reviewed', action='store_true')
    parser.add_argument('--import-review', type=Path, help='Import candidate-exported decisions; never generated approvals')
    args = parser.parse_args()
    if args.import_review:
        validate()
        payload = json.loads(args.import_review.read_text())
        records = validate_records([json.loads(s) for s in (ROOT / 'data/incidents.jsonl').read_text().splitlines()], load_bundle())
        digest = sha256((ROOT / 'data/incidents.jsonl').read_bytes()).hexdigest()
        validate_review(payload, records, digest)
        destination = ROOT / 'data/review/candidate-decisions.json'
        if destination.exists():
            raise SystemExit('A review already exists; preserve it and reconcile updates before replacing it.')
        destination.write_text(json.dumps(payload, indent=2) + '\n')
    print(json.dumps(validate(require_reviewed=args.require_reviewed), indent=2))
