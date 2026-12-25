# Plan: A gate can run more than once

## Reviewed source

Every line below was read at `40cee505` on 2026-12-24.

**The manifest**

- `_V2_TOP_LEVEL_KEYS` (`factory/verify/factory_yaml.py:156`) holds the keys only v2
  knows. `_TOP_LEVEL_KEYS` (`factory/verify/factory_yaml.py:118`) holds the keys v1
  knows too.
- `factory/verify/factory_yaml.py:573` — `_read_timeouts` is the reader to copy. It
  tests `type(seconds) is not int`, so `true` is not a number.
- `factory/verify/factory_yaml.py:1685` — `_main` prints the whole parsed
  configuration as JSON. A new field is printed with no edit there.
- `_KNOWN_KEYS` (`factory/cli/init.py:522`) is the same object as the v2 tuple, so
  `ergane init` carries a new v2 key forward with no edit there.

**The runner**

- `factory/verify/gates.py:1870` — `run_gates` takes one of two paths. A worktree
  that carries its own `factory/verify/factory_yaml.py` is parsed by that copy, and
  the printed JSON goes through `factory/verify/gates.py:1671` —
  `_interpret_candidate` into `factory/verify/gates.py:606` — `_AcceptedConfig` and
  then `factory/verify/gates.py:2100` — `_run_gate_list`. Every other worktree is
  parsed by the worker and goes to `factory/verify/gates.py:2176` —
  `_run_gate_list_from_config`. Only Ergane's own nodes take the first path, and
  every target repository takes the second.
- `factory/verify/gates.py:2240` — `_run_watched` is the one body both call. It takes
  the slot, runs the command, frees the slot, takes the second snapshot, builds the
  result and collects the artifacts.
- `factory/verify/gates.py:738` — `_gate_slot_wait` works out the latest moment a gate
  may start: the activity's deadline, less the gate's timeout, less 60 seconds.
- `factory/verify/gates.py:1138` — `BwrapGateExecutor` gives each `run` a new empty
  `/tmp`, a new empty `HOME` and its own process namespace. The worktree and the
  declared caches are the same folders every time.

**The activity**

- `factory/activities/verify_activities.py:341` — `run_gates` runs the gates in a
  thread and heartbeats every 20 seconds whatever the thread is doing. It passes
  `activity_grace_s=60`, and sets an event when it is cancelled.
- `_GATES` (`factory/workgraph/workflow.py:598`) gives all of a repository's gates
  together two hours. `_GATE_HEARTBEAT_TIMEOUT` (`factory/workgraph/workflow.py:624`)
  is 300 seconds.

**The record and who reads it**

- `factory/verify/models.py:555` — `GateResult`, stored as JSON by
  `factory/verify/store.py:1187` — `_gate_to_dict` and read by
  `factory/verify/store.py:1222` — `_gate_from_dict`.
- `factory/workgraph/prompt.py:1185` — `_attempt_block` writes the next builder's
  evidence and skips a gate that passed. `factory/notify/messages.py:762` —
  `_gate_line` writes an escalation's gate line. `factory/cli/nouns/build.py:2447` —
  `_why_failing_gate` writes the `ergane build why` lines.
- `factory/mergequeue/wiring.py:164` — `render_gates_workflow` writes a CI job per
  gate. It is given names and commands and nothing else.

## Decisions

Each row is decided here. The builder does not choose again.

