from copy import deepcopy
import shutil
import sqlite3
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from app.domain.definitions import Bundle, ROOT, load_bundle
from app.domain.workflow import Case, Engine, WorkflowError, example_trace
from app.main import app


@pytest.fixture
def bundle():
    return load_bundle()


@pytest.mark.parametrize('fault', ['duplicate_state', 'unknown_target', 'unknown_guard',
    'ambiguous', 'unreachable', 'no_terminal', 'terminal_outgoing', 'duplicate_question',
    'optional_rule', 'unknown_parent', 'cycle', 'eligibility_cycle', 'invalid_severity'])
def test_invalid_definitions_rejected(bundle, fault):
    data = deepcopy(bundle.model_dump())
    w = data['workflow']
    if fault == 'duplicate_state': w['states'].append('DRAFT')
    elif fault == 'unknown_target': w['transitions'][0]['target'] = 'MISSING'
    elif fault == 'unknown_guard': w['transitions'][0]['guard'] = 'eval'
    elif fault == 'ambiguous': w['transitions'].append(w['transitions'][0])
    elif fault == 'unreachable': w['states'].append('ORPHAN')
    elif fault == 'no_terminal': w['terminal'] = []
    elif fault == 'terminal_outgoing': w['transitions'].append(dict(source='CLOSED', target='DRAFT', event='reopen', guard='report_present'))
    elif fault == 'duplicate_question': data['questions']['questions'].append(data['questions']['questions'][0])
    elif fault == 'optional_rule': data['rules']['rules'][0]['when'] = {'entered_credentials': True}
    elif fault == 'unknown_parent': data['network']['parents']['severity'] = ['missing']
    elif fault == 'cycle': data['network']['parents']['category'] = ['severity']
    elif fault == 'eligibility_cycle': data['questions']['questions'][6]['eligible_when'] = {'entered_credentials': True}
    elif fault == 'invalid_severity': data['rules']['rules'][0]['severity_floor'] = 5
    with pytest.raises(ValidationError): Bundle.model_validate(data)


def started(bundle):
    engine, case = Engine(bundle), Case('Synthetic: locked files.')
    engine.transition(case, 'start')
    return engine, case


def test_required_guards_and_illegal_transitions(bundle):
    engine, case = started(bundle)
    with pytest.raises(WorkflowError): engine.transition(case, 'checks_complete')
    with pytest.raises(WorkflowError): engine.transition(case, 'submit')
    assert case.state == 'REQUIRED_CHECKS'


def test_unknown_not_false_and_decision_is_not_recomputed(bundle):
    engine, case = started(bundle)
    decision = engine.next_required_question(case)
    assert engine.next_required_question(case) is decision
    assert len(case.decisions) == 1
    engine.answer(case, decision['question_id'], None)
    assert case.evidence['ransom_locked_files'] is None
    assert not case.escalations
    assert any(e['event'] == 'manual_review_needed' for e in case.history)
    assert engine.next_required_question(case)['question_id'] != decision['question_id']
    assert decision['evidence_at_ask'] == {}


def test_escalation_survives_correction(bundle):
    engine, case = started(bundle)
    engine.next_required_question(case)
    engine.answer(case, 'ransom_locked_files', True)
    engine.answer(case, 'ransom_locked_files', False)
    assert case.severity_floor == 4
    assert len(case.escalations) == 1
    assert case.escalations['HR-01']['evidence']['ransom_locked_files'] is True


@pytest.mark.parametrize('rule_id,answers', [
    ('HR-01', {'ransom_locked_files': True}),
    ('HR-02', {'exposed_information': True, 'issue_ongoing': True}),
    ('HR-03', {'unauthorized_account_activity': True, 'issue_ongoing': True}),
    ('HR-04', {'important_service_unavailable': True, 'multiple_people_affected': True}),
])
def test_each_hard_rule(bundle, rule_id, answers):
    engine, case = started(bundle)
    while question := engine.next_required_question(case):
        engine.answer(case, question['question_id'], answers.get(question['question_id'], False))
    assert set(case.escalations) == {rule_id}
    engine.transition(case, 'checks_complete')
    with pytest.raises(WorkflowError): engine.transition(case, 'finish_questions')
    case.questioning_complete = True
    engine.transition(case, 'finish_questions')
    with pytest.raises(WorkflowError): engine.transition(case, 'submit')
    case.confirmed = True
    engine.transition(case, 'submit')
    with pytest.raises(WorkflowError): engine.transition(case, 'review')
    engine.transition(case, 'review', analyst_authenticated=True)
    engine.transition(case, 'close', analyst_authenticated=True)
    assert case.state == 'CLOSED'


@pytest.mark.parametrize('answer', ['yes', 1, [], {}])
def test_invalid_answer_rejected_without_mutation(bundle, answer):
    engine, case = started(bundle)
    engine.next_required_question(case)
    before = deepcopy(case)
    with pytest.raises(WorkflowError): engine.answer(case, 'ransom_locked_files', answer)
    assert case == before


def test_unasked_answer_rejected(bundle):
    engine, case = started(bundle)
    with pytest.raises(WorkflowError): engine.answer(case, 'issue_ongoing', True)


def test_trace_and_schema(bundle):
    trace = example_trace(bundle)
    assert trace['severity_floor'] == 4
    assert len(trace['decisions']) == 6
    with sqlite3.connect(':memory:') as db:
        db.executescript((ROOT / 'app/persistence/schema.sql').read_text())
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO cases VALUES ('x', 'test', 'DRAFT', 0, 'missing', 'now', 'now')")


def test_web_shell(tmp_path, monkeypatch):
    monkeypatch.setenv('DESK_DATABASE', str(tmp_path / 'desk.sqlite'))
    with TestClient(app) as client:
        page = client.get('/')
        assert page.status_code == 200
        assert 'Local assessment build' in page.text
        assert 'HR-01 matched' in page.text
        assert client.get('/static/style.css').status_code == 200
        assert client.get('/health').json()['intake_ready'] is True


def test_duplicate_yaml_keys_rejected(tmp_path):
    for source in (ROOT / 'config').glob('*.yaml'):
        shutil.copy(source, tmp_path / source.name)
    with (tmp_path / 'rules.yaml').open('a') as file:
        file.write('\nversion: silently-overridden\n')
    with pytest.raises(ValueError, match='Duplicate YAML key'):
        load_bundle(tmp_path)


def test_correction_requires_new_confirmation(bundle):
    engine, case = started(bundle)
    engine.next_required_question(case)
    case.confirmed = True
    engine.answer(case, 'ransom_locked_files', False)
    assert case.confirmed is False
