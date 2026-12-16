# Synthetic incident labeling guide — v1 draft

These are defensive, fictional reports, prepared with AI assistance for candidate review. No report is a real customer incident. The candidate must inspect and own the labels before final training/evaluation. Do not change test examples to improve model scores.

## Category: principal observed incident

| Label | Use when | Important boundary |
| --- | --- | --- |
| phishing | A deceptive message, call or page attempts to obtain credentials, money or another action | If unauthorized account activity is confirmed, use account_compromise as the principal incident; keep the phishing symptoms as evidence. |
| account_compromise | Someone performed account actions or obtained a session without authorization | Unfamiliar activity that is subsequently verified as the user's own device is other. Unknown activity alone does not establish compromise. |
| malware | An identified malicious/unwanted program or ransom-related file locking is observed | A vague pop-up warning alone does not establish malware. Use availability for a failure without identified malicious software. |
| data_exposure | Private information has been seen or accessed by an unauthorized recipient | Severity depends on sensitivity, scope and containment. An ongoing confirmed exposure meets the hard critical rule. |
| availability | A service or device interruption is the main observed problem | Confirmed malicious software or account takeover takes precedence when it explains the outage. |
| other | Verified ordinary behavior, or insufficient evidence to assign a specific incident category | This is not a promise that the situation is safe. Unknown/unresolved cases still need human review. |

Choose one primary category. Preserve secondary symptoms in the evidence; the categories are not mutually exclusive in real incidents. That simplifying single-label decision must be reported as an evaluation limitation.

## Ordinal severity

| Level | Meaning | Examples |
| --- | --- | --- |
| 1 — Low | Negligible impact, ordinary behavior, or an attempted incident stopped before harmful interaction | Unopened deceptive message; harmless calendar behavior; very brief nonessential interruption. |
| 2 — Moderate | Limited impact, uncertainty, or a contained incident with no substantial continuing harm | Password exposure promptly contained; a recovered account; local service loss with a working alternative. |
| 3 — High | Substantial local/team interruption, active account misuse, uncontained credential risk, or material disclosure now contained | Team outage; ongoing unauthorized session; customer data downloaded before access was removed. |
| 4 — Critical | Ongoing sensitive-information exposure, ransom-related file locking, or critical organization-wide loss of operations/control | Public private-record access; payment demand with encrypted files; all essential systems unavailable. |

The four operational rules in `config/rules.yaml` establish minimum severity for records with matching explicit evidence. Labels may be higher based on documented scope. This policy is an authored assessment policy, not a clinical, legal or industry-standard risk scale. Severity is not determined by the category name alone. It is reasonable for other to have no critical examples and malware to have no low examples in this small corpus.

## Evidence: explicit follow-up answers

Every record carries all ten canonical question IDs from `config/questions.yaml`. Values are `true` (Yes), `false` (No), or `null` (Not sure). The structured answers are separately authored synthetic follow-up answers, not extracted from the report text. A fact omitted from the free text can therefore have an explicit answer, but must not contradict a fact the reporter clearly states.

- `ransom_locked_files`: both inaccessible/encrypted files and a payment demand. A general pop-up is insufficient.
- `exposed_information`: confirmed unauthorized viewing/access to private company/customer information. This remains true after containment; issue_ongoing captures whether the exposure continues.
- `unauthorized_account_activity`: verified activity/session without authorization. Remains true for a contained account incident.
- `important_service_unavailable`: an important service/device is unavailable and blocking work. Nonessential inconvenience or a fully usable fallback can be false.
- `issue_ongoing`: the incident's harmful activity or immediate exposure is continuing. A previously downloaded copy can create residual risk after active access has ended; explain that in the rationale.
- `multiple_people_affected`: multiple staff or data subjects are affected; this is broader than how many people reported it.
- `clicked_suspicious_link`: a suspicious page was opened, including via QR/search.
- `entered_credentials`: credentials were entered on the suspicious page. In this schema it requires clicked_suspicious_link=true; normal sign-in is not this symptom.
- `suspicious_download`: an unexpected/suspicious file/program was downloaded or opened. A file quarantined before being opened can be false if it was only detected on external media.
- `unable_to_work`: usual work is materially blocked, even if a partial manual fallback is available.

A source evidence vector uses the question-bank order and T/F/?; generated records use named JSON fields. Unknown values stay null. No unknown is coerced into a negative.

## Review each record

1. Read all three facts: situation, observation and impact, as rendered in the report variant.
2. Check the primary category against the boundary rules above.
3. Check severity against observed impact and all applicable hard rules; inspect the rationale.
4. Read all ten evidence answers. Mark contradictory or unsupported assumptions for correction.
5. Check the wording for accidental real identifiers, nonsensical phrasing, or loss of meaning in a variant.
6. Consider whether a supposedly separate scenario is actually a paraphrase of another. Related scenarios must stay in one leakage group across the splits.
7. Accept each report explicitly or mark Needs changes with a note in DATASET_REVIEW.html. Do not approve a family based only on its first variant.

Priority ambiguities: OT07 (browser warning vs a social-engineering attempt); PH05/PH06 (contained credential exposure vs observed account misuse); AC04 (uncertain disclosure vs account compromise); DE03 (ended access but downloaded copies remain); OT08–OT10 (unresolved symptoms). Their current labels are proposals for candidate review, not adjudicated truth.

Corrections belong in `data/source/scenarios.json` (or the variant builder for a rendering defect), followed by regeneration, validation and review. Changes invalidate the previous dataset hash and review export; preserve the old export as evidence and review the new version. Lock the dataset before model tuning.
