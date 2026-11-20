"""The Differentia and the Assay: Branch E's ledger, and the three gates that close it.

PACKAGE, not a module (plan 16.2 G4 / J9). Agape is `holon/integrity/` (15 modules); Eros was one
918-line file. An arbiter that weighs two drives needs two things it can name symmetrically.

WHY THIS SPLIT IS SAFE. Every caller writes `from holon.execution import variation` and then calls
`variation.x()`. `__init__.py` re-exports the whole public surface, so no caller changes and the
import DAG is unchanged: `variation` is still one node with the same edges. The census is what had
to survive this move (the plan says a move that adds a cycle is worse than the asymmetry), and a
package whose `__init__` re-exports is the same node to the census as the file was.

THE SECTIONS ARE THE FILE'S OWN. Intake (where a stated shortfall comes from), Differentia (what
was tried, at what cost), Assay (fitness before and after, with min_samples), Gates (retain,
promote, the three gates), Readers. Nothing was invented for the split; the seams were already
comment banners in the file.

Law 3 unchanged: these tables are this package's own, and `work.py` stays the only writer of tasks,
outputs and runs.
"""

from __future__ import annotations

# The public surface, re-exported so every caller writes `variation.x()` unchanged. `*` skips
# underscore names, so the two the suite legitimately reaches for are named explicitly: `_READERS`
# (a test asserts the intake's sources are the design's own) and `write_txn` (a test swaps it to
# simulate a crash between the files and the undo row). Patching `variation.write_txn` must reach
# the name `gates.promote` actually calls, which is only true if this package and that module read
# the SAME module object -- hence the explicit alias, not a second import.
from . import common as _common, intake as _intake, differentia as _differentia, assay as _assay, gates as _gates, readers as _readers  # noqa: F401

from .common import *          # noqa: F401,F403
from .intake import *          # noqa: F401,F403
from .differentia import *     # noqa: F401,F403
from .assay import *           # noqa: F401,F403
from .gates import *           # noqa: F401,F403
from .readers import *         # noqa: F401,F403

from .intake import _READERS   # noqa: F401 -- a test asserts the intake's source list
from .common import write_txn  # noqa: F401 -- a test swaps it to simulate a crash
