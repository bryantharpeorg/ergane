---
state: draft
fixes:
  - verify/a-deterministic-gate-refusal-names-no-cause-an-operator-can-read
# TRIMMED 2026-12-24: US3, US4, FR-011 to FR-020 and the finding
# verify/a-gate-that-runs-exactly-once-cannot-see-a-flaky-gate moved to spec 316
# (a-gate-can-run-more-than-once). This spec keeps US1 and US2. Task and trap
# numbers were kept, so the plan's traps 1, 2 and 8 to 12 are gone on purpose. The
# notes below were written before the trim.
#
# DRAFTED 2026-09-04 by the refinement workflow (refinement-2026-09-04) from
# docs/triage-2026-09-03-ergane-web-round3.md § "a-gate-refusal-names-what-refused"
# (lines 294-311), against ergane-buildout at 602a92c.
# Every `file:line` in spec.md and plan.md was read from that commit with `sed`
# and verified to resolve to the symbol named, not recalled.
#
# WHERE THIS CAME FROM. Two ledger rows, both open, both `severity=warning`, and
# both about the same sentence. The first was measured by the operator on
# 2026-08-25 against epic-106 node us6 attempt 1: verdict FAIL, `judge_outcome`
# null, `rejection_cause` None, `terminal_reason` None — the deterministic gate
# refused before the judge ran, and that is the entire record. Five places were
# searched (the archived stdout.log, the attempt transcript directory, the
# worker journal over the exact window, `.factory` newer than the dispatch, and
# `ergane build --help`) and no gate output was in any of them. The second came
# from the `ergane-web` round-2 hand-over as N42: independent validation from a
# clean clone found a smoke gate failing 2 of 4 executions of the command
# exactly as declared, while the same test in isolation passed 3 of 3.
#
# WHAT IT COST, MEASURED. Diagnosing one refusal costs a hand re-run of the whole
# suite in the node's worktree — roughly 7 minutes on this box — and the re-run
# may not reproduce: on 2026-08-24 22:54 the operator gate on c3fb86e failed on
# `tests/test_us4_boundary.py::test_hanging_agent_is_killed_at_deadline_with_no_survivors`
# and that test passed in isolation in 3.40s, because the failure was contention
# against a concurrent boundary gate. A refusal that is not written down cannot
# be told from a flake after the fact. The second row's cost is the one the
# reporter named: twelve landed stories could not have caught the 2-of-4 smoke
# failure, so the defect shipped and the first person to meet it was whoever
# cloned the repository.
#
# WHY THE NAMING HALF IS FIRST. The reporter wrote, in the row itself, "This is
# not an argument for running every gate N times", and named a flake ledger keyed
# on test name as the cheapest alternative. A ledger keyed on test name needs a
# test name. Nothing in this factory records one today, so the naming half is the
# prerequisite that makes a flake countable at all, and it is US1 and US2.
#
# THE KEY. It is fixed whole by US1 (the row records what refused) and US2 (the
# operator reads it from `ergane build status --json` without a re-run): its
# summary names exactly those two halves and nothing else.
#
# NOT IN SCOPE. No third `GateStatus` member and no third `OverallVerdict`
# member: a disagreement between executions is a recorded field, not a new
# outcome flowing through `gates_passed`, the verdict truth table and the ladder.
# No gate runs twice by default. No cross-attempt flake ledger. No change to what
# the judge is shown, to the retry ladder's arithmetic, or to the merge queue.
# The ledger grades both rows `warning` and the source document's own header
# reads P2; a promoted priority is not a licence for a larger build.
#
# REPAIRED 2026-09-04 (refinement-2026-09-04), same sha 602a92c: split the
# oversized US3 into US3 (the repetition and disagreement mechanism, driven by a
# runner-level view) and a new US4 (the manifest declaration that fills that
# view), because the nearest landed analogue — 084-US3 (d4a1406), the same
# manifest-key-to-runner path — measured 49,371 bytes of a 65,536-byte refusal
# threshold at five scenarios, and the old US3 was a strict superset of it at ten.
# FR-011..FR-019 were renumbered so the mechanism FRs precede the declaration
# ones, and the prohibition half of the old FR-018 became its own FR; the FR count
# went 19 to 20 and no requirement was dropped. Narrowed FR-006 to
# `ergane build status --json`, which is the surface that actually carries an
# attempt's history. Tightened US1-S6 so the cross-executor claim cannot be
# discharged by a test that skips where bwrap is absent. Two traps added (the
# worker's parser predates the landing; a skipped bwrap test proves nothing) and
# four `_AcceptedConfig` citations rewritten into the checked symbol form.
# `fixes:` is unchanged: both keys still map whole onto the FRs, US3 and US4
# jointly where US3 alone stood before.
---

# Feature Specification: a gate refusal names what refused

**Created**: 2026-09-04
**Depends on**: nothing.

## The gap, stated precisely

A node refused by the deterministic gate records `verdict: FAIL` with
`judge_outcome: null`, and no surface an operator can reach names the check that
failed. The chain is six steps, and the last is why a re-run does not close it.

