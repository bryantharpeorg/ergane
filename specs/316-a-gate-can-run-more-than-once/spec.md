---
state: draft
depends_on_landed: []
fixes:
  - verify/a-gate-that-runs-exactly-once-cannot-see-a-flaky-gate
---

# A gate can run more than once

## Scope and authority

Each gate runs once per attempt. A check that fails half the time passes half the
time, and the story lands. Nothing in the record says the gate was doubtful.

On 2026-12-23 the operator chose this fix for the finding named above: "An opt-in
per-gate repeat count in ergane.yaml, default 1: every run must pass, and a
disagreement is recorded on the GateResult", refined from draft spec 146's US3 and
US4 "as its own small spec". This is that spec. It does three things:

1. A repository can declare `runs:` in `ergane.yaml`, a count for each gate it
   doubts.
2. The gate runner runs that gate up to that many times. Every run must pass. The
   gate's one result says how many runs there were and whether they disagreed.
3. The next builder and the operator are told, and the setup guide says how to use
   it.

Nothing else was approved, and nothing else is here. See "Out of scope".

**Spec 146** stays a draft. This spec replaces its US3 and US4 and takes nothing of
its US1 and US2, which name the checks a refusal came from. It differs from 146 in
these points:

- Ergane stops once the runs disagree. 146 makes every declared run (its FR-011).
- A failure and a timeout agree, and a run that could not start is no evidence. In
  146 any two different statuses disagree (its FR-013).
- 146 has no highest count. Here it is 10, and a manifest that repeats a gate is
  refused when its gates cannot fit in the time they share.
- `ergane build why` shows the runs too.

Until 146 is trimmed, it still describes the same key and still lists the same
finding. It cannot dispatch while it is a draft, so nothing is built twice.

## What happens today

Read at `cf178004` on 2026-12-24.

- `factory/verify/gates.py:2197` — `_run_watched` runs one gate's command once. Both
  gate-list runners call it once per declared gate.
- `factory/verify/models.py:546` — `GateResult` has no field for a number of runs.
- The setup guide has a section, "A gate that may be flaky", that tells a repository
  to loop the command inside the gate. That works, but the loop is one gate to
  Ergane. Its one timeout has to cover all the runs, a flake is recorded as a plain
  FAIL, and the guide says so: "Nothing records that the runs disagreed."

## Assumptions

- **The number is how many times the gate runs, not how many extra times.** So 1 is
  today's behaviour, and `runs: {smoke: 3}` means three runs at most.
- **Two runs disagree when one passed and another ran and did not.** A run passes
  when its command starts, ends in time and exits 0. A run that failed and a run
  that timed out agree: neither passed. A command the sandbox would not start says
  something about the host and nothing about the gate, so it is not a disagreement.
- **Running stops when nothing more can be learned.** That is when two runs have
  disagreed, when the count is reached, or when a run could not start. After a pass, a failing run ends it at
  once. After a failure, the gate runs again, because only another run can tell a
  flaky gate from a broken one. So a broken gate costs all its runs.
- **A disagreement is a failure.** The gate's status is the failing run's. The
  attempt fails and costs what a failing gate costs today. There is no new status
  and no free retry.
- **The runs share the worktree, and nothing cleans it between them.** A gate that leaves
  something behind can fail its own next run. A declared artifact is whatever is on disk
  after the last run, so it can be an earlier run's.
- **A count does not prove a gate sound.** A check that fails half the time still
  gets through three runs one time in eight. The guide keeps saying so.

## User Scenarios & Testing

### User Story 1 - A declared gate runs more than once, and its result says so (Priority: P1)

As an operator who doubts a gate, I declare how many times it runs. A gate that
fails now and then stops a story more often, and the record shows that it both
passed and failed on the same code.

**Why this priority**: This is the approved fix. The second story only shows what
this one records.

**Independent Test**: Run a manifest with `runs: {smoke: 3}` through `run_gates`
with a scripted executor, once down each of the two paths the runner has, and read
the one result the gate produced.

**Acceptance Scenarios**:

