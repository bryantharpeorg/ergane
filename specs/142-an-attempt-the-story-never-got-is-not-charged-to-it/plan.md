# Implementation Plan: an attempt the story never got is not charged to it

Every `file:line` below was re-read from `ergane-buildout` at `381db1b3` on
2026-11-23 and verified to resolve to the symbol named. The plan was first
written against `602a92c` on 2026-09-04, and spec.md's frontmatter lists what
moved since then. Do not trust an anchor that has moved; re-read before editing.

## What already exists, and where

**The accounting function is not called what the triage entry and both ledger
rows call it.** They name `charged_attempts`; no such symbol exists in this tree
and `git log -S charged_attempts -- factory/verify/ladder.py` returns nothing.
The function is `factory/verify/ladder.py:368` — `_attempts_spent`, and its whole
body is four lines:

```python
    promotion_target = config.promotion_persona if config is not None else None
    excluded = {DEBUGGER_PERSONA, promotion_target} if promotion_target else {DEBUGGER_PERSONA}
    return sum(
        1
        for record in history
        if record.persona not in excluded and not record.pre_agent
    )
```

Its docstring at `factory/verify/ladder.py:378` already argues this spec's case
for a different noun: "A pre-agent failure is excluded too (095-US2, FR-005): the
agent never started, so it is not a rung at all — the same argument as the
debugger's, from the other end." The exclusion is a property of the record, not
of the config (`factory/verify/ladder.py:380`), which is why it works at call
sites that pass no config. Keep that property.

**The flag that exclusion reads is a claim about the agent, and it is False
here.** `factory/workgraph/workflow.py:3046` sets it:

```python
                        pre_agent=termination == Termination.PRE_AGENT_FAILURE,
```

`Termination.PRE_AGENT_FAILURE` (`factory/usage/models.py:70`) is documented as
"an attempt in which no agent turn ever ran ... the whole attempt ending before
the start". A boundary that could not start is the opposite case: the agent ran
for its full time and produced a diff, and only the verification refused.

**And that append is one of three.** `grep -n 'record.history.append'
factory/workgraph/workflow.py` returns 2040 (the question expiry, trap 8), 2095
(the ladder loop, above), 2885 and 4017. The last two each call `self._verify`
first — `factory/workgraph/workflow.py:4224` and
`factory/workgraph/workflow.py:5931` — so they run the same gates through the same
activity on the same host, and each appends its own record:

```python
        record.history.append(
            AttemptRecord(
                attempt=record.attempt,
                persona=resolved.node.persona,
                verdict=result.verdict,
```

