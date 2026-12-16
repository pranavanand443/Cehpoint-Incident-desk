# Day 2 — local models, uncertainty and question selection

Status: implemented and tested with **provisional** models. The candidate has not accepted the synthetic dataset yet. No final model accuracy claim is made and the held-out test set has not been scored. Day 1 dataset review remains incomplete.

## 2A: local embedding classifier

Encoder: sentence-transformers/all-MiniLM-L6-v2, immutable revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. `models/encoder_manifest.json` records SHA-256 for 12 acquired files and license information. Runtime verifies these checksums and loads local files only; no API key or network inference is used. Weights are stored in `models/encoder/` and excluded from source control; the release must include them or run the documented acquisition step.

Reports are tokenized into nonoverlapping 224-wordpiece chunks. Each chunk receives a normalized 384-dimensional embedding; their mean is renormalized. The same preprocessing is used for training and runtime, so long reports are not silently truncated to their opening paragraph. Training fits regularized logistic category and severity heads on 180 reports. Coefficients are stored as inspectable JSON, not executable pickle objects.

Two scalar temperatures minimize log loss on the separate 60-report calibration split, using bounded optimization in log temperature [-3,3]. Test records are never embedded or scored by training. The classifiers use all five variants per training family; this increases wording examples, not independent incident count. Network fitting instead weights each variant 0.2 so five identical evidence vectors count as one family observation.

Observed provisional temperatures: category 0.374499; severity 20.085419 (near the upper bound). Calibration-fit log loss changes: category 1.1980 → 0.9503; severity 1.7948 → 1.3962. These numbers measure the same data used to fit temperature, so they are optimistic fit diagnostics, **not unbiased evaluation**. Severity results indicate weak/overconfident prediction and should not be presented as strong calibration. The calibration split has just eight related groups and only one critical family. Reliability bins/counts and Brier scores are saved in `models/classifier.json`; the plot is `docs/evidence/day2-calibration.png`.

A fresh synthetic password/account-misuse example scored 52.7% account compromise and 40.8% phishing. Full output is in `docs/evidence/day2-demo.json`. No threshold converts this text prediction into a verified symptom.

## 2B: Bayesian reasoning and editable tables

The 12-node structure comes from the validated network definition. Training-only local conditional counts receive symmetric Dirichlet(1) smoothing; rows with unknown child/parent observations are skipped for that local table, and entirely unobserved rows remain uniform. This is a simple complete-case local estimator, not EM or a causal estimator.

`models/network.json` contains explicit states, parents and conditional probability rows. Rows follow the Cartesian product of parent states in declared order. pgmpy performs exact variable elimination. Unknown answers are omitted from evidence, not interpreted as false. Invalid probabilities, bad dimensions, cycles and impossible evidence are detected. Impossible evidence produces a manual-review fallback rather than fabricated probabilities.

The hybrid adds one virtual likelihood factor on category: `(max(q(category|text), 1e-12) / training_prior(category)) ** 0.5`. It applies this once; severity is then inferred through the network. The text severity head is retained for the classifier-only baseline and is not independently fused. Temperature calibration on a distribution with different class proportions does not guarantee the vector obeys the training prior assumption; this is an additional approximation to document during evaluation. Text and explicit answers also remain dependent; tempering reduces influence but does not prove independence or calibrate the fused posterior.

For the fresh example, adding explicit answers increased account compromise from 0.4014 to 0.7796 and high severity from 0.2806 to 0.6175. The leading eligible question was `unable_to_work`, with expected normalized entropy reduction 0.02646, followed by `clicked_suspicious_link` at 0.01828.

Local administrative probability editing is implemented through `scripts.network_admin`. It validates edits before a transaction, persists immutable versions and atomically selects the active one. Node states/structure cannot be changed by a probability edit. Each incident pins a full table snapshot and version, so later edits do not rewrite its reasoning. **The authenticated analyst web editor belongs to Day 3 and is not implemented yet.** The CLI is for a trusted local operator, not a remotely exposed API.

```sh
.venv/bin/python -m scripts.network_admin > /tmp/network-tables.json
# Edit probabilities in the exported file, then validate and publish:
.venv/bin/python -m scripts.network_admin --import-file /tmp/network-tables.json --actor local-analyst
```

A row totaling 3 instead of 1 was rejected with `category: probabilities must sum to 1`; the previous active version remained unchanged.

## 2C: workflow integration

At report creation the classifier scores text once. Accepted answers are checked against hard rules first, then update the pinned Bayesian posterior. The next mandatory question takes priority; after all six safety answers, eligible unanswered optional questions are ranked by expected entropy reduction, equally weighting normalized category and severity entropy. Equal scores within 12-decimal rounding use lexicographic question ID. Stop when no eligible gain reaches 0.01 or six optional answers have been received (the current bank contains only four optional questions).

The yes/no branches used for expected gain assume a substantive answer. An actual Not sure is saved as unknown, leaves the model evidence unchanged and prevents asking that question again. Every chosen optional question stores the actual ranking, gain, evidence and posterior at ask time, plus model/config/network versions. Reopening a case does not regenerate its decision.

Runtime failures preserve the report and rules, continue required checks, and route to human review. Old Day 1 cases retain their manual-review behavior. A hard escalation remains independent of classifier confidence and posterior severity. Tests verify a critical ransom answer wins even with a benign text prediction, a uniform text prediction, and a Bayesian severity distribution over 99% low. Model and policy values are shown separately.

## Reproduction

```sh
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m scripts.acquire_encoder
# Provisional development only until candidate acceptance:
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python -m scripts.train_classifier --provisional
.venv/bin/python -m scripts.fit_network --provisional
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python -m scripts.day2_demo
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python -m pytest -q
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8008
```

Omitting `--provisional` requires current candidate acceptance of all records. After review/corrections, retrain both artifacts and restart the application. Keep old artifacts/config versions for reproducibility. Use `DESK_INFERENCE=0` for the manual-review baseline or isolated HTTP tests. `/health` reports whether runtime inference actually loaded. Missing or corrupt model files do not prevent the intake desk from saving reports, but model readiness becomes false.

Test evidence: `docs/evidence/day2-tests.txt`: 71 passed, with an upstream pgmpy deprecation warning and an expected numerical warning in the deliberately impossible-evidence fixture. Coverage includes independent hand-calculated posterior checks, prior-corrected fusion, invalid edits and version persistence, eligible-question ranking and ties, calibration fitting, real local-model domain and HTTP intake/termination, retained ask-time decisions, contradictory-model overrides, and failure fallback.

Primary references: [SentenceTransformer local-file/revision API](https://www.sbert.net/docs/package_reference/sentence_transformer/model.html), [pgmpy exact inference and virtual evidence](https://pgmpy.org/examples/Inference_Discrete_BN.html), [scikit-learn probability calibration](https://scikit-learn.org/stable/modules/calibration).

Live browser QA is partial: a new provisional-model case and its first question were observed; after an answer the native inspection surface became blank despite successful server responses. See `docs/evidence/day2-browser.md`. The complete real-model HTTP flow passes, but it is not a substitute for the remaining visual walkthrough.
