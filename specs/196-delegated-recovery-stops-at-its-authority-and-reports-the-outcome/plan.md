# Implementation Plan: Recovery integration and activation

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US7 | 196-US7 | Integrated recovery obeys the same policy through restart and release |

Required landed packages:

- [214: Guidance grants and factual answers](../214-guidance-and-factual-answers-use-current-evidence/spec.md).
- [215: Preserved Operator-agent recovery](../215-operator-agent-recovery-preserves-native-owner-fences/spec.md).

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
| US7 | New `factory/activities/recovery_activities.py`;162 host workflow/admission/continuation integration; worker registration and status/docs | `tests/test_196_us7_integration.py`; actual joined workflows, replay and cross-feature races |

## US7: integration, replay and activation

Register actual consumers for factory recovery, Operator agent recovery,192
memory pause,193 uncertainty attention and 214-US2 factual questions. Register a typed review interface;
194 later supplies its real candidate/score consumer. Connect162 host watch
changed assessments to bounded policy/proposal activities, not model decisions
inside workflow code. Register 213-US1's concrete interpretation activity, heartbeat/timeouts and actual worker
pollers before enabling the policy.

Shared host authority serializes recovery with stop/admission/amendment/resume.
Immediately before any effect, recheck current mandate generation, owned
execution and all independent holds. D29 permits recovery only for admitted
stories while draining; D28 stop revokes it. D40 same-batch continuation preserves
counts and grant identities and rebinds held work explicitly.

Test cross-feature traces: memory pause plus provider recovery; exhausted cause
plus batch fresh approval; pending review plus deadline drain; stop racing a
replacement start; duplicate reply after successful external effect; changed
candidate plus late review PASS. A fake review consumer tests the196 boundary
without implementing194 or asserting a future real judge ran.

Legacy workflow payloads/rows keep prior behavior. New policy version fields
route histories explicitly; replay controls cover both. Disable new automatic
actions on rollback while serving existing holds with compatible code and
retaining work/history. Do not reinstall old workers over incompatible histories
or erase pending decisions to make rollback look complete.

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
210-US1 40–55KiB, 215-US1 30–45KiB, 214-US1 30–45KiB, 211-US1 30–45KiB, US7 35–50KiB.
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