That one is `factory/workgraph/workflow.py:4238`, inside
`factory/workgraph/workflow.py:4190` — `_apply_external_completion_if_present`
(the operator's hand-back). The other is `factory/workgraph/workflow.py:5946`,
inside `factory/workgraph/workflow.py:5686` — `_recovery_attempt`, whose docstring
calls it "the full 002 ladder authority (gates -> output -> judge)" and which
raises the number at `factory/workgraph/workflow.py:5751` under the comment "a
recovery is an attempt too". Both write the node's own persona, so
`_attempts_spent` counts both. Neither is `pre_agent`. FR-013 exists because of
them.

**Which of the boundary's two refusals production can actually reach.** The
backend is chosen by `factory/verify/gates.py:1522` — `_resolve_gate_executor`,
and the choice is guarded:

```python
    if executor is not None:
        return executor
    if boundary.runtime == "bwrap" and BWRAP_BACKEND_BINARY.is_file():
        return BwrapGateExecutor(caches=boundary.caches)
    return SubprocessGateExecutor()
```

Its docstring says why (`factory/verify/gates.py:1531`): the fallback "keeps the
suite green on hosts where bwrap is not installed". The production verify activity
resolves through it — `factory/activities/verify_activities.py:364` wraps
`gates.resolve_gate_executor(...)` in the heartbeating executor. So on a host with
no `bwrap`, verification gets a `SubprocessGateExecutor`
(`factory/verify/gates.py:536` — `SubprocessGateExecutor`), which has no refusal
arm at all: `factory/verify/gates.py:552` goes straight to `subprocess.Popen`. The
missing-binary refusal below is therefore reachable only through an injected
executor or a race between the `is_file()` at `factory/verify/gates.py:1540` and
the one at `factory/verify/gates.py:686`. **The live trigger is the toolchain
arm**, and it is the one the operator steps drive.

**The boundary's refusals, and why they look like failures.** Both live in
`factory/verify/gates.py:684` — `BwrapGateExecutor.run`, which was rewritten
around a scratch lease after this plan was first drafted. The missing-binary
refusal is the method's first statement, `factory/verify/gates.py:686-687`:

```python
        if not BWRAP_BACKEND_BINARY.is_file():
            return ExecutionOutcome(127, f"sandbox backend 'bwrap' not available: {BWRAP_BACKEND_BINARY} missing on this host", 0.0, False)
```

Every other refusal goes through one `try`. `exit_code = 127` is set first
(`factory/verify/gates.py:691`). Then `_build_argv`, the lease allocation, its
validation and the `Popen` run in order, and a single
`except (ToolchainError, ScratchError, OSError)` at
`factory/verify/gates.py:713` turns any of them into a `report`. The toolchain
refusal is the `ToolchainError` arm. When one of these fires, `process` is
still None, so `exit_code` keeps its 127, and the `report` is appended to the
output (`if process is None or ...`). The method then returns at
`factory/verify/gates.py:741`. That is the shape the landed toolchain test
names, "Exit 127 carrying the reason, like the missing-bwrap refusal beside it —
not an exception the gate runner has nowhere to put"
(`tests/test_toolchain_discovery.py:633`).

So the structural fact FR-001 asks for already exists as a local variable: **the
command never started exactly when `run` returns with `process` None.** That
covers the missing-binary return and the three pre-fork arms, and nothing else.
A command that started and then had its scratch lease retained
(`lease.status.startswith('retained')`) is a command that ran. Its diagnostic
already rides on `scratch_diagnostic`, and it must stay charged.
`ExecutionOutcome` is `factory/verify/gates.py:292` — `ExecutionOutcome`, and it
has five fields today: `exit_code`, `output`, `duration_s`, `timed_out` and
`scratch_diagnostic` (defaulted). The missing-binary return builds it
positionally, so a new field must come last and carry a default.

**The single funnel, and the ladder that flattens both refusals into FAIL.**
`factory/verify/gates.py:1985` — `_to_result` is called exactly once, from
`factory/verify/gates.py:1795` inside `factory/verify/gates.py:1732` —
`_run_watched`, and its status ladder reads, at `381db1b3`:

```python
    if outcome.timed_out:
        status, exit_code = GateStatus.TIMEOUT, None
    elif outcome.exit_code != 0:
        status, exit_code = GateStatus.FAIL, outcome.exit_code
    elif snapshot_error:
        status, exit_code = GateStatus.DIRTIED_WORKTREE, 0
    elif not writes_declared and tuple(
        path
        for path in worktree_writes
        if path not in {artifact.path for artifact in artifacts}
    ):
        status, exit_code = GateStatus.DIRTIED_WORKTREE, 0
    else:
        status, exit_code = GateStatus.PASS, 0
```

`factory/verify/gates.py:2028` is the line that swallows the distinction. The
new branch goes **above** it and below the `timed_out` arm. A boundary refusal
never times out, and putting the branch first would only matter if one did. A
few lines further down, `annotate_install_advice` is applied to `FAIL` and
`TIMEOUT` rows only (`if status in (GateStatus.FAIL, GateStatus.TIMEOUT):`). The
new status does not join that tuple: the refusal text is the boundary's own,
not a tool's install advice. The
module's own comment at `factory/verify/gates.py:2053` says `_to_result` is "the
single line every backend's outcome passes through — `SubprocessGateExecutor`,
`BwrapGateExecutor` and the activity's `_HeartbeatingExecutor` alike", which is
why the branch belongs here and in no executor.

**The status enum and the verdict it feeds.** `factory/verify/models.py:89` —
`GateStatus` holds five members at `factory/verify/models.py:109-113`, and
`factory/verify/models.py:92` reserves `CONFIG_ERROR` for "a missing or malformed
`factory.yaml`". `factory/verify/models.py:1107` — `gates_passed` is:

```python
    return bool(gate_results) and all(
        gate.status == GateStatus.PASS for gate in gate_results
    )
```

so a new member fails the deterministic half with no edit at all, which is
FR-003. Its docstring at `factory/verify/models.py:1115` states the comparison
rule the new branch must follow: "Statuses are compared by value, not by
identity: a `GateResult` that crossed a Temporal payload boundary carries the
enum's string."

**The wrapper the new field must survive, and the codec it must not need.**
`factory/activities/verify_activities.py:309` — `_HeartbeatingExecutor.run` ends
`return self._inner.run(invocation)`, so a field added to `ExecutionOutcome`
reaches `_to_result` untouched — and `ExecutionOutcome` never crosses a payload
boundary. `GateResult` does: `factory/verify/store.py:1143` writes
`GateStatus(gate.status).value` and `factory/verify/store.py:1177` reads
`GateStatus(data["status"])`. A new enum member round-trips through both for
free; a new boolean field on `GateResult` would need a codec change in both
directions plus a default for old rows (`factory/verify/store.py:1185` is what
that costs). Put the fact in the status.

**The bound this spec must copy, argued in the tree already.**
`factory/verify/ladder.py:410` — `pre_agent_bound_spent` sits on
`factory/verify/ladder.py:393` — `pre_agent_failures_spent`, which counts "the
length of the unbroken tail". `factory/verify/ladder.py:188` — `next_action`
consults it at `factory/verify/ladder.py:228`, above the ordinary-allowance
branch, and the comment at `factory/verify/ladder.py:222` names the reason: "An
exclusion without a bound of its own is a starvation bug (plan trap 2)". The dial
is `factory/verify/models.py:1413`, whose comment block from
`factory/verify/models.py:1404` explains the default of 4.

**Registering a ladder dial is three edits, not one.** `_LADDER_KEYS` is
`factory/verify/factory_yaml.py:180-187`, `_LADDER_BOUNDS` is
`factory/verify/factory_yaml.py:193-200`, and the construction that turns read
values into a `VerificationConfig` is `factory/verify/factory_yaml.py:1275-1284`,
with `max_pre_agent_failures` at `factory/verify/factory_yaml.py:1283` as the
worked example. All three sit inside `factory/verify/factory_yaml.py:1213` —
`_read_ladder` and its neighbours.

**The sentence the escalation prints, and where the new bound joins it.**
`factory/verify/ladder.py:270` — `exhausted_bound` opens by asking `next_action`
itself (`factory/verify/ladder.py:305`) so a node with somewhere left to go can
never be described as exhausted, then branches in the order `next_action` reaches
them. The pre-agent branch is `factory/verify/ladder.py:311-321` and names the
remedy — "Re-authenticate on the worker host". The new branch goes beside it, and
its remedy is a different one. The workflow's fail-safe default for that bound is
`factory/workgraph/workflow.py:3085-3091`, which chooses `PAUSE_EPIC` over `KILL`
because "a dead credential is fixed by re-authenticating, not by killing the
node" — the same argument holds for a host with no sandbox binary.

**The question path, which already costs no rung and already says so.** The
marker reclassifies at `factory/workgraph/workflow.py:2876`; on an answer,
`factory/workgraph/workflow.py:2991` stores the exchange and the comment above it
at `factory/workgraph/workflow.py:2986` states the current behaviour exactly:

```python
                            # The operator answered. Carry the exchange verbatim into
                            # the next attempt's prompt under a dedicated section
                            # (FR-003) — the question the agent asked and the answer the
                            # operator gave, read as the operator's decision. No
                            # `AttemptRecord` is appended: the QUESTION attempt broke
                            # the loop before the history append, so `_attempts_spent`
                            # excludes it by construction and the answer costs no slot
                            # (FR-001). The retry re-enters the ladder with the same
                            # budget it had before the question.
```

The expiry branch above it, `factory/workgraph/workflow.py:2972`, appends a
charged FAIL on purpose, and `factory/workgraph/workflow.py:2970` says so. The
loop then `continue`s to `factory/workgraph/workflow.py:2658`, which is
`record.attempt += 1`.

**What US4 renders, and the two fields it renders from.**
`factory/notify/messages.py:529` — `_render_attempt` opens with
`factory/notify/messages.py:531`:

```python
    lines = [f"Attempt {result.attempt} — {_value(result.verdict)}"]
```

and `factory/notify/messages.py:270` — `render_history` joins those with blank
lines. `factory/verify/models.py:1094` and `factory/verify/models.py:1095` are
`started_at` and `finished_at`, both `NOT NULL` in the store
(`factory/verify/store.py:227` and `factory/verify/store.py:228`; the gate JSON
sits above them at `factory/verify/store.py:219`), and both written
by `factory/workgraph/workflow.py:6386` — `_now`, which formats through
`factory/workgraph/workflow.py:6395` — `_iso` as
`isoformat(timespec="seconds").replace("+00:00", "Z")` — whole seconds, `Z`
suffix.

**The operator's reading of this history, and the two surfaces that are not
readings of it.** `factory/workgraph/workflow.py:1173` — `epic_status` puts every
`AttemptRecord` into the status document — `factory/workgraph/workflow.py:1213` is
`history=tuple(record.history)` — and `factory/cli/nouns/build.py:1550-1563`
copies that document and prints it as JSON under `--json`. So a reason field
added to the record is
readable through `ergane build status <epic> --json` with no CLI change at all,
and that is the only reading of it there is. The *rendered* status line is not:
`factory/cli/nouns/build.py:530` — `render_status` prints
`factory/cli/nouns/build.py:576`, `attempt {node['attempt']}` and the tokens
beside it. One token is a *count* derived from that history: since 252-US1,
`ladder {ladder_ordinal}` appears whenever it differs from the launch count
(`factory/cli/nouns/build.py:573`), and FR-013 keeps it true by not advancing
it for a boundary-refused record (trap 15). None of the tokens is the history
itself —
`factory/cli/nouns/build.py:809` — `_reason_token` renders `terminal_reason`
(why a node *ended*), and `factory/cli/nouns/build.py:857` —
`_attempt_note_lines` renders `attempt_note`, which 095-US1 writes for the
pre-agent failure alone (`factory/workgraph/workflow.py:2845`) and rewrites every
attempt. `ergane build attempts` is not a reading of it either:
`factory/cli/nouns/build.py:1743` — `render_attempts` prints
`factory/cli/nouns/build.py:1781`, one line per `VerificationResult` out of the
evidence store — node, attempt, form, verdict, judge-input token — with no gate
row and no history in it. US1's new `GateStatus` does reach a human surface,
through the page rather than the CLI: `factory/notify/messages.py:581` —
`_gate_line` renders `factory/notify/messages.py:584`,
`gate {name}: {status} (exit N, X.Xs)`, for every gate of every attempt in the
escalation history.

**The offline seam for driving the boundary refusals — and the seam that looks
like it and is not.** The tempting one is the module attribute:
`tests/test_101_declared_caches.py:363` and `tests/test_sandbox_mount_set.py:289`
both reach it with `monkeypatch.setattr(gates_module, "BWRAP_BACKEND_BINARY",
...)`, and both plant a *real* binary so the host stops being a variable.
Pointing it at a path that does not exist does **not** drive
`factory/verify/gates.py:687` through those tests' own route:
`tests/test_101_declared_caches.py:366` is `executor =
resolve_gate_executor(host.worktree)`, and with the attribute pointed at nothing
that returns a `SubprocessGateExecutor` (`factory/verify/gates.py:1540`). To reach
the refusal, **construct `BwrapGateExecutor` directly** and call `run` on it — the
class is `factory/verify/gates.py:684` — `BwrapGateExecutor.run` and it needs no
resolution helper. Note what is **not** there: no test in this suite asserts the
missing-binary refusal. `tests/test_sandbox_mount_set.py:133` writes
`gates_module.BWRAP_BACKEND_BINARY = Path("/nonexistent/bwrap")` inside that
module's own docstring, as a recipe an operator runs by hand
(`tests/test_sandbox_mount_set.py:135` is the `pytest -p no_bwrap_plugin`
invocation beside it), and every other bwrap test skips when the binary is
missing (`tests/test_us3_boundary.py:194`). The `ToolchainError` half, which is
the arm production actually reaches, is already driven end to end, and the
first draft of this plan missed it. `tests/test_toolchain_discovery.py:628` —
`test_a_gate_on_a_host_without_uv_refuses_by_name_before_it_forks` plants `git`
only. It empties `_SYSTEM_FALLBACK_DIRS`, points `BWRAP_BACKEND_BINARY` at a
planted file so the binary check passes, and replaces `subprocess.Popen` with a
detonator. Then it calls `BwrapGateExecutor().run(...)` and asserts the 127 and
the `'uv'` in the output. **That is the seam T001 copies**: same set-up, plus one
assertion on the new field. The neighbouring
`tests/test_toolchain_discovery.py:289` —
`test_a_missing_tool_is_absent_rather_than_guessed` tests `require_tool` alone,
with `pytest.raises` at `tests/test_toolchain_discovery.py:300`, and never
reaches `run`. `PlantedHost` is a module-local helper class rather than a pytest
fixture — `tests/test_toolchain_discovery.py:133` — `PlantedHost` — so the new
test imports it from that module. The missing-binary arm needs nothing planted:
point `BWRAP_BACKEND_BINARY` at a path that does not exist and call `run`
directly.

**The seam US2-S7 needs, which already exists.** `tests/test_interpreter.py:699` —
`scored` takes a `gates=` list, so a scripted attempt can carry any `GateResult`
the story invents, and `tests/test_rung_resolves_its_own_model.py:183` —
`test_a_clean_resync_recovery_keeps_the_nodes_own_persona_and_model` already
drives a **clean re-sync recovery** end to end in a `WorkflowEnvironment`
(`script_landing(..., checks_failed_snapshot(), merged_snapshot())` plus
`script_sync("us1", clean=True, ...)`). A clean re-sync keeps the node's own
persona, which is the case `_attempts_spent` counts — so that is the fixture the
recovery scenario copies.
**The seam US2-S8 needs, which also already exists.**
`tests/test_external_completion.py:717` —
`test_external_completion_fails_when_work_breaks_gates` already drives an
operator hand-back whose gates fail, end to end in a `WorkflowEnvironment`: its
`tests/test_external_completion.py:199` — `ConfigurableScript` takes a list of
per-attempt gate results and `tests/test_external_completion.py:253` —
`_fail_gate` is the entry to swap for a boundary-never-ran result. The node is
exhausted first (`max_attempts=1` at `tests/test_external_completion.py:499`,
because the hand-back is refused while attempts remain), so the history that
comes back holds one genuine charged record and then the hand-back's — which is
what makes "the ordinary allowance counts only the genuine attempts before it"
an assertion rather than a tautology. The settled `EpicStatus` carries the
history verbatim (`factory/workgraph/workflow.py:1213`), so the test reads it
without touching the store.

## Traps

**Trap 1 — The exclusion mechanism already exists and the name in the entry does
not.** FR-005. Both new ledger rows and the triage entry say `charged_attempts`;
grep finds nothing, because the function is
`factory/verify/ladder.py:368` — `_attempts_spent`. An implementer who greps the
entry's name concludes the mechanism is missing and builds a second one beside
it. Worse: the obvious shortcut once found is to set `pre_agent=True` for a
boundary refusal. That flag is a claim about the agent
(`factory/verify/models.py:1471`), and it is what
`factory/verify/ladder.py:311-321` uses to tell the operator "Re-authenticate on
the worker host" — so a boundary whose toolchain would not resolve would page
the operator about a credential that is fine. The new exclusion needs its own
predicate and its own reason value.

**Trap 2 — Exit code 127 is not the signal, and branching on it inverts the
defect.** FR-001. Both boundary refusals return `exit_code=127`
(`factory/verify/gates.py:687`, `factory/verify/gates.py:713`) — but so does
`bash -c` when the *gate command itself* is misspelled or its binary is not in the
container's `PATH`. A branch written as `elif outcome.exit_code == 127:` in
`factory/verify/gates.py:1985` — `_to_result` would stop charging the node for
"your `typecheck` gate names a binary that does not exist", which is a real defect
in the repository under test and must keep costing a rung. US1-S3 exists to fail
that diff: it pins a ran-and-exited-127 command as `FAIL` beside a never-started
outcome. Carry the fact on `ExecutionOutcome`
(`factory/verify/gates.py:292` — `ExecutionOutcome`) instead.

**Trap 3 — `CONFIG_ERROR` is not an escape hatch, and it must stay charged.**
FR-002, FR-004. `factory/verify/models.py:92` and
`factory/verify/factory_yaml.py:1535` reserve that status for a missing or
malformed manifest, and its synthetic gate is literally named `config`
(`factory/verify/gates.py:1477`). Reusing it here would be wrong twice: the name
lies, and — the half that costs money — an unusable `factory.yaml` is a fact about
the worktree the agent has just been editing, so excluding it from the ladder
would hand an agent a free loop for breaking the manifest. US1-S5 asserts the new
predicate answers "it ran" for `CONFIG_ERROR`. The empty list is the same trap
one step further in: a predicate shaped `all(result never started)` answers
"never ran" over zero results, and `factory/verify/gates.py:2023` states this
module's rule for exactly that shape — "fail-closed is this module's rule
wherever the evidence is missing". `factory/verify/models.py:1107` — `gates_passed`
already refuses an empty list for the same reason. US1-S5 asserts it as a fourth
case.

**Trap 4 — Do not touch `gates_passed`, and do not compare the new status with
`is`.** FR-003. `factory/verify/models.py:1107` — `gates_passed` already refuses
anything that is not `PASS`, so the new member fails the deterministic half for
free; editing it is how this story accidentally lets a never-started gate land.
Every other consumer keys off `PASS` the same way —
`factory/notify/messages.py:536`, `factory/verify/judge.py:509` — so none of them
needs a branch either. But `factory/workgraph/prompt.py:962` reads
`if gate.status is GateStatus.PASS:`, an identity comparison, and
`factory/verify/models.py:1115` explains why that is a trap for anything that
crosses a Temporal payload boundary. Write the new comparison by value.

**Trap 5 — An exclusion without a bound is a starvation defect, which is why
US2 ships the dial in the same story.** FR-007.
`factory/verify/ladder.py:220-229` already carries the argument in the tree's own
words, for the pre-agent case. If the exclusion lands in one commit and the bound
in the next, a worker host whose boundary cannot resolve its toolchain retries
the same node forever in between, holding a slot at concurrency 1 and starving
every other spec — a live regression on the landing branch, not a hypothetical. Do not "split this story to
make it smaller": the smallness is bought with an outage window.

**Trap 6 — A ladder dial is three registrations, and a dataclass default is not
one of them.** FR-007. The dial must appear in `_LADDER_KEYS`
(`factory/verify/factory_yaml.py:180-187`), in `_LADDER_BOUNDS`
(`factory/verify/factory_yaml.py:193-200`) and in the construction at
`factory/verify/factory_yaml.py:1283`. A dial added to
`factory/verify/models.py:1379` — `VerificationConfig` alone reads its default in
every test the implementer writes and is refused as an unknown key the first time
an operator declares it in a manifest. US2-S6 is the scenario that catches it, and it needs
both halves — declared and undeclared — in one test.

The default is load-bearing and FR-007 fixes it at 4.
`factory/verify/models.py:1404` gives the argument for the dial this one copies:
4 is "above the default
`max_attempts` of 3, so the exclusion is observable". Default this one to 3 and
US2-S2 becomes unprovable — a history of three boundary refusals escalates on the
new dial at exactly the rung the ordinary allowance would have escalated on, and
`next_action` returns the same `ESCALATE` either way. That is why US2-S2 and
US2-S4 assert through `factory/verify/ladder.py:270` — `exhausted_bound`, which
names the dial, rather than through `next_action`, which cannot.

**Trap 7 — The answered-question path already costs no rung; the defect is the
hole in the history, not a charge to remove.** FR-009. The ledger row says a node
"advanced to attempt 2 with an empty history list" and infers that it "begins its
real work one rung down". The first clause is true, the inference is not:
`factory/workgraph/workflow.py:2986` says no record is appended, so
`_attempts_spent` sees nothing and the ordinary allowance is genuinely intact. An
implementer who takes the row literally will hunt for a charge, find none, and
then do one of two wrong things — conclude the story is a no-op, or stop
`factory/workgraph/workflow.py:2658` from incrementing `record.attempt`. The
second is the expensive one: the attempt number is part of the evidence store's
upsert key, `UNIQUE (epic_id, node_id, attempt, form, dispatch)` at
`factory/verify/store.py:263`, so re-using it makes the answered attempt overwrite
the question attempt's row. Leave the number alone and append the record.

The record's verdict is the third wrong move, because the spec's truth table
prints "no rung" and an implementer reads that as "nothing failed".
`AttemptRecord.verdict` (`factory/verify/models.py:1462`) has no default, so a
value must be chosen, and `factory/verify/ladder.py:209` returns
`NextAction.PASSED` the moment the last record reads `PASS` — writing `PASS` here
lands the node with nothing verified. Copy the expiry branch four lines above
(`factory/workgraph/workflow.py:2972`): `OverallVerdict.FAIL`, made uncharged by
the reason field rather than un-failed by the verdict.

**Trap 8 — The expired question must keep burning its rung.** FR-010.
`factory/workgraph/workflow.py:2972` appends a charged FAIL when the operator
never engaged, and `factory/workgraph/workflow.py:2970` explains that "the FAIL
`AttemptRecord` is what `_attempts_spent` counts, so appending it here is what
consumes the slot" — 008-US2 FR-001/FR-004, deliberate. A story that adds the new
reason field to *both* branches because they sit four lines apart lets a node park
on unanswered questions forever. US3-S3 pins the two paths side by side in one
test for this reason.

**Trap 9 — One reason field, not a flag per trigger.** FR-006. There are already
three "not a rung" conditions on `factory/verify/models.py:1443` —
`AttemptRecord`: the debugger persona, the promotion persona and `pre_agent`. Two
more booleans would make five ways to ask one question and four places to forget
one. Add a single reason field (empty means charged), give it a named constant per
reason, and have `_attempts_spent` exclude on any non-empty reason. US2 adds the
field and **both** constants, the boundary's and the answered question's, so US3
costs one append in `factory/workgraph/workflow.py` and nothing else, instead of a
second schema change. That is the whole reason US2 and US3 are separate stories
rather than one, and it is why US3's writes name no file under `factory/verify/`.

**Trap 10 — The escalation renderer may not read a clock and may not raise.**
FR-011, FR-012. `factory/notify/messages.py:529` — `_render_attempt` runs on the
paging path; an exception there is a page that never arrives on the one night it
mattered. The timestamps are whole seconds with a `Z` suffix
(`factory/workgraph/workflow.py:6395` — `_iso`), so parse defensively and omit the
line when either value will not parse. And compute the elapsed from the two stored
values only: US4-S1 asserts the rendered number equals the difference of two known
timestamps, which no implementation that consults the wall clock can satisfy.

**Trap 11 — `concurrent_gates` is a dead end, and the key's name will send you
there.** The key `gates/concurrent-epics-collide-on-a-fixed-gate-port` is refuted
by its own occurrences 3-5, which record `max_concurrent_nodes=1`. The field
`factory/verify/models.py:541` already recorded 0 for all three reported failures,
and its only readers are `factory/notify/messages.py:588` and
`factory/verify/store.py:1148`/`factory/verify/store.py:1185` — nothing in the
verdict path consults it. Do not add a contention branch, do not allocate ports,
and do not give the boundary `--unshare-net`: `factory/verify/gates.py:995` —
`_resolver_binds` documents that a namespace with no `/etc/resolv.conf` turns every
package install into "Temporary failure in name resolution", which reads like a
broken dependency rather than a missing mount.

**Trap 12 — The uncharged reason has exactly one operator reading, and it is the
JSON one.** FR-006, FR-009. `ergane build status <epic> --json` carries the
history verbatim (`factory/workgraph/workflow.py:1213`,
`factory/cli/nouns/build.py:1550-1563`). The rendered line
(`factory/cli/nouns/build.py:576`) prints `attempt N`, and `ladder N` only when
the 252 ladder count differs from it. `ergane build attempts`
(`factory/cli/nouns/build.py:1743` — `render_attempts`) prints neither the
history nor a gate row. Two wrong moves follow from that. The first is to add
a reason token to the rendered line while passing through: that is a fifth
production file in the story trap 5 already refuses to split, on a surface no
scenario here asserts and no FR here asks for. The second is more expensive,
because it looks like a failure of the fix: after an answered question the
rendered line reads `attempt 2  ladder 1`. An implementer or an operator who
reads `attempt 2` as "a rung was spent" will go and stop `factory/workgraph/workflow.py:2658` from
incrementing — the number is the dispatch counter and part of the evidence
store's upsert key (`factory/verify/store.py:263`). The reading that answers "was
a rung spent" is the history's reason field in the JSON document, and after that
the arithmetic the escalation prints.

**Trap 13 — Removing `bwrap` reproduces the opposite of this defect, and the
first draft of this plan told you to do it.** FR-001, FR-008. The experiment
everyone reaches for is "move `bwrap` aside and watch the boundary refuse". It
does not refuse. `factory/verify/gates.py:1522` — `_resolve_gate_executor` returns
`SubprocessGateExecutor` unless the binary is present
(`factory/verify/gates.py:1540`), the docstring at
`factory/verify/gates.py:1531` says that is deliberate, and the production verify
activity resolves through it (`factory/activities/verify_activities.py:364`). So
the gates run on the host and pass or fail normally. Worse, the *agent* side does
not fall back at all: `factory/workgraph/adapter.py:1531` — `_resolve_backend` is
documented as "never a silent fallback to the host launch (FR-008)", and
`factory/workgraph/adapter.py:810` raises `AdapterError` for the missing binary —
so the dispatch dies before the agent's first token and the node pages on
`max_pre_agent_failures`, the exact credential-shaped escalation FR-008 forbids.
An implementer who "verifies the fix" that way sees no reason field, no new
status, and a credential page, and concludes the change does not work. Drive the
`ToolchainError` arm at `factory/verify/gates.py:713` instead — binary present,
`uv` or `git` unresolvable — and construct `BwrapGateExecutor` directly in tests.

**Trap 14 — There are three sites that append a verification-derived record, and
the obvious fix wires one.** FR-013. `factory/workgraph/workflow.py:3032` is the
one every reader finds, because it is the one in `_run_node`'s ladder loop. The
other two are `factory/workgraph/workflow.py:4238` — inside
`factory/workgraph/workflow.py:4190` — `_apply_external_completion_if_present` —
and `factory/workgraph/workflow.py:5946` — inside
`factory/workgraph/workflow.py:5686` — `_recovery_attempt`. Both call
`self._verify` first (`factory/workgraph/workflow.py:4224`,
`factory/workgraph/workflow.py:5931`), so both run the same gates through the same
activity on the same host, and both leave `pre_agent` False. The hand-back writes
`resolved.node.persona`; the recovery writes the persona its fork selected, the
node's own on a clean re-sync (`tests/test_rung_resolves_its_own_model.py:183` is
that path) and the debugger's on a conflicted one. So
`factory/verify/ladder.py:368` — `_attempts_spent` counts the hand-back and every
clean-re-sync recovery — the debugger's cycle is excluded on its own rung, which
is why US2-S7 drives the clean fork. A fix
that sets the reason at 2095 alone leaves FR-005 false on two of the three paths
while the ledger row it declares — "a boundary gate that never started is still
recorded as a FAIL and still charges the node a rung" — stays true on them; a fix
that wires two of the three leaves it true on the third, which is the same defect
one third smaller. That
is the 100/092/118 half-fix shape, at the level of a single `if`. Derive the reason
**once**, from `result.gate_results` through the FR-004 predicate, and pass it at
all three appends. Two scenarios hold the two non-loop sites and nothing else
here does: US2-S7 the recovery, US2-S8 the hand-back. The operator sequence below
drives the ladder loop alone — a worker host cannot be held in a
boundary-refusing state across an operator's hand-back — so those two paths are
proven by committed test or they are not proven.

