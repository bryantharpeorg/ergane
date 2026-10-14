# Plan: Subscription builders run without launch friction

## Reviewed source

Reviewed at `e597fc4b` on `ergane-buildout`. Recheck every anchor by symbol at
the assignment base. The line numbers are hints.

- `factory/workgraph/builder_allowance.py:242` — `reserve_launch` (the only place a slot is spent)
- `factory/workgraph/builder_allowance.py:105` — `_state` (the strict state validator)
- `factory/workgraph/builder_allowance.py:147` — `initialize_allowance` (the policy digest is the token)
- `factory/workgraph/builder_allowance.py:166` — `read_allowance`
- `factory/workgraph/adapter.py:1279` — `_run_attempt` (calls `reserve_launch` just before the spawn)
- `factory/workgraph/models.py:498` — `AttemptContext` (closed field set; one field is added)
- `factory/workgraph/models.py:366` — `NodeRecord` (`launch_ordinal`, `ladder_ordinal` already live here)
- `factory/workgraph/prompt.py:146` — `OperatorAnswer` (question and answer text, no id)
- `factory/workgraph/workflow.py:2419` — `_run_node` (the attempt loop; trap 1)
- `factory/workgraph/workflow.py:740` — `NodeStatus`
- `factory/workgraph/workflow.py:1143` — `epic_status`
- `factory/cli/nouns/build.py:522` — `render_status`
- `tests/test_builder_launch_allowance.py:82` — `test_delivery_retries_questions_and_recovery_spend_the_same_cap` (preserved unedited; trap 4)

`MAX_BYTES` (`factory/workgraph/builder_allowance.py:25`) bounds the state file
at 32 KiB, and resume rows count toward it. The `_run_node` loop:
- sets `record.pending_question_id = question.id` when a node parks on a
  question;
- clears it when the answer arrives;
- stores the exchange as `record.operator_answer`;
- clears that right after the prompt is assembled, before the
  `AttemptContext` is built.

## US1 design

**The context field.** Add one defaulted field to `AttemptContext`:
`resumes_question: str | None = None`. It is the id of the answered question
this launch carries back. It is a payload field, so the default keeps old
histories decoding (`tests/test_temporal_payload_shape.py`).

**The workflow.** In `_run_node`, carry the answered question's id with the
answer:
- add a defaulted `question_id: str = ""` to `OperatorAnswer`, set from the
  `question.id` that was pending when the answer arrived; or
- add a `NodeRecord` field the answer branch sets and the next context
  build consumes.

Either way, keep the answer and its id on the record until a launch that
carries them **starts an agent**. Today `record.operator_answer = None` runs
right after prompt assembly. Move the clearing to after the adapter returns
for a launch that started (trap 1), so that a `_LaunchFailed` pass leaves
both in place for the retry's prompt and context. Pass the id as
`resumes_question` on every launch that carries the answer. The expiry branch never sets it, and neither do launch retries,
recovery launches, nor the recovery path's own `AttemptContext` (trap 2).
The value is pure workflow data, so it replays identically. No
`workflow.patched` is needed because no command changes, only an activity
input's contents.

**The allowance.** Teach `_state` one optional top-level key, `resumes`: a
list of rows `{question_id, invocation_id, session_id, reserved_at}`. It is
absent from every file written before this change, and absence means
empty. Validate the rows as strictly as `launches` rows:
- exact keys;
- non-empty strings, each no longer than 2048;
- no `question_id` with more rows than the policy's `limit`;
- no `(invocation_id, session_id)` repeated across `launches` and `resumes`
  together.

Do not change the policy, its digest or `limit`'s bounds.

In `reserve_launch`, after every existing identity, owner, model, effort and
target check passes:
- **A context with `resumes_question` set:** append a resume row instead of
  a slot. This happens even when the slots are exhausted. It is refused once
  that question already has `limit` rows. Each pre-start retry is a new loop
  pass with a new invocation id (167), so rows are bounded by count, not by
  invocation. Return a distinguishable value, for example `0`, so the caller
  can tell "admitted, uncharged" from slot 1.
