# Changelog

## 0.2.0-rc6 — 15 December 2026

- Added an interactive safety example and expandable workflow reference, reporter progress and analyst queue filters. No model or workflow configuration changed.

## 0.2.0-rc5 — 15 December 2026

- Verify the bundled encoder during the Docker build as well as at startup. Reuse the model layer across application changes.

## 0.2.0-rc4 — 15 December 2026

- Clarified required checks, follow-ups, analyst sign-in, rule reasons and probability editing. Kept the original question configuration for dataset reproducibility.
- Improved narrow-screen tables and navigation. Added a password pipe for non-interactive setup and tested rejection of invalid input.
- Rehearsals use the password CLI. Release packaging excludes internal planning notes and portal drafts.

## 0.2.0-rc3 — 2026-12-15

- Reject malformed form tokens cleanly, log failed requests by route template and status, and clarify interactive password setup.

## 0.2.0-rc2 — 14 December 2026

- Reviewed all 60 synthetic scenario premises and checked all 300 rendered reports. Corrected 25 records across five families; retained original split membership, baseline data/models/results and explicit candidate-review status.
- Refit the same model recipe and published a transparent descriptive rerun on the already-exposed holdout. No test-driven parameter tuning or blind-performance claim.
- Added labeled numeric probability tables with validation and stale-edit protection, readable history styling, probability bars and operational severity labels.
- Distinguished withdrawn dependent answers from a reporter's explicit Not sure response.
- Serialized shared Bayesian virtual-evidence queries to prevent concurrent inference interference.
- Verified 85 automated tests. Added cloud-file recovery guidance and updated reporting/release evidence.


## 0.2.0-rc1 — 11 December 2026

- Added audited pre-submission corrections, dependent-answer invalidation, preserved ask-time explanations and guarded workflow revision.
- Added configurable acknowledgment targets, overdue indicators and acknowledgment of urgent drafts.
- Added local analyst password setup, salted scrypt hashing, expiring sessions, logout/revocation, throttled login and CSRF protection.
- Added analyst queue, persisted case review/closure, saved question explanations, probability editing with validation and stale-edit detection, and health/workflow views.
- Added frozen three-way held-out evaluation with exact predictions, hashes, category accuracy, severity MAE and error breakdowns. Results remain provisional pending candidate review.
- Added browser error pages and security headers; moved reporter styles into the stylesheet.
- Updated Compose packaging for offline CPU inference, configurable local port, password setup, sample data and installation checks.

## 0.1.0 — 10 December 2026

- Added declarative workflow, hard escalation rules, question bank, SQLite persistence and reporter intake.
- Prepared 300 synthetic reports with family-aware splits and candidate review materials.
- Added local MiniLM embeddings, calibrated classifier heads, Bayesian tables, adaptive question selection and pinned ask-time decisions.
