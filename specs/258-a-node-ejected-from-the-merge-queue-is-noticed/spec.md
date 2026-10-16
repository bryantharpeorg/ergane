---
state: landed
depends_on_landed:
- 256-a-forge-outage-does-not-discard-verified-work
fixes:
- mergequeue/a-merge-group-failure-ejects-the-pr-and-the-poller-never-notices
---

# A node ejected from the merge queue is noticed

## Scope and authority

This is the follow-up to R6 (247) of the 2026-09-15 stability plan, approved by
the Operator on 2026-10-14 once 247 had landed. 247 made a cancelled or
timed-out required check on the PR a defined landing outcome. It reads only
the PR's own check rollup. Nothing in the factory observes the merge queue
itself, so a PR that the queue ejects is invisible: its checks stay green, its
merge state stays `CLEAN`, and the node reads ENQUEUED until the stall timer
kills it.

Two stories:
- **US1:** the landing poll notices an ejection and routes it through an
  outcome the factory already has.
- **US2:** `ergane build status` says why an ENQUEUED node is still waiting.

The spec waits for 256, which reworks the same poll and adds the enqueue
re-send this spec reuses.

## What happened

**#843, 2026-10-14 (operator PR, not a factory node).**
- 05:45:51Z: added to the merge queue.
- Merge-group run `38518410783` failed in `worker-3`.
- 06:00:48Z: removed from the queue. GitHub's `RemovedFromMergeQueueEvent`
  records `reason: "failed_checks"`, and auto-merge was dropped with it.

An hour later the PR still read `CLEAN`, with every PR check `SUCCESS`, no
auto-merge request and no queue entry. Nothing reported it.

**The finding's three producers (2026-08-22 to 2026-09-03, seen 3 times):**
- an auto-merge arm dropped with no push;
- a conflict ejection 16 seconds after enqueue;
- a real merge-group check failure.

All three end in the same unwatched state.

**Reproduced on 2026-10-14 against `5bcf25ea`.** We fed the production
`classify` #843's post-ejection shape: open, unmerged, `CLEAN`, no failing
checks, `auto_merge_requested=False`, enqueued at 05:45:51Z.
- 06:00:49Z, one second after the ejection: `None` (keep polling).
- 07:45:50Z: still `None`.
- 07:45:52Z: `STALLED`, which ends the node KILLED.

A factory node in #843's place would have died two hours after enqueue with
a green PR.

**What GitHub says, measured on this repository.** `gh pr view --json` (gh
2.98.0) has no queue-membership field. GraphQL has `isInMergeQueue`,
`mergeQueueEntry { state }`, `RemovedFromMergeQueueEvent { createdAt reason }`
and `AutoMergeDisabledEvent { createdAt reason reasonCode }`. `reason` is an
undocumented free string. Across the last 100 PRs the removal reasons
observed were:
- `merged` (74);
- `failed_checks` (2);
- `manual` (1).

Auto-merge was disabled with `manually_disabled` (20) or `closed` (2). A
conflict reason has not been observed here.

## User Scenarios & Testing

### User Story 1 - An ejected landing is noticed and routed, not waited out (Priority: P1)

As an Operator, when the merge queue drops a verified story's pull request
without merging it, the factory notices on its next poll, says why, and sends
the story down the route it already has for that cause. It does not leave the
story ENQUEUED until the stall timer kills it.

**Independent Test**: Feed the production poll fixtures recorded from this
repository's GraphQL answers, through a scripted `gh` runner: an open PR
with no auto-merge request and no queue entry, plus each removal reason. Run
the interpreter's scripted world through each, and read the landing outcome
and the node's route.

**Acceptance Scenarios**:

