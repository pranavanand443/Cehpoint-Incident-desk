-- Checkpoint 1A schema definition. Migration execution is checkpoint 1C.
PRAGMA foreign_keys = ON;
CREATE TABLE configuration_versions (
    fingerprint TEXT PRIMARY KEY,
    definition_json TEXT NOT NULL CHECK (json_valid(definition_json)),
    created_at TEXT NOT NULL
);
CREATE TABLE cases (
    id TEXT PRIMARY KEY,
    report TEXT NOT NULL CHECK (length(trim(report)) BETWEEN 1 AND 10000),
    state TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0 CHECK (revision >= 0),
    config_hash TEXT NOT NULL REFERENCES configuration_versions(fingerprint),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE events (
    case_id TEXT NOT NULL REFERENCES cases(id),
    sequence INTEGER NOT NULL CHECK (sequence > 0),
    kind TEXT NOT NULL,
    payload_json TEXT NOT NULL CHECK (json_valid(payload_json)),
    created_at TEXT NOT NULL,
    PRIMARY KEY (case_id, sequence)
);
CREATE TABLE question_decisions (
    case_id TEXT NOT NULL REFERENCES cases(id),
    sequence INTEGER NOT NULL,
    question_id TEXT NOT NULL,
    decision_json TEXT NOT NULL CHECK (json_valid(decision_json)),
    PRIMARY KEY (case_id, sequence),
    FOREIGN KEY (case_id, sequence) REFERENCES events(case_id, sequence)
);
CREATE TABLE escalations (
    case_id TEXT NOT NULL REFERENCES cases(id),
    rule_id TEXT NOT NULL,
    match_json TEXT NOT NULL CHECK (json_valid(match_json)),
    PRIMARY KEY (case_id, rule_id)
);