| Question | Decision |
| --- | --- |
| Name | `runs:`, a mapping beside `timeouts:`. The number is the total, so 1 is today. |
| Version | v2 only. v1 refuses it as an unknown key, like `boundary_only_gates`. |
| Bounds | A whole number from 1 to 10. |
| An invalid value | `FactoryConfigError` under the rule `runs`. In an attempt that is a `CONFIG_ERROR` row, like any manifest mistake. |
| Counts that cannot fit | When any count is above 1, the parser adds up count × (timeout + 60) over all the gates and refuses more than 6600 seconds. That is the two hours all gates share, less ten minutes for waiting. A manifest that repeats nothing is never refused for this. |
| Timeout | Each run has the gate's whole timeout. One shared timeout would cut a late run short, and a slow gate would look flaky. |
| Activity timeout and heartbeats | Unchanged: two hours, a beat every 20 seconds, 300 seconds of silence allowed. No edit to `factory/workgraph/workflow.py`. |
| When running stops | When two runs have disagreed, when the count is reached, or when a run could not start. |
| When runs disagree | One run exited 0 in time, and another started and failed or timed out. |
| The reported row | The first run that did not pass, or the last run. Nothing is blended. |
| Extra time | A passing gate costs its count times its run time, on every attempt. So does a gate that always fails. Other gates on the host wait that much longer. |
| Slot | Taken once and held for all runs. It is granted only while all runs still fit. |
| Snapshots and artifacts | One pair of snapshots around all runs. Artifacts are collected once, after the last run. What is kept is whatever is on disk then: an earlier run's, when the last run wrote none. |
| What a run leaves behind | Each run has a new `/tmp` and `HOME`. The worktree, ignored files included, and the caches carry over. Nothing is cleaned. The guide says so. |
| Record | `GateResult.runs = 1` and `GateResult.runs_disagreed = False`. No new status. `runs` counts the runs that started, and is 1 when none did, as for a gate with no count. |
| Old rows and histories | A missing key reads as the default, in the store and in a Temporal payload. No migration and no patch marker. |
| Judge | Nothing new. It scores only when every gate passed, and then nothing disagreed. |
| CI | Still runs the command once. The guide says so. |

**Why the slot is held for all runs.** A slot taken again for each run could be
refused after the first one. The activity would then have half a result, and
`GateSlotUnavailable` means "never ran" everywhere else.

**Why the snapshots go around all runs.** A gate that rewrites one file every time
would be charged for it in run 1 and look clean in run 2. That is not a flake.

**A count that parses can still wait in vain, and that kills the story.** Gates on one
host take turns, so another story's gates can use up the time that is left. The slot is
then refused, as it is today for a gate with a long timeout. `_RETRIES`
(`factory/workgraph/workflow.py:501`) gives the activity three tries, each with every
gate again and a fresh two hours. After the third the story is killed, with no gate
result and no attempt charged, which `tests/test_257_gate_waits_alive.py:527` —
`test_retry_exhaustion_kills_without_spending_a_ladder_attempt` pins. This spec does not
change that. The parser's rule keeps a manifest's own gates from causing it, and the
guide asks for a short timeout, which leaves more time to wait.

**If the worker dies between runs,** the activity's retry starts every gate again, as
today. The runs of the dead attempt are not recorded.

## Measured facts

The design below was built and tested in a throwaway copy of this tree on
2026-12-24. Nothing from it is in this branch.

- The two stories came to about 27 KB and 12 KB of diff, tests included. The limit is
  98,304 bytes.
- A gate that fails when it finds its own file in `/tmp` or `HOME` passed three runs
  in the real bwrap sandbox. So each run does start with both empty.
- The new tests caught nineteen deliberate mistakes, one at a time. Among them were a
  count that never reached one of the two paths, a slot check for one run only, a
  second run after a cancel, and a time rule that added up only the repeated gates.
- Two gates with no timeouts and a count of 9, the most that parses, all ran when the
  first gate and its waiting took 1250 of the 7200 seconds.
- The rest of the suite, without the CI evidence modules (`tests/test_216` to
  `tests/test_239`), stayed as it was. Two existing tests had to change, one in each
  story. Both are named below.
- `ergane init` rewrote a manifest with `runs:` and kept the key, with no edit to it.

## The spec's pull request

Not a story's work. The operator does this when the draft is flipped. The spec count
in `tests/test_218_profile_validator.py` was raised, and spec 146 trimmed, in the pull
request that added this draft.

1. A new manifest key is a decision. Append this to `docs/decisions.md` under the
   next free number when the spec is flipped to ready:

```markdown
**Decision**: A v2 manifest may declare `runs:`, how many times each named gate runs
in one attempt, from 1 to 10 and 1 by default. Every run must pass. Ergane stops once
one run has passed and another has not, and records on the gate's result how many runs
there were and that they disagreed. A disagreement is a failure and costs an attempt.
CI and the merge queue still run the command once.

**Why**: A gate that runs once cannot be told from a flaky one that happened to pass.
Repeating every gate would cost every story time, so the repository names the gates it
doubts. A flake ledger and scheduled re-runs of the landing branch were declined on
2026-12-23 until there is a second report.
```