1. **Given** an ENQUEUED landing whose PR is open, unmerged, unarmed and absent from the queue, with a latest removal reason of `failed_checks`, **When** the next poll runs, **Then** the landing is classified CHECKS_FAILED, its evidence names the queue removal and the reason, and the node takes the existing recovery route. No STALLED is recorded.
2. **Given** the same PR with a latest removal reason of `manual`, **When** the next poll runs, **Then** the landing is classified DEQUEUED_BY_HUMAN, exactly as an Operator dequeue is today.
3. **Given** the same PR with a removal reason this factory does not know, or with an auto-merge disabled for a reason other than `manually_disabled` or `closed`, **When** the next poll runs, **Then** the factory pages the Operator once through the existing escalation child, quoting GitHub's reason verbatim. Nothing is guessed from the string.
4. **Given** an ENQUEUED landing whose PR is open, unmerged, unarmed and absent from the queue with **no** removal event since it was enqueued, **When** the next poll runs, **Then** the factory requests the enqueue again exactly once, using the same request 256 re-sends. If the PR is again unarmed and unqueued on a later poll with still no removal event, it pages instead of re-arming a second time.
5. **Given** a PR that is in the queue (`isInMergeQueue` true), or armed and awaiting checks, or merged, **When** the poll runs, **Then** no extra read changes anything: the outcome is exactly today's, and the GraphQL read happens only when the PR is open, unmerged and unarmed.
6. **Given** the GraphQL read failing, **When** the poll runs, **Then** the failure is handled as 256 handles any failed forge read: unknown, inside the forge-unavailable window. It is never read as ejected or as healthy.

### User Story 2 - `build status` says why an ENQUEUED node is waiting (Priority: P2)

As an Operator, when a node reads ENQUEUED, its status line says which of
the waiting states it is in, so "in the queue", "armed, waiting for checks"
and "not armed" stop rendering as the same word.

**Independent Test**: Render `ergane build status` for nodes whose last poll
recorded each queue state, and read the lines.

**Acceptance Scenarios**:

1. **Given** a node whose last poll saw it in the queue, **When** status renders, **Then** its line says `queue: <state>`, using GitHub's entry state (for example `AWAITING_CHECKS`).
2. **Given** a node whose last poll saw it armed and not yet queued, or re-armed after a dropped arm, **When** status renders, **Then** its line says `queue: armed` or `queue: re-armed once`.
3. **Given** a node whose landing left the queue, **When** status renders, **Then** its line says `queue: removed (<reason>)` until the route taken replaces it.
4. **Given** a node never enqueued, or a status document from an older worker without the field, **When** status renders, **Then** the line is exactly today's.

## Functional Requirements

- **FR-001**: While a landing is ENQUEUED and its PR reads open, unmerged and without an auto-merge request, the poll MUST read the PR's queue membership and its latest queue-removal and auto-merge-disabled events since the landing was enqueued. It MUST do so through one GraphQL read, and only in that case.
- **FR-002**: A removal reason of `failed_checks` MUST be classified CHECKS_FAILED, and `manual` MUST be classified DEQUEUED_BY_HUMAN. The reason MUST be recorded on the landing's outcome as evidence. No new `QueueOutcome` member is added.
- **FR-003**: Any other removal reason, and an auto-merge disabled for any reason other than `manually_disabled` or `closed`, MUST page the Operator once through the existing escalation child, quoting the reason verbatim.
- **FR-004**: An unarmed, unqueued, unmerged PR with no removal event since enqueue MUST be re-armed exactly once per landing, through 256's enqueue re-send. A second occurrence MUST page.
- **FR-005**: A failed queue read MUST be handled as a failed forge read under 256's rule, never as an ejection and never as healthy.
- **FR-006**: When the PR is in the queue, armed, merged or closed, the extra read MUST NOT happen, and the classification MUST be exactly today's. The stall window, recovery budgets and 247's terminal-check handling MUST NOT change.
- **FR-007**: `epic_status` MUST carry the last observed queue state for each node, with a default, and the rendered node line MUST name it for an ENQUEUED node.

## Out of scope

- **Fetching the failing merge-group job's log into the recovery prompt.**
  The recovery route takes the evidence it takes today. The removal reason
  and the run it came from are recorded, not fetched.
- **Changing what the stall window counts.**
- **Changing anything for an Operator PR such as #843.** The factory watches
  only its own landings. #843 is evidence, not scope.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-007]
```
