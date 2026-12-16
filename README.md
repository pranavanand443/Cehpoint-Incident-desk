# Incident Desk

A local defensive incident intake desk with a deterministic workflow, calibrated text classifier and Bayesian triage. **Use synthetic incidents only.** No API key or external inference service is required.

**0.2.0-rc6** includes the app, local model, 300 synthetic reports, tests and [evaluation](docs/EVALUATION.md). The model is provisional pending personal review of the synthetic labels. The bundled [MiniLM encoder](models/encoder/README.md) is distributed under the [Apache 2.0 license](docs/encoder-LICENSE.txt). Its revision and file hashes are listed in the [encoder manifest](models/encoder_manifest.json).

![Incident Desk home page with an interactive safety check](docs/overview.png)

## Run from GitHub

With Docker Desktop running, clone the repository and open the project directory.

```sh
git clone https://github.com/pranavanand443/Cehpoint-Incident-desk.git
cd Cehpoint-Incident-desk
```

Continue at step 2 below. The clone includes the local model weights. After startup, open [Incident Desk](http://127.0.0.1:8008/) to try the safety example or start a report.

## Install with Docker Compose

Prerequisites: Docker Desktop (or Docker Engine with Compose), running; a modern browser; internet for the first dependency download; approximately 4 GB available RAM and several GB of free disk space on both the host and Docker volume. Python 3.13 is used inside the image. The image installs CPU-only PyTorch from its [official package index](https://pytorch.org/get-started/previous-versions/).

1. Unzip the release and open a terminal in its `incident-desk-0.2.0-rc6` folder outside cloud-synced Desktop/Documents storage. The release includes the pinned MiniLM encoder, so model acquisition is unnecessary.
2. Build and start:

   ```sh
   docker compose up --build -d
   docker compose logs -f desk
   ```

   Wait for `Application startup complete`. Press Ctrl+C to leave the log viewer; the service continues running.
3. Set your own analyst password (12–256 characters; hidden input):

   ```sh
   docker compose exec desk python -m scripts.set_analyst_password
   ```

   There is no default password. Run the password command in an interactive terminal (on macOS, open Terminal in this folder). Typing stays hidden. If you see “stdin is not a terminal”, run it directly in Terminal instead of a shortcut or script runner. Resetting it revokes existing analyst sessions. Passwords are salted and hashed; do not put plaintext passwords in source files or shell arguments.
   For automation only, pipe a single password line from a trusted secret provider to `docker compose exec -T desk python -m scripts.set_analyst_password --stdin`. Keep the password out of command arguments, logs and files.
4. Open http://127.0.0.1:8008/intake. Open http://127.0.0.1:8008/health and verify both `intake_ready` and `inference_ready` are true.
5. Follow the reporter and analyst walkthrough below. Restart with `docker compose restart`; reopen the same case to verify persistence.

On macOS, if `docker` or `docker-credential-desktop` is not found, add Docker Desktop's tools to your terminal PATH:

```sh
export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"
```

If working from source without `models/encoder/model.safetensors`, use local setup below and run `scripts.acquire_encoder` before building Docker. Never claim model readiness just because the HTTP server responds. Dependency downloads require internet; normal inference is local and offline.

## Install locally

Prerequisites: Python 3.13 and internet for dependencies. Verified development platform: macOS ARM64; Linux ARM64 is exercised through Docker. Other platforms require their own installation check.

```sh
python3 -m venv .venv
# Linux: install CPU-only torch first to avoid large GPU dependencies.
# .venv/bin/python -m pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
.venv/bin/python -m pip install -r requirements.txt
# Only when the encoder is missing:
# .venv/bin/python -m scripts.acquire_encoder
.venv/bin/python -m scripts.validate
.venv/bin/python -m scripts.set_analyst_password
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8008 --no-access-log
```

Use `.venv\Scripts\python.exe` on Windows and set environment variables using your shell's syntax. Do not expose this assessment build directly to the internet. The supplied Compose port binds to loopback only. HTTPS and a proper deployment review are required before shared hosting.

## Reporter and analyst walkthrough

Visit http://127.0.0.1:8008/ for an interactive safety example. Selecting an answer here creates no case. Expand a transition to see its event and guard. In the analyst queue, Open includes unfinished escalations and submitted cases still under review. Overdue shows open cases past their acknowledgment target. Closed shows completed reviews.


1. At `/intake`, enter a **fictional** report such as: “My files are locked and a message demands payment.” Sample labeled reports are in `data/incidents.jsonl`; fresh text works too.
2. Answer each mandatory safety check with Yes, No or Not sure. Unknown is not treated as No. A ransom answer of Yes immediately creates a critical escalation, even if the reporter leaves before submitting.
3. Answer eligible adaptive follow-ups. The app stores why each question was chosen and its ranking at the time it was asked. Review and confirm submission. The receipt is an acknowledgment, not an email notification or remediation.
4. Sign in at `/analyst/login`. The queue includes unfinished urgent cases. Open a case to see report text, answers, model posteriors, escalation rules, every question decision and event history. Acknowledge receipt (also available for urgent drafts), then start review and close the submitted case when appropriate. The queue shows overdue acknowledgment targets; ordinary unfinished drafts stay outside it.
5. At `/analyst/probabilities`, expand a node and edit its labeled numeric probability cells. The advanced JSON editor remains available. Rows must sum to one, with finite values in [0,1]. State labels and parent structure cannot change. Invalid and stale edits are rejected. New cases use the published version; existing cases retain their pinned version.
6. `/analyst/status` shows database integrity, inference readiness and the workflow diagram generated from the validated definition.

Reporter access is scoped to the original browser cookie. Clearing cookies loses reporter access; the analyst can still find the persisted case. Submitted cases are immutable. Saved answers can be corrected before submission. A correction is audited, inapplicable dependent answers become unknown, and existing safety alerts remain for human review. Older cases pinned to workflow-v1 do not support correction from the confirmation screen. The domain retains an escalation after a correction rather than silently clearing a safety alert. Closing a case does not erase its history.

## Configuration and persistence

| Setting | Default / purpose |
| --- | --- |
| `DESK_DATABASE` | `.runtime/desk.sqlite` locally; `/data/desk.sqlite` in Compose |
| `DESK_PORT` | Compose host port, default `8008` |
| `DESK_ACK_MINUTES` | JSON mapping severity to acknowledgment minutes; default `{"1":1440,"2":240,"3":60,"4":15}` (local product targets, not SLAs) |
| `DESK_INFERENCE` | `1`; set `0` only to exercise manual fallback |
| `HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE` | `1` in Compose; runtime uses bundled local weights |

Definitions live in `config/`; run the validator and tests after edits. Configuration and probability versions are pinned per case. SQLite's Compose named volume persists restarts. Back up the volume while the service is stopped. There are no default credentials or API keys. Analyst sessions expire after eight hours; five failed attempts from a client address cause a 15-minute lockout. Do not trust unconfigured forwarding headers or run behind a public proxy without a security review.

Logs report inference failure types without raw reports or passwords. The supplied launch commands disable request access logs. Health confirms database access and reports inference separately; an unavailable model preserves deterministic safety checks and routes the case for manual review.

## Data review and evaluation

Open [the offline candidate review pack](docs/DATASET_REVIEW.html), read [the labeling guide](docs/LABELING_GUIDE.md), inspect each report and export your decisions. See [the data card](docs/DATA_CARD.md) for import commands. Nothing is automatically accepted.

```sh
.venv/bin/python -m scripts.validate_dataset
.venv/bin/python -m scripts.validate_dataset --require-reviewed
```

The second command intentionally fails until all 300 reports have current candidate acceptance. The synthetic data has 60 scenario families and 40 leakage groups, split into 180 training, 60 calibration and 60 test reports. Five variants per family are correlated, not independent examples.

[The evaluation report](docs/EVALUATION.md) compares classifier-only, network-only and hybrid using the same held-out IDs. Frozen hashes and all predictions are in `docs/evidence/evaluation.json`. Models remain provisional. The corrected-data rerun gives category accuracy 71.7% / 75.0% / 76.7% and severity MAE 0.583 / 0.500 / 0.500 (classifier / network / hybrid). This is a descriptive rerun of an already-exposed test set, not a new blind evaluation. The original baseline remains in `docs/evidence/baseline-v1/`; see [the assistant review](docs/ASSISTANT_REVIEW.md). Test results have now been inspected: further tuning needs a fresh untouched holdout for an unbiased claim. [Day 2 notes](docs/DAY2.md) document calibration and fusion assumptions.

## Verify

From the extracted release folder with Compose running, run the packaged tests in a separate container. The bind mount supplies the tests excluded from the runtime image. These commands use a POSIX shell.

```sh
docker compose run --rm --no-deps -v "$PWD:/app:ro" desk python -m pytest -q -p no:cacheprovider
docker compose exec -T desk python -m scripts.validate_dataset
```

For a local Python development environment use the following commands.

```sh
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python -m pytest -q
.venv/bin/python -m scripts.validate
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python -m scripts.evaluate --provisional
# Against a running server; creates a new synthetic case:
.venv/bin/python -m scripts.smoke
```

The smoke command requires real model readiness, answers and submits a new case, and checks the hard-rule alert. Automated tests cover authenticated analyst actions, CSRF, expiration/logout, stale revisions, invalid probability edits, immutable versions, illegal workflow transitions, model fallback and hard-rule overrides against contradictory predictions. Two known warnings are upstream pgmpy deprecation and the deliberately impossible-evidence test.

## Troubleshoot

- **Docker export fails with an input/output error:** check host and Docker disk space before retrying. Keep the named data volume.
- **Files hang or Docker reports input/output errors on macOS:** cloud storage may have offloaded source or model files. Extract the release into a local folder outside synced Desktop/Documents (for example `~/Projects`) and build there.
- **Cannot connect to Docker:** start Docker Desktop and retry `docker info`.
- **Build/download fails:** check PyPI, Docker Hub and the official PyTorch CPU index are reachable. Retry the build; do not disable TLS verification.
- **Port occupied:** set `DESK_PORT=8009 docker compose up -d`, then open port 8009. Local uvicorn also accepts `--port 8009`.
- **Encoder checksum mismatch:** check disk space and verify the ZIP checksum. Extract a fresh copy, run `docker compose build --no-cache` and start again. Never skip the integrity check.
- **Inference not ready:** check bundled model files/checksums and `docker compose logs desk`. A manual fallback is useful but does not satisfy model acceptance.
- **Sign-in fails:** run the password setup command against the same database/container. After repeated failures, wait 15 minutes. Reset revokes old sessions.
- **Form expired / stale page:** reopen the case or editor and retry from the newest revision. Saved answers remain intact.
- **Invalid probability row:** restore finite values in [0,1] summing to 1. Do not change state labels or parent structure.
- **Case not found:** use the original reporter browser or the authenticated analyst queue.
- **Database error:** check the volume/file permissions and free disk space. Unknown schema versions fail safely.

## Stop, uninstall and handoff

`docker compose down` stops the service and retains its volume. `docker compose down --volumes` also destroys its case/account data; use it only when you intend that deletion. To uninstall locally, stop uvicorn and remove the checkout/virtual environment after saving anything you need.

See [the changelog](CHANGELOG.md), [demo walkthrough](docs/DEMO.md) and [evaluation report](docs/EVALUATION.md).
