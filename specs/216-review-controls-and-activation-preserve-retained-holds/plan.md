# Implementation Plan: Review controls and final activation

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 194-US5 | Operator controls and new-policy activation preserve the hold |

Required landed packages:

- [194: Pending review in all factory callers](../194-independent-review-stays-pending-until-it-actually-approves/spec.md).
- [196: Recovery integration and activation](../196-delegated-recovery-stops-at-its-authority-and-reports-the-outcome/spec.md).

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
| US1 | Existing build/attestation CLI nouns, shared query/report types, `factory/verify/factory_yaml.py` and `factory/verify/models.py` for policy configuration, new-dispatch payload creation in build and roadmap callers, final activation/reply integration in the interpreter; `docs/cli/build.md` and new `docs/pending-review.md` | `tests/test_216_us1_review_controls.py`; `artifacts/us5-controls.md` |

## US1: configuration, status, replies and activation

Add optional `review` configuration to the common v2 manifest, using the parser
introduced/updated before this epic's declared prerequisites. Closed fields:

- `unavailable_attention_after_s`: positive integer seconds, default 900,
  excluding booleans. Resolve once into each new review-policy snapshot.
- `gate_evidence_max_age_s`: map from declared gate names to positive integer
  seconds; default empty. Empty introduces no age-only expiry. An omitted gate
  has no added age limit; relevant input changes still invalidate reuse.

Unknown keys/gates and invalid numeric types refuse. This config cannot disable
required review, authorize a route fallback or change the five-minute startup
and ten-minute uncertainty policies. Configuration changes govern new snapshots;
they do not silently rewrite a paused review's recorded policy or original clock.

Expose pending state, current binding, last failure, remaining/expired quiet
window, delivery/fence state and canonical hold decision in existing build status
text/JSON and attestation readback where relevant. No second decision inbox.
Use 196's exact reply channel/service for resume, validating offered action and
current generation. Ordinary resume_epic is not a review decision.

D40 uses162-US10's current continuation binding. After fresh batch approval,
rebind a preserved review to the new mandate/run only through 196's guarded hold
rebind protocol. Keep the logical hold, candidate and old invocation lineage;
invalidate stale reply tokens without inventing a human answer or resetting a
quiet window. A still-pending pause remains paused. A current explicit
`resume_review` reply then creates its new window after input/fence checks.
Cover an interrupted rebind, a closed old epic, `keep_held`, lost acknowledgement
and an old late PASS. No new builder or extra coding/recovery allowance results.

After 209-US1–194-US4 and the 196 hold integration are qualified, new dispatches through
both direct build and roadmap explicitly capture required-review policy version1
for work where independent review is required. Do not leave the new release's
normal gateway path on unavailable-as-PASS merely because an optional manifest
block is absent. Historical payload absence retains historical behavior.

Keep 195's strict scoring activation coupled to this policy capability. Reject
incompatible worker/policy combinations before effect; never silently downgrade.
Version workflow branches/commands with existing Temporal patch conventions and
retain old/new serialization/replay fixtures. Deliberately preserve old
subscription unavailable-as-FAIL and historical gateway composition in old-policy
tests while requiring pending behavior in all new-policy tests.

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
194-US3 45–60 KiB, 194-US4 20–35 KiB, US1 30–45 KiB. 194-US3 is the sizing risk: reassess its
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

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.
