> Shared release contract. Its URL is stable; implementation owners are assigned
> in the [current allocation](../../../docs/operator-release-2026-09-19/story-allocation.md).
> Reading this contract does not add the former whole-feature dependency chain.

# Batch stop and deadline: accepted behavior and required handoffs

Planning contract for D28/D29, accepted 2026-09-20. Spec162 owns batch authority
and host continuation, 196 owns effect fences/holds, and 194 owns pending review.
This does not authorize stopping a current batch or changing production code.

D30 scopes each batch to one project on one factory host. Bind every action and
stop to that canonical target/host pair. Supervising several batches together
does not combine their mandates or grant cross-host cancellation authority.

## Explicit stop

An explicit stop revokes the named batch's authority to start or continue work.
Stop new admission and safely stop already-running agents while preserving their
useful work. Running stories do not retain permission to finish through review
and landing. Previously landed work remains landed; stopping is not a rollback.

Record the stop request durably against the exact target, batch and current
mandate generation before acknowledging acceptance. Acceptance is distinct from
confirmed completion. Fence dispatch, recovery, review, landing and attestation
continuations against that revoked generation. A restart, reconnect, late result
or reply to an old decision cannot revive it.

Stop only execution owned by this batch. Do not kill a shared worker, supervisor,
service, another batch or an unrelated interactive Operator agent. An Operator agent executing
an owned delegated action must stop that action; mere attachment does not make
its whole interactive session a batch-owned process. Preserve observation and
outcome reconciliation while effects are being stopped.

## Safe stopping is an evidenced lifecycle

1. Stop further admission immediately at the durable authority boundary.
2. Resolve each owned execution's actual identity and request its supported
   cancellation. Continue established teardown and bounded process-tree cleanup;
   do not bypass salvage by cancelling the lifecycle coroutine itself.
3. Retain useful committed, uncommitted and untracked work plus exact candidate,
   evidence, process-fence and landing identities. If preservation or stopping
   is incomplete, keep the remaining copy and report the incomplete outcome.
4. Reconcile effects already in flight. A lost acknowledgement is not proof that
   a process stopped, an action never happened or a merge was prevented.
5. Report the batch stopped only when all owned effects are stopped or their
   completed outcomes are reconciled. Otherwise show stopping with the exact
   outstanding effect; an inaccessible host cannot produce a fictitious success.

Idempotent repeated stop requests observe the same transition. Competing client
requests and host restarts must not create another effect owner or revive
authority. D40 resumes remaining work under the same batch identity with a fresh
explicit mandate generation; an old attachment or decision reply is insufficient.
Retain previous stop/drain outcomes and exact preserved-work references, as well
as consumed recovery and coding grants. Fresh approval must identify the current
remaining scope and optional renewed deadline. It cannot erase completed work,
revive an in-doubt old execution or answer another pending decision implicitly.

Already-completed work is reconciled rather than rerun. Resume from verified
preserved state through normal ladder/review/landing policy; an immutable closed
epic stays closed, with a new continuation linked to its actual history where
needed. Candidate/evidence freshness and process fences are rechecked first.

## Membership amendments

D31 permits the operator to add or remove specs that have not started. Record
the exact amendment against the current batch revision, revalidate project/host,
spec readiness and prerequisite eligibility, then acknowledge the resulting
membership. No automatic inclusion of other ready specs or missing prerequisites.
Adding a spec approves only that named scope through normal admission gates.

For membership purposes, a spec has started once its epic execution has been
durably admitted, even if its first agent has not yet launched. Serialize the
amendment with admission: either removal wins and no epic starts, or admission
wins and removal refuses with its actual started state. A stale client cannot
remove an in-flight spec based on a cached list. Duplicate amendments have one
effect and two editors cannot overwrite each other's accepted revision.

Removing an unstarted prerequisite does not authorize dependents without it.
Show newly blocked selected specs and their missing prerequisites; normal
dependency checks remain authoritative. Do not silently remove additional
approved specs or widen the amendment to restore eligibility.

