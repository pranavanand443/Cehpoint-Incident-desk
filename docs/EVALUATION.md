# Post-review evaluation — provisional

Assistant review checked all 300 rendered records and corrected 25 records across five families. Candidate acceptance is still pending. The original test results were already inspected before these policy-based corrections: this is a descriptive rerun on the same frozen split, not a new blind held-out result. Original artifacts and scores are preserved under `evidence/baseline-v1/`. No hyperparameter or fusion-weight tuning was performed.

| Arm | Cases | Category accuracy | Severity MAE (1–4) | Severity underestimates |
| --- | ---: | ---: | ---: | ---: |
| classifier | 60 | 71.7% | 0.583 | 20 |
| network | 60 | 75.0% | 0.500 | 0 |
| hybrid | 60 | 76.7% | 0.500 | 5 |

## Method and limitations

Training uses 180 reports and calibration uses 60; the held-out set has 60 reports from 12 scenario families. Five templated variants per family are correlated; the effective evaluation size is much smaller than 60 independent incidents. Related scenario groups stay in one split. Confidence intervals treating reports as independent would be misleading.

The classifier predicts category and ordinal severity from text only. The network uses all available structured evidence. The hybrid uses exactly the same evidence plus the prior-corrected category text signal, tempered by 0.5. Missing evidence remains unknown. Category uses argmax with lexical ties; severity uses the lower posterior median, which minimizes expected absolute error. Hard escalation rules do not inflate these model metrics; they are verified independently in workflow tests.

The report saves each prediction, confusion matrices, per-category errors and SHA-256 hashes of frozen inputs in `evidence/evaluation.json`. No test labels are used to train, calibrate or choose parameters. The evaluator is rerunnable and does not modify model artifacts. Test results are now exposed: future tuning requires a new untouched holdout for an unbiased final claim.

Severity calibration previously reached its upper temperature bound and is weak. Synthetic labels and structured evidence reflect the same authoring assumptions as the network; results may favor structured-evidence methods and do not establish generalization. There is no promise that the hybrid beats either baseline.

## Reproduce

```sh
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python -m scripts.evaluate --provisional
```

Complete candidate review before final assessed retraining. If review changes labels or reports, preserve this run and explicitly document the changed dataset and evaluation limitations.
