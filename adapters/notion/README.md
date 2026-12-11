# adapters/notion — RETIRED (UX Wave 1, 2026-12)

The `holon-notion` mirror is retired. The operator surface is the shared `holon/ux/`
Projection & Command Façade (`holon ux pulse`, `holon ux inbox`, `holon ux dept-scorecard`,
`holon ux evolution`, `holon ux trace`), served to the web console and both Telegram
surfaces from one read layer.

This directory is a tombstone: dated design records still cite this path, and the repo's
citation guard requires it to exist. The adapter code, its unit template, `install.py`'s
Notion setup/tunnel path, the `notion.mirror` doctor check and its tests are all removed —
`git log -- adapters/notion` has the full history. Live instance state is archived at
`$HOLON_HOME/archive/retired-notion-*/`.
