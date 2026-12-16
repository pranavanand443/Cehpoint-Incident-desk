# Synthetic incident dataset — v2 assistant reviewed

## Status and origin

300 AI-assisted synthetic reports, derived from 60 manually specified scenario premises using five deterministic wording/layout variants. The assistant reviewed all 60 premises and checked all 300 rendered reports on 14 December 2026. Personal candidate acceptances remain pending. Models have been trained and evaluated; the test split is already exposed. See ASSISTANT_REVIEW.md for the 25 corrected records and preserved original baseline. No probability tables were used to generate its labels or observations.

The variants change ordering, ticket formatting, request framing and a small spelling error; they are **not independent incidents or five independently authored paraphrases**. This is a compact, controlled assessment corpus and is not evidence of real-world performance. The source scenarios, transformations, canonical records and hashes are included so this limitation is inspectable.

## Counts and splitting

Fixed seed: 42. All five variants of each scenario stay together. Closely related premises are further joined into **40 leakage groups**, including cross-category cases (such as credential lures with later account misuse). A label-only grouped allocation targets 180/60/60 records and category coverage; no model outputs or test errors influence allocation.

| Split | Reports | Scenario families | Leakage groups |
| --- | ---: | ---: | ---: |
| Train | 180 | 36 | 20 |
| Calibration | 60 | 12 | 8 |
| Test | 60 | 12 | 12 |

| Category | Train | Calibration | Test |
| --- | ---: | ---: | ---: |
| Account compromise | 30 | 10 | 10 |
| Availability | 30 | 10 | 10 |
| Data exposure | 30 | 10 | 10 |
| Malware | 35 | 5 | 10 |
| Other | 25 | 15 | 10 |
| Phishing | 30 | 10 | 10 |

| Severity | Train | Calibration | Test |
| --- | ---: | ---: | ---: |
| 1 | 20 | 25 | 5 |
| 2 | 60 | 15 | 20 |
| 3 | 40 | 15 | 25 |
| 4 | 60 | 5 | 10 |

Overall categories each have 50 records. Per-split category and severity imbalance is deliberate where needed to preserve related groups. Calibration has only one critical scenario family (five variants), which limits severity-calibration claims. Report macro/category breakdowns and severity counts alongside accuracy and MAE. A confidence interval, if included, must resample leakage groups rather than treating all 60 test reports as independent.

## Files and reproduction

- `data/source/scenarios.json`: 60 authored premises, proposed labels, evidence vectors and rationales.
- `scripts/build_dataset.py`: deterministic five-variant expansion, conservative grouping and grouped split allocation.
- `data/incidents.jsonl`: 300 records with IDs, text, category, severity, explicit evidence, family/group, split, provenance and pending review state.
- `data/manifest.json`: full dataset/source/config hashes, per-record hashes and frozen split membership.
- `data/review/similarity-audit.json`: family-level lexical overlap audit. Zero flags at the declared word-bigram Jaccard threshold of 0.38 is not proof of semantic independence.
- `docs/DATASET_REVIEW.html`: standalone offline review UI. It contains all 300 records; no external services or libraries are used. Split membership is omitted in the review view.

From the repository root:

```sh
.venv/bin/python -m scripts.build_dataset
.venv/bin/python -m scripts.build_review
.venv/bin/python -m scripts.validate_dataset
.venv/bin/python -m pytest -q
```

Regeneration preserves the existing family/split/group mapping and rejects changed family membership. Regeneration does not overwrite candidate decisions. A changed dataset invalidates old reviews. Do not regenerate or alter the test set in response to model performance.

## Candidate review

Open `docs/DATASET_REVIEW.html` in a browser. Use the labeling guide and mark each report Accepted or Needs changes. Choices are saved in that browser's local storage where available; export a durable JSON copy before leaving. Exporting sends nothing to the portal and does not itself change dataset acceptance.

Import the actual candidate export, replacing the example path with its location:

```sh
.venv/bin/python -m scripts.validate_dataset --import-review /absolute/path/to/cehpoint-candidate-review.json
.venv/bin/python -m scripts.validate_dataset --require-reviewed
```

The final command intentionally fails until every record has a valid, current acceptance. Hashes prevent stale reviews from approving changed records. Import never fabricates review completion and refuses to replace an existing review silently. Preserve any previous decisions before reconciling a later review version.

## Evaluation rules and limitations

Use the same held-out IDs for all three arms. Classifier-only sees text; network-only sees structured evidence; hybrid sees both, with network/hybrid receiving identical evidence. These modalities contain unequal information by design: some verified follow-up answers are absent from the free text. Do not describe results as a pure algorithm comparison with identical input information.

English only; small synthetic distribution; controlled templates; few independent calibration/test groups; single primary category; severity derived from an authored operational rubric; unrealistic class balance relative to deployment; no natural reporter answer error model; no real-client validation. Text and structured evidence can describe the same facts and are not independent. Category-only text fusion and its assumptions remain documented in PROJECT_PLAN.md.

The main dataset is internally consistent. Deliberately contradictory text/model outputs should be separate robustness fixtures, not mislabeled held-out examples. Those fixtures and the hard-rule-versus-model tests belong to Day 2. Current accuracy and severity errors are in EVALUATION.md. Its corrected-data rerun is descriptive and is not a fresh blind test.