1. A gate's entire account of its own failure is a text tail. `GateResult`
   carries `output_tail` at `factory/verify/models.py:403` — `GateResult`, the
   last 32 KiB of combined stdout and stderr, cut by
   `factory/verify/gates.py:369` — `tail_output`. There is no field for a check
   name, and nothing derives one.
2. The evidence store persists exactly that and nothing computed from it:
   `factory/verify/store.py:1091` — `_gate_to_dict` writes `output_tail`,
   `worktree_writes` and `writes_declared`, so re-reading a stored row gives back
   the same undifferentiated text.
3. Everything downstream that is not the operator does get the tail. The retry
   prompt quotes it verbatim for the next attempt at
   `factory/workgraph/prompt.py:867` — `_attempt_block`; the judge is shown the
   last 2 KiB at `factory/verify/judge.py:441` — `_gate_blocks`; the escalation
   message quotes it at `factory/notify/messages.py:536` — `_render_attempt`.
4. What the operator reads is `ergane build status --json`, and it reads the epic
   status query, which returns `history=tuple(record.history)` at
   `factory/workgraph/workflow.py:895` — `epic_status`.
5. That history is a tuple of `AttemptRecord`
   (`factory/verify/models.py:1245` — `AttemptRecord`), whose fields are attempt,
   persona, verdict, judge_outcome, model_alias, pre_agent and credential_source.
   No gate, no check, no output. The measured row was
   `{'attempt': 1, 'judge_outcome': None, 'model_alias': ..., 'persona': ...,
   'verdict': 'FAIL'}` and that is the whole record. **The agent is told and the
   operator is not.**
6. So the operator's only move is to re-run the suite by hand in the node's
   worktree, and a re-run answers a different question than the one asked,
   because every gate is executed exactly once and a test may pass the second time.

## The rule this spec is asking for

**A gate refusal is a record of what refused — the checks named where the
runner's output format is recognised, the raw tail where it is not — readable by
the operator from the attempt record itself.**

What a gate records about the checks that refused it:

| gate outcome | output carries a recognised runner's summary | recorded check names |
|---|---|---|
| PASS | — | **none** — a green gate refused nothing |
| non-PASS | yes | the names that runner printed, in the order printed |
| non-PASS | no | **none**, and the tail remains the whole evidence, unchanged |

### What this spec is not

It is not a new verdict. No `GateStatus` member is added
(`factory/verify/models.py:73` — `GateStatus` keeps exactly five) and no
`OverallVerdict` member is added (`factory/verify/models.py:114` —
`OverallVerdict` keeps exactly two).

It is not a change to how many times gates run. That is spec 316.

It is not a flake ledger. Nothing correlates check names across attempts, across
nodes or across epics; a name is recorded on the row that produced it, and what
anybody does with the corpus is a later spec's problem.

It is not an inference engine. A gate whose output matches no recognised runner
records no names at all, rather than a guess assembled from lines containing the
word "failed".

## User Scenarios & Testing

### User Story 1 - The gate result records the checks that refused it (Priority: P1)

As the factory, when a deterministic gate refuses a node, I write down which
checks refused it, so the fact survives the attempt that produced it.

**Why this priority**: P1 and it depends on nothing. The other story in this
spec reads a field this one creates; without it US2 has nothing to report.

**Independent Test**: Build a gate outcome carrying a recognised runner's failure
summary, turn it into a result, and read the recorded names; do the same for an
outcome carrying an unrecognised format and for a green gate.

**Acceptance Scenarios**:

1. **Given** a gate that exited non-zero and whose recorded output carries a
   recognised runner's failure summary, **When** the outcome becomes a
   `GateResult`, **Then** the result carries the check names that summary
   printed, in the order printed, and a committed test asserts each name against
   the pasted output it was parsed from.
2. **Given** a gate that exited non-zero and whose recorded output matches no
   recognised runner signature, **When** the outcome becomes a `GateResult`,
   **Then** the result carries no names and its `output_tail` is unchanged —
   asserted by a committed test on the same object, so a diff that started
   guessing at "failed"-shaped lines fails it.
3. **Given** a gate that exited zero and passed, **When** the outcome becomes a
   `GateResult`, **Then** the result carries no names, because a green gate
   refused nothing.
4. **Given** a gate whose output was long enough that the recorded tail dropped
   its earlier lines, **When** the names are recorded, **Then** every recorded
   name appears literally in the `output_tail` on that same result, proven by a
   committed test that asserts the containment for each name rather than
   asserting the count.
5. **Given** a result carrying recorded names, **When** it is written to the
   verification store and read back, **Then** the names round-trip; and **Given**
   a stored row written before this field existed, **When** it is read back,
   **Then** the names read as empty and no other field moves.
6. **Given** the shipped subprocess executor and a second backend handed to the
   same `factory/verify/gates.py:1511` — `_run_watched` seam, neither of them
   skippable on a host without bubblewrap, **When** each produces a failing
   outcome for one shared fixture command, **Then** both results carry the same
   names, because the derivation is applied once at the single point every
   executor's outcome becomes a `GateResult`. A committed test drives both
   backends; a test that calls the parser directly cannot satisfy this scenario,
   and a bubblewrap-guarded assertion may be added beside this pair but may never
   be the only proof, because it does not execute on the host the gate runs on.