- **Every other context:** behaves exactly as today.

The row is written under the same lock, before the spawn, and is never
removed. That is the never-refund rule (trap 3).

**Status.** Add defaulted `launch_ordinal` and `ladder_ordinal` to
`NodeStatus`, filled from the record in `epic_status`. In `render_status`,
print `ladder <n>` beside `attempt <n>` when the two differ, so a node that
asked a question reads, for example, `attempt 4  ladder 3`.

**Tests** in `tests/test_252_us1_answered_resume_is_not_charged.py`:

- **S1, S2 and S4.** Reuse the `bounded` fixture pattern from
  `tests/test_builder_launch_allowance.py`: a real allowance file, the real
  owner lease and `ERGANE_CODEX_OWNER_PATH`. Cover:
  - three charged launches, then an admitted resume;
  - further resumes for the same question admitted up to `limit`, then
    refused;
  - a plain launch refused as exhausted;
  - an old-format file read and rewritten with its digest unchanged;
  - damaged resume rows refused, parametrized.
- **S3.** Use the interpreter harness. Model on
  `tests/test_answered_question_unparks_the_node.py` for the
  answered-question flow, and on
  `test_an_expired_question_still_re_enters_the_ladder_as_a_fail` for the
  expiry. Record every `AttemptContext` the scripted agent activity
  receives, and assert `resumes_question` on each.
- **S5.** `render_status` over the JSON round trip of a status whose
  ordinals differ.

`tests/test_builder_launch_allowance.py`, `tests/test_launch_is_not_an_attempt.py`
and `tests/test_answered_question_unparks_the_node.py` must pass unedited.

**Evidence** in `specs/252-subscription-builders-run-without-launch-friction/artifacts/us1-evidence.md`:
the failing control on your unchanged base (a fourth launch after an answer
is refused as exhausted), then the passing run.

**Writes**:
- `factory/workgraph/builder_allowance.py`
- `factory/workgraph/models.py`
- `factory/workgraph/prompt.py`
- `factory/workgraph/workflow.py`
- `factory/cli/nouns/build.py`
- `tests/test_252_us1_answered_resume_is_not_charged.py`
- `specs/252-subscription-builders-run-without-launch-friction/artifacts/us1-evidence.md`

