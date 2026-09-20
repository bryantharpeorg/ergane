> Shared release contract. Its URL is stable; implementation owners are assigned
> in the [current allocation](../../../docs/operator-release-2026-09-19/story-allocation.md).
> Reading this contract does not add the former whole-feature dependency chain.

# Context retention and Hindsight failure contract

Accepted D11/D12 and D34–D36. Spec192 owns this behavior; 197 must preserve its
pause across provider transitions and 162 must not infer a factory-wide stop.

## Visible history and compact recall are different records

Retain captured visible operator agent conversation history until explicit operator
deletion. Do not import every old conversation retrospectively or capture hidden
reasoning. Keep native session ids, host/project scope, source position and
provenance. Credentials and secrets remain excluded/redacted at capture.

A compact working brief is a derived index into retrievable history, not the
entire transcript repeatedly sent to a model. Refresh actual factory facts
through their authoritative sources on reconnect; a retained status summary
cannot become a current live reading. Hindsight retains scoped preferences,
explicit decisions, verified facts and labelled tentative lessons with provenance
and correction/supersession links. These objects do not grant execution authority.

Bound every capture/read/recall page and model context envelope. Keeping history
until deletion does not require unbounded memory, a full transcript reread at
every turn or infinite synchronous writes. Use paginated append-only capture and
a compact resumable cursor. An exhausted local storage limit must become a
visible capture failure; it cannot silently erase old history or claim a saved
record that was never retained.

Corrections create a new current version with provenance while preserving
reviewable supersession history. An explicit deletion has distinct semantics:
remove the selected retained conversation and its derived recall references from
the managed context stores; do not resurrect it from queued synchronization or
another host's stale cache. Retain only the minimal non-content tombstone needed
to reconcile deletion. Factory evidence governed by its separate retention
contract is not silently removed by deleting an operator agent conversation.

The final trio must state exact managed-store coverage and unavailable remote
deletion status. Do not claim that an Ergane deletion also deleted provider-owned
chat history or inaccessible backups.

## Hindsight outage: loud failure, recommendation, then full operator agent pause

On confirmed memory-service failure, prominently report the actual failed
capability and affected context, what locally retained information is available,
which current facts can still be verified and why proceeding is or is not
advisable for the current work. A health badge without a task-specific
recommendation does not meet D35. Unknown failure is reported as unknown;
unavailability is not inferred merely from an empty successful recall.

After that report/recommendation, pause all operator agent work until the operator
replies (D36), including work that seems independent of missing context. Do not
quietly continue research, delegated operator agent work, edits or model turns while
claiming to be paused. Safely preserve/cancel owned operator agent work where possible;
an in-flight external effect must be reconciled, not duplicated or concealed.
Deterministic status and preserved context remain inspectable.

The pause is durable and belongs to the operator agent session's work, not the provider
process. A recovered Hindsight connection, new client window, provider failover
or restart cannot clear it. An operator response must be bound to the current
pause and offered continuation choice. If permission to proceed with reduced
context is granted, record the acknowledged limitation and scope; do not convert
that one answer into blanket permission for every future outage.

A distinct, already-approved factory batch keeps its own authority and
deterministic host monitoring. Pausing the operator agent is not an implicit kill of
builders, reviewers, the factory worker or all host services. A operator agent memory
pause also cannot suppress a separate urgent factory decision.

## Required cases in the final trio

- Both native clients, two projects and reconnect: exact visible history and
  corrected personal preferences; no cross-project context or authority leakage.
- History larger than a context/read page: bounded capture/recall with retrievable
  older entries and no silent age-based deletion.
- Explicit conversation deletion races with queued retain and another host:
  tombstone wins; stale sync cannot resurrect the deleted content.
- Confirmed Hindsight outage during planning versus critical continuation:
  distinct task-grounded recommendations and full operator agent pause in both.
- Empty successful recall versus unreachable/unauthorized service: distinguish
  honest emptiness from failure and do not manufacture unavailable status.
- Service recovery, provider switch, restart and duplicate response: same
  unresolved pause, once-only guarded continuation after an actual reply.
- Concurrent owned delegated work and in-doubt effect: preserve/fence/reconcile;
  no new delegated execution while the operator agent is paused.
- Unrelated approved factory work still obeys its own mandate and limits.