**Trap 15 — `ladder_ordinal` is the 252 count of charged attempts, and an
uncharged record must not move it.** FR-009, FR-013, US2-S9. Since 252-US1 the
node record carries `launch_ordinal` and `ladder_ordinal`
(`factory/workgraph/workflow.py:843-844`, under the comment "Launches and
charged ladder attempts can diverge after an operator answer"). The status line
prints `ladder N` whenever the two differ (`factory/cli/nouns/build.py:573`).
Exactly two lines advance `ladder_ordinal`:
- the expiry branch, right after its charged FAIL (`factory/workgraph/workflow.py:2980`);
- the ladder loop, guarded `if termination != Termination.PRE_AGENT_FAILURE:`
  (`factory/workgraph/workflow.py:3053-3054`).

There are two wrong moves.
- **US2** sets the reason at 3032 and leaves the guard as it is. A
  boundary-refused record is then uncharged by `_attempts_spent` and charged by
  `ladder N`, so the status line over-reports the one case this spec exists to
  stop over-reporting. Guard the increment on the same derivation that set the
  reason: increment only when the record is charged.
- **US3** copies the expiry branch eight lines up, increment and all, into the
  answered branch. That turns 252's `attempt 2  ladder 1` into `attempt 2
  ladder 2`, and 252's own test
  (`tests/test_252_us1_answered_resume_is_not_charged.py:291` —
  `test_status_json_shows_launch_and_ladder_counts`) only renders a
  hand-built record, so it would not notice.

The hand-back (4238) and the recovery (5946) advance no ordinal today, and this
spec does not start them.

**Trap 16 — The new dial joins three lists, and must stay out of two others.**
FR-007. Trap 6's three registrations are the ones it joins. There are two lists
it must not join:
- `_LOOP_DIGEST_LADDER_FIELDS` (`factory/verify/models.py:1286`) is the ladder
  half of `loop_digest`, which is the identity of a resolved loop. It names five
  fields and leaves out `max_pre_agent_failures`. Adding the new dial there
  moves `DEFAULT_LOOP_DIGEST` and every digest a stored result is compared
  against, for a dial that shapes no verdict. The comment at
  `factory/verify/models.py:1418` makes the same call for `max_launch_retries`.
- `_LADDER_DIALS` (`factory/cli/nouns/build.py:729`) is the
  status page's three dials. The comment above it says why
  `max_pre_agent_failures` is "deliberately not here", and the new dial is absent
  for the same reason: an escalation names it in full when it is the bound that
  fired. Neither list is in any story's writes.

**Trap 17 — Two uncharged kinds that alternate break each other's tail, and
must not loop.** FR-007, US2-S4. 095's counter is
`factory/verify/ladder.py:393` — `pre_agent_failures_spent`. It counts the
unbroken tail of pre-agent records and stops at the first record that is not
one. Once US2 lands, a boundary-refused record is one of those non-pre-agent
records, and it is uncharged too. Copy that counter shape for the new bound and
the history `B, P, B, P, B, P, …` (B a boundary refusal, P a pre-agent failure)
reads a tail of 1 on both counters forever. It charges no ordinary rung and
never escalates, which is trap 5's starvation defect reached by a different
road. The new counter therefore walks back from the end of the history:
- it counts boundary-refused records;
- it steps over pre-agent records without counting them;
- it stops at the first charged record.

095's counter is not edited. Its tail still breaks on B, which is harmless
because the new counter then bounds the run. US2-S4's second history is the
test that fails a copied counter. Whether an answered-question record (US3) is
stepped over too does not matter for termination, because each one costs an
operator's answer. Step over it as well, so the counter's rule is "charged
records stop it, and nothing else does".

**Trap 19 — The debugger and promotion rungs count by persona, and this spec
leaves them alone.** FR-005 is about the *ordinary* allowance, and only that.
Two counters work differently:
- `factory/verify/ladder.py:426` — `_debugger_cycles_spent` counts every record
  whose persona is the debugger's, including a pre-agent one.
- `factory/verify/ladder.py:431` — `_promotion_cycles_spent` counts by persona
  in the same way.

095 left both counters as they were, so a dead credential on the debugger rung
spends the debugger cycle today. This spec keeps that precedent. A boundary
refusal on either rung spends that rung's cycle, and the node then escalates on
whichever bound runs out first. The page still shows the new status on every
gate line. Do not widen `_attempts_spent`'s exclusion into those two counters,
which belong to no FR here. The case is named here, so a reviewer who finds it
reads a decision rather than an omission.

**Trap 18 — Evidence is a file in this spec's `artifacts/`, made by running the
worktree's code, never the `ergane` CLI.** T011, T025, T030, T036. The judge
sees the diff and nothing else (D-037), so a verification task's evidence
counts only if the diff adds it. Since 190 the convention is
`specs/<feature>/artifacts/`. Each story writes exactly one file there, named
in its tasks and in the record's writes. Builders have no factory CLI (269).
`ergane build status --json` names the *shape* T030's evidence must take, not
a command to run. Produce it from `uv run python -c` or a pytest `-s` print
over the worktree's own modules, such as `EpicWorkflow().epic_status()` the
way `tests/test_252_us1_answered_resume_is_not_charged.py:291` builds one, and
paste the output verbatim.

## Sizing

**US1** touches `factory/verify/gates.py` (one field on `ExecutionOutcome`, two
refusal sites, one branch in `_to_result`) and `factory/verify/models.py` (one
`GateStatus` member and one predicate beside `gates_passed`). Under sixty
production lines. Its tests go in a new module that **constructs
`BwrapGateExecutor` itself** — the module attribute at
`tests/test_101_declared_caches.py:363` is the seam for the binary, but the
resolution helper beside it is not the route (trap 13) — and are pure unit calls
into `_to_result` and `gates_passed` for the rest.

**US2** touches `factory/verify/models.py` (the reason field on `AttemptRecord`,
its constants, the new dial on `VerificationConfig`),
`factory/verify/factory_yaml.py` (three registrations),
`factory/verify/ladder.py` (`_attempts_spent`'s predicate, the two new
tail-counting functions, one branch in `next_action`, one branch in
`exhausted_bound`) and `factory/workgraph/workflow.py` (one shared derivation of
the reason, set at all three append sites — `factory/workgraph/workflow.py:3032`,
`factory/workgraph/workflow.py:4238`, `factory/workgraph/workflow.py:5946` — plus
the fail-safe default). Four production files and roughly a hundred and twenty
lines: it is the largest story here, and trap 5 is why it is not split. Its nearest
landed comparable is 095-US2 (84ffa26) at 448 insertions / 33.6 KB, which built the
same exclusion, tail counter, dial and three registrations; this one adds two more
append sites, the `ladder_ordinal` guard and a third workflow-driven test
(US2-S9), and it reuses the `ExhaustedBound` machinery 095-US3 built. So the
estimate is about 45 KB: well under the 98,304-byte refusal bound and under the
80% working ceiling of 78.6 KB.

**US3** touches `factory/workgraph/workflow.py` alone — one `AttemptRecord`
append in the answered branch of the question path, using the constant US2
added.

**US4** touches `factory/notify/messages.py` alone.

US1 and US2 share `factory/verify/models.py`; US2 and US3 share
`factory/workgraph/workflow.py`. Both pairs carry a declared `depends_on_merged`
edge, so neither pair is ever in flight at once. **US4 shares no production file
with any other story** and is the only one that could run beside them.

All four are well inside the deterministic diff bound. `diff_refusal_bytes:
98304` in `ergane.yaml` refuses a story's diff unjudged above 96 KiB, and the
judge carries diff plus gate evidence under 131,072 bytes. The largest is US2:
four files of small edits plus two new test modules. One is the ladder and
manifest unit tests. The other is the workflow-driven three, T018, T018b and
T018c, each a copy of a scripted world that already exists with its gate results
swapped. The pasted evidence each verification task asks for is a few dozen
lines of rendered text in one file under `artifacts/`, not a transcript.

**Test module names are fixed here, so the record's writes are exact:**
`tests/test_142_us1_boundary_never_started.py`,
`tests/test_142_us2_uncharged_boundary_ladder.py` (T012–T017),
`tests/test_142_us2_append_sites.py` (T018, T018b, T018c),
`tests/test_142_us3_answered_question_record.py` and
`tests/test_142_us4_escalation_elapsed.py`. Copy fixtures into the new module,
or import a module-local helper the way T001 imports `PlantedHost`. Do not add
tests to the existing modules being copied: they are not in any story's writes.

## Verification the operator will run, independent of the gate

Per constitution VIII and D-037 the judge sees the diff and the criteria only, so
runtime evidence must be committed as pasted output. Beyond that:

1. **First, falsify the reproduction that looks obvious** (trap 13). With `bwrap`
   moved aside, run one line against the installed package on the worker host —
   `python -c "from factory.verify.gates import resolve_gate_executor;
   print(type(resolve_gate_executor('<a worktree>')))"`. It must print
   `SubprocessGateExecutor`. That is the proof that removing the binary reproduces
   nothing here: the gates fall back to the host, and the *agent* refuses instead
   (`factory/workgraph/adapter.py:810`), which pages on `max_pre_agent_failures`.
   Restore `bwrap` before anything else.
2. **Drive the reachable arm end to end.** With `bwrap` present, dispatch one story
   with `max_attempts` deliberately below the new dial — 2 against 4. While that
   node's agent is still running (before it reaches VERIFYING, readable from
   `ergane build status <epic>`), move the `uv` binary out of every directory
   toolchain discovery searches; restore it as soon as the node's verification has
   failed once. The agent launched before the move, so it finishes and produces a
   diff, and the boundary then refuses at `factory/verify/gates.py:713`. Read
   `ergane build status <epic> --json`: that attempt's record under
   `nodes.<node>.history` must carry the new reason field, and the ordinary
   allowance must not have moved — the node must still get its two genuine
   attempts afterwards. Read the JSON, not the rendered line and not `ergane build
   attempts`: neither shows the history, and `attempts` shows no gate row at all
   (trap 12). Also read the escalation when it comes: its per-gate line
   (`factory/notify/messages.py:581` — `_gate_line`) must show the new status
   rather than `FAIL`.
   **The dial's other half, checked separately** because a host cannot be held in
   that state for four consecutive attempts: declare the new dial in the target
   repo's `ladder:` block (`ergane.yaml:123` is where this repository's own block
   starts) and load it through the loader the worker uses —
   `python -c "from factory.verify.factory_yaml import load_factory_config;
   print(load_factory_config('ergane.yaml').ladder)"`. The declared value must come
   back, and a value outside `factory/verify/factory_yaml.py:199`'s bounds must be
   refused by name. A dataclass default passes neither check.