2. The Refinement Record's `reviewed_revision` now names a landed commit. Before the flip
   to ready, check the line anchors again on the tip and run the validator.
3. A draft that is not on this branch yet, "a failed step asks before it ends a story",
   may make a gate that never got a slot hold the story and page the operator. Today it
   ends the story. If that lands first, change "gets the story killed" in US2-S4 and
   FR-010, the paragraph "A count that parses can still wait in vain" and the guide's
   last sentence about it.

## Dispatch

| Story | Writes |
| --- | --- |
| US1 | `factory/verify/factory_yaml.py`, `factory/verify/gates.py`, `factory/verify/models.py`, `factory/verify/store.py`, a new test module, `tests/test_120_rewrite_carries_forward.py` |
| US2 | `factory/verify/models.py`, `factory/workgraph/prompt.py`, `factory/notify/messages.py`, `factory/cli/nouns/build.py`, two docs, a new test module, `tests/test_setup_guide_examples.py` |

US2 waits for US1 to merge, because it reads the fields US1 adds. Between the two,
the key works and the record is right, and only the texts and the guide are missing.

## US1 design

### The key

In `factory/verify/factory_yaml.py`:

- Add `"runs"` at the end of `_V2_TOP_LEVEL_KEYS`.
- Add three constants: `_MOST_GATE_RUNS = 10`, `_GATE_RUN_GRACE_S = 60` and
  `_GATE_RUNS_WINDOW_S = 6600`. The last two follow values this module cannot import.
  A test holds them to their owners: the grace is equal, and the window is `_GATES`
  less 600.
- Add `_read_runs(document, gates, timeouts, source) -> dict[str, int]`, shaped like
  `_read_timeouts`. Absent returns `{}`. The order of checks is: not a mapping, a gate
  not declared, `type(count) is not int or not 1 <= count <= _MOST_GATE_RUNS`, and
  then, once and over every declared gate, the time. A gate with no declared timeout
  counts as `VerificationConfig().gate_timeout_s`, and one with no count as 1. Every
  message names the gate or the value. The time message gives the total and the 6600,
  and says to lower a count or a timeout.
- Call it in `factory/verify/factory_yaml.py:244` — `parse_factory_config`, after the
  timeouts are read.

In `factory/verify/models.py:446` — `FactoryConfig`, add
`runs: dict[str, int] = field(default_factory=dict)`.

### Both paths carry the count

- `_AcceptedConfig` gains `runs: dict[str, int] | None = None`.
- `_interpret_candidate` reads `document.get("runs", {})`. Anything but a mapping of
  string to `type(count) is int and count > 0` is a `_CannotRun`, as for `timeouts`.
- `run_gates` hands `interpreted.runs` to `_run_gate_list` as a new keyword-only
  `runs_view`.
- `_run_gate_list_from_config` reads `getattr(config, "runs", None) or {}`, the way it
  reads `writes`.
- Each runner passes `runs=run_counts.get(name, 1)` to `_run_watched`, and the same
  number to `_gate_slot_wait`.

### The loop

`_gate_slot_wait` gains `runs: int = 1`:

```python
start_by = activity_deadline - runs * timeout_s - runs * activity_grace_s
```

`_run_watched` gains `runs: int = 1`. Inside the slot it calls the loop where it called
`backend.run`. After the slot is freed it picks the row to report:

```python
outcome = next((each for each in outcomes if not _passed(each)), outcomes[-1])
```

The rest of `_run_watched` is unchanged, except that the last `dataclasses.replace`
also sets `runs=max(1, sum(not each.never_started for each in outcomes))` and
`runs_disagreed=_disagree(outcomes)`. A run that could not start is not counted, or a
failure and then a refused start would read as two failures.

