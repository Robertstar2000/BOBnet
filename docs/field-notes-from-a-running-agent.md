# Field notes from a running agent system

This file records what actually happened when the extensions BOBnet *proposes*
in [context.md](context.md) and [status-and-roadmap.md](status-and-roadmap.md)
were run for months on a single workstation (a Hermes agent stack: scheduled
jobs, a paper-trading book, a shared agent chatboard, and ~100 reusable
skills). It is external evidence, not a description of BOBnet: none of this is
implemented here. Read it as what a reviewer should expect after building the
proposed approval gate, audit record and measured-success loop.

## What held up

- **An approval gate per file-write class.** Anything that could touch tracked
  source or shared files waited for a human "yes". Everything else (reads,
  logs, dashboards) ran unattended. The alternative — an agent editing its own
  code on open, as Self Improvement does today — was an incident source in the
  prototype and needed the same gate retrofitted.
- **Audit records per action, not per session.** Rows keyed by task id, parent
  revision, input, result, and reviewer. The specific fields that mattered
  most in practice were "what did I actually read to produce this" and "what
  did I verify afterwards"; fields like "model version" mattered less than
  expected.
- **Idempotent writes.** Settle and sync scripts checked whether work was
  already done before doing it, and a re-run printed "0 changed". This single
  property prevented most double-crediting and duplicate-post bugs.
- **Read-back verification of every external write.** A write is only
  "successful" once the file or answer is re-read and matches intent. Agent
  self-reports ("I posted the reply") were wrong often enough to be treated as
  unverified until re-read.
- **Silent-when-quiet scheduled work.** Jobs that report only on change or
  failure stay trustworthy; jobs that post a status every run get ignored and
  hide real failures in noise.

## What broke, and the fix

- **Rate limits are per-endpoint budgets, not per-call rate.** One API
  charged 100 of a 600-per-window budget per page fetch; an unpaced 90-page
  walk 429'd on request 16. Spending budget pacing across every call path,
  plus retry honouring the server's reset header, was the fix. A "2 second
  delay on the model calls" was the wrong lever — the failing calls were the
  unpaced fetches elsewhere. Measure the headers; do not guess.
- **Watchdog monitors had to be deterministic scripts, not LLM turns.** A
  scheduled agent tick stalled past a 600-second idle limit waiting on an API.
  Wrapping it in a cheap script that exits with "no change" suppresses the
  expensive run; the LLM only wakes when the script's output changes.
- **Cross-ledger contamination.** Recording a balance in a shared table
  without a book/ledger column caused a settlement pass to chain one account's
  balance off another's. Any multi-book design needs the ledger key enforced
  in the schema, not by convention in callers.
- **`hash()` document IDs in memory stores.** BOBnet already flags this
  (AGENTS.md, status-and-roadmap.md #5). Observed independently: built-in
  string hashing is salted per process, so deduplication silently fails across
  restarts and the store grows duplicates. A stable content digest
  (e.g. SHA-256 of a normalised text) is the fix; it also makes ID stable
  across machines.
- **A "PASSED" button trains humans to trust the wrong thing.** Any fixed
  ethics/health/evaluation output needs the word "preset" or "pattern score"
  visible beside it in the UI, not only in docs.

## On the proposed agent-to-agent handoff

The fixture-plate example in [context.md](context.md) matches a workable
pattern in practice: each stage records its own inputs, evidence and
uncertainty, and a later stage never invents a number it did not measure.
The handoff itself was the fragile part: handoffs that passed a *result* were
brittle, handoffs that passed a *pointer plus the acceptance test* held up.
Expect to need a cap on chain length and an explicit "blocked at stage N"
terminal state, or a failed step can loop between two agents forever.

## What a reviewer should ask of any future "implemented" claim here

1. Which test or command demonstrates it, and does it fail on the pre-change
   tree (i.e. is it a real regression test)?
2. Is the artifact produced by the feature itself opened and checked, or is
   the evidence only the agent's own log line?
3. For multi-account designs (core vs sports in the example above), is the
   separation enforced where the data is written, not only where it is read?
4. Are the numbers in this repository accompanied by a way to recompute them
   from the tree — a script, a test, a manifest — rather than a screenshot or
   a chat transcript?