3. With `bwrap` and the toolchain both in place, break one gate command instead
   (point it at a binary that does not exist so the command itself exits 127), and
   confirm the node **does** spend
   its rungs and escalates on `max_attempts`. This is the control for trap 2, and
   it is the step that fails if the implementation branched on the exit code.
4. Dispatch a story whose plan mandates a stop-and-ask, answer the question, and
   read `ergane build status <epic> --json`: the node's `history` must hold a
   record for the parked attempt whose reason names the pause and whose verdict
   is `FAIL`. The rendered line will read `attempt 2` — that is the dispatch
   counter, not a rung (trap 12), and the reading that settles it is the ladder's
   own: with `max_attempts` at 2, the node must still get two genuine attempts
   after the answer before it escalates. Then let a second question expire
   unanswered and confirm that one **does** spend a rung — the escalation arrives
   one genuine attempt earlier.
5. Force an escalation with two or more attempts behind it and read the message an
   operator actually receives: each attempt line must state its elapsed time and
   the history must state the span across all of them.

Step 1 is the one to run first and the one to believe: it costs a minute and it
stops an afternoon spent "reproducing" a defect the tree cannot produce that way
(trap 13). Step 2 proves the new exclusion exists on the arm production reaches.
Step 3 is the falsifiable test of the whole spec — the only step that proves the
exclusion did not swallow the failures it was never meant to excuse.