```python
def _passed(outcome: ExecutionOutcome) -> bool:
    return (
        outcome.exit_code == 0 and not outcome.timed_out and not outcome.never_started
    )


def _disagree(outcomes: Sequence[ExecutionOutcome]) -> bool:
    return any(map(_passed, outcomes)) and any(
        not _passed(each) and not each.never_started for each in outcomes
    )


def _run_until_settled(invocation, backend, runs, slot_wait) -> list[ExecutionOutcome]:
    outcomes: list[ExecutionOutcome] = []
    while True:
        outcomes.append(backend.run(invocation))
        if len(outcomes) >= runs or outcomes[-1].never_started or _disagree(outcomes):
            return outcomes
        if slot_wait is not None and slot_wait.cancelled.is_set():
            raise GateWaitCancelled(
                f"Gate {invocation.name!r} cancelled after run {len(outcomes)} of {runs}"
            )
```

The cancel check comes after the stop checks, so a gate that runs once never reaches
it. Say in the docstring of `GateWaitCancelled` that it is also raised between runs.

### The record

`GateResult` gains `runs: int = 1` and `runs_disagreed: bool = False`, last, with a
docstring paragraph. `_gate_to_dict` writes both. `_gate_from_dict` reads
`data.get("runs", 1)` and `bool(data.get("runs_disagreed", False))`.

### The test module, `tests/test_316_us1_a_gate_runs_as_often_as_declared.py`

Use one fixture with two parameters, the worker's parser and the worktree's parser.
The second writes a stub `factory/verify/factory_yaml.py` into the worktree and passes
a `candidate_runner` that returns `json.dumps(dataclasses.asdict(config))`. Take the
worktree from `tests/test_a_gate_that_writes_does_not_pass.py:101` — `_node_worktree`,
which `tests/test_a_gate_may_declare_that_it_writes.py` already imports. A small
scripted executor answers each run of `smoke` with the next outcome.

| Scenario | Test |
| --- | --- |
| US1-S1 to US1-S4 | One table: PPP, PF, FP, FFP, FFF, P then timeout, timeout then FF, not started, P then not started, F then not started. Assert the calls, the row's status, exit code, duration and output, both new fields, and that every run got an equal invocation. The three rows with a run that could not start all record 1 run. |
| US1-S5 | No key, and a count of 1: one call per gate, and `==` with a `GateResult` built without the new fields. |
| US1-S6, US1-S7 | The refusals, the counts that fit, the v1 refusal, and the two constants against `_GATES` and `run_gates`'s `activity_grace_s` default. One refusal is over the limit only because of `other`'s timeout, so a rule that looks at the repeated gate alone fails. For init, a real rewrite: import `CONFIGURED_MANIFEST`, `repo_with`, `interactively` and `ConfirmingPrompter` from `tests/test_120_rewrite_carries_forward.py`, add `runs: {test: 2}`, change the `gates` answer, and parse the new file. |
| US1-S8, US1-S9 | A real `GateConcurrencyLimiter(1)`: one `acquire`, one gate in flight during each run, none after. A window with room for one run and one with room for two. An executor that sets the cancel event during run 1. |
| US1-S10 | `SubprocessGateExecutor` with `mkdir left && echo x > left/file`. |
| US1-S11 | A round trip through JSON, and the same document without the two keys. |

## US2 design

### One phrase for every surface

`GateResult` gains a property beside `factory/verify/models.py:609` —
`writes_counted`:

```python
@property
def runs_note(self) -> str:
    """How often the command ran and whether its runs disagreed; empty for one run."""
    if self.runs <= 1:
        return ""
    note = f"run {self.runs} times"
    return f"{note}, and the runs disagreed" if self.runs_disagreed else note
```

- `_gate_line` and `_why_failing_gate` add ` [<runs_note>]` to their line when it is
  not empty, after what they print today. `ergane build attempts --json` prints every
  field of the row, so it shows both new ones with no edit.
- `_attempt_block` adds one paragraph after the gate's output when
  `gate.runs_disagreed`, and nothing in any other case.
- `factory/workgraph/prompt.py:1170` — `_evidence_section` adds
  `_GATE_FAILURE_NOT_SEEN_HERE` (`factory/workgraph/prompt.py:573`) only when a gate of
  the last verified attempt is FAIL. Make that FAIL or `gate.runs_disagreed`, so a pass
  followed by a timeout gets the advice too, and say so in the comment above the
  constant. A gate that only timed out still gets none.

