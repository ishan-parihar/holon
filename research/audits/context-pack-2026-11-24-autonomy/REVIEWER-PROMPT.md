You are reviewing a small slice of a working system. Answer the three questions in ASK.md.

Read every file in this pack before answering. The MEASURED file is live state read from the
running instance earlier today; treat it as evidence about behaviour, not intent.

For every claim about code cite file:line. Label each finding CONFIRMED or PLAUSIBLE.

The interesting answers name a cause, a smallest fix, and — where no fix is warranted — what was
checked and why the code is right. "No defect found, here is what I verified" is a complete and
useful answer. A finding you cannot support from these files is worse than none.

Do not propose mechanisms the five clauses in LAW.md do not ask for. Where a change is warranted,
name the guard test that would prove it and say what you would assert.

End with the smallest upgrade set: the ordered changes, each with the clause it serves.