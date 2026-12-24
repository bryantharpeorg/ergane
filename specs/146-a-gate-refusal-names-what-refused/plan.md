# Implementation Plan: a gate refusal names what refused

Every `file:line` below was read from `ergane-buildout` at `602a92c` on
2026-09-04 and verified to resolve to the symbol named. Do not trust an anchor
that has moved; re-read before editing.

## What already exists, and where

**One gate, one result, and the result's whole account of a failure is a string.**
`factory/verify/models.py:362` — `GateResult` is frozen and additive-by-default;
its fields end with three that were each added the way this spec adds more:

```python
    name: str
    command: str
    status: GateStatus
    exit_code: int | None
    duration_s: float
    output_tail: str
    concurrent_gates: int = 0
    worktree_writes: tuple[str, ...] = ()
    writes_declared: bool = False
```

`concurrent_gates` (007 FR-005), `worktree_writes` and `writes_declared` (084)
are all defaulted, all documented in the class docstring, and all round-tripped
through the store. Copy that pattern exactly; there is no other pattern here.

**The single point every executor's outcome becomes a result** is
`factory/verify/gates.py:1583` — `_to_result`, and it already does one derivation
of this shape. The tail is finalised at `factory/verify/gates.py:1634` —
`_to_result`, annotated at `factory/verify/gates.py:1652` — `_to_result`, and
handed to the constructor at `factory/verify/gates.py:1655` — `_to_result`:

```python
    tail = tail_output(outcome.output)
    if snapshot_error:
        note = f"[worktree snapshot failed: {snapshot_error}]"
        tail = tail_output(f"{tail}\n{note}" if tail else note)
    ...
    if status in (GateStatus.FAIL, GateStatus.TIMEOUT):
        tail = tail_output(annotate_install_advice(tail))
```

The parse belongs after that last line, over `tail`, so the names are a fact
about the string the row keeps (trap 3). `_run_watched`
(`factory/verify/gates.py:1511` — `_run_watched`) says in its own docstring why
the derivation goes here rather than in a backend: the wrapper is "the single
line `SubprocessGateExecutor`, `BwrapGateExecutor` and production's
`_HeartbeatingExecutor` … all pass through, and a check inside any one of them is
bypassed by the other two."

**The precedent for the recogniser, argued and paid for.**
`factory/verify/gate_annotation.py:113` — `matched_install_signature` is 137 lines
of module whose whole thesis is "a signature, not a guess", with the measured
failure that produced it written into the module docstring: a loose match over
"install" or "not found" "annotates every failing gate with a `HOME` lecture, and
a retry prompt full of confident irrelevant advice is the failure US1 exists to
avoid". `factory/verify/gate_annotation.py:125` — `annotate_install_advice`
returns its argument object unchanged on the unmatched path, deliberately, so
"unchanged" is a property of the code and not a coincidence about whitespace.
Both decisions transfer whole to check names.

**Where the evidence is persisted, and how a new field survives an old row.**
`factory/verify/store.py:1091` — `_gate_to_dict` and
`factory/verify/store.py:1105` — `_gate_from_dict` are a JSON codec pair, not a
schema, so a new field needs no migration — only a `data.get(...)` with a
documented reading of absence:

```python
        "output_tail": gate.output_tail,
        "concurrent_gates": gate.concurrent_gates,
        "worktree_writes": list(gate.worktree_writes),
        "writes_declared": gate.writes_declared,
```

**What the operator actually reads.** `factory/workgraph/workflow.py:860` —
`epic_status` returns `history=tuple(record.history)` at
`factory/workgraph/workflow.py:895` — `epic_status`, and that history is
`factory/verify/models.py:1245` — `AttemptRecord`:

```python
    attempt: int
    persona: str
    verdict: OverallVerdict
    judge_outcome: JudgeOutcome | None = None
    model_alias: str = UNRESOLVED_MODEL_ALIAS
    pre_agent: bool = False
    credential_source: str | None = None
```

`model_alias`'s own docstring states the defaulting rule this spec's field
inherits: it defaults "because a history recorded before this field existed
genuinely does not know, and a default that guessed would be indistinguishable
from a reading."

