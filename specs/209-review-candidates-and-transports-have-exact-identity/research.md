> Historical source research, retained for checked facts. Story ownership and
> dispatch order are superseded by the current spec/plan/tasks and release allocation.

> Discovery record. The refined [spec](spec.md), [plan](plan.md) and [tasks](tasks.md)
> supersede its earlier open questions and proposed ordering; current release
> status is in [readiness](../../docs/operator-release-2026-09-19/readiness.md).

# Pending independent review — source reconciliation

Checked 2026-09-20 at `7cfa628139718fe79b13624b1f157d01c166c994`.
This is current-source evidence for the194 refinement, not a fresh provider
availability measurement or permission to run a paid review.

The first full trio now applies D25–D29. Its release-level checks still include
162's concrete batch-authority integration, the final 196 hold
core and shared-file/sizing review. The story suggestions below are historical
research; spec.md/plan.md/tasks.md now own the actual story allocation.

## The two current outage outcomes both need reconciliation

`factory/verify/models.py` — `compose_result` normally accepts an absent judge,
an actual PASS, UNAVAILABLE, or certain entirely contradicted findings. It also
accepts `require_judge_pass=True`, which requires an actual judge PASS. Both
paths still return only `OverallVerdict.PASS` or `OverallVerdict.FAIL`.

`factory/workgraph/workflow.py` — `_verify` currently enables strict composition
for the selected subscription scorer when a verdict exists. That fixes its
unavailable-as-PASS issue, but a strict unavailable result is still FAIL. The
normal `_run_node` caller appends that result to builder history and calls
`next_action`; it has no durable “same candidate awaiting reviewer” state.

`factory/verify/store.py` also constrains `verification_results.verdict` to
PASS/FAIL. Adding a third enum member only in a renderer or composer is not a
working pending-review implementation. Keep historical rows intact and add an
explicit prospective review lifecycle, with eligibility checked before any
caller passes work to the builder ladder or landing path.

## Required truth table for the new explicit policy

This table describes accepted release behavior. Exact data names and activation
settings are still to be finalized in the trio. A requirement for independent
review must be explicit; the table does not silently reinterpret old histories.

| Deterministic/output evidence | Independent review evidence | New required-review result |
| --- | --- | --- |
| Failed | Any or absent | Preserve the actual deterministic failure. Do not buy a judge call to discover the known failure. |
| Passed and valid | Actual matching PASS | Eligible only after all existing attribution/criteria/counterexample requirements also pass. |
| Passed and valid | Reviewer unavailable or no required review yet | Pending, ineligible to unlock/land; no builder retry solely for the outage. |
| Passed and valid | Concrete RETRY/FAIL with standing code findings | Preserve the findings and follow normal implementation-rework policy. Do not repeatedly review the unchanged candidate to seek a nicer verdict. |
| Passed and valid | Malformed response or contradiction requiring a semantic re-ask | Use the bounded semantic-review mechanism with its own accounting; never turn the exhausted ambiguity into invented independent approval. |
| Changed/missing/stale binding | Earlier PASS or pending review | Invalidate reuse explicitly; obtain the required current evidence before eligibility. Preserve the earlier record as history. |
| Any | Verdict for another target/candidate/criteria/route | Reject attribution; no approval transfer. |
| Historical row under an old policy | Historical unavailable-as-PASS | Display its stored status and recorded policy honestly; do not rewrite it or label it actual independent approval. |

D27 now settles reuse after a long wait: exact candidate and relevant verification
inputs must be unchanged, and declared validity must not have expired. Elapsed
time alone does not invent a new expiry. Missing input/environment identity cannot
be guessed fresh. Normal merge-queue checks still run.

## All actual workflow consumers need coverage

AST inspection found three callers of `_verify` in the current interpreter:

| Caller | Existing next step | Pending-review requirement |
| --- | --- | --- |
| `_run_node` | Appends `AttemptRecord`, increments ladder accounting and calls `next_action` | Suspend this candidate's review lifecycle before outage becomes an implementation failure/history entry. A resumed review does not relaunch the builder. |
| `_apply_external_completion_if_present` | Records external completion and returns PASSED or KILLED from the binary result | Preserve explicit human provenance, keep required review pending and do not turn unavailability into acceptance or kill. |
| `_recovery_attempt` | Records the recovery attempt and returns a passing result or `None` to landing recovery | Avoid spending another landing/implementation recovery solely because the reviewer is unavailable. Preserve the recovery candidate and its existing authority. |

These callers share `_verify` but differ in cleanup, history and continuation.
Tests must exercise each actual path. `tests/test_verification_flow.py` uses the
test-only reference flow; its useful policy tests are not a substitute for
running `EpicWorkflow` through `tests/test_interpreter.py` and the real scoring
activity seam.

## Existing retry multiplication and cleanup boundaries

The continuation pass also checked actual scheduling/resource boundaries:
the scheduler caps `len(in_flight)` and normally wakes for task completion,
pause or kill. `_drain_in_flight` documents that an operator-question coroutine
keeps its slot while waiting. Pending review therefore needs a separate
nonterminal state, wake transition and capacity accounting; reusing a broad
question park would block unrelated work. The actual interpreter at capacity
one must prove this, including all-waiting behavior and later scorer admission.

Completed builder owner fences are closed around the adapter call, but the
producer key/usage teardown can remain in an outer finally after `_verify`.
Both normal and landing-recovery callers need exactly-once completed-producer
teardown before an indefinite review hold; do not keep an unused key alive or
create another builder lease merely to resume scoring.

The gateway path has an inner HTTP loop in `factory/verify/judge.py` — `_complete`:
three HTTP attempts, each using the configured HTTP timeout and backoff. The
workflow's `_JUDGE` activity options also allow three Temporal attempts with a
15-minute start-to-close timeout each. Semantic re-asks in `_judge` add a
different, intentional outer mechanism.

