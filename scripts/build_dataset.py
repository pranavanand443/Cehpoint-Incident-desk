"""Deterministically expand authored scenarios; never overwrite candidate decisions."""
import json
import random
from hashlib import sha256
from pathlib import Path
from collections import Counter
from app.domain.definitions import ROOT, load_bundle
from app.domain.dataset import validate_records, summary, record_hash, similarity_flags

# Conservative groups cover related story premises, even across category boundaries.
RELATED = [
    ['PH03', 'PH05', 'PH06', 'PH08', 'PH10', 'AC07'],
    ['AC01', 'AC03', 'OT06'], ['AC02', 'AC04'], ['AC08', 'AC09', 'AC10'],
    ['MA01', 'MA02'], ['MA07', 'MA08', 'MA09'],
    ['DE01', 'DE03', 'DE09'], ['DE04', 'DE07'], ['DE06', 'DE08'],
    ['AV02', 'AV07'], ['AV08', 'AV09', 'AV10'],
]
VARIANTS = ['plain', 'impact_first', 'ticket', 'informal', 'request']
EVIDENCE_KEYS = ['ransom_locked_files', 'exposed_information', 'unauthorized_account_activity',
    'important_service_unavailable', 'issue_ongoing', 'multiple_people_affected',
    'clicked_suspicious_link', 'entered_credentials', 'suspicious_download', 'unable_to_work']


def variants(s):
    a, b, c = s['situation'], s['observation'], s['impact']
    return [f'{a}. {b}. {c}.',
            f'{c}. What happened: {a[0].lower() + a[1:]}. {b}.',
            f'Problem reported: {a}.\nWhat I noticed: {b}.\nEffect on work: {c}.',
            f'Hi, can someone chek this? {a}. {c}. Also, {b[0].lower() + b[1:]}.',
            f'Please help me understand what to do next. {b}. {a}. For context, {c[0].lower() + c[1:]}.']


def assign_splits(scenarios):
    group_for = {s['id']: s['id'] for s in scenarios}
    for related in RELATED:
        for family in related:
            group_for[family] = 'GROUP-' + related[0]
    groups = {}
    for s in scenarios:
        groups.setdefault(group_for[s['id']], []).append(s)
    rng = random.Random(42)
    best = None
    # Exact 36/12/12 family counts, while never breaking a conservative leakage group.
    for _ in range(20000):
        order = list(groups)
        rng.shuffle(order)
        capacity = {'train': 36, 'calibration': 12, 'test': 12}
        assignments = {}
        for group in order:
            options = [p for p, cap in capacity.items() if cap >= len(groups[group])]
            if not options:
                break
            chosen = rng.choices(options, weights=[capacity[p] for p in options])[0]
            capacity[chosen] -= len(groups[group])
            assignments[group] = chosen
        if any(capacity.values()):
            continue
        score = 0
        for part, target in [('train', 6), ('calibration', 2), ('test', 2)]:
            members = [s for g, split in assignments.items() if split == part for s in groups[g]]
            counts = Counter(s['category'] for s in members)
            if len(counts) != 6 or {s['severity'] for s in members} != {1, 2, 3, 4}:
                break
            score += sum((count - target) ** 2 for count in counts.values())
        else:
            if best is None or score < best[0]:
                best = (score, assignments)
                if score == 0:
                    break
    if best is None:
        raise ValueError('No valid grouped split found; do not separate related scenarios')
    return group_for, best[1]


def build():
    definitions = load_bundle()
    source_path = ROOT / 'data/source/scenarios.json'
    scenarios = json.loads(source_path.read_text())
    if len(scenarios) != 60 or len({s['id'] for s in scenarios}) != 60:
        raise ValueError('Expected 60 distinct authored scenarios')
    group_for, splits = assign_splits(scenarios)
    existing_path = ROOT / 'data/incidents.jsonl'
    if existing_path.exists():
        previous = [json.loads(line) for line in existing_path.read_text().splitlines()]
        old_families = {r['scenario_family'] for r in previous}
        if old_families != {s['id'] for s in scenarios}:
            raise ValueError('Family membership changed; explicitly version the split before rebuilding')
        splits = {}
        for row in previous:
            if group_for[row['scenario_family']] != row['leakage_group']:
                raise ValueError('Leakage groups changed; explicitly version the split before rebuilding')
            group = row['leakage_group']
            if group in splits and splits[group] != row['split']:
                raise ValueError('Existing group crosses split boundaries')
            splits[group] = row['split']

    keys = [q.id for q in definitions.questions.questions]
    if keys != EVIDENCE_KEYS:
        raise ValueError('Question order/schema changed; explicitly migrate the source evidence vectors')
    rows = []
    for s in scenarios:
        values = ''.join(s['evidence'].split())
        if len(values) != len(keys) or set(values) - set('TF?'):
            raise ValueError(f"Bad evidence vector: {s['id']} {values}")
        evidence = dict(zip(keys, [dict(T=True, F=False, **{'?': None})[v] for v in values]))
        for index, (style, report) in enumerate(zip(VARIANTS, variants(s)), 1):
            rows.append(dict(id=f"SYN-{s['id']}-{index}", report=report,
                category=s['category'], severity=s['severity'], evidence=evidence,
                scenario_family=s['id'], leakage_group=group_for[s['id']],
                split=splits[group_for[s['id']]], variant=style, rationale=s['rationale'],
                provenance='AI-assisted synthetic scenario; deterministic report variant',
                candidate_review='pending'))
    records = validate_records(rows, definitions)
    content = ''.join(json.dumps(r.model_dump(), ensure_ascii=False) + '\n' for r in records)
    data_path = ROOT / 'data/incidents.jsonl'
    data_path.write_text(content)
    manifest = {'version': 'synthetic-v2-assistant-reviewed', 'seed': 42,
                'config_hash': definitions.fingerprint,
                'source_sha256': sha256(source_path.read_bytes()).hexdigest(),
                'dataset_sha256': sha256(content.encode()).hexdigest(),
                'review_status': 'pending_candidate_review',
                'split_method': 'whole leakage groups; balance labels only; no model scores',
                'counts': summary(records),
                'records': {r.id: {'sha256': record_hash(r), 'split': r.split,
                            'family': r.scenario_family, 'group': r.leakage_group} for r in records}}
    (ROOT / 'data/manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    audit = {'method': 'family plain-text word-bigram Jaccard >= 0.38, excluding same group',
             'limitations': 'Lexical audit cannot rule out semantic leakage; candidate review required.',
             'flags': similarity_flags(records)}
    (ROOT / 'data/review/similarity-audit.json').write_text(json.dumps(audit, indent=2) + '\n')
    print(json.dumps(manifest['counts'], indent=2))


if __name__ == '__main__':
    build()
