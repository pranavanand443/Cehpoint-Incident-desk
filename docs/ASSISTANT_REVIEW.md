# Day 3 assistant dataset review

Reviewed 14 December 2026. Codex semantically inspected all 60 source premises and the five deterministic rendering transforms. The audit checks every one of the 300 variants against its source clauses, schema, hard rules, fixed split and leakage group. Each record has a hash-bound assistant note in `data/review/assistant-review.json`. This is not 300 independent human acceptances.

| Family | Split | Correction and reason |
| --- | --- | --- |
| PH07 | Test | Severity 3 → 2. Gift-card impersonation without payment, compromised credentials or substantial work interruption does not meet the high-severity rubric. |
| MA04 | Train | Important service unavailable → true: essential files/device prevent normal work. |
| MA05 | Test | Same availability correction; severity unchanged. |
| MA06 | Calibration | Same availability correction; severity unchanged. |
| MA07 | Train | Same availability correction; severity unchanged. |

Five variants per family means 25 corrected records. Report text, category, scenario membership and train/calibration/test membership are unchanged. Ambiguous premises retain explicit reasoning in `assistant-family-notes.json`.

Original data, model artifacts and results are preserved under `docs/evidence/baseline-v1/`. The same training/calibration recipe was rerun without performance-driven parameter changes. Because test labels/results were already inspected, corrected-data evaluation is descriptive, not a fresh blind estimate. The hybrid's one-report category advantage over network-only is not evidence of dependable superiority. Severity calibration is weak and reaches the preset temperature bound.

## Reproduce

From a configured Python environment at the project root:

```sh
python -m scripts.validate_dataset
python -m scripts.audit_review
python -m scripts.train_classifier --provisional
python -m scripts.fit_network --provisional
python -m scripts.evaluate --provisional
python -m pytest -q
```

Current exact training output is in `docs/evidence/day3-training.txt`; all evaluation predictions/hashes are in `docs/evidence/evaluation.json`.

Personal candidate acceptance is intentionally separate. `validate_dataset --require-reviewed` continues to fail until the candidate imports their own decisions. No personal review decisions were fabricated.
