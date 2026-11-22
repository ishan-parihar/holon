# The 704 failed rows, decomposed (2026-11-19)

Population: every row in `departments/career-pipeline/data/applications.jsonl` with
`status == "failed"` — 704 of 1,103. Basis: the row's own `error` field, classified by
substring. Owner: the ledger; re-derive at any time.

## Three cause classes, not one

| class | count | what it means |
|---|---|---|
| **Browser-bridge failures** | ~99 | the CDP connection or the file upload broke mid-run: `Locator.set_input_files: ReferenceError: DataTransfer` 31, `CDPSession.send: Protocol error (DOM.setFileInputFiles)` 27, `connect_over_cdp` connection 24 + WebSocket 17, `Page.goto` timeout 25, browser closed mid-run 56 |
| **Selector / ATS-shape failures** | ~186 | `wait_for_selector` 15s timeout 144, `selectors not found` 27, `Lever form never rendered` 15 |
| **Unknown submission outcome** | 99 | `No confirmation found after submit` 56 + `reCAPTCHA` 43 |

Plus 53 rows with no `error` recorded at all.

## The finding that matters

**99 rows say "submitted, but I could not confirm it", and all 99 carry a `job_url`.**
43 of them name a reCAPTCHA challenge. These are not failures of submission; they are
failures of *confirmation*. Reporting them as `failed` overstates failure and understates
delivery, and no amount of executor work fixes them — a human at the URL does.

The second finding: the largest single class is the **browser bridge**, not the ATS pages.
`set_input_files` throwing `ReferenceError: DataTransfer` and `DOM.setFileInputFiles`
protocol errors are both file-upload failures in the neo bridge. The driver's selectors
are not the main problem; its transport is.

## By platform

ashby 350, greenhouse 205, lever 63, wellfound 29, bos-sidecar 26, unknown 27.

## What this does not say

- It does not say whether the 99 unconfirmed applications were received. A human has to
  open the URL.
- It does not separate "the selector is wrong" from "the page shape changed" for the 144
  timeouts; that needs one sampled page per ATS.
- 53 rows have no error field, so they are unclassified, not classified benign.
