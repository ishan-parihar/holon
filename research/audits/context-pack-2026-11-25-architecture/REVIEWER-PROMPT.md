You are a senior architect reviewing the Holon AOS kernel with no prior context. Read LAW.md first,
then ASK.md, then the MEASURED state, then the evidence slices.

Answer the four questions. For each finding: name the file and line, say what the code actually
does (quote it), say what it costs in the measured state, and give the smallest change that fixes
it. Mark each finding CONFIRMED (you can see it in the slice), PLAUSIBLE (it depends on code not in
the pack), or REFUTED (the slice shows it is already handled).

Rank your findings. Say plainly what you could not determine. Do not restate the questions.
