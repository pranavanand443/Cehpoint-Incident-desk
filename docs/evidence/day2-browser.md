# Day 2 live browser observation — 10 December 2026 IST

Started the local Uvicorn server with HF_HUB_OFFLINE=1 and TRANSFORMERS_OFFLINE=1; startup loaded the local encoder and inference service successfully.

In Chrome, created a new synthetic case containing “Synthetic report: something unexpected happened on my computer.” The first required question and the “Current triage estimates · Provisional model” disclosure were visible. Answered the first mandatory question No. Server logs show POST /answer → 303 and subsequent GET → 200; the saved case is revision 1, inference status ready, with one accepted answer and the exposed-information question next.

The native Chrome inspection surface then stopped exposing the page content and returned a blank screenshot, including after refresh attempts. Therefore a complete Day 2 browser walkthrough is not claimed. The 71-test suite includes a separate complete HTTP route flow with the actual local model and adaptive questions, as well as independent domain persistence/reopen checks.

No portal actions were performed. The prior Day 1 browser case remains stored.