1. **Given** a manifest with gates `smoke` and `other` and `runs: {smoke: 3}`, and an executor whose every run passes, **When** `run_gates` runs it, once with the worker's own parser and once with a worktree that carries its own parser, **Then** each time the executor was asked for `smoke` three times and then for `other` once, there is one result per gate, `smoke` is PASS with 3 runs and no disagreement, and `other` has 1 run.
2. **Given** the same manifest on each path, **When** `smoke` passes and then fails, and when it fails and then passes, **Then** both times it ran twice, its status, exit code, duration and output are the failing run's own, and the result records 2 runs and a disagreement.
3. **Given** the same manifest on each path, **When** `smoke` fails three times, **Then** its result is the first run's, with 3 runs and no disagreement; **and when** the first run times out and the other two fail, **Then** its status is TIMEOUT, with 3 runs and no disagreement.
4. **Given** the same manifest on each path, **When** the sandbox refuses to start the command, on the first run or after a pass, **Then** the gate is NEVER_STARTED; **and when** it refuses after a failure, **Then** the gate is FAIL with the failing run's output; and every time no further run is made, and the result records 1 run and no disagreement.
5. **Given** a manifest with no `runs:`, and one with `runs: {smoke: 1}`, **When** each runs on each path, **Then** every gate runs once and the result of a failing `smoke` equals a `GateResult` built with today's fields alone.
6. **Given** a v2 manifest whose `runs:` is a list, names a gate the manifest does not declare, or gives a gate `0`, `11`, `true`, `2.0` or `"2"`, **When** it is parsed, **Then** it is refused under the rule `runs` with a message that names the value or the gate; **and given** gates `smoke` and `other` with no timeouts, **Then** 10 runs of `smoke` are refused too and 9 parse, 2 runs with a timeout of 2911 seconds are refused and with 2910 parse, and 1 run with a timeout of 9000 seconds parses.
7. **Given** a v1 manifest that declares `runs:`, **When** it is parsed, **Then** it is refused as an unknown key; **and given** a v2 manifest that declares `runs: {test: 2}`, **When** `ergane init` rewrites that file because another answer changed, **Then** the new file still declares it and no question named it.
8. **Given** a gate with a count of 3, **When** it runs, **Then** the gate slot is taken once, is held during all three runs, and is free afterwards.
9. **Given** a gate with a count of 2 and a 100 second timeout, **When** the activity has time left for one run and not for two, **Then** the gate never starts and `GateSlotUnavailable` is raised, and with time for two it runs twice; **and when** the activity is cancelled during the first run, **Then** no second run starts and the slot is released.
10. **Given** a gate that creates a folder in the worktree and fails when the folder is already there, with a count of 3, **When** it runs, **Then** it ran twice and the runs disagreed, the file it left is named once in its `worktree_writes`, and the next gate is not charged with it.
11. **Given** a gate result with 2 runs and a disagreement, **When** it is stored and read back, **Then** both facts survive; **and given** a stored row without the two keys, **When** it is read, **Then** it says 1 run and no disagreement.

### User Story 2 - A disagreement is shown to the next builder and to the operator (Priority: P1)

As the next builder, or as the operator reading an escalation, I am told that the
gate passed and failed on the same code, so that I do not take a flaky gate for a
broken change.

**Why this priority**: A disagreement that nobody is shown changes nothing. The
output of one failing run reads like any other failure.

**Independent Test**: Build one failing gate result with 2 runs and a disagreement,
render the retry prompt's evidence section, the escalation history and the
`ergane build why` lines from it, and read them.

**Acceptance Scenarios**:

1. **Given** a gate with 2 runs and a disagreement whose status is FAIL, and one whose status is TIMEOUT, **When** the next builder's evidence section, the escalation history and the `ergane build why` lines are rendered, **Then** each contains `run 2 times, and the runs disagreed` beside that run's output, and the builder is also told that the command passed at least once on the same code, that every run has to pass, and, under the heading `If the gate failure does not happen here`, what to do.
2. **Given** a failing gate with 3 runs that agreed, **When** the same three are rendered, **Then** the escalation history and the `ergane build why` lines contain `[run 3 times]`, and the builder's section is the same text as for a gate that ran once.
3. **Given** a gate that ran once, **When** the same three are rendered, **Then** none of them mentions a number of runs, and the existing tests that compare those texts byte for byte pass unedited.
4. **Given** the manifest printed in the setup guide's section "A gate that may be flaky", **When** a test runs it over a check that fails on its second run, **Then** the gate is FAIL with 2 runs and a disagreement; **and when** the check always passes, **Then** the gate is PASS with 3 runs; and the section says that a repeated gate needs a short timeout, because a gate that cannot start in time gets the story killed, that nothing cleans the worktree between runs, that a disagreement still fails the attempt, and that CI and the merge queue run the command once.

