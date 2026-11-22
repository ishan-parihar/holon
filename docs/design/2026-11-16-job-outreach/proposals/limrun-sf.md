Subject: A note on operant, and an honest gap on Go

Hi Limrun team,

You asked for a short note on a project and what I personally owned. Here is the honest version.

I built operant, a local-first agent runtime in Rust. The hard problem was not the loop, it was making an agent's behaviour debuggable. I owned the tool-dispatch layer, the journal format and the replay path.

What improved: a class of bug I had been chasing by re-running conversations by hand became reproducible from a journal. Same inputs, same tool responses, same divergence. That turned "it happened once" into something I could fix, and then into a regression test.

Where I would be straight with you: you want Go and Kubernetes controller depth. My systems work is in Rust, and my Kubernetes is operator-level rather than controller-authoring.

I have built the parts underneath it (state machines, durable queues, hash-chained audit) and I would expect to be productive in Go quickly. But I am not going to claim I have written production controllers when I have not.

The reason Limrun specifically: sandboxed remote execution for cloud coding agents is the same shape as an agent runtime.

Isolation, scheduling, observability, and a hard line between what the agent may touch and what it may only read. That is a problem I have been working on from the runtime side and would like to work on from the platform side.

Portfolio: github.com/ishan-parihar/operant and ishanparihar.com.

I am in India and would need sponsorship and relocation, which you offer.

Ishan Parihar
