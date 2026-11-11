---
cron_id: "1bcf46075baf"
employee: emp-1bcf46075baf
name: "job-loop-p2-score"
description: "Phase p2-score of the job-engine autonomous flywheel."
schedule: "15 */4 * * *"
system: "career-pipeline"
status: "active"
sub_system: "loop"
no_agent: false
axe_awareness: true
deliver: "telegram:123456789:129032"
workdir: ""
model: "large-stack"
provider: "Kilo"
enabled_toolsets:
  - terminal
  - web
created: "2026-08-16"
last_updated: "2026-08-17"
notes:
  - "Migrated from revenue-engine as part of AD-054 (2026-08-16)."
skills:
  - job-application-automation
  - resume-system
tags:
  - job
system_pool: job-engine
registers_on_spawn: x
---

# Job loop, phase p2 — score

Score each open application against the role. Rank them.
