# Implementation Plan: Preserved Operator-agent recovery

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 196-US4 | Operator-agent recovery uses the actual native owner |

Required landed packages:

- [197: Provider switching and outage continuity](../197-an-operator-session-survives-a-subscription-outage-without-paid-fallback/spec.md).
- [208: Recovery policy and shared holds](../208-recovery-policy-and-shared-holds-preserve-authority/spec.md).

The dependencies above replace the former whole-feature sequence. Do not
restore that sequence from old research notes. Check actual task paths for
shared writers; a file conflict cannot be removed by omitting its declaration.
The [concurrency review](../../docs/operator-release-2026-09-19/concurrency-review.md)
names the retained integration ordering and producer/consumer boundaries.

## Source and architecture: Checked source and story ownership

The current ladder in `factory/verify/ladder.py` uses `next_action`,
`grant_produces_work`, `offered_choices` and `_attempts_spent`; operator RETRY
resolutions are human grant provenance. `EpicWorkflow._refuse_unoffered` in
`factory/workgraph/workflow.py` refuses unsupported choices.
`_close_out` salvages then removes/archives work for terminal paths. Recovery
must not call that destructive terminal path merely to pause a retained attempt.

`EscalationWorkflow.run` in `factory/escalation/workflow.py` currently settles
an undelivered decision immediately and expires delivered decisions after their
timer. `insert_escalation`, `resolve_escalation`, `expire_escalation` and
`_transition` in `factory/verify/store.py` provide guarded settlement;
`send_escalation` / `settle_escalation` in
`factory/activities/notify_activities.py` and `CallbackBridge` in
`factory/notify/service.py` own delivery/reply paths. Reuse these boundaries,
not an invented `factory/escalation/store.py`.

| Story | Owned writes | Proof boundary |
| --- | --- | --- |
| US1 | New `factory/operator/recovery.py`;192 `session_owner.py` integration through current control API | `tests/test_215_us1_operator_recovery.py`; actual native-owner stub processes, children and197 transitions |

## US1: Operator agent recovery

Use192's `inspect`, `stop_owned` and `resume_owned` with exact session/work/
execution generation and162 effect id.193 evidence supplies a qualified incident,
not permission to control an unrelated native TUI. D43 detached authorized work
has the same owner/control path as attached work.

Preserve managed visible history, current brief/source pointers, planning
workspaces and child-task artifacts before replacing the owned native execution.
Parent pause/stop propagates to child tasks. Safe stop means all owned execution
capable of effects is fenced; a child surviving teardown is explicit uncertainty,
not a successful restart. Reuse197's provider transition fence if a change is
already in progress; do not run two competing replacement transactions.

Retain192 memory pause and every other held reason, existing native-provider
selection and authority; recovery alone does not authorize a provider switch.
197 may independently choose a qualified fallback under its accepted policy.
Both use the same owner/effect journal and cannot clear each other's holds.
Record failed remedy and blocked-step outcome using 208-US1, with current context
restored on actual resumed invocation. A successful CLI launch is not proof
the original blocked step passed.

## Preserved checks: Traps, checks and size

- **Recovery count becomes coding budget**: distinct physical invocation,
  charged attempt and per-cause action history.
- **Startup failure versus lost acknowledgement**: only proved non-execution
  avoids a failure charge and permits another start; unknown never duplicates.
- **Restart success becomes reset**: require the original blocked-step predicate.
- **New cause by renaming**: cause evidence, not exception/model wording.
- **Hold implemented as old PAUSE_EPIC/EXPIRED**: versioned consumer policies
  preserve only affected work; old histories retain their own outcomes.
- **Fake operator RETRY**: typed delegated grant and source provenance.
- **Partial preservation reported complete**: actual tracked/untracked/artifact
  evidence, no cleanup until preservation/fencing is established.
- **A reply overrides changed authority**: consumer checks current state after
  settlement, including stop, fresh batch approval and other holds.
- **Timeout hides a behavioral failure**: retain earlier failed assertions and
  current evidence; do not grant an infrastructure-only diagnosis from TIMEOUT.
- **The channel executes the action**: bridges settle data; owners perform
  authorized effects and later report observed outcomes.

Test first, run each unique196 suite plus affected existing ladder, worktree,
escalation, callback, native-owner and workflow tests; finish full declared
handoff gates and independent verification. Evidence artifacts are compact
commands/results with candidate and fixture identities. Later199 runtime/
pilot proof remains mandatory; no live escalation is answered by these tests.

Estimated implementation+tests/evidence: 208-US1 30–45KiB, 208-US2 35–50KiB,
210-US1 40–55KiB, US1 30–45KiB, 214-US1 30–45KiB, 211-US1 30–45KiB, 196-US7 35–50KiB.
Review actual diffs against the configured bound and split by caller where
needed; never drop preservation/replay controls to fit.

This prospective plan does not itself edit active standards, alter services,
dispatch work, answer a current decision, change credentials or authorize
publication. Actual factory implementation/activation follows the release plan.

213-US1 implementation plus compact proof is estimated at30–45KiB; it owns the
interpretation transport wrapper so 214-US1 remains a separate coding-grant slice.
These are sizing estimates, not measured future diffs.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.
