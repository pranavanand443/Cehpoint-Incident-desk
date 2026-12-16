"""Dataset contracts and leakage checks; independent of training or inference."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import re
from typing import Literal
from pydantic import Field, StrictBool
from app.domain.definitions import Definition, Bundle


class IncidentRecord(Definition):
    id: str = Field(pattern=r'^SYN-[A-Z]{2}[0-9]{2}-[1-5]$')
    report: str = Field(min_length=30, max_length=10000)
    category: str
    severity: int = Field(ge=1, le=4)
    evidence: dict[str, StrictBool | None]
    scenario_family: str
    leakage_group: str
    split: Literal['train', 'calibration', 'test']
    variant: Literal['plain', 'impact_first', 'ticket', 'informal', 'request']
    rationale: str = Field(min_length=15)
    provenance: Literal['AI-assisted synthetic scenario; deterministic report variant']
    candidate_review: Literal['pending']


def record_hash(record: IncidentRecord):
    # Split membership is frozen too: review and downstream artifacts bind to exact contents.
    return sha256(json.dumps(record.model_dump(), sort_keys=True).encode()).hexdigest()


def normalized(text):
    return ' '.join(re.findall(r'\w+', text.casefold()))


def validate_records(rows, definitions: Bundle, expected_count=300):
    records = [IncidentRecord.model_validate(row) for row in rows]
    if len(records) != expected_count:
        raise ValueError(f'Expected {expected_count} reports, found {len(records)}')
    ids, texts = set(), set()
    families, groups = defaultdict(list), defaultdict(set)
    questions = {q.id for q in definitions.questions.questions}
    for record in records:
        if record.id in ids:
            raise ValueError('Duplicate report ID')
        ids.add(record.id)
        text = normalized(record.report)
        if text in texts:
            raise ValueError('Duplicate normalized report text')
        texts.add(text)
        if record.category not in definitions.taxonomy.categories:
            raise ValueError('Unknown incident category')
        if set(record.evidence) != questions:
            raise ValueError('Evidence keys must exactly match the question bank')
        if record.evidence['entered_credentials'] is True and record.evidence['clicked_suspicious_link'] is not True:
            raise ValueError('Credential-page evidence requires an opened link')
        for rule in definitions.rules.rules:
            if all(record.evidence[k] is v for k, v in rule.when.items()):
                if record.severity < rule.severity_floor:
                    raise ValueError(f'{record.id}: label conflicts with {rule.id} severity floor')
        families[record.scenario_family].append(record)
        groups[record.leakage_group].add(record.split)
    if any(len(splits) != 1 for splits in groups.values()):
        raise ValueError('Leakage group crosses split boundaries')
    for family, members in families.items():
        if len(members) != 5 or len({r.variant for r in members}) != 5:
            raise ValueError(f'{family}: expected five distinct report variants')
        signatures = {(r.category, r.severity, r.split, r.leakage_group,
                       json.dumps(r.evidence, sort_keys=True), r.rationale) for r in members}
        if len(signatures) != 1:
            raise ValueError('Scenario variants disagree on labels, evidence or split')
        if any(r.id.split('-')[1] != family for r in members):
            raise ValueError('ID and family disagree')
    for split in ('train', 'calibration', 'test'):
        part = [r for r in records if r.split == split]
        if {r.category for r in part} != set(definitions.taxonomy.categories):
            raise ValueError(f'{split}: missing category coverage')
        if {r.severity for r in part} != {1, 2, 3, 4}:
            raise ValueError(f'{split}: missing severity coverage')
    return records


def summary(records):
    result = {'records': len(records), 'scenario_families': len({r.scenario_family for r in records}),
              'leakage_groups': len({r.leakage_group for r in records}),
              'candidate_reviewed': 0, 'splits': {}}
    for split in ('train', 'calibration', 'test'):
        part = [r for r in records if r.split == split]
        result['splits'][split] = {'records': len(part),
            'families': len({r.scenario_family for r in part}),
            'groups': len({r.leakage_group for r in part}),
            'categories': dict(sorted(Counter(r.category for r in part).items())),
            'severities': {str(k): v for k, v in sorted(Counter(r.severity for r in part).items())}}
    return result


def similarity_flags(records, threshold=0.38):
    # Family-level word-bigram audit, not an embedding model or a guarantee of independence.
    families = {}
    for record in records:
        if record.variant == 'plain':
            words = normalized(record.report).split()
            families[record.scenario_family] = (record, set(zip(words, words[1:])))
    items = list(families.values())
    flags = []
    for index, (a, left) in enumerate(items):
        for b, right in items[index + 1:]:
            if a.leakage_group == b.leakage_group:
                continue
            score = len(left & right) / len(left | right)
            if score >= threshold:
                flags.append({'families': [a.scenario_family, b.scenario_family],
                              'splits': [a.split, b.split], 'bigram_jaccard': round(score, 4),
                              'status': 'needs_candidate_review'})
    return sorted(flags, key=lambda row: -row['bigram_jaccard'])