## Functional Requirements

- **FR-001**: A v2 manifest MAY declare `runs:`, a mapping from a declared gate's name to how many times that gate runs in one attempt. A gate with no entry runs once. A v1 manifest that declares it MUST be refused as an unknown key. `ergane init` MUST carry it forward when it rewrites a manifest and MUST NOT ask about it.
- **FR-002**: The parser MUST refuse, under the rule `runs`, a value that is not a mapping, a gate the manifest does not declare, and a count that is not a whole number from 1 to 10. When any count is above 1, it MUST also refuse a manifest whose gates add up to more than 6600 seconds, each gate being its count × (its timeout + 60 seconds). All the gates of an attempt share 7200 seconds, and a gate that cannot start in time is never run.
- **FR-003**: The declared count MUST reach the gate runner on both of its paths: from the worker's own parser, and from the parser a worktree carries.
- **FR-004**: A gate MUST run again until two of its runs have disagreed, its count is reached, or a run could not start, and never more often than its count. Every run MUST use the same command, environment and folder, and MUST have the gate's whole timeout. The gate MUST NOT be PASS unless every run passed.
- **FR-005**: All runs of one gate MUST share one gate slot, one pair of worktree snapshots and one capture of declared artifacts. The slot MUST be granted only while enough time is left for every declared run. A cancelled activity MUST NOT start another run.
- **FR-006**: `GateResult` MUST record how many runs started (1 when none did) and whether they disagreed, and MUST otherwise be the first run that did not pass, or the last run when all passed. Both facts MUST survive the verification store, and a row stored before them MUST read as one run and no disagreement. `GateStatus` MUST gain no member.
- **FR-007**: A gate with no declared count MUST run once, with the same invocation, slot arithmetic, snapshots and result as before this spec.
- **FR-008**: When a gate's runs disagreed, the next builder's evidence MUST say so, with the number of runs, and MUST carry the advice that a gate with status FAIL gets today, also when the status is TIMEOUT. In every other case that evidence MUST be unchanged.
- **FR-009**: The escalation's gate line and the `ergane build why` gate line MUST show the number of runs when it is above one, and whether the runs disagreed. The text for a gate that ran once MUST be unchanged.
- **FR-010**: The setup guide's section on a flaky gate MUST show `runs:` in place of the loop, and MUST say what it costs, that a repeated gate needs a short timeout because a gate that cannot start in time gets the story killed, that nothing cleans the worktree between runs and the kept artifact can be an earlier run's, that a disagreement still fails the attempt, and that CI and the merge queue still run the command once.

## Open questions

None that stop the work. The one thing the operator has to do outside this spec is
trim spec 146: remove its US3, its US4 and its second `fixes:` line. The recommended
moment is the pull request that lands this draft.

## Out of scope

- **CI and the merge queue.** The generated workflow, a workflow the repository
  wrote and the required checks run the command once, as today. A repository that
  wants repeats there loops the command in its workflow file.
- **Which test was flaky.** Ergane records that the runs of a gate disagreed, not
  the name of the check that did. That is spec 146's US1 and US2.
- **A history of flakes, and scheduled re-runs of the landing branch.** The operator
  chose neither.
- **The retry ladder.** A disagreement costs an attempt, like any failing gate.
- **This repository's own `ergane.yaml`.** No gate here gets a count. The `test`
  gate could not take one: two runs of 3900 seconds do not fit.
- **What a builder is told before it starts.** A first prompt does not mention the
  count.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007]
  consumes: {}
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-008, FR-009, FR-010]
  consumes:
    US1: [factory/verify/models.py]
```
