# Implementation Plan: Progress rules and uncertainty clock

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 193-US2 | Progress evidence stays bounded and honest |
| US2 | 193-US3 | Known loops and failures are recognized with counterexamples |
| US3 | 193-US4 | Quiet uncertainty asks at the shared operation limit |

Required landed packages:

- [204: Event journal and native capture](../204-bounded-native-events-have-one-journal/spec.md).
- [195: Actual builder and scorer readiness](../195-a-launch-proves-its-runtime-policy-and-capabilities/spec.md).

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
| US1 | New `factory/supervision/progress_models.py`, `progress_projection.py`;124 `factory/events/codex.py` and `claude.py` narrow structural operation classification | `tests/test_207_us1_projection.py`; actual124 journal/cursor consumer, unique fixtures |
| US2 | New `factory/supervision/progress_rules.py`; versioned synthetic incident corpus | `tests/test_207_us2_detection.py`, `tests/fixtures/operator_progress/rules/` |
| US3 | New `factory/supervision/uncertainty.py`; common manifest parser/types;195 readiness check/receipt projection | `tests/test_207_us3_uncertainty.py`; parser and Temporal clock consumer |

## US1: projection contract

`ProgressObservation` binds the same target/role/work/invocation/operation
identity, source incarnation/sequence, source timestamp/clock domain and
capability version. Typed facts are:
`alive`, `activity`, `progress_candidate`, `wait`, `terminal`, `gap`.
A relevant progress candidate names what changed and the trusted source; it
does not declare196's blocked-step predicate satisfied.

A named wait identifies kind, awaited object/generation, owning source,
deadline if actually known, and next observable transition. Legitimate waits
include required decision, dependency, live gate/CI and declared provider
backoff. A model saying 'waiting' without an owning reference is unverified
evidence and cannot extend a deadline. A work-product change counts only as
a relevant candidate with revision; uncommitted useful work can matter without
requiring a commit per task.

Consume124's event read contract with maximum256 events/256KiB per tick.
Retain at most128 active operation entries per work generation,128 recent
structural observations per active incident, and256KiB total rule state per
work. Overflow coalesces a gap and reports reduced coverage. A source timestamp
never provides a global order across hosts; source sequence orders that source.
Late data may add evidence but cannot clear a newer operation/incident.
Persist compact projection revision/cursors with the host watch state.

Loop recognition needs minimum structural classifications, not raw shell text.
Extend124's qualified projections for:
- A parser-proven canonical no-op (`true` or shell `:` with no arguments,
  redirection, substitution, chaining or wrapper).
- A reference to a previously completed, already-consumed owned operation.
- A declared expected-repetition/wait identity, with its actual scope/deadline.
- Trusted process exit and owning continuation state.

Anything outside that closed grammar is `other`/unknown, not a secret-derived
fingerprint. Read bounded source fields only to classify, then discard raw text.
No prompts, hidden reasoning, outputs, command hashes or arbitrary paths enter
the event/progress record. A string merely containing 'true' never qualifies.
Both provider adapters require their own parser/identity proof.

## US2: initial rule catalogue

Each rule specifies id/version, role/client capabilities, required evidence,
window/threshold, emitted cause class, clearing facts and negative controls.
These are engineering thresholds to qualify, not extra operator authority.
Initial defaults are frozen with the assessment's policy version:

| Rule | Positive evidence and bound | Exclusions / clearing |
| --- | --- | --- |
| repeated-noop-v1 | At least16 canonical no-op completions over at least60 seconds within a120-second window, same active blocked operation/work generation, complete relevant source coverage and no relevant progress/wait/declared repetition | Explicit expected repetition, different operations, missing source window or noncanonical command refuses confirmation. Trusted relevant progress changes assessment; only196's predicate resets recovery counts. |
| consumed-terminal-poll-v1 | At least3 later read/wait requests over30 seconds for the same exact already-consumed terminal operation by the same continuation, with no new operation or legitimate observer subscription | Duplicate notification delivery is not another poll. Separate consumers/generations and a still-running child are controls. |
| answered-question-loop-v1 | One recurrence of the same canonical factual question after trusted owner receipts prove its current cited answer reached the resumed agent; same blocked step/source, complete delivery lineage and no step completion | Duplicate delivery, missing answer-consumption proof, changed question/source and an unresolved human decision are not this loop.214-US2 later emits the typed receipts;193 tests a synthetic producer, creating no reverse code dependency. |
| unexpected-exit-v1 | The owning controller proves the physical execution started and then exited without an expected terminal/stop outcome while its work remains active | Pre-start refusal, accepted stop, normal final result and declared provider outage use their own states. Missing acknowledgement is unknown, not a crash. |
| impossible-owned-wait-v1 | Two authoritative owner snapshots at least one normal reconciliation interval apart prove its awaited operation terminal/consumed while the same continuation is still registered solely to await that generation, with no remaining event that can release it | General low CPU, silence, heartbeat age, locked files or a failed responsiveness probe cannot establish this predicate. |

