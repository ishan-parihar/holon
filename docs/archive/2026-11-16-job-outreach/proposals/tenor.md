Subject: Replay and eval gates for agent harnesses

Hi Tenor team,

Your posting asks for tool-use loops and for evaluation and promotion gates. The gate is the part I have spent two years on, so I will be concrete about what exists.

operant is a local-first agent runtime in Rust. The interesting part is not the ReAct loop, it is that tool dispatch is mediated: every call is journaled with its inputs, its outputs and the policy decision that allowed it. Replay is deterministic, so I can re-run an agent's exact trajectory against a changed tool and diff where the behaviour diverged. That turns "it went wrong once" into a failing test.

The evaluation gate is the same mechanism read forward. Because the journal is the source of truth, a change to a tool or a prompt can be scored against recorded trajectories before it ships, rather than after a user notices.

The data side of your list (warehouse, ETL, modelling) is the part I would be learning on your stack rather than teaching. I have built the event and telemetry layers underneath agents, including ClickHouse-backed analysis of tool-call traces, but I have not owned a production warehouse.

Two things about me that are checkable rather than asserted: the code is public at github.com/ishan-parihar/operant, and if a number in this note matters to you, ask and I will show you the command that produced it.

I am based in India and would need US sponsorship and relocation, which you offer. I would rather say that in the first message than the fourth.

Ishan Parihar
ishanparihar.com
