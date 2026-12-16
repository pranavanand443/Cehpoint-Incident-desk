"""Bind assistant review notes to every rendered report; never approve as the candidate."""
import hashlib
import json
from datetime import datetime, timezone
from app.domain.definitions import ROOT, load_bundle
from app.domain.dataset import validate_records, record_hash
from scripts.build_dataset import variants, VARIANTS


def audit():
    source={s['id']:s for s in json.loads((ROOT/'data/source/scenarios.json').read_text())}
    notes=json.loads((ROOT/'data/review/assistant-family-notes.json').read_text())
    if set(notes)!=set(source):
        raise ValueError('Every source scenario needs an explicit assistant review note')
    content=(ROOT/'data/incidents.jsonl').read_bytes()
    records=validate_records([json.loads(line) for line in content.splitlines()],load_bundle())
    original=[json.loads(line) for line in (ROOT/'docs/evidence/baseline-v1/data/incidents.jsonl').read_text().splitlines()]
    old={r['id']:r for r in original}
    decisions=[]
    changed=[]
    for record in records:
        expected=variants(source[record.scenario_family])[VARIANTS.index(record.variant)]
        if record.report!=expected:
            raise ValueError(f'{record.id}: rendered variant lost or changed a source fact')
        if record.split!=old[record.id]['split'] or record.leakage_group!=old[record.id]['leakage_group']:
            raise ValueError('Previously exposed split membership must remain frozen')
        differences=[k for k in ('category','severity','evidence','rationale','report') if getattr(record,k)!=old[record.id][k]]
        if differences: changed.append({'id':record.id,'fields':differences})
        decisions.append({'id':record.id,'sha256':record_hash(record),'reviewer':'Codex assistant',
            'status':'assistant_checked','family_note':notes[record.scenario_family],
            'variant_check':f'{record.variant}: exact source-clause rendering verified',
            'candidate_acceptance':False})
    result={'reviewed_at':datetime.now(timezone.utc).isoformat(),'dataset_sha256':hashlib.sha256(content).hexdigest(),
        'method':'Assistant semantic review of all 60 source scenarios and five rendering transforms; exhaustive fact-preservation, schema, hard-rule and split checks on all 300 rendered records. Not 300 independent human acceptances.',
        'reviewer':'Codex assistant','candidate_review_status':'pending','records_checked':len(decisions),
        'families_checked':len(notes),'changes':changed,'decisions':decisions,
        'limitations':['Single-label synthetic taxonomy','Five correlated variants per family',
                      'Separately authored follow-up evidence can contain facts absent from text',
                      'Previously exposed test set; corrected-data metrics are descriptive, not a new blind evaluation']}
    (ROOT/'data/review/assistant-review.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'records_checked':len(decisions),'families_checked':len(notes),'changed_records':len(changed),'candidate_acceptance':False}))

if __name__=='__main__': audit()
