# ASK — two decisions open, one owner

The operator (the Chair) owns both. Neither is answerable from the artefacts alone;
each needs a judgement about risk appetite or content.

## A. The résumé corpus is at its page-density limit

Nine of eleven résumés now fill 97.5–99.5% of a page against a 97% ceiling in
`lint_resumes.py`. The gate therefore fails 9 of 11 and no PDF may ship.

- **Population:** the 11 `.md` sources in `capabilities/identity/resumes/`.
- **Basis:** `check_density` measures the rendered PDF's text extent as a fraction of
  the page box.
- **Selection constraint:** the corpus was already at ~96–97% before the 2026-11-19
  figure corrections. The corrections changed same-length digit strings
  (7,168→7,120; 203→212; 1,170→1,211). In a proportional face (Helvetica) digit
  widths differ, so line breaks move and a corpus at the margin tips over.

Two options, and the choice is a content decision, not a mechanical fix:
1. Trim the prose of the nine bullets until each is under the ceiling.
2. Raise or remove the ceiling, accepting the risk the check exists to prevent
   (a spill to a second page, or a page too dense to scan).

## B. Does this host file applications, or only prepare them?

The executor is bridged and works to the submit button. Every live submit requires
`--approval` and `--reason` through the outbound gate. **No approval has ever been
given**, so the last mile is unproven.

- If this host **prepares**, the dry-run path is the intended steady state and the
  submit code should be left explicitly unreachable by default.
- If this host **files**, one supervised live submit is needed on a low-stakes
  posting to prove the confirmation probe reads the site's real response.

## C. Smaller, and answerable by anyone reading this pack

- `inbox-scanner` has no OAuth token at all (`Token file not found`), so replies are
  never classified and the digest's reply counts are stale. Needs a human to create
  a Gmail OAuth client with a `http://localhost` redirect.
- 11 pre-existing failures in `departments/opportunity-recon/tests/test_apply_stage.py`
  (decision-boundary assertions such as `'fallback' != 'refused'`). Proven
  pre-existing by reverting a one-line change and re-running. `opportunity-recon` is a
  pool member of this department, so the red suite will keep surfacing.
