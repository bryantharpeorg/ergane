# Implementation Plan: Review candidate and delivery foundations

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 194-US1 | Pending review retains the exact candidate and its evidence |
| US2 | 194-US2 | One transport delivery cannot multiply into hidden retries |

Required landed packages:

- [201: Runtime and readiness foundations](../201-runtime-bindings-and-readiness-evidence-are-reusable/spec.md).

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
| US1 | New `factory/verify/review.py`, `factory/verify/review_snapshot.py`; additive tables/access in `factory/verify/store.py`; reuse `PreparedWorktree`, `diff`, `salvage` in `factory/workgraph/worktree.py`, existing artifact identities and launch journal | `tests/test_209_us1_review_binding.py`; `artifacts/us1-binding.md` under this spec |
| US2 | `run_judge`, `_complete`, `parse_verdict` in `factory/verify/judge.py`; `complete`/`_invoke_cli` in `factory/verify/codex_judge.py`; preserve legacy signatures/defaults with explicit new-policy options | `tests/test_209_us2_single_delivery.py`; `artifacts/us2-deliveries.md` |

## US1: immutable binding, reachable candidate and additive state

Define a versioned ReviewBinding with canonical target, workflow/run, node,
implementation attempt, continuation kind (normal/external/landing recovery),
review id/generation, base ref and retained candidate ref/tree identity; criteria
fingerprint; exact gate result/artifact identities; relevant input fingerprints;
verification policy; frozen reviewer backend/runner/route/model/reasoning tuple.
An alias alone does not freeze its later resolution. Link scoring job and actual
delivery records through existing launch identity; retain each invocation.

Capture a reachable candidate tree/ref without changing the worktree, branch tip
or working index. Reuse existing scratch-index/diff and salvage conventions,
including useful untracked output; preserve forbidden-runtime-file protections.
Hold a dedicated reachable ref for the review generation, not only a sha in a
row. Keep supporting gate artifacts and prompt/evaluation references available.
If retention fails, retain the worktree and hold before cleanup; do not manufacture
a successful preservation record. No garbage collection policy is introduced here.

Add review bindings and append-only transition events to the existing verification
store with guarded idempotence. Do not widen or rewrite the existing PASS/FAIL
CHECK constraint. Same transition id and identical content is a no-op; conflicting
identity/content refuses. Keep terminal verification rows as final results,
written once through existing attribution/recording after a definitive outcome.
Read-only access must not initialize absent tables.

Lifecycle states distinguish prepared, reviewing, waiting for temporary recovery,
held for reply, invalidated, approved, code-rejected, review-inconclusive and
cancelled. The exact spelling is closed in the implementation; no transition
from unavailable to approved without matching actual PASS. Temporal owns
continuation; stored state is durable evidence/projection and cannot start work.

Freshness is a per-gate comparison: exact retained candidate, gate command/config,
declared runtime/image and relevant dependency/environment inputs, artifact
references and any declared validity deadline. A missing comparable fingerprint
does not prove unchanged. Re-run affected checks before reuse when inputs changed,
expired or cannot be proved; retain old results as history. Do not rerun unrelated
checks when their validity can be proved. Actual fresh verification must still
meet the normal complete-gate contract.

Capture post-gate candidate bytes for gates permitted to write. If a rerun changes
the candidate, create a new binding generation and invalidate old approval/replies;
do not label newly produced bytes as the old candidate. Preserve criteria-drift
and counterexample evidence. A long pause alone has no implicit expiry (D27).

## US2: one bounded physical delivery

Add an explicit single-delivery mode to the existing judge library. Legacy default
callers keep their existing retry behavior until the new workflow policy is used.
In new mode, gateway `_complete` makes one HTTP attempt; the corresponding
Temporal activity uses maximum_attempts=1. No transparent transport fallback.

Retain the current private subscription scorer and its role/model/tool-isolation
qualification. Bound qualification and exchange by the remaining delivery budget.
Do not claim process cleanup has completed merely because that budget elapsed:
terminate/drain/reap through the existing owner fence; if cleanup is uncertain,
return that fact and prevent a replacement. Preserve WAIT_CANCELLATION_COMPLETED
where it already protects subscription scoring.

Transport failure records no code verdict. Exact parse/scenario/counterexample
rules remain in the existing parser. A concrete RETRY/FAIL with standing findings
is code feedback, not an excuse to keep reviewing the same unchanged code.
Bounded semantic re-asks retain the existing declared limit; their call ordinal
and feedback are distinct from transport delivery retries. When ambiguity is
exhausted, preserve inconclusive review for an operator decision, never invent
approval or a code fix that would only satisfy a broken response.

Record every actual request/evaluation with existing job/invocation/delivery
identity and observed usage. Absence of measured tokens or billing stays unknown.
Use fake transports and controlled subprocesses in tests, preserving legacy tests
and adding separate new-policy controls rather than rewriting all expectations.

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

Estimated implementation plus compact proof: US1 30–45 KiB, US2 20–35 KiB,
194-US3 45–60 KiB, 194-US4 20–35 KiB, 216-US1 30–45 KiB. 194-US3 is the sizing risk: reassess its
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