These narrow wedge rules deliberately require positive owner evidence. Other
suspected wedges become uncertainty, not an invented diagnosis. The historical
no-op and finished-log shapes are synthetic fixtures until their original
sanitized source traces are supplied. Qualify false positives and missed cases
through 199; do not advertise all proprietary client loops as controlled.

`ProgressAssessment` has stable incident key, work/blocked-operation generation,
rule/version, reason class, status (`working|waiting|inconclusive|confirmed_loop|
confirmed_crash|confirmed_wedge|terminal`), evidence references, coverage,
qualified recovery capability and revision. Cause key is based on closed rule
family plus owned blocked-step identity and specific authoritative cause facts,
not mutable model wording.196 owns final cause matching/counters.
New evidence with the same assessed meaning updates a bounded counter/cursor
without a new interpretation request. Emit only meaningful state/reason changes.

## US3: one common uncertainty clock

Implement [the accepted clock contract](../193-a-live-attempt-proves-progress-or-names-its-wait/contracts/uncertainty-policy.md) in the
common manifest resolver. `supervision.uncertainty_alert_after_s` defaults600;
accept positive integers only, reject booleans and unknown/malformed keys.
Expose resolved value/source in195's policy receipt and both client/status
surfaces. Do not add hidden adapter/client overrides or mutate the active
manifest before the deployed parser supports the field.

An actual inner operation's original owning deadline wins. A whole-attempt
ceiling, unverified model estimate or another operation's timer does not.
If the external deadline cannot be mapped to the local/workflow clock with
qualified provenance, report it unusable and apply the shared fallback.

Persist `UncertaintyInterval` with exact operation/work generation, first
inconclusive assessment, policy snapshot, deadline basis, due time, emitted
attention id and resolution reference. Use Temporal time in workflow authority
and monotonic elapsed time inside a process; no cross-host wall-clock subtraction.
Reload the persisted interval after restart, failover and file rotation.
Repeated heartbeat/activity alone cannot restart it.

Trusted relevant progress or a verified named wait can close an uncertainty
interval, with its evidence recorded. If uncertainty later returns it gets a
new interval only after that actual resolving transition; relabeling the same
wait cannot gain more time. This has no effect on recovery failure counts.
At the due boundary emit a single `AttentionRequest` into162's existing
changed-state observation channel. Continue running and monitoring the work.
The request names evidence, missing facts, exact limit and current actual
execution status.196 later binds applicable operator choices; no fake old
escalation button or automatic kill is emitted here.

When the operation's own deadline fires concurrently, reconcile the real result
first; show one current attention/terminal outcome with retained timing history.
Do not suppress its execution timeout or manufacture an extra failure.
Confirmed loop/crash/wedge follows its own immediate qualified assessment,
without waiting for this uncertainty timer. Detector rule windows are separate
from5-minute recovery startup and15-minute review retry clocks.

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

Implementation+proof estimate: 206-US2 25–40KiB; US1 25–40KiB; US2 30–45KiB;
US3 25–40KiB; 193-US5 35–50KiB. Recheck actual diff bounds and split by owning
consumer if integration grows; do not remove negative controls to fit.

Rollout: parser/worker/qualified source support first, then opt in new sessions.
Rollback disables new assessments while preserving incident/timer evidence and
current holds; it cannot revive stopped work or reset196. No destructive store
migration, service restart or runtime enablement occurs in this planning task.

## Independent rule and clock ownership

US2 and US3 both consume US1's closed projection/assessment types. The
uncertainty module receives the typed assessment and registered operation
deadline; it does not import, execute or modify progress_rules.py. Its actual
clock/parser tests use those production types. The live consumer in193 joins
the rule and clock results after both land. This is a real interface boundary,
not permission to replace a missing rule implementation with a fake claim.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.
