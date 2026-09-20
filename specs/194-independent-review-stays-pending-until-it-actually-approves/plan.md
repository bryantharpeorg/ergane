# Implementation Plan: Pending review in all factory callers

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US3 | 194-US3 | A normal attempt waits for review without rebuilding or blocking unrelated work |
| US4 | 194-US4 | External completion and landing recovery obey the same review lifecycle |

Required landed packages:

- [214: Guidance grants and factual answers](../214-guidance-and-factual-answers-use-current-evidence/spec.md).
- [209: Review candidate and delivery foundations](../209-review-candidates-and-transports-have-exact-identity/spec.md).
- [195: Actual builder and scorer readiness](../195-a-launch-proves-its-runtime-policy-and-capabilities/spec.md).

The dependencies above replace the former whole-feature sequence. Do not
restore that sequence from old research notes. Check actual task paths for
shared writers; a file conflict cannot be removed by omitting its declaration.
The [concurrency review](../../docs/operator-release-2026-09-19/concurrency-review.md)
names the retained integration ordering and producer/consumer boundaries.

## Source and architecture: Design and standards

Preserve the binary historical verification store. Add a review lifecycle which
can remain pending before producing a final VerificationResult. Do not encode
pending as PASS with a flag or as FAIL fed into the builder ladder. Keep one
deterministic workflow owner and actual independent judge semantics.

Use existing approved Python, SQLite, HTTP and Temporal dependencies, existing
scorer adapters and worktree/attestation evidence. No new provider, service,
package or arbitrary recovery runner. Tests precede implementation. Required
gates, independent verification, merge-group checks, salvage and attribution
remain unchanged.

This epic follows 195's readiness/caller changes and 196's shared hold/decision
core. The proposed [hold interface](../196-delegated-recovery-stops-at-its-authority-and-reports-the-outcome/contracts/hold-interface.md)
is an explicit implementation dependency, not a claim about today's API.208-US2
owns the registered hold protocol; this epic supplies its review-specific
consumer, with no reverse implementation dependency.

## Source and architecture: Checked sources and exact ownership

| Story | Reuse and owned writes | Tests and retained proof |
| --- | --- | --- |
| US3 | `_verify`, `_judge`, `_score`, `_run_node`, scheduler/reaper in `factory/workgraph/workflow.py`; `NodeState`/node status in `factory/workgraph/models.py`; `RunJudgeInput` and supporting evidence activities in `factory/activities/verify_activities.py`;216-US1 owns any new worker registration | `tests/test_194_us3_pending_workflow.py`; `artifacts/us3-workflow.md` |
| US4 | `_apply_external_completion_if_present`, `_recovery_attempt` and `_run_recovery` in `factory/workgraph/workflow.py`; preserve existing owner/key brackets, provenance and landing counters | `tests/test_194_us4_other_callers.py`; `artifacts/us4-callers.md` |

## US3: normal workflow and one retry owner

For explicit new-policy executions, keep review continuation inside the owning
EpicWorkflow, with a retained binding and deterministic state. _verify may await
this continuation, but cannot return a binary result during an outage. Before
the existing history append, ladder or landing receives a result, eligibility
requires all normal deterministic/output checks plus actual matching PASS when
independent review is required.

Do not buy review when a deterministic/output failure is already definitive.
For healthy code and a temporary prerequisite/transport failure, record the first
failure time in workflow time and a quiet-window generation. D25's default is
900 seconds. Repeated failures, delivery ids, provider recovery and host/client
restart do not reset it. Key/owner/readiness waiting relevant to a failed review
counts in the window; never report a provider call when none happened.

The workflow alone schedules transport retries with deterministic backoff of
5, 15, 30, then at most one retry per 60 seconds, clamped to the remaining quiet
window. Per-call timeout is the lesser of the configured route timeout and
remaining window; no call starts without time/authority/capacity. Treat known
nontransient configuration or unsupported-role failures as needing attention,
not as a fifteen-minute loop over a fact retries cannot fix. Semantic re-asks
remain separately bounded; they cannot extend an already-open outage window.

At the attention boundary, stop scheduling new calls and establish one
`review-paused-v1` hold through 196's canonical decision interface, referencing
the exact binding/generation. Notification failure does not resume review or kill
work. Reconnect/provider recovery alone cannot release it. A valid operator
resume reply creates a recorded new quiet-window generation after current
authority, evidence and old-execution reconciliation; old replies never do.

A deadline limits new calls; cancellation and owner cleanup may still be in
progress. Keep that uncertainty visible and retain the fence. A matching result
from an already-authorized invocation must be reconciled exactly once against
current binding and authority. It is not permission to launch another scorer.
Invalidated or revoked authority cannot trigger new landing/action from a late
result; retain the observation for the current owner to reconcile.

### Capacity and completed producer brackets

Today's scheduler caps `len(in_flight)` and waits for tasks to finish. A coroutine
merely awaiting review would otherwise occupy capacity forever. Add the pending
review state outside _UNREACHABLE; preserve the owning continuation/task so the
same node cannot be dispatched as a fresh builder. Count actual executing work,
not a parked review wait, against the existing concurrency limits.

Wake the scheduler on the transition into/out of review waiting as well as task
completion. When all nodes wait, await a durable timer/reply/state change instead
of busy polling or declaring the epic complete. Reacquire the normal execution
and subscription-owner capacity before another scorer starts. Use deterministic
admission order; do not bypass limits by reclassifying an active call as waiting.