**Which surface the refusal line actually reaches, and the near miss beside it.**
The record lands in `nodes.<id>.history`, and only the JSON view prints that:
`factory/cli/nouns/build.py:1188` — `_query_status` prints the query document
verbatim, which is why FR-006 says `ergane build status --json` and not
`ergane build status`. The human render is
`factory/cli/nouns/build.py:464` — `render_status`, one line per node plus
`factory/cli/nouns/build.py:738` — `_attempt_note_lines`, the per-attempt operator
sentence 095-US1 added for exactly this kind of reading. **That is the near miss
this spec deliberately does not use.** `attempt_note` is the *latest* attempt's
sentence, written where the line above cannot say the cause and read off the node
document rather than off an `AttemptRecord`; a refusal written there would be
overwritten by the next attempt and would carry no per-attempt history, which is
precisely the record the 2026-08-25 measurement went looking for. US2 writes the
refusal on the record, per attempt, and adds no line to `render_status`. An
implementer who finds `attempt_note` and wires the refusal into it satisfies no
scenario in this spec and breaks US2-S4's per-attempt claim.

**The four append sites, and why the fourth is different.** `AttemptRecord` is
constructed at `factory/workgraph/workflow.py:2041` — `_run_node` (the
unanswered-question FAIL — **no verification result exists there**),
`factory/workgraph/workflow.py:2096` — `_run_node` (the main loop),
`factory/workgraph/workflow.py:2886` — `_apply_external_completion_if_present`
(the operator hand-back) and `factory/workgraph/workflow.py:4018` —
`_recovery_attempt` (the conflicted re-sync). The three with a `result` in scope
take the refusal line; the first does not. FR-007.

**The gate line the operator reads in an escalation** is
`factory/notify/messages.py:581` — `_gate_line`, and it already carries two
markers appended the way this spec appends more:

```python
    if gate.concurrent_gates:
        line += f" [contended: {gate.concurrent_gates} peer(s)]"
    ...
    if gate.worktree_writes:
        written = gate.worktree_writes
        line += f" [wrote {len(written)} path(s): {_writes_marker(written)}]"
```

It is called from `factory/notify/messages.py:529` — `_render_attempt`, which
quotes a non-PASS gate's tail beneath it at `factory/notify/messages.py:536` —
`_render_attempt`.

**The verdict this spec may not move** is
`factory/verify/models.py:950` — `gates_passed`, an `all(...)` over statuses,
composed from `factory/verify/models.py:73` — `GateStatus` (five members) and
`factory/verify/models.py:114` — `OverallVerdict` (two).

## Traps

Traps 1, 2 and 8 to 12 were about repeat runs and went to spec 316 with that work.

**Trap 3 — Parse the recorded tail, never `outcome.output`.** FR-003, US1-S4. The
untruncated output is not evidence; nothing keeps it. The row keeps
`output_tail`, and the store, the judge, the retry prompt and the escalation
message all carry that. A name parsed from the full output but cut out of the
tail is a name the operator cannot find anywhere, which is a smaller version of
the defect this spec is fixing. Parse after
`factory/verify/gates.py:1652` — `_to_result`, so the annotation is already
folded in and the tail is final.

**Trap 4 — The derivation goes in `_to_result`, not in an executor.** FR-003,
US1-S6. Three executors produce outcomes and only one function turns them into
results. `factory/verify/gates.py:1511` — `_run_watched` makes this argument
about `backend.run` in its own docstring, and
`factory/verify/gates.py:1652` — `_to_result` is where the tree already applies a
tail derivation for the same reason. An implementer who puts the parse in
`SubprocessGateExecutor` will have green tests and no names under bwrap, which is
where production runs.

**Trap 5 — A signature, not a guess.** FR-002, US1-S2.
`factory/verify/gate_annotation.py:113` — `matched_install_signature` already paid
for this lesson and wrote the receipt into its module docstring. A pattern over
"failed" matches a green suite that prints the word in a test name, a linter's
own summary, and a compiler's prose. Name the runner and pin the exact shape it
prints against real committed output; where nothing matches, record nothing. The
temptation is strongest for the second and third runners — resist adding one you
cannot paste real output for.

**Trap 6 — A new import in `factory/workgraph/workflow.py` must go inside the
passthrough block.** FR-007. `with workflow.unsafe.imports_passed_through():`
opens at `factory/workgraph/workflow.py:119` and every non-stdlib import in that
module is inside it. An import added at the top of the file compiles, passes
every unit test, and fails inside Temporal's workflow sandbox at worker boot —
green suite, dead worker, and the failure surfaces as an epic that will not
start. Add the shared derivation's import beside the other
`from factory.verify...` lines in that block.

