# The Telegram interaction layer of holon-aos — round of 2026-11-23
#
# Subject: the two bot surfaces (@ip_holonc_bot = this repo's adapter, @ip_holon_bot = the
# gateway's), the token placement that decides which one speaks, the inbound surface's liveness,
# and the missing surface area between the kernel's communication commands and the phone.
#
# Roles are fixed and ordered: delta, state, ask, law, evidence, analysis, lenses.
# Build from the repo root:  python3 $CP build research/audits/context-pack-2026-11-23-telegram-surface --spec research/audits/context-pack-2026-11-23-telegram-surface/pack.spec

[A-DELTA] what changed since the 2026-11-20 two-surface audits: both pollers dead, the clock moved, the digest's bot changed, and which of the old findings still hold
research/audits/context-pack-2026-11-23-telegram-surface/A-DELTA.md

[B-STATE] the surface as it is: the two bots and their tokens, what each process does, what the operator can do today, and what the health checks assert
research/audits/context-pack-2026-11-23-telegram-surface/B-STATE.md

[C-ASK] the seven decisions that block the design, the operator's request in their words, and what a good answer looks like
research/audits/context-pack-2026-11-23-telegram-surface/C-ASK.md

[D-LAW] the binding law, verbatim: the ten laws, the role vocabulary, and the notify/chair configuration contract
AGENTS.md "@## Laws (enforced by..@## Verify a change"
docs/BYLAWS.md "@## 1. Roles and stages..@## 2. Profiles"
docs/BYLAWS.md "@## 6. `holon.toml` reference..@## 7. Operations"

[E-EVIDENCE] every measured figure with its class, population, basis and producer; and what is explicitly not measured
research/audits/context-pack-2026-11-23-telegram-surface/E-EVIDENCE.md
research/audits/context-pack-2026-11-23-telegram-surface/E-MEASURED.txt

[F-ANALYSIS] the artefacts under review: the adapter (both directions), the renderer, the health check, the kernel's communication surface, the prior audit record
adapters/telegram/holon_telegram.py
adapters/telegram/render.py
adapters/telegram/README.md
holon/integrity/doctor.py "@def _telegram_surface(k, add) -> None:..@def _notion_mirror(k, add) -> None:"
docs/COMMANDS.md "@## the Chair's surface..@## communication"
docs/COMMANDS.md "@## communication..@## intactness"
docs/design/2026-11-20-telegram-two-surface-audits.md

[G-LENSES] the eight required passes, each of which must produce at least one named finding
research/audits/context-pack-2026-11-23-telegram-surface/G-LENSES.md