"""Local elapsed-time acknowledgment targets, not contractual SLAs."""
from datetime import datetime, timedelta, timezone
import json
import os


def targets():
    values=json.loads(os.environ.get('DESK_ACK_MINUTES') or '{"1":1440,"2":240,"3":60,"4":15}')
    if set(values) != {'1','2','3','4'} or any(type(v) is not int or v<=0 for v in values.values()):
        raise ValueError('DESK_ACK_MINUTES needs positive integer minutes for severities 1–4')
    return values


def response_status(case, minutes, now=None):
    severity=case.severity_floor
    distribution=case.triage.get('posterior',{}).get('severity',{})
    cumulative=0
    for label in sorted(distribution,key=int):
        cumulative+=distribution[label]
        if cumulative>=.5:
            severity=max(severity,int(label)); break
    start=next((e['at'] for e in case.history if e['event']=='escalated'),None)
    start=start or next((e['at'] for e in case.history if e['event']=='submit'),None)
    acknowledged=next((e['at'] for e in case.history if e['event'] in {'acknowledged','review'}),None)
    deadline=datetime.fromisoformat(start)+timedelta(minutes=minutes[str(severity)]) if start else None
    now=now or datetime.now(timezone.utc)
    return {'severity':severity,'started':start,'acknowledged':acknowledged,
            'deadline':deadline.isoformat() if deadline else None,
            'overdue':bool(deadline and not acknowledged and now>deadline)}