### User Story 2 - The operator reads what refused without re-running the suite (Priority: P1)

As an operator whose node was refused by the gates, `ergane build status --json`
tells me which gate refused and which checks it named.

**Why this priority**: P1 and it depends on US1 having written the names down.
This is the story that ends the measured cost: seven minutes of hand re-running,
against a suite that may not reproduce the failure.

**Independent Test**: Compose a verification result whose gate refused with named
checks, append it to a node's history, and read the attempt record the status
query returns.

**Acceptance Scenarios**:

1. **Given** an attempt refused by a deterministic gate whose result named two
   checks, **When** the attempt record is built, **Then** the record carries a
   refusal line naming the gate, its status and both check names, and a committed
   test asserts the exact string.
2. **Given** an attempt refused by a gate whose result named no checks, **When**
   the attempt record is built, **Then** the refusal line still names the gate and
   its status and says the check names were not recognised — never an empty
   string, which reads as "nothing refused".
3. **Given** an attempt that passed its gates, **When** the attempt record is
   built, **Then** the record's refusal line is absent, so the field marks a
   refusal rather than annotating every row.
4. **Given** each of the three places the epic workflow appends an attempt record
   *from a verification result* — the main loop, the operator hand-back path and
   the conflicted re-sync recovery — **When** each appends, **Then** each
   populates the refusal line from the one shared derivation, proven by a
   committed test that exercises all three paths and by a diff in which the
   derivation is called three times and spelled once.
5. **Given** a node history recorded before this field existed, **When** it is
   replayed and the status query answers, **Then** the query answers with the
   refusal line absent and raises nothing, because the field is defaulted the way
   `model_alias` is.
6. **Given** an escalation message rendering a refused attempt, **When** its gate
   line is composed, **Then** the line carries the named checks as a marker beside
   the contention and writes markers already there, asserted against the pasted
   rendered message committed as evidence.
7. **Given** the fourth append site, where an unanswered operator question burns
   a slot and no verification result exists, **When** it appends its FAIL record,
   **Then** the record carries no refusal line, because no gate produced a result
   there and a line invented for it would name a refusal that did not happen.

## Functional Requirements

- **FR-001**: A `GateResult` MUST carry the names of the checks that refused it,
  parsed from the gate's own recorded output where a runner's summary format is
  recognised, and empty where it is not.
- **FR-002**: The recogniser MUST be signature-based — a named runner and the
  exact shape it prints — following
  `factory/verify/gate_annotation.py:113` — `matched_install_signature`. A general
  search for lines containing words like "failed" MUST NOT be used, and output
  matching no signature MUST be recorded unchanged with no names.
- **FR-003**: The names MUST be parsed from the recorded `output_tail` of the
  same result, so every recorded name is present in the evidence that row
  carries; and the derivation MUST be applied at
  `factory/verify/gates.py:1583` — `_to_result`, the single point every executor's
  outcome becomes a result, and in no individual executor. The committed test that
  proves this MUST drive at least two backends through
  `factory/verify/gates.py:1511` — `_run_watched` without a host-dependent skip.
- **FR-004**: A gate whose status is PASS MUST record no names.
- **FR-005**: The field MUST default to empty and MUST round-trip through
  `factory/verify/store.py:1091` — `_gate_to_dict` and
  `factory/verify/store.py:1105` — `_gate_from_dict`, with an absent value on a
  row written before the field read as empty.
- **FR-006**: `AttemptRecord` (`factory/verify/models.py:1245` — `AttemptRecord`)
  MUST carry a refusal line naming the gate that refused the attempt, its status,
  and the checks it named; the epic status query MUST return it unchanged, so
  `ergane build status --json` answers "what refused" without a re-run.
- **FR-007**: The refusal line MUST be derived by one shared function called at
  every site that appends an `AttemptRecord` **from a verification result** — the
  main loop, the operator hand-back path and the conflicted re-sync recovery —
  and spelled once. The fourth append site, the unanswered-question FAIL at
  `factory/workgraph/workflow.py:2041` — `_run_node`, holds no verification
  result and MUST carry no refusal line.
- **FR-008**: An attempt refused with no recognised check names MUST still name
  the gate and its status and MUST state that the check names were not
  recognised; an attempt whose gates passed MUST carry no refusal line.
- **FR-009**: The refusal line field MUST be defaulted, so a node history
  recorded before it existed replays and answers the status query rather than
  refusing it, following `model_alias` at
  `factory/verify/models.py:1245` — `AttemptRecord`.
- **FR-010**: The escalation message's gate line
  (`factory/notify/messages.py:581` — `_gate_line`) MUST carry the named checks as
  a marker beside the contention and writes markers already rendered there.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-006, FR-007, FR-008, FR-009, FR-010]
```

One `depends_on_merged` edge and no pass-edge, declared rather than left inferred
(069-US2 FR-007). US2 reads the field US1 adds to `GateResult` and would have
nothing to report before it merges.
