# F-LENSES — instruments, each required to name one finding

Naming a lens earns nothing. Each must force a move.

**L1 — The generated-versus-hand test.** Find every artefact the kernel could generate
from a source but does not. For each, name the drift it has already allowed or would
allow. The schemas are generated and cannot drift; what else is in that class?

**L2 — The reverse-binding test.** Law 7 binds every term to a mechanism. Run it
backwards: name a mechanism with no term, or a check that runs and governs nothing.

**L3 — The one-writer audit.** For each database and each shared directory, count the
writers. A store with two writers and no lock is a lost update waiting for a timer.

**L4 — The seam-crossing test.** The kernel's own rule: an interface is done only when one
test crosses the seam with the other side's real artifact. Name an interface whose tests
stub the far side, and say what would break that the tests would not catch.

**L5 — The serialisation test.** One Chair key, one agent UID, one broker, one heartbeat.
For each, say what work queues behind it and whether the queue is load or design.

**L6 — The deletion test.** For each of the eleven laws, name what would break if it were
deleted. A law whose deletion breaks nothing is prose.

**L7 — The growth test.** The tree grew from one kernel module to 32 units. Name the
mechanism that would tell you a unit should be merged, split or deleted — or state that
none exists.