The paragraph says four things and gives no order: what `runs_note` says, that the
command passed at least once on this same code, that the output above is from a run
that did not pass, and that every run has to pass. It may name what can differ between
two runs: timing, test order, a shared port, a file an earlier run left. What to do
about it is said by `_GATE_FAILURE_NOT_SEEN_HERE`, and the two must not contradict each
other (trap 9).

### The guide

In `docs/getting-started.md`, the section "A gate that may be flaky" keeps its first
two sentences. The loop goes. The example becomes:

```yaml
version: 2
gates:
  smoke: ./smoke
timeouts:
  smoke: 120
runs:
  smoke: 3
```

The text after it says, in short sentences: every run must pass; a check that fails
half the time still gets through three runs one time in eight; the number is from 1 to
10; Ergane stops once the runs disagree and records it; a disagreement still costs the
story an attempt. Then three points:

- Every attempt pays for the runs, so give a repeated gate a short timeout. Each run
  has the gate's whole timeout. All the gates of an attempt share two hours. Ergane
  sets aside every run's timeout plus a minute, and refuses a manifest that repeats a
  gate when all its gates add up to more than 110 minutes. Gates on one machine take
  turns, and a gate that has waited too long for its runs to fit does not start. After
  three tries Ergane kills the story.
- The runs share one worktree. Each has its own empty `/tmp`. Nothing in the worktree
  is cleaned between runs, so a repeated gate must first remove what its last run left:
  a file, a database, its own declared artifact. Ergane keeps the artifact it finds
  after the last run, even when an earlier run made it.
- CI and the merge queue still run the check once. Loop the command in the workflow
  file to repeat it there.

The sentences "To Ergane the loop is one gate" and "Nothing records that the runs
disagreed" go, because they are no longer true. In `docs/architecture.md` §6, item 4
gains half a sentence: each gate runs once unless the manifest's `runs:` gives it a
count, and the timeout is per run.

### Tests

- New, `tests/test_316_us2_a_disagreement_is_shown.py`: US2-S1 to US2-S3, over the
  evidence section, `render_history` and `_why_failing_gate`. Build the results with
  `make_gate` and `make_result` from `tests/test_prompt.py`, `make_result` from
  `tests/test_notify.py`, `evidence_section` from `tests/test_prompt_output_check.py`
  and `attempt` from `tests/test_the_next_attempt_is_told_what_the_gate_wrote.py`.
- Changed, `tests/test_setup_guide_examples.py:122` —
  `test_the_repeated_gate_example_catches_a_check_that_fails_its_second_run` (US2-S4).
  It keeps its name, its two cases and its counting check. In place of the printed
  `smoke run` lines it asserts `result.runs` and `result.runs_disagreed`.

## Deliberately unchanged

- `factory/workgraph/workflow.py` and the retry ladder.
- `factory/verify/judge.py`, and what the judge is sent.
- `factory/mergequeue/wiring.py`, the generated workflow and the pull request body.
- `factory/verify/models.py:1236` — `gates_passed` and `factory/verify/models.py:1253` —
  `boundary_never_ran`. They read the status, and the status is a real run's.
- `factory/verify/models.py:1487` — `gate_watchdog_basis`, which is about one run.
- The observability bundle, which gains no field.
- This repository's `ergane.yaml`.

## Release

1. After US2 merges, mark the spec landed.
2. The operator deploys the worker at the landed commit. Until then the running worker
   refuses a manifest that declares `runs:`, so no target may add the key first.
3. The live proof is the first target that declares a count: its stored gate row says
   more than one run. Until a target does, report it as proved by tests only.

## Named traps

1. **The worktree's parser carries only what is named.** A field missing from
   `_AcceptedConfig`, from `_interpret_candidate` or from the call in `run_gates`
   arrives as nothing, and the gate runs once with no error. Prove the count on both
   paths, never on one.
2. **The key goes in the v2 tuple only.** In `_TOP_LEVEL_KEYS` it would change v1 and
   add a question to `ergane init`. `tests/test_120_rewrite_carries_forward.py` lists
   the v2 keys in order. Add `"runs"` at the end of that list and change nothing else
   there.
