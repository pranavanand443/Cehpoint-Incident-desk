"""Deterministic workflow foundation. Inference is deliberately not simulated."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from app.domain.definitions import Bundle


class WorkflowError(ValueError):
    pass


@dataclass
class Case:
    report: str
    state: str = 'DRAFT'
    evidence: dict[str, bool | None] = field(default_factory=dict)
    escalations: dict[str, dict] = field(default_factory=dict)
    decisions: list[dict] = field(default_factory=list)
    history: list[dict] = field(default_factory=list)
    triage: dict = field(default_factory=dict)
    confirmed: bool = False
    questioning_complete: bool = False

    @property
    def severity_floor(self):
        return max((r['severity_floor'] for r in self.escalations.values()), default=1)


def record(case: Case, event: str, **detail: Any):
    case.history.append({'sequence': len(case.history) + 1, 'event': event,
                         'at': datetime.now(timezone.utc).isoformat(), **detail})


class Engine:
    def __init__(self, definitions: Bundle):
        self.definitions = definitions

    def mandatory_answered(self, case):
        return all(q.id in case.evidence for q in self.definitions.questions.questions if q.required)

    def transition(self, case: Case, event: str, *, analyst_authenticated=False):
        edge = next((e for e in self.definitions.workflow.transitions
                     if e.source == case.state and e.event == event), None)
        if edge is None:
            raise WorkflowError('This action is not available in the current state.')
        guards = {
            'report_present': bool(case.report.strip()) and len(case.report) <= 10000,
            'mandatory_answered': self.mandatory_answered(case),
            'questioning_complete': self.mandatory_answered(case) and case.questioning_complete,
            'reporter_confirmed': self.mandatory_answered(case) and case.confirmed,
            'analyst_authenticated': analyst_authenticated,
        }
        if not guards[edge.guard]:
            raise WorkflowError(f'Required condition has not been met: {edge.guard}')
        previous = case.state
        case.state = edge.target
        record(case, event, previous=previous, current=case.state,
               workflow_version=self.definitions.workflow.version)

    def next_required_question(self, case: Case):
        if case.state != 'REQUIRED_CHECKS':
            raise WorkflowError('Required questions are unavailable in this state.')
        for question in self.definitions.questions.questions:
            if question.required and question.id not in case.evidence:
                existing = next((d for d in case.decisions if d['question_id'] == question.id), None)
                if existing:
                    return existing
                decision = {'question_id': question.id, 'text': question.text,
                            'reason_type': 'workflow_required', 'reason': question.reason,
                            'config_hash': self.definitions.fingerprint,
                            'question_version': self.definitions.questions.version,
                            'evidence_at_ask': dict(case.evidence), 'score': None}
                case.decisions.append(decision)
                record(case, 'question_asked', decision=decision)
                return decision
        return None

    def answer(self, case: Case, question_id: str, answer: bool | None):
        if case.state not in {'REQUIRED_CHECKS', 'ADAPTIVE_QUESTIONS', 'CONFIRMATION'}:
            raise WorkflowError('Answers cannot be changed in this state.')
        if answer is not None and type(answer) is not bool:
            raise WorkflowError('Choose yes, no or not sure.')
        if not any(d['question_id'] == question_id for d in case.decisions):
            raise WorkflowError('This question has not been asked.')
        previous = case.evidence.get(question_id)
        case.evidence[question_id] = answer
        case.confirmed = False
        record(case, 'answer_accepted', question_id=question_id, answer=answer, previous=previous)
        for rule in self.definitions.rules.rules:
            if all(case.evidence.get(k) is v for k, v in rule.when.items()):
                if rule.id not in case.escalations:
                    match = {**rule.model_dump(), 'rule_version': self.definitions.rules.version,
                             'evidence': {k: case.evidence[k] for k in rule.when}}
                    case.escalations[rule.id] = match
                    record(case, 'escalated', rule=match)
        if answer is None:
            record(case, 'manual_review_needed', question_id=question_id,
                   reason='The reporter could not verify a required safety fact.')


def example_trace(definitions: Bundle):
    engine = Engine(definitions)
    case = Case('Synthetic incident: my files are locked and a message asks for payment.',
                state=definitions.workflow.start)
    engine.transition(case, 'start')
    while question := engine.next_required_question(case):
        engine.answer(case, question['question_id'], question['question_id'] == 'ransom_locked_files')
    engine.transition(case, 'checks_complete')
    # No invented model output: this trace stops at the inference boundary.
    return {'scope': 'Executable mandatory-check trace; no inference or persistence yet',
            'config_hash': definitions.fingerprint, 'state': case.state,
            'severity_floor': case.severity_floor, 'history': case.history,
            'escalations': case.escalations, 'decisions': case.decisions}


def answer_text(case, question_id):
    """Distinguish an explicit abstention from evidence withdrawn after a correction."""
    if question_id not in case.evidence:
        return 'Unanswered'
    latest=next((e for e in reversed(case.history)
                 if e.get('question_id')==question_id and e['event'] in {'answer_accepted','answer_invalidated'}),None)
    if latest and latest['event']=='answer_invalidated':
        return 'No longer applicable after correction'
    value=case.evidence[question_id]
    return 'Not sure' if value is None else 'Yes' if value else 'No'