Thus one logical semantic call can involve up to nine HTTP attempts on the
retryable outage path. The default HTTP timeout of120 seconds is not a global
deadline for the entire job: an HTTP timeout applies to transport operations,
activity retries have their own clocks, and teardown is separate. Do not claim
an18-minute hard maximum from multiplying nominal request timeouts.

The subscription path uses one Temporal activity attempt, a heartbeat and
`WAIT_CANCELLATION_COMPLETED`. Its `factory/verify/codex_judge.py` — `_invoke_cli`
uses a process group and drains/reaps it in cleanup. Local model qualification
and scoring are separate invocations, and cleanup is outside the timed exchange.
An overall review budget must account for qualification, call, cleanup and
uncertain completion without allowing overlapping scorer processes.

The new policy needs one durable transport retry owner. Each delivery must have
a bounded single-call budget, with internal/Temporal retry multiplication
disabled for that policy. Keep semantic re-asks distinct: their response is a
parser/contradiction problem, not an infrastructure outage and not permission to
change the frozen reviewer. D25/D26 settle fifteen minutes of quiet retries, then
pause further retries awaiting the operator's reply with the candidate preserved.
This is an attention/retry boundary; it cannot falsely certify that an in-flight
scorer has already stopped. Reconcile cleanup and late outcomes before resuming.

Current key issuance has its own bounded infrastructure retries. Include that
time in the lifecycle's observed waiting and total policy budget where relevant;
do not report that review started before a scorer was actually called. A failed
key/owner operation cannot become a fake judge verdict.

## Candidate, evidence and scorer identity

Use the existing scoring journal and launch identity, not a parallel attribution
system. `_judge` creates a scoring job and lease; `RunJudgeInput` carries
invocation id, scoring job id, tested revision, criteria, gate results, backend,
route, model, effort and timeout. `factory/verify/judge.py` records evaluations
including unavailable, parse-error and contradiction outcomes.

Freeze a review binding to the actual target, workflow/run, candidate/base,
criteria fingerprint, gate evidence, resolved verification policy and actual
reviewer tuple. An alias alone is not sufficient because its registry definition
can change. New deliveries and semantic re-asks need their own recorded identity
under the same logical candidate review; no overwriting previous evaluations.

The candidate can include useful uncommitted work. Preserve an actual retrievable
snapshot/reference through restart and cleanup; a hash with no retained bytes or
reachable git object is not preservation. A later workspace mutation, branch
advance or changed criteria cannot be silently reviewed under an earlier binding.
Reconcile source changes before reuse and name exactly which evidence must be
recomputed. D27 supplies the accepted freshness rule; the trio must specify the
actual input fingerprints, retained evidence and declared-validity evaluation.

Keep builder and judge routing frozen.197's operator agent/supervisor subscription
failover is not a reviewer fallback.195 can report readiness failures at the
scorer boundary;194 remains the one review retry owner.196 must not independently
start another judge job for the same pending candidate.

## Existing tests to preserve or replace deliberately

| Existing source | Final disposition |
| --- | --- |
| `tests/test_subscription_judge_workflow.py` — `test_native_workflow_scores_without_a_gateway_key` | Preserve private-target restriction, no gateway key, exact scorer attribution and legacy strict-unavailable behavior. Add a new-policy case with pending review and no builder/landing action; do not blanket-change the old-policy expectation. |
| `tests/test_subscription_judge_workflow.py` — `test_epic_kill_reaches_and_reaps_an_in_flight_subscription_scorer` | Preserve actual cancellation, fencing and cleanup. Extend for pending/resume and no overlapping call after uncertain completion. |
| `tests/test_codex_judge.py` | Preserve bounded private tool-isolated scorer, selected model/effort qualification, strict JSONL, unavailable reasons, secret exclusion and usage evidence. |
| `tests/test_judge.py` | Preserve exact per-scenario parsing and concrete rejection behavior. Separate new-policy one-delivery transport tests from the retained legacy retry contract. |
| `tests/test_verification_flow.py` and `tests/reference_flow.py` | Retain historical policy evidence; explicitly label the reference flow's limits. New eligibility claims require actual interpreter cases. |

Additional negative cases: late verdict after invalidation; duplicate resume;
simultaneous resumers; lost reply after scorer submission; timed-out but unfenced
scorer; target/candidate collision; drifted gate configuration; missing retained
candidate; stop while pending; restart with no provider available; actual code
failure mixed with transport failure. None may create a PASS, erase a finding or
spend an implementation retry merely to wait for review.

## Suggested story boundaries, pending final policy choices

1. Add explicit review-policy/binding/state and append-only review evidence with
   a real read surface; preserve existing verification rows and attribution.
2. Add the prospective single-delivery transport contract and bounded retry-owner
   inputs, preserving the current scorer and legacy behavior.
3. Integrate durable same-candidate pending/resume at the actual interpreter,
   including retained snapshot/evidence and each caller above; split normal and
   other caller integration if code plus proof exceeds the resolved diff bound.
4. Complete CLI/status/eligibility, restart/replay and activation/rollback
   qualification, ensuring pending work never becomes landing-eligible on rollback.

Allocate real story ids only with the final trio. Shared writes in the interpreter,
models, stores, activities and build CLI must be ordered against124/162/195/196;
a conceptual dependency does not automatically serialize every epic. Final
batch stop and deadline behavior are settled by D28/D29; membership edits remain
Q06. Q05 is resolved by D25–D27. Exact persistent state/schema, evidence binding and compatibility
activation are now implementation refinement, not questions to offload onto
the operator.