Close completed producer key/usage brackets before a potentially indefinite
review hold, exactly once, after proving the producer stopped and capturing its
usage. The current outer finally paths may otherwise retain a builder key until
review returns. Preserve owner fences and avoid premature release if execution
is uncertain; do not reissue a builder key when only review resumes. Each scorer
delivery keeps its own normal attributed lease/cleanup lifecycle.

Prove with the actual interpreter at capacity one: a review waits, an independent
node runs, pending descendants do not, and later scoring reacquires capacity.
Also exercise all-nodes-waiting, restart, cancellation and simultaneous readiness.
This is an extension of the existing scheduler, not a new external scheduler.

## US4: all verification callers

Route external completion and landing recovery through the same review owner
with a typed continuation discriminator. Preserve external human provenance;
the act of resuming its review is not another external completion or builder
attempt. A review outage must not trigger _apply_external_completion_if_present's
old binary acceptance/kill outcome.

For _recovery_attempt, preserve the already-executed recovery's count, candidate,
routing and key/owner cleanup. Do not return None solely for review unavailability:
that would spend a new landing recovery or escalate the wrong cause. Resume its
review before normal result/history and re-enqueue logic. Rerun gates only when
the accepted freshness rule requires it.

Cancellation/revocation fences new calls and retains useful work. D28's explicit
batch stop invokes this boundary and safely stops any owned scorer; do not let
a late PASS or old resume reply create new landing under the revoked mandate.
D29's optional deadline only closes story admission: already-admitted stories
retain review authority and the D26 reply requirement. Test explicit stop versus
deadline drain across normal, external-completion and recovery callers, including
restart and deadline races. An explicit stop during drain takes precedence.
The existing kill/cancel path still closes its brackets and preserves output.
162 owns admission/mandate state; this consumer takes the exact versioned
authority snapshot and does not create a second batch scheduler.

## Preserved checks: Test disposition and traps

1. **A third enum label does not fix a binary consumer.** Preserve old store rows;
   intercept pending before all three callers update ladder/landing history.
2. **No actual PASS means no independent approval.** Keep strict parser,
   counterexamples and standing code findings; do not hide them as transport.
3. **Nested retries multiply physical calls.** Single HTTP delivery and one
   Temporal activity attempt under one durable owner; count actual calls.
4. **Timeout is not a process fence.** Preserve scorer cleanup and owner locks;
   no replacement until stopped or reconciled.
5. **A sha alone does not preserve work.** Retain reachable bytes/ref and useful
   untracked output; snapshot failure holds without deleting the worktree.
6. **A fresh row can carry stale evidence.** Compare real candidate/input
   fingerprints and artifact identity, not timestamps or branch names.
7. **A timeout may hide an earlier assertion failure.** Preserve both; known
   deterministic failure is never converted to reviewer unavailability.
8. **A parked coroutine can hold capacity and keys.** Exercise actual scheduler,
   producer teardown and all-waiting wake behavior; a helper-only test misses it.
9. **Historical question expiry is not this hold.** 196's versioned hold cannot
   use old eight-hour question expiry or escalation expiry-to-kill.
10. **The same local id can exist on another target.** Match target, workflow/run,
    candidate and generation before applying result or reply.
11. **Provider recovery is not operator permission.** D26 keeps retries paused
    after the attention boundary until an explicit matching reply.
12. **Rollback can reopen an unsafe composer.** Preserve pending eligibility and
    do not replay new-policy histories on incompatible old code.
13. **Reference-flow tests do not run EpicWorkflow.** Add actual interpreter,
    scoring activity, notification/hold and CLI tests with external effects faked.
14. **Cross-epic edits need order.** 195 and 196 land first; preserve their scorer
    receipts, decisions and authority fences when this interpreter change lands.

Preserve tests/test_codex_judge.py and the actual subscription scorer cancellation
case. Separate new-policy assertions from historical behavior in
tests/test_subscription_judge_workflow.py and tests/test_judge.py. Keep
tests/test_verification_flow.py as historical/reference evidence, not the only
proof of new workflow eligibility. New scenario tests use story-owned modules.

## Preserved checks: Size, rollout and release evidence

Estimated implementation plus compact proof: 209-US1 30–45 KiB, 209-US2 20–35 KiB,
US3 45–60 KiB, US4 20–35 KiB, 216-US1 30–45 KiB. US3 is the sizing risk: reassess its
scheduler/cleanup proof against the resolved bound and split before dispatch if
necessary. Do not compress tests or omit caller evidence to fit.

Run focused snapshot/store, transport, interpreter/capacity and CLI/replay suites;
then all declared handoff gates, independent verification and merge-group checks.
Capture exact commands, source revision, observed call counts/clock transitions
and negative controls in compact story artifacts. No real provider, Telegram,
live store or deployment is part of fixture validation.

Deploy additive storage/library support first. Drain/restart workers through the
separate authorized release process before activating new dispatch policy. Keep
new-policy work on compatible workers through completion. Rollback stops new
activation/admission and retains holds/candidates; it does not reinterpret pending
as PASS or silently resume retries. Old rows/histories remain immutable.

Implementation readiness uses the reconciled162 batch and196 hold contracts
and the final cross-spec ownership/sizing review. Recheck their actually landed
APIs before dispatch.199's combined runtime/client trial follows implementation;
a ready planning package does not claim that future qualification has run.

## Shared worker registration ownership

These caller stories extend already registered verifier activities and their
versioned payloads. They do not edit factory/worker.py. Any additional evidence
activity registration belongs to216-US1, after196's final host/worker wiring.
This permits pending-review caller work alongside final recovery integration;
strict new-dispatch activation still waits for both in216.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.
