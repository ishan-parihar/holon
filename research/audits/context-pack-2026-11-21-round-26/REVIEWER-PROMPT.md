# Reviewer prompt

You are reviewing a system, not a document. The pack holds five sections: what was built (A-STATE),
the question this round asks (B-ASK), the laws and config the change must keep (C-LAW), the four
mechanisms themselves as source (D-EVIDENCE), and the defect ledger with its guard tests (E-LEDGER).

Answer the question in B-ASK. Rules that make the answer worth reading:

- **Cite the artefact.** Every claim names a file and, where you can, a line or a function. A finding
  with no locator is an opinion, and opinions do not survive verification.
- **Label each finding `confirmed` or `plausible`.** Confirmed means you traced it in the source in
  front of you. Plausible means it follows from the design but you could not see the line. The
  reviewers before you did this and it is why their findings could be adopted quickly.
- **Prefer a specific defect over a general concern.** "The breaker will gate healthy automations
  when a dependency flaps for ten minutes because `operational` has a budget of 1" is actionable.
  "Consider the breaker's tuning" is not.
- **Say what would falsify each finding.** The next round verifies findings against the tree; a
  finding that names its own falsifier is one the verifier can close in minutes.
- **Do not restate the ledger.** It is 25 rounds of defects already found and fixed. If a mechanism
  it describes looks wrong to you, say so and cite it -- but a summary of it is not an answer.
- **The sharpest thing you can do** is find a place where the source and its own documentation
  disagree. Twenty-two of the twenty-five rounds in the ledger found exactly that: a reader looking
  at the wrong population, or a rule that was documented and never implemented. If that pattern is
  still present, show it. If it is not, say so plainly -- that is a finding too.
