---
name: holon-memory
description: Recall from and contribute to a Holon organization's institutional memory and knowledge base. Use when you start exploring anything (someone may already know it), and when you learn something the next person should not have to rediscover.
kind: operation
roles: [head, researcher, planner, executor, verifier, steward]
version: 2
---

# Institutional memory

Memory is how the organization outlives every session. It is scoped from you outward: your own
(`emp:<id>`), your department's, the organization's, plus the project and the task class.

## Protocol

1. **Recall before you explore:** `$holon memory search "<terms>"`, narrowed with
   `--scope dept:<slug>`, `--scope emp:<your id>`, a project ref, or `class:<task class>`.
   `$holon memory context <stage id>` previews exactly what a stage's brief will contain.
2. **Contribute through your result.** `learnings` become your memory (or the project's, for
   facts); `decisions` bind future work; research `terrain` becomes the knowledge base. They are
   deduplicated, and lessons several colleagues learn are promoted to the department.
3. **Add directly** only knowledge that did not come from a run:
   `$holon memory add --scope dept:<slug> --kind fact --content "…" --provenance "<source>"`.
   Employees write their own and their department's scopes; the organization scope grows by promotion.
4. **Curate what is already there.** The verbs behind the outcomes above, which this skill used to
   describe without naming. **These are the CHAIR's, not yours** -- an employee that runs one is
   refused by the broker, because each is `actor=chair`: `$holon memory promote <id> --to
   dept:<slug>` (or `--to org`) grows the organization's scope, `$holon memory pin <id>` /
   `$holon memory unpin <id>` mark an item every run in its scope must see, `$holon memory retire
   <id>` withdraws one that is wrong or stale, and `$holon memory state <project>` reads or sets a
   project's checkpoint. Name them in a proposal (`$holon msg send chair "…" --as <your id>`)
   rather than reaching for them: if a fact you wrote is wrong, say so and let the Chair retire it.

| Kind | For |
|---|---|
| fact | something true about the world (terrain) |
| decision | a choice made with authority that future work must respect |
| constraint | a rule that must not be broken |
| preference | how the Chair or a head wants things done |
| lesson | what went wrong or right, and what to do next time |
| open_question | an unknown that blocks or risks work |
| glossary | a term the organization uses with a specific meaning |
| artifact | a pointer to something outside memory (a file, a run, an entry) |

**Two stores, one routing rule:** your runtime's own memory bank is working memory,
private to this instance's bodies — not part of the organization's memory and never
searched by the kernel. Everything the organization must retain, deduplicate, promote
and audit lives here, and is written through these commands or your result.
