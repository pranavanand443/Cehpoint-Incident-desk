from copy import deepcopy
import json
import shutil
import pytest
from app.domain.definitions import ROOT, load_bundle
from app.domain.dataset import validate_records, record_hash
from scripts.validate_dataset import validate, validate_review


@pytest.fixture
def rows():
    return [json.loads(s) for s in (ROOT / 'data/incidents.jsonl').read_text().splitlines()]


@pytest.fixture
def unreviewed_data(tmp_path):
    destination = tmp_path / 'data'
    shutil.copytree(ROOT / 'data', destination, ignore=shutil.ignore_patterns('candidate-decisions.json'))
    return destination


def test_dataset_counts_and_group_integrity(unreviewed_data):
    result = validate(unreviewed_data)
    assert result['records'] == 300
    assert result['scenario_families'] == 60
    assert result['leakage_groups'] == 40
    assert [result['splits'][s]['records'] for s in ['train', 'calibration', 'test']] == [180, 60, 60]
    assert result['review'] == {'accepted': 0, 'needs_changes': 0, 'pending': 300}
    assert not result['checkpoint_complete']


@pytest.mark.parametrize('fault', ['count', 'duplicate_id', 'duplicate_text', 'unknown_category',
    'unknown_evidence', 'boolean_string', 'invalid_severity', 'credential_without_link',
    'rule_floor', 'split_leakage', 'variant_mismatch', 'false_review_claim'])
def test_bad_datasets_rejected(rows, fault):
    if fault == 'count': rows.pop()
    elif fault == 'duplicate_id': rows[1]['id'] = rows[0]['id']
    elif fault == 'duplicate_text': rows[1]['report'] = rows[0]['report'].upper()
    elif fault == 'unknown_category': rows[0]['category'] = 'ransomware'
    elif fault == 'unknown_evidence': rows[0]['evidence']['made_up'] = True
    elif fault == 'boolean_string': rows[0]['evidence']['issue_ongoing'] = 'false'
    elif fault == 'invalid_severity': rows[0]['severity'] = 0
    elif fault == 'credential_without_link': rows[0]['evidence']['entered_credentials'] = True
    elif fault == 'rule_floor': rows[0]['evidence']['ransom_locked_files'] = True
    elif fault == 'split_leakage': rows[0]['split'] = 'test' if rows[0]['split'] != 'test' else 'train'
    elif fault == 'variant_mismatch': rows[1]['severity'] = 2
    elif fault == 'false_review_claim': rows[0]['candidate_review'] = 'approved'
    with pytest.raises(ValueError): validate_records(rows, load_bundle())


def test_unknown_evidence_preserved(rows):
    records = validate_records(rows, load_bundle())
    assert any(v is None for r in records for v in r.evidence.values())


def test_missing_candidate_review_blocks_gate(unreviewed_data):
    with pytest.raises(ValueError, match='Candidate acceptance is incomplete'):
        validate(unreviewed_data, require_reviewed=True)


def test_changed_source_and_manifest_rejected(tmp_path):
    shutil.copytree(ROOT / 'data', tmp_path / 'data')
    source = tmp_path / 'data/source/scenarios.json'
    source.write_text(source.read_text() + ' ')
    with pytest.raises(ValueError, match='Authored source changed'):
        validate(tmp_path / 'data')


@pytest.mark.parametrize('fault', ['dataset_hash', 'record_hash', 'unknown_id', 'duplicate', 'missing_note'])
def test_invalid_review_rejected(rows, fault):
    records = validate_records(rows, load_bundle())
    item = dict(id=records[0].id, sha256=record_hash(records[0]), decision='accepted', note='')
    payload = {'dataset_sha256': 'fixture-digest', 'decisions': [item]}
    if fault == 'dataset_hash': payload['dataset_sha256'] = 'stale'
    elif fault == 'record_hash': item['sha256'] = 'stale'
    elif fault == 'unknown_id': item['id'] = 'unknown'
    elif fault == 'duplicate': payload['decisions'].append(deepcopy(item))
    elif fault == 'missing_note': item['decision'] = 'needs_changes'
    with pytest.raises(ValueError): validate_review(payload, records, 'fixture-digest')


def test_valid_review_is_counted_without_writing_approvals(rows):
    records = validate_records(rows, load_bundle())
    payload = {'dataset_sha256': 'fixture-digest', 'decisions': [dict(
        id=records[0].id, sha256=record_hash(records[0]), decision='needs_changes', note='Clarify the impact.') ]}
    assert validate_review(payload, records, 'fixture-digest') == {'accepted': 0, 'needs_changes': 1}


def test_review_pack_covers_every_record(rows):
    page = (ROOT / 'docs/DATASET_REVIEW.html').read_text()
    assert page.count('<article data-id=') == 300
    assert all(f'data-id="{r["id"]}"' in page for r in rows)
    assert 'No records are accepted automatically' in page