**Development**: `uv run pytest -q tests/test_252_us1_answered_resume_is_not_charged.py tests/test_builder_launch_allowance.py tests/test_launch_is_not_an_attempt.py tests/test_answered_question_unparks_the_node.py tests/test_temporal_payload_shape.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

One mechanism, the uncharged resume, plus its status reading. Expect about
25 to 35 KB. If it passes 60 KB, stop and ask rather than trimming docstrings
to fit.

## Named traps

1. **The answer is cleared before its launch is known to have started.**
   `_run_node` sets `record.operator_answer = None` right after prompt
   assembly, before the key is issued, the context is built or the adapter
   runs. A launch that fails before the agent starts goes back through the
   loop (`continue` after `_LaunchFailed`), and that pass's prompt has no
   answer. This is the second defect behind 235. The answered question's
   id is also cleared from `pending_question_id` when the node un-parks.
   Keep both until an agent has started. Prove it with a scripted launch
   failure on the answered attempt: assert on the retry's prompt *and* its
   context. A test that checks only the first launch passes against today's
   code.
2. **Only the answer's own launch is uncharged.** D-061 and Principle XI
   bind "three producing attempts… across ordinary retries and recovery".
   - A launch retry after a failed spawn (167's `launch_failures` path) is
     charged, *unless* it re-carries an answer. A retry that re-carries an
     answer keeps `resumes_question`, so the allowance records it uncharged
     under the same question, up to `limit` rows. Otherwise an answered
     launch that fails to spawn on an exhausted allowance would strand the
     answer again, which is 235's failure one level down.
   - Recovery and debugger launches are charged.
   - The attempt after an *expired* question is a new attempt that already
     spent a ladder FAIL, and is charged.

   Set `resumes_question` on the answer's own launch, and on its retries
   and redeliveries, never on any other.
3. **Never refund, never reset.** The module's own contract says a
   reservation is durable before the child launches and is never refunded
   after an uncertain outcome. A resume row follows the same rule. Do not
   delete it if the launch fails, and do not let a damaged file read as
   empty.
4. **The existing "question-restart" assertion stays true.**
   `test_delivery_retries_questions_and_recovery_spend_the_same_cap` reserves
   a fourth launch with a new session and **no** answered question, and
   expects "exhausted". That is the expired-question case, and it must still
   refuse. Do not edit or rename that test. Add the answered case beside it
   in the new file.
5. **The policy digest is the token.** Adding `resumes` to the *state*, not
   the *policy*, keeps every armed token valid. Any change to the policy's
   keys changes the digest and strands every allowance in flight.
6. **An old worker reading a new file fails closed.** Today's `_state`
   refuses unknown top-level keys, so a worker deployed before this change
   refuses an allowance that has a resume row. That is the safe direction.
   It means the change reaches the floor only through a between-epics
   redeploy (`ergane worker deploy`), never under a live epic.
7. **Do not touch the other two problems.** No owner provider, no
   `set_builder_owner_provider` call, no pool, no change to the limit's
   1-to-3 bound and no poll interval. Those are the Deferred section's, and
   they wait on a constitution amendment.
8. **The judge sees only the diff.** Paste the failing control from your
   base, then the passing run, into the evidence file.

## Refinement Record

```yaml
version: 1
reviewed_revision: e597fc4b372086473ea8e28f85debb5d04adc2bd
stories:
  US1:
    tests:
    - path: tests/test_252_us1_answered_resume_is_not_charged.py
      status: new
      disposition: add
      assertion: A launch naming an answered question is admitted uncharged once per question even when slots are exhausted, every other launch is charged as before, old allowance files still read with their digest, malformed resume state is refused, the workflow names the question only on the answer's own launch, and status shows ladder beside attempt.
      decision: spec.md FR-001 to FR-006; docs/decisions.md D-075
    - path: tests/test_builder_launch_allowance.py
      status: existing
      disposition: preserve
      assertion: Exactly three charged launches across processes; retries, recovery and an unanswered question restart spend the same cap; damaged files never reset or authorize.
      decision: spec.md FR-003
    - path: tests/test_launch_is_not_an_attempt.py
      status: existing
      disposition: preserve
      assertion: A launch failure consumes no ladder attempt and stays bounded.
      decision: spec.md FR-003
    - path: tests/test_answered_question_unparks_the_node.py
      status: existing
      disposition: preserve
      assertion: An answered park re-dispatches with the exchange in the prompt; an expired question re-enters the ladder as a FAIL.
      decision: spec.md FR-004
    preserved_behavior:
    - The allowance policy, its digest, its limit bounds and the never-refund rule are unchanged.
    - Retries, recovery and the attempt after an expired question are charged.
    - No owner-provider, pool or poll change.
    checks:
      development:
      - uv run pytest -q tests/test_252_us1_answered_resume_is_not_charged.py tests/test_builder_launch_allowance.py tests/test_launch_is_not_an_attempt.py tests/test_answered_question_unparks_the_node.py tests/test_temporal_payload_shape.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; redeploy the worker between epics, because an older worker fails closed on a file with a resume row'
    writes:
    - factory/workgraph/builder_allowance.py
    - factory/workgraph/models.py
    - factory/workgraph/prompt.py
    - factory/workgraph/workflow.py
    - factory/cli/nouns/build.py
    - tests/test_252_us1_answered_resume_is_not_charged.py
    - specs/252-subscription-builders-run-without-launch-friction/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
