# Analyst, evaluation and packaging walkthrough

The analyst signs in using one locally configured password. SQLite stores a salted scrypt hash and hashed session tokens; no default password or plaintext credential is shipped. Sessions expire after eight hours and are revoked by logout/password reset. Forms use CSRF tokens, bounded input and optimistic revisions. Five failed attempts per client address trigger a 15-minute lockout. This remains a localhost assessment deployment.

A saved case contains its original workflow, model/network versions and ask-time decisions. The analyst sees all submitted cases and escalated drafts. Acknowledgment is a separate audited action so urgent drafts can be acknowledged before submission. Starting review also ends the acknowledgment timer. Local targets default to 15 minutes critical, 60 high, 240 moderate and 1440 low; operational severity is at least the hard-rule floor and otherwise uses the posterior median. Target settings apply to the current display, not a contractual promise. All displayed timestamps are explicitly UTC.

A reporter can correct a saved answer before submission. The workflow's `revise` edge reopens adaptive selection from confirmation. Original question decisions are retained, and a pending valid question is not silently replaced with a newly computed explanation. If correcting a prerequisite makes a dependent answer inapplicable, its prior value remains in history while current evidence becomes unknown. Hard-rule matches remain sticky for human review. Older cases without the revise edge do not gain new workflow behavior retroactively.

Probability publishing validates values, normalization and the fixed network structure. An expected-version check rejects edits from stale tabs. Immutable versions mean a change affects new cases without rewriting historical reasoning.

The three-way evaluator fits nothing. It checks dataset/model consistency, hashes inputs and scores identical held-out cases. Classifier-only uses text; network-only uses structured evidence; hybrid adds tempered prior-corrected text to that same evidence. Severity prediction uses the posterior median to match MAE. See EVALUATION.md: hybrid does not win here, and these synthetic-family results are provisional.

The release builder allowlists project files and bundled model weights, excludes runtime databases/caches and verifies zip CRC plus per-file SHA-256. Docker uses CPU-only PyTorch from the official index; runtime loads bundled weights offline. The initial no-cache build plus synthetic reporter/analyst flow took 200.01 seconds on an existing Docker host; this is not a pristine-machine timing claim. A later check of the final archive may reuse dependency layers and is labeled accordingly.

## Reproduction

```sh
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 MPLCONFIGDIR=.runtime/matplotlib .venv/bin/python -m pytest -q
.venv/bin/python -m scripts.validate_dataset
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python -m scripts.evaluate --provisional
.venv/bin/python -m scripts.release
```

Browser verification was interrupted by ScreenCaptureKit capture failure and then a blank capture surface. Do not confuse automated HTTP verification with full visual QA or a recorded video.
