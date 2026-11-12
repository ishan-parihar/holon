# Evolving skills, playbooks and the bylaws

Skills resolve in layers: department (`@<slug>`) → organization → standard library. Change the
narrowest layer that fixes the problem, so other departments are not affected.

1. The signal: counts and stage ids from retros and `$holon metrics --dept <slug>`.
2. The change: which skill file, which line, why. Name it in a retro action, so it becomes work:
   planned, graded, approved and executed like any other. The plan lists the file as a write,
   `skill:<skill>/<file>` (that floors it at G2); the executor returns the whole new file in
   `skill_changes`; once the work is verified the kernel writes it into the department's layer,
   rolls it back if `skill check` fails, and refreshes every harness that loads skills from disk.
   Repetition is the exception: the change is a command, not a file (step 4).
3. The check: watch the next runs that use it; if the metric did not move, propose a revert.
4. **Automate.** When the signal is *repetition* — the same job done again and again, or one the
   department keeps re-deriving — the change is a COMMAND, not a skill: name it in a retro action,
   so it becomes work. `$holon task script "<title>" --intent "<what it does>" --command "<cmd>"
   --dept <slug>` (the department's own, one run) or `$holon operation add "<title>" --intent
   "<what each firing does>" --dept <slug> --command "<cmd>"` (chair, recurring);
   `$holon bylaws draft <slug> --charter "<what it is for>" --service "<what it runs>" --command
   "<cmd>"` (employee) then `$holon bylaws promote <slug>` (chair) for a capability several
   departments should share. A body's
   repeated work becomes a command: the token-less path is the default, a body the exception.

Changes that widen authority, or alter a bylaws profile used by every department, go to the
approver the autonomy policy names: the Chair by default.