## Refinement Record

```yaml
version: 1
reviewed_revision: 381db1b3ae2b2d32133a7027b43f96b8877c72fb
stories:
  US1:
    tests:
    - path: tests/test_142_us1_boundary_never_started.py
      status: new
      disposition: add
      assertion: The missing-binary and toolchain refusals of BwrapGateExecutor.run each set the never-started field while a SubprocessGateExecutor outcome for a command that ran keeps its default; _to_result turns a never-started outcome into the new GateStatus keeping the refusal text and exit 127 while a command that ran and exited 127 stays FAIL in the same test; gates_passed is False over the new status and every existing status keeps its verdict; the predicate answers never-ran only for a list of never-started results and answers it-ran for FAIL, CONFIG_ERROR, an empty list and a mixed list.
      decision: spec.md FR-001, FR-002, FR-003, FR-004
    - path: tests/test_toolchain_discovery.py
      status: existing
      disposition: preserve
      assertion: A host without uv still refuses before it forks, exit 127, naming the tool.
      decision: spec.md FR-001
    - path: tests/test_gates.py
      status: existing
      disposition: preserve
      assertion: Every existing gate status mapping, tail cap and executor behaviour is unchanged.
      decision: spec.md FR-002, FR-003
    - path: tests/test_101_toolchain_failure_is_annotated.py
      status: existing
      disposition: preserve
      assertion: Install advice is still appended to FAIL and TIMEOUT rows only.
      decision: spec.md FR-002
    - path: tests/test_a_gate_that_writes_does_not_pass.py
      status: existing
      disposition: preserve
      assertion: A gate that succeeded and wrote is still demoted to DIRTIED_WORKTREE.
      decision: spec.md FR-003
    preserved_behavior:
    - gates_passed (factory/verify/models.py:1107) is not edited and refuses every status that is not PASS.
    - SubprocessGateExecutor has no refusal arm and its outcomes are unchanged.
    - A BwrapGateExecutor command that started, including one whose scratch lease was retained, is reported exactly as today.
    checks:
      development:
      - uv run pytest -q tests/test_142_us1_boundary_never_started.py tests/test_toolchain_discovery.py tests/test_gates.py tests/test_101_toolchain_failure_is_annotated.py tests/test_a_gate_that_writes_does_not_pass.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; gate code reaches epics only once a worker is deployed at or past the landing commit, on Bryan''s word.'
    writes:
    - factory/verify/gates.py
    - factory/verify/models.py
    - tests/test_142_us1_boundary_never_started.py
    - specs/142-an-attempt-the-story-never-got-is-not-charged-to-it/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/verify/models.py
      other_spec: 142-an-attempt-the-story-never-got-is-not-charged-to-it
      other_story: US2
      disposition: merge_order
      reason: US2 adds the reason field, its constants and the new dial in the same module and is declared depends_on_merged on US1.
    open_questions: []
  US2:
    tests:
    - path: tests/test_142_us2_uncharged_boundary_ladder.py
      status: new
      disposition: add
      assertion: A record derived from never-started gate results carries the boundary reason with pre_agent False and pre_agent_failures_spent zero; three such records leave _attempts_spent at zero and exhausted_bound None; one boundary, one FAIL, one boundary counts one; consecutive boundary refusals at the limit, with or without pre-agent failures interleaved, ESCALATE with exhausted_bound naming the new dial; its sentence names the dial and the boundary and neither the credential nor max_pre_agent_failures; a manifest declaring the dial carries it and one declaring none reads a default above 3.
      decision: spec.md FR-005, FR-006, FR-007, FR-008
    - path: tests/test_142_us2_append_sites.py
      status: new
      disposition: add
      assertion: A clean re-sync recovery and an operator hand-back whose gates never ran each append a record with the boundary reason and leave the ordinary allowance unmoved; a ladder-loop boundary refusal followed by a genuine FAIL under an allowance of one settles with two records, only the second charged, launch_ordinal 2 and ladder_ordinal 1.
      decision: spec.md FR-013
    - path: tests/test_095_ladder_excludes_pre_agent.py
      status: existing
      disposition: preserve
      assertion: Pre-agent failures are still excluded from the ordinary allowance and still bounded by max_pre_agent_failures.
      decision: spec.md FR-005
    - path: tests/test_095_the_ladder_names_its_bound.py
      status: existing
      disposition: preserve
      assertion: Every existing exhausted_bound sentence is unchanged.
      decision: spec.md FR-008
    - path: tests/test_factory_yaml.py
      status: existing
      disposition: preserve
      assertion: Every existing ladder key, bound and unknown-key refusal is unchanged.
      decision: spec.md FR-007
    - path: tests/test_promotion_rung.py
      status: existing
      disposition: preserve
      assertion: Promotion and debugger cycles are counted by persona exactly as today.
      decision: plan.md trap 19
    - path: tests/test_external_completion.py
      status: existing
      disposition: preserve
      assertion: An operator hand-back is verified and recorded as today.
      decision: spec.md FR-013
    - path: tests/test_rung_resolves_its_own_model.py
      status: existing
      disposition: preserve
      assertion: A clean re-sync recovery keeps the node's own persona and model.
      decision: spec.md FR-013
    - path: tests/test_252_us1_answered_resume_is_not_charged.py
      status: existing
      disposition: preserve
      assertion: Launch and ladder ordinals, and their rendering, are unchanged for every path this story does not touch.
      decision: spec.md FR-013
    - path: tests/test_verify_store.py
      status: existing
      disposition: preserve
      assertion: Stored loop digests and gate rows round-trip unchanged.
      decision: plan.md trap 16
    preserved_behavior:
    - _LOOP_DIGEST_LADDER_FIELDS and DEFAULT_LOOP_DIGEST are unchanged.
    - pre_agent_failures_spent and the pre-agent escalation sentence are unchanged.
    - The status page's _LADDER_DIALS are unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_142_us2_uncharged_boundary_ladder.py tests/test_142_us2_append_sites.py tests/test_095_ladder_excludes_pre_agent.py tests/test_095_the_ladder_names_its_bound.py tests/test_factory_yaml.py tests/test_promotion_rung.py tests/test_external_completion.py tests/test_rung_resolves_its_own_model.py tests/test_252_us1_answered_resume_is_not_charged.py tests/test_verify_store.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; workflow and ladder code reach epics only once a worker is deployed at or past the landing commit, on Bryan''s word.'
    writes:
    - factory/verify/models.py
    - factory/verify/factory_yaml.py
    - factory/verify/ladder.py
    - factory/workgraph/workflow.py
    - tests/test_142_us2_uncharged_boundary_ladder.py
    - tests/test_142_us2_append_sites.py
    - specs/142-an-attempt-the-story-never-got-is-not-charged-to-it/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/workgraph/workflow.py
      other_spec: 142-an-attempt-the-story-never-got-is-not-charged-to-it
      other_story: US3
      disposition: merge_order
      reason: US3 appends the answered-question record in the same module and is declared depends_on_merged on US2.
    open_questions: []
  US3:
    tests:
    - path: tests/test_142_us3_answered_question_record.py
      status: new
      disposition: add
      assertion: An answered question appends a FAIL record naming the pause, leaves _attempts_spent and ladder_ordinal where they were, and an expired question in the same test still appends its charged FAIL.
      decision: spec.md FR-009, FR-010
    - path: tests/test_answered_question_unparks_the_node.py
      status: existing
      disposition: preserve
      assertion: An answer still un-parks the node and carries the exchange into the next prompt.
      decision: spec.md FR-009
    - path: tests/test_operator_question.py
      status: existing
      disposition: preserve
      assertion: Question classification and parking are unchanged.
      decision: spec.md FR-009
    - path: tests/test_252_us1_answered_resume_is_not_charged.py
      status: existing
      disposition: preserve
      assertion: The answered resume still reads ladder_ordinal 2, and an expired question still spends a FAIL.
      decision: spec.md FR-009, FR-010
    preserved_behavior:
    - record.attempt still increments after an answer, and the evidence store's upsert key is unchanged.
    - The expiry branch's charged FAIL and its ladder_ordinal increment are unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_142_us3_answered_question_record.py tests/test_answered_question_unparks_the_node.py tests/test_operator_question.py tests/test_252_us1_answered_resume_is_not_charged.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; workflow code reaches epics only once a worker is deployed at or past the landing commit, on Bryan''s word.'
    writes:
    - factory/workgraph/workflow.py
    - tests/test_142_us3_answered_question_record.py
    - specs/142-an-attempt-the-story-never-got-is-not-charged-to-it/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US4:
    tests:
    - path: tests/test_142_us4_escalation_elapsed.py
      status: new
      disposition: add
      assertion: Each attempt line states the difference of its stored timestamps exactly; a history of more than one attempt adds one span line; an unparseable timestamp omits that attempt's clause without raising while a parseable sibling in the same test states its elapsed time.
      decision: spec.md FR-011, FR-012
    - path: tests/test_notify.py
      status: existing
      disposition: preserve
      assertion: Every other line of the escalation message renders as today.
      decision: spec.md FR-011
    preserved_behavior:
    - A single-attempt history gains no span line.
    checks:
      development:
      - uv run pytest -q tests/test_142_us4_escalation_elapsed.py tests/test_notify.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the renderer reaches pages only once a worker is deployed at or past the landing commit, on Bryan''s word.'
    writes:
    - factory/notify/messages.py
    - tests/test_142_us4_escalation_elapsed.py
    - specs/142-an-attempt-the-story-never-got-is-not-charged-to-it/artifacts/us4-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
