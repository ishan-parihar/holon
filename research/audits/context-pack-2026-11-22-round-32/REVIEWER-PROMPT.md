# Reviewer prompt

You are reviewing the FIXES to a system, not the system from scratch. A prior round of yours found
four defects; all four are closed. The pack holds the design record's account of each fix (A-STATE),
the questions this round asks (B-ASK), the laws (C-LAW), the two changed mechanisms as source
(D-EVIDENCE), and the ledger rows for the fix rounds (E-LEDGER).

Answer the questions in B-ASK. Rules that make the answer usable:

- **A fix is a change, and a change can be wrong.** Do not assume a closed finding means a correct
  fix. The most valuable thing you can do is find a defect the fix INTRODUCED, or a second defect
  the fix walked past.
- **Cite the artefact.** File and function for every claim. A finding without a locator cannot be
  verified and will not be adopted.
- **Label each finding `confirmed` or `plausible`.** Confirmed means you traced it in the source in
  front of you.
- **Name what would falsify it.** The next round verifies against the tree.
- **Question 2 is the one I care most about.** The prior round's sharpest finding was a *shape*: a
  reader consulting a different population than its writer. I found four instances across four
  rounds and closed them. Tell me whether the shape is gone or whether I have only closed the
  instances I happened to look at. If you can find a fifth instance, that is worth more than a
  comment on any of the four fixes.
- **Be specific about severity.** A defect that stops healthy work outranks a defect that lets
  broken work run one more time.
