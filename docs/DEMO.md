# Candidate demo outline — target 6 minutes 30 seconds

This is a recording plan, not a finished video. Record actual terminal/browser use; do not substitute slides for clean-install evidence. Use fictional reports and hide passwords. Keep the candidate's review and ownership clear.

| Time | Show and explain |
| --- | --- |
| 0:00–1:15 | Unzip release into a fresh folder, follow README Compose commands, show elapsed install time and health. State any already-installed prerequisites and caches honestly. |
| 1:15–2:30 | Create fresh fictional report; answer mandatory checks, including Not sure. Explain unknown versus false. Complete adaptive follow-ups and submit; show receipt. |
| 2:30–3:45 | Analyst login; open persisted case, each question reason and posterior. Show restart preserving the case. Start review and close. |
| 3:45–4:30 | Create ransom example; show hard escalation despite low/contradictory model output using the verified test/demo evidence. No automatic remediation. |
| 4:30–5:15 | Show workflow derived from YAML. Reject an invalid probability edit, then publish a valid edit; explain pinned existing-case versions. |
| 5:15–6:00 | Show held-out comparison and limitations: provisional synthetic data, correlated variants, weak severity calibration, small category difference without a demonstrated generalization win; post-review rerun is not blind. |
| 6:00–6:30 | Show tests, install timing, known limits and release contents. Explain candidate review/submission status accurately. |

Explain these decisions in your own words: safety rules precede predictions; immutable history preserves what was known at ask time; prior correction and tempered fusion limit double counting; calibration and held-out evaluation serve different purposes; severity median matches MAE; no live customer data is used.

## Recording notes

Use a fresh extraction and a unique Compose project. In a POSIX terminal in the extracted folder, run `export COMPOSE_PROJECT_NAME=desk_demo_$(date +%s)` before the README commands. Stay in that terminal. Use port 8008 unless you set DESK_PORT. Start timing before extraction and stop when a new report is visible to the analyst. State which downloads were cached. Hide the password and notifications.

For a fictional first report try “A spreadsheet link came from an unfamiliar address. I opened it and closed the tab.” Answer the safety questions consistently. For the second case try “I thought it was a sync issue.” Answer Yes to the locked-files and payment question and open the queue before submission. Show HR-01 and the minimum severity. Only call the prediction contradictory if the screen actually shows disagreement.

To show row validation, change one value without balancing its row. After rejection, reopen Category and transfer 0.01 from one nonzero cell above 0.01 to another below 0.99. Publish in the demo project only. Compare the active version with the earlier case snapshot.

The hybrid got 46 categories right out of 60, one more than the network. Both had a severity MAE of 0.50. The same scenarios have several wordings and the test set was previously inspected, so the difference is descriptive.
