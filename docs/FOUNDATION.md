# Checkpoint 1A: decisions to explain

The state machine decides which actions are legal. It does not let a model skip required questions, submit a report or close a case. Guard names come from a fixed Python registry, so a YAML edit cannot introduce arbitrary executable code.

The four escalation rules inspect explicit boolean answers. An unknown is stored as null and creates a manual-review event. It is not a negative answer. Once a hard rule matches, its evidence and reason remain in the history even if the reporter later corrects an answer; an analyst will need to resolve the discrepancy.

The engine saves each required-question decision when it is first requested. Rendering it again returns the recorded reason and original evidence snapshot. Optional question ranking will be introduced alongside actual Bayesian inference, not estimated or mocked in this checkpoint.

The network has category and severity nodes plus ten symptom nodes. The question and network names are validated against each other. One deliberate refinement to the design draft: `entered_credentials` depends on both category and `clicked_suspicious_link`, reflecting its conditional question eligibility. The account signal is consistently named `unauthorized_account_activity` rather than the draft's `unusual_sign_in`.

The `Case` dataclass is the current domain data model. The SQL schema defines immutable configuration records, cases, ordered events, ask-time decisions and escalation matches; actual repository transactions and restart tests belong to 1C. HTTP routes currently only read definitions and render a synthetic in-memory trace. They do not expose a pretend reporter flow or analyst console.

Taxonomy: phishing, account compromise, malware, data exposure, availability, other. Severity is ordered 1 low through 4 critical. Dataset labels and model severity are separate from the rule-based operational severity floor. Labeling criteria and data preparation are next at 1B.

Reproduce the decision trace with `python -m scripts.validate`. It records six required decisions and one HR-01 escalation, then stops in ADAPTIVE_QUESTIONS. `docs/evidence/checkpoint-1a-trace.txt` contains the observed output. No inference, persistence, contradictory-model test or clean-install claim is implied by this trace.
