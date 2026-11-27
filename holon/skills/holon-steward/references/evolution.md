# Evolving skills, playbooks and the bylaws

Skills resolve in layers: department (`@<slug>`) → organization → standard library. Change the
narrowest layer that fixes the problem, so other departments are not affected.

1. The signal: the counts and stage ids in your brief (the department's numbers travel with the retro).
2. The change: which skill file, which line, why. Name it in a retro action, so it becomes work:
   planned, graded, approved and executed like any other. The plan lists the file as a write,
   `skill:<skill>/<file>` (that floors it at G2); the executor returns the whole new file in
   `skill_changes`; once the work is verified the kernel writes it into the department's layer,
   rolls it back if `skill check` fails, and refreshes every harness that loads skills from disk.
   Repetition is the exception: the change is a command, not a file (step 4).
3. The check: watch the next runs that use it; if the metric did not move, propose a revert.
4. **Automate.** When the signal is *repetition* — the same job done again and again, or one the
   department keeps re-deriving — the change is a COMMAND, not a skill. Name it in a retro action,
   the way `briefs/retro.md` shows: `"lane": "script"` with its `"command"` for one run, or
   `"cron"` with its `"command"` for a repeating job. The kernel creates it, prices it, and seats
   it with the approver its grade names. **You do not run it**: the retro stage is observe
   posture, and its fence is 31 POSIX read tools with no `holon` in it — saying it in your result
   is the whole of your part. The kernel's two routes are `holon task script` (a department's own,
   one run) and `holon operation add` (the Chair's, recurring); name the ACTION and the kernel
   files it through the right one. A capability several departments should share is a unit:
   `holon bylaws draft` proposes it and `holon bylaws promote` (the Chair's) lands it, so name
    that as an action too and the executor runs the draft. A body's repeated work becomes a command:
    `script` runs it with no body and no tokens. Every stage's brief states the rule and
    the measured price in full.

Changes that widen authority, or alter a bylaws profile used by every department, go to the
approver the autonomy policy names: the Chair by default.