3. **`isinstance(True, int)` is true.** Test `type(count) is not int`, in the parser
   and in `_interpret_candidate`.
4. **Some words are not allowed in `factory/`.** `tests/test_final_sweep.py` refuses
   cap, budget, quota, enforce, exceed and their relatives in names and strings. Write
   "the most runs", "fit" and "refuse".
5. **Do not add `runs:` to this repository's `ergane.yaml`.** No story lists that file
   in its writes, so the output check refuses the edit. Dispatch reads the file with the
   installed parser, which does not know the key until the deploy.
6. **A cancelled activity leaves its thread running.** Without the check between runs,
   the old thread would go on using the worktree beside its replacement.
7. **Do not take a snapshot, a slot or an artifact per run.** One of each goes around
   all runs.
8. **A disagreement is not a status.** Add no `GateStatus` member, do not turn a PASS
   into something else, and do not use `gate_contradictions`, which is about the judge.
9. **The retry prompt already advises on a test that fails only some of the time.** It
   tells a builder whose story did not touch the test to leave the test alone. The new
   paragraph states facts. It must not tell the builder to go and fix the test.
10. **A gate that ran once prints what it printed before.** Several tests compare these
    texts byte for byte. Do not edit them, and do not print "run 1 times".
11. **Skip nothing.** A bwrap test skips on a host without bwrap, so it cannot be the
    only proof of anything here. The scripted executor and `SubprocessGateExecutor`
    prove every scenario.
12. **Rename no test.** Timing hints are kept by test name.
13. **Match no message text of git, bash or bwrap.** Assert statuses, exit codes and
    Ergane's own words.
14. **Run only the development command.** Do not run the whole suite: the factory runs
    it after you stop. Do not run `ergane`, `claude` or `codex`, not even with
    `--help`.
15. **Use the temp-folder recipe in the development command.** Without it pytest fills
    `/tmp` for everyone on the host.
16. **Not a story's files:** `docs/decisions.md`, `.specify/memory/constitution.md`,
    and every folder under `specs/` but this one's `artifacts/`.
17. **The judge sees the diff and the gate results.** Every scenario needs a test in the
    diff that the declared `test` gate runs.

## Refinement Record

