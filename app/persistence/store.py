"""SQLite case transactions, durable snapshots and append-only domain events."""
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
import json
import logging
import sqlite3
import uuid
from app.domain.definitions import ROOT, Bundle
from app.domain.workflow import Case, Engine, WorkflowError, record


class Conflict(WorkflowError):
    pass


class Store:
    def __init__(self, path, triage=None):
        self.triage = triage
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            version = db.execute('PRAGMA user_version').fetchone()[0]
            if version == 0:
                schema = (ROOT / 'app/persistence/schema.sql').read_text()
                db.executescript('BEGIN IMMEDIATE;\n' + schema + '''
ALTER TABLE cases ADD COLUMN owner_hash TEXT NOT NULL;
ALTER TABLE cases ADD COLUMN request_id TEXT NOT NULL;
ALTER TABLE cases ADD COLUMN snapshot_json TEXT NOT NULL CHECK(json_valid(snapshot_json));
CREATE UNIQUE INDEX case_request ON cases(owner_hash, request_id);
PRAGMA user_version = 1;
COMMIT;
''')
            elif version != 1:
                raise RuntimeError('Unsupported database schema version')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def advance(self, case, engine):
        if self.triage and case.triage:
            try:
                self.triage.advance(case, engine)
                return
            except Exception as exc:
                logging.getLogger('desk.triage').warning('inference_failed type=%s', type(exc).__name__)
                case.triage['status'] = 'unavailable'
                record(case, 'inference_unavailable', reason='Model triage could not be updated; human review required.')
        if case.state == 'REQUIRED_CHECKS':
            question = engine.next_required_question(case)
            if question is not None:
                return
            engine.transition(case, 'checks_complete')
        if case.state == 'ADAPTIVE_QUESTIONS':
            record(case, 'inference_unavailable', reason='Model triage is unavailable; human review required.')
            case.questioning_complete = True
            engine.transition(case, 'finish_questions')

    @staticmethod
    def append_events(db, case_id, case, after):
        for event in case.history[after:]:
            db.execute('INSERT INTO events VALUES (?,?,?,?,?)',
                       (case_id, event['sequence'], event['event'], json.dumps(event), event['at']))
            if event['event'] == 'question_asked':
                d = event['decision']
                db.execute('INSERT INTO question_decisions VALUES (?,?,?,?)',
                           (case_id, event['sequence'], d['question_id'], json.dumps(d)))
            elif event['event'] == 'escalated':
                rule = event['rule']
                db.execute('INSERT INTO escalations VALUES (?,?,?)',
                           (case_id, rule['id'], json.dumps(rule)))

    def create(self, owner, request_id, report, definitions):
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            existing = db.execute('SELECT id FROM cases WHERE owner_hash=? AND request_id=?', (owner, request_id)).fetchone()
            if existing:
                return existing['id']
            engine = Engine(definitions)
            case = Case(report, state=definitions.workflow.start)
            engine.transition(case, 'start')
            if self.triage:
                try:
                    self.triage.begin(case)
                except Exception as exc:
                    logging.getLogger('desk.triage').warning('text_scoring_failed type=%s', type(exc).__name__)
                    record(case, 'inference_unavailable', reason='Local text scoring unavailable; human review required.')
            self.advance(case, engine)
            key = uuid.uuid4().hex
            db.execute('INSERT OR IGNORE INTO configuration_versions VALUES (?,?,?)',
                       (definitions.fingerprint, definitions.model_dump_json(), now))
            db.execute('INSERT INTO cases VALUES (?,?,?,?,?,?,?,?,?,?)',
                       (key, report, case.state, 0, definitions.fingerprint, now, now,
                        owner, request_id, json.dumps(asdict(case))))
            self.append_events(db, key, case, 0)
            return key

    def get(self, key, owner):
        with self.connect() as db:
            row = db.execute('SELECT * FROM cases WHERE id=? AND owner_hash=?', (key, owner)).fetchone()
            if row is None:
                raise LookupError('Case not found in this browser session.')
            return dict(row), Case(**json.loads(row['snapshot_json']))

    def list_owned(self, owner):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT id,state,created_at FROM cases WHERE owner_hash=? ORDER BY created_at DESC', (owner,))]

    def mutate(self, key, owner, revision, action, question=None, answer=None):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM cases WHERE id=? AND owner_hash=?', (key, owner)).fetchone()
            if row is None:
                raise LookupError('Case not found in this browser session.')
            case = Case(**json.loads(row['snapshot_json']))
            if action == 'submit' and case.state == 'SUBMITTED':
                return  # Retrying a submitted form is safe.
            if row['revision'] != revision:
                raise Conflict('This page is out of date. Reload the case before continuing.')
            definitions = Bundle.model_validate_json(db.execute('SELECT definition_json FROM configuration_versions WHERE fingerprint=?', (row['config_hash'],)).fetchone()[0])
            engine = Engine(definitions)
            before = len(case.history)
            if action == 'answer':
                if case.state not in {'REQUIRED_CHECKS', 'ADAPTIVE_QUESTIONS'}:
                    raise WorkflowError('This case is not awaiting a safety answer.')
                expected = next((d for d in case.decisions if d['question_id'] not in case.evidence), None)
                if expected is None or question != expected['question_id']:
                    raise WorkflowError('Answer the question currently shown.')
                engine.answer(case, question, answer)
                self.advance(case, engine)
            elif action == 'correct':
                if case.state not in {'REQUIRED_CHECKS','ADAPTIVE_QUESTIONS','CONFIRMATION'}:
                    raise WorkflowError('Submitted answers cannot be changed.')
                definition = next((q for q in definitions.questions.questions if q.id == question), None)
                if definition is None or question not in case.evidence:
                    raise WorkflowError('Only a saved answer can be corrected.')
                if not all(case.evidence.get(k) is v for k,v in definition.eligible_when.items()):
                    raise WorkflowError('This question is no longer applicable.')
                engine.answer(case, question, answer)
                # Preserve ask-time decisions and historical answers; remove invalid dependent evidence.
                for q in definitions.questions.questions:
                    if q.eligible_when and not all(case.evidence.get(k) is v for k,v in q.eligible_when.items()):
                        if any(d['question_id']==q.id for d in case.decisions):
                            previous=case.evidence.get(q.id)
                            if q.id not in case.evidence or previous is not None:
                                case.evidence[q.id]=None
                                record(case,'answer_invalidated',question_id=q.id,previous=previous,
                                       reason='A corrected answer made this follow-up inapplicable; excluded from model evidence.')
                if case.state == 'CONFIRMATION':
                    engine.transition(case, 'revise')
                    case.questioning_complete=False
                self.advance(case, engine)
            elif action == 'submit':
                case.confirmed = True
                engine.transition(case, 'submit')
            else:
                raise WorkflowError('Unknown action')
            self.append_events(db, key, case, before)
            db.execute('UPDATE cases SET state=?,revision=revision+1,updated_at=?,snapshot_json=? WHERE id=?',
                       (case.state, datetime.now(timezone.utc).isoformat(), json.dumps(asdict(case)), key))