**Trap 7 — There are four append sites, the fourth must stay empty, and the
diff you will read as the pattern populated only two.** FR-007, FR-009, US2-S4,
US2-S7. The sites are `factory/workgraph/workflow.py:2041` — `_run_node`,
`factory/workgraph/workflow.py:2096` — `_run_node`,
`factory/workgraph/workflow.py:2886` — `_apply_external_completion_if_present`
and `factory/workgraph/workflow.py:4018` — `_recovery_attempt`. The first has no
verification result — it is the FAIL an unanswered operator question burns — and
must carry no refusal line. Commit `ed9aa51` (125-US1) added `credential_source`
and populated **two** of the four, for reasons specific to that field; an
implementer who reads that diff as "the pattern" will skip the hand-back path,
pass every test that only drives the main loop, and leave a hole exactly where
an operator most wants an answer. And the field must be **defaulted**:
`AttemptRecord` is replayed workflow state, and a required field breaks every
history recorded before it, which presents as `ergane build status` degrading to
a query refusal rather than as a test failure.

**Trap 13 — A bubblewrap-guarded test proves nothing on the host the gate runs
on.** FR-003, US1-S6. This tree's convention guards every bwrap-driving test with
`@pytest.mark.skipif(not BWRAP_PRESENT, ...)` — the flag is defined at
`tests/test_us5_gates.py:44` — and `tests/test_sandbox_mount_set.py:156` records
that sixteen such tests already skip on the host this repository's gate runs on.
So the natural way to write US1-S6 — drive `SubprocessGateExecutor` and
`BwrapGateExecutor` and assert equal names — lands as a green gate, a passing
judge, and one half that never executed. Drive the subprocess executor for real
and a second backend through the same `_run_watched` seam without a skip guard,
so the claim under test is the *call site* rather than the binary. A bwrap-guarded
assertion may sit beside that pair; it may not replace it.

## Sizing

The bound is measured, not assumed. `DIFF_REFUSAL_THRESHOLD` is
`DIFF_INPUT_LIMIT` at `factory/verify/diffbounds.py:66`, which is 64 KiB at
`factory/verify/diffbounds.py:47`, and this repository's `ergane.yaml` declares no
`diff_refusal_bytes`, so 65,536 bytes is what a story here is refused unjudged
above (D-050). Two landings bracket these stories: 057-US4 (`1027a05`) at 63,932
bytes on five scenarios, and 126-US3 (`94c8cd8`) at 32,059 on four.

US1 touches `factory/verify/models.py` (one defaulted field plus its docstring
paragraph on `GateResult`), `factory/verify/gates.py` (one call in `_to_result`),
`factory/verify/store.py` (one line in each codec) and one new module holding the
recogniser, beside `factory/verify/gate_annotation.py` and modelled on it. Its
tests are one new module plus a fixture of real runner output. Six scenarios, five
FRs, eleven tasks; the production half is under a hundred lines and the fixture is
one pasted failure summary.

US2 touches `factory/verify/models.py` (one defaulted field on `AttemptRecord`),
`factory/workgraph/workflow.py` (one import inside the passthrough block and
three call sites), `factory/notify/messages.py` (one marker in `_gate_line`), and
the module US1 created gains the shared derivation. Its tests are one new module
plus an addition to the existing message-rendering tests. Seven scenarios, five
FRs, twelve tasks; the smaller production diff of the two.

The two stories share `factory/verify/models.py` and the module US1 creates, which
is why US2 waits for US1 to merge.

## Verification the operator will run, independent of the gate

Per constitution VIII and D-037 the judge sees the diff and the criteria only, so
runtime evidence must be committed as pasted output. Beyond that:

1. On a scratch repository, declare a gate whose command runs a test suite with a
   deliberately failing test, dispatch a node, and let the gate refuse. Read
   `ergane build status --json` and confirm the attempt record names the gate and
   the failing check. Today that reading is `judge_outcome: null`, `verdict:
   FAIL`, and nothing else — the exact document the ledger row records.
2. Repeat with a gate command whose failure output is not a recognised runner's —
   a shell script that exits 1 with prose. The status must still name the gate and
   its status and say the check names were not recognised, and the recorded tail
   must be unchanged from what the command printed.

Step 1 is the falsifiable test of the whole spec: it is the 2026-08-25 reading,
run forwards, with an answer where the ledger row recorded a blank.