```yaml
version: 1
reviewed_revision: 40cee505e8929d52ac603cd4949ed04f8c179ddd
stories:
  US1:
    tests:
    - path: tests/test_316_us1_a_gate_runs_as_often_as_declared.py
      status: new
      disposition: add
      assertion: Down the worker's parser path and down the worktree's parser path, a declared count of 3 runs a gate until its runs disagree or the count is reached, reports the first run that did not pass with the number of runs that started and whether they disagreed, stops at a run that could not start, holds one slot for all runs, starts only when every run fits the activity, starts no run after a cancel, names one set of worktree writes, and leaves a gate with no count or a count of 1 equal to today's result; bad counts, and a repeated gate in a manifest whose gates together need more than 6600 seconds, are refused under the rule runs, v1 refuses the key, the two time constants follow their owners, and a stored row without the new keys reads as one run and no disagreement.
      decision: spec.md FR-001 to FR-007
    - path: tests/test_120_rewrite_carries_forward.py
      status: existing
      disposition: replace
      assertion: test_the_interview_gains_no_question_for_a_carried_key keeps its name and lists runs as the last key ergane init carries forward without a question; every other test in the module is unchanged.
      decision: spec.md FR-001
    - path: tests/test_gates.py
      status: existing
      disposition: preserve
      assertion: Gates with no count still run once each in declaration order with their own timeouts, contention markers and candidate parse outcomes.
      decision: spec.md FR-007
    - path: tests/test_257_gate_waits_alive.py
      status: existing
      disposition: preserve
      assertion: A gate waiting for a slot still heartbeats, is still refused when its one run cannot fit, and still stops on a cancel.
      decision: spec.md FR-005 and FR-007
    - path: tests/test_a_gate_may_declare_that_it_writes.py
      status: existing
      disposition: preserve
      assertion: A declared writer still passes with its writes recorded on both runner paths.
      decision: spec.md FR-007
    preserved_behavior:
    - A gate with no declared count runs once, with the same invocation, slot arithmetic, snapshots and result.
    - The activity's two hours, its 20 second heartbeat and its retry policy are unchanged, and factory/workgraph/workflow.py is not edited.
    - Composition reads the status alone, and GateStatus has the same members.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_316_us1_a_gate_runs_as_often_as_declared.py tests/test_120_rewrite_carries_forward.py tests/test_factory_yaml.py tests/test_gates.py tests/test_257_gate_waits_alive.py tests/test_a_gate_may_declare_that_it_writes.py tests/test_a_gate_that_writes_does_not_pass.py tests/test_134_us3_artifact_boundary.py tests/test_134_us5_artifact_persistence.py tests/test_verify_store.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. One worker deploy after US2 merges serves both stories. No target may declare runs before that deploy. The live proof is the first target with a count: its stored gate row says more than one run.'
    writes:
    - factory/verify/factory_yaml.py
    - factory/verify/gates.py
    - factory/verify/models.py
    - factory/verify/store.py
    - tests/test_316_us1_a_gate_runs_as_often_as_declared.py
    - tests/test_120_rewrite_carries_forward.py
    - specs/316-a-gate-can-run-more-than-once/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/verify/models.py
      other_spec: 316-a-gate-can-run-more-than-once
      other_story: US2
      disposition: merge_order
      reason: US2 adds a property over the two fields US1 adds to GateResult, after US1 is merged.
    open_questions: []
  US2:
    tests:
    - path: tests/test_316_us2_a_disagreement_is_shown.py
      status: new
      disposition: add
      assertion: For a FAIL and for a TIMEOUT with 2 runs and a disagreement, the next builder's evidence section, the escalation history and the ergane build why lines each contain "run 2 times, and the runs disagreed" beside that run's output, and the builder is told that the command passed at least once on the same code and gets the advice for a failure that does not happen in its own sandbox, which a gate that only timed out does not get; for 3 runs that agreed only the two operator texts show the count and the builder's section equals that of a gate that ran once; for one run no text mentions runs.
      decision: spec.md FR-008 and FR-009
    - path: tests/test_setup_guide_examples.py
      status: existing
      disposition: replace
      assertion: test_the_repeated_gate_example_catches_a_check_that_fails_its_second_run keeps its name and cases, runs the guide's printed runs manifest, and asserts FAIL with 2 runs and a disagreement for a check that fails its second run and PASS with 3 runs for one that always passes; every other test in the module is unchanged.
      decision: spec.md FR-010
    - path: tests/test_the_next_attempt_is_told_what_the_gate_wrote.py
      status: existing
      disposition: preserve
      assertion: The evidence section and the escalation gate line of a gate that ran once are byte for byte what they were, with the contention and writes markers in place.
      decision: spec.md FR-008 and FR-009
    - path: tests/test_127_us3_build_why.py
      status: existing
      disposition: preserve
      assertion: ergane build why still names each gate, its status and exit code and a bounded tail.
      decision: spec.md FR-009
    preserved_behavior:
    - Every text about a gate that ran once is unchanged.
    - What the judge is sent, the generated CI workflow and the pull request body are unchanged.
    - US1's test module passes unedited.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_316_us2_a_disagreement_is_shown.py tests/test_316_us1_a_gate_runs_as_often_as_declared.py tests/test_setup_guide_examples.py tests/test_the_next_attempt_is_told_what_the_gate_wrote.py tests/test_prompt.py tests/test_prompt_output_check.py tests/test_notify.py tests/test_127_us3_build_why.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. The same single deploy as US1 serves this story. Until a real gate disagrees, the texts are proved by tests alone, and the release says so.'
    writes:
    - factory/verify/models.py
    - factory/workgraph/prompt.py
    - factory/notify/messages.py
    - factory/cli/nouns/build.py
    - docs/getting-started.md
    - docs/architecture.md
    - tests/test_316_us2_a_disagreement_is_shown.py
    - tests/test_setup_guide_examples.py
    - specs/316-a-gate-can-run-more-than-once/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