An amendment does not reset recovery counts, clocks, a deadline, pending
decisions or running-work identity. Membership revision and authority revocation
are distinct: adding an unstarted spec must not invalidate unrelated live work.
After deadline expiry, adding a spec cannot reopen story admission; extending or
renewing authority requires an explicit current authorization.

## Optional deadline drains already-running stories

D29 gives the deadline a different effect: stop admitting new stories, but let
already-running stories finish through normal verification and landing. Capture
the authoritative admitted set and deadline transition durably. A dependency
finishing later does not admit a downstream story, even inside an existing epic.

A story is admitted when its durable execution authorization has been recorded,
not when a client first lists it or when an unacknowledged start request is sent.
The start and deadline decisions must share an authoritative ordering; clocks
on a client cannot manufacture admission. Final 162 implementation must use the
actual scheduler boundary and cover a start racing with deadline expiry.

Already-admitted stories retain their normal bounded ladder, review and scoped
recovery rules; a deadline grants no extra attempts or broader authority. A
pending review/hold still requires its matching operator reply under D26/D08;
deadline expiry neither supplies that reply nor changes it to a kill. Preserve
the drain set across restart so an expired deadline cannot reopen admission.

Show deadline reached / draining, including held work and unstarted remainder.
Do not call the entire approved batch completed when some selected stories were
never admitted. Once no admitted work remains, retain the unstarted remainder in
batch history for an explicit future authorization. An explicit stop during drain
takes precedence and invokes the safe-stop behavior above.

## Review and merge-queue handoff

For 194, explicit batch stop invokes authority revocation on every owned review
continuation: stop scheduling reviewer calls, cancel/fence an in-flight owned
scorer using its existing cleanup, and retain the candidate/evidence. A late PASS
is retained as evidence but cannot trigger new landing under the old mandate.
An old resume_review reply cannot override the stopped batch.

Deadline expiry alone does not revoke the admitted story's review continuation.
It may continue under D25–D27, including the fifteen-minute pause and matching
reply requirement; it cannot admit a dependent story after landing.

For explicit stop during landing, request withdrawal/disablement of an owned
queued landing through its existing queue interface and reconcile the provider's
result. A merge that won the race remains a real completed merge; do not relabel
it as never landed or automatically revert it. A failed/unknown withdrawal stays
visible as an unresolved stop effect and is not confirmed cancellation.

Checked source: EpicWorkflow.kill_epic persists a replayable flag and existing
drain preserves per-node teardown. _kill_landings cancels polling, invokes
disable_auto_merge, catches its ActivityError, and still writes KILLED. That last
behavior is insufficient evidence for the new batch-level stop receipt. Reuse the
lifecycle machinery with explicit versioned outcome reconciliation; renaming the
old kill button is insufficient. Historical workflow behavior stays under its
original policy.

## Required cases in the final trio

- Stop races with admission: no new execution after revocation; any already
  admitted execution is included in stopping and preservation.
- Stop during an agent, review outage, active scorer or recovery: exact owned
  process stopped/fenced, candidate preserved, no new retry or route switch.
- Stop while all work is held: no legacy expiry kill, no provider-recovery
  resume, no stale reply capable of restoring authority.
- Host unreachable, partial salvage or queue failure: accepted stop persists,
  incomplete details remain visible, reconciliation resumes after reconnect.
- Merge wins the stop race: retain actual merged result and do not reverse it;
  unresolved withdrawal never masquerades as a successful stop.
- Deadline races with admission: durable admitted set governs; later dependency
  completion does not start another story. Restart retains that exact set.
- Deadline during pending review: admitted candidate continues its existing
  review contract and any required reply; explicit stop can still revoke it.
- Two batches or an unrelated operator agent: their independent authority is unchanged.
- Restart/duplicate request/reply: one logical transition and no revived mandate.

Implementation sizing must include queue-race and deadline-admission proof through
actual interpreter callers, not only batch-state enum tests.162's rewritten trio
implements these boundaries, including the US10 preserved-work continuation.
