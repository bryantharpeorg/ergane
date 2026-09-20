# Implementation Plan: Live progress consumers

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US5 | 193-US5 | Both agent roles expose actionable evidence through real consumers |

Required landed packages:

- [192: Native bindings, memory pause and delegation](../192-one-launch-restores-the-operators-working-context/spec.md).
- [207: Progress rules and uncertainty clock](../207-progress-evidence-distinguishes-loops-from-legitimate-waits/spec.md).
- [210: Preserved factory-agent recovery](../210-factory-recovery-preserves-the-original-coding-contract/spec.md).
- [206: Native owner and terminal results](../206-native-session-ownership-consumes-terminal-results-once/spec.md).

The dependencies above replace the former whole-feature sequence. Do not
restore that sequence from old research notes. Check actual task paths for
shared writers; a file conflict cannot be removed by omitting its declaration.
The [concurrency review](../../docs/operator-release-2026-09-19/concurrency-review.md)
names the retained integration ordering and producer/consumer boundaries.

## Source and architecture: Architecture and checked ownership

The detector is deterministic, versioned and observational. It consumes124's
bounded metadata and registered operation receipts, emits changed assessments,
and delegates all recovery authority to196. Use approved stdlib/Temporal
dependencies. No new model, service or interpreter is needed for each tick.

The existing `SharedAttemptPolicy._monitor` in
`factory/workgraph/adapter.py` already creates one process wait future,
shields it across heartbeat waits and returns after process completion.
Preserve that behavior. The audit's repeated inner log reads are a different
caller; new detector and recovery integration must address their actual owner.
`CodexEventDecoder` in `factory/workgraph/codex_events.py` is schema knowledge,
not a new portable control handle or bounded live reader.

| Story | Owned implementation writes | Integration/proof |
| --- | --- | --- |
| US5 | New `factory/activities/progress_activities.py`;162 watch/host workflow, worker registration, actual workflow/adapter observation consumers,192 owner callback wiring and shared status/LAN projection | `tests/test_193_us5_consumers.py`; actual fake-provider/process workflow/caller tests and installed status reads |

## US5: actual runtime and operator consumers

Add one bounded activity to collect/project new source facts and return typed
assessments; all I/O remains outside workflows.162's host watch persists the
changed assessment and timer state, scheduling deterministic attention at the
due time. Register activity/heartbeat policy through the existing worker.
No unchanged tick calls a model or resends a notification.

Connect the factory attempt lifecycle and192's owned operator agent lifecycle to the
same observation schema. Their control capabilities remain distinct. Register
source identity before capture; drain/cancel observers on completion, preserving
terminal facts. Shared observer failure is reported and contained, never allowed
to suppress heartbeat, kill a running agent or consume a builder rung.

Expose a bounded projection through existing batch/status and ordinary LAN
read models: role, operation, current state, evidence age/gaps, applicable due
time, last transition and resolution. No new dashboard framework, polling
interpreter or second decision store.196 receives a typed assessment/reference,
not arbitrary shell text, model-generated code or blanket permission.

Negative integration cases must drive actual owner→capture→watch→assessment
paths for both supported clients/roles using fake native providers and owned
processes. A separate later real-client matrix proves supported versions. Until
qualified, show missing capability and retain inconclusive status rather than
claiming recovery success. Replay old histories without new commands; new
histories carry optional versioned progress policy/fields and remain served by
compatible workers during rollback.

## Preserved checks: Traps, validation and size

- **Outer versus inner operation**: the existing outer wait is already correct;
  actual internal-loop coverage needs supported evidence and196 recovery.
- **Activity is progress**: no heartbeat/log growth/reset shortcut.
- **Observation is authority**: detector output cannot answer decisions or start
  remedies. A memory/model/event payload cannot widen it.
- **Terminal result loses failure**: preserve earlier assertions alongside
  TIMEOUT/cancel; a later event cannot turn a failed result into success.
- **Threshold hides a missing client**: unavailable metadata remains a visible
  capability gap, not a passing negative test.
- **Different error text earns two more restarts**: reason wording is not cause
  identity; preserve196's per-step histories.
- **Uncertainty timer resets on reconnect**: persist the original interval and
  effective common policy with explicit evidence for any resolving transition.
- **Ambient host tests**: compare owned before/after identities, never global
  temporary-directory counts or unrelated running processes.

Test-first focused checks use the owning193 module and affected124/162/192
caller tests; all stories run complete declared gates and independent handoff.
Artifacts record exact candidate, fixture/command, positive and negative results.
No provider request or production interruption is needed for deterministic tests.

Implementation+proof estimate: 206-US2 25–40KiB; 207-US1 25–40KiB; 207-US2 30–45KiB;
207-US3 25–40KiB; US5 35–50KiB. Recheck actual diff bounds and split by owning
consumer if integration grows; do not remove negative controls to fit.

Rollout: parser/worker/qualified source support first, then opt in new sessions.
Rollback disables new assessments while preserving incident/timer evidence and
current holds; it cannot revive stopped work or reset196. No destructive store
migration, service restart or runtime enablement occurs in this planning task.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.
