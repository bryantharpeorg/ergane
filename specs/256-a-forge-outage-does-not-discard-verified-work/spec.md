---
state: landed
depends_on_landed:
- 247-terminal-required-checks
- 255-cleanup-cannot-kill-a-landing
fixes:
- landing/transient-github-api-outage-kills-the-epic
---

# A forge outage does not discard verified work

## Scope and authority

This is R5 of the 2026-09-15 stability plan: "A temporary forge outage does not
discard verified work." The Operator scoped it on 2026-10-13 (D-074) as two
stories:

- **US1, the landing poll.** It keeps watching through an outage, sees a
  merge that happened during one, and pages the Operator at a bound.
- **US2, opening and enqueueing the pull request.** These follow the same
  rule.

The bound is a new landing dial with a default of 30 minutes. The onboarding
sibling, `temporal/a-transient-forge-blip-kills-an-entire-epic-dispatch`, is
deferred: it fails an epic before any work runs and discards no verified work.

The rule is the same everywhere it applies: **a forge call that fails while a
verified node is landing is unknown.** It is never read as KILLED, as
MERGED or as an Operator's dequeue. The factory keeps trying on the landing's
poll interval. Once the failures have run continuously for the bound, it pages
the Operator through the existing landing escalation, with the forge's last
words on the page. A refusal that will never clear, such as a field the
installed `gh` lacks, therefore reaches the Operator after the bound as a page
with its reason, instead of at once as a kill.

This spec waits for 247 and 255, which edit the same landing code
(`_poll_landing`, `_stop_landing`), so it is refined against both.

## What happened

**Epic 166, 2026-09-11.** The `poll_landing` activity for PR 511 was
scheduled at 08:10:35Z. Its third attempt failed at 08:11:13Z with
`RETRY_STATE_MAXIMUM_ATTEMPTS_REACHED`, after `gh` reported
`error connecting to api.github.com`. The workflow marked US1 KILLED and
completed with US2 and US3 still PENDING. GitHub merged the already-verified
pull request as `2649bf6` at 08:40:10Z. The whole tolerance had been the
activity's three-attempt retry budget, about 38 seconds.

**Reproduced on 2026-10-13 against `21314947`**, with the interpreter's
scripted world and a credential-free `gh` runner:

- **Polling.** Three failed reads, followed by a read that would have
  answered MERGED. us1 ends `KILLED` after exactly three reads, with reason
  `landing poll stopped for PR #486: error connecting to api.github.com …`.
  The merge is never asked about, us2 (`depends_on_merged: [us1]`) is
  `PENDING attempt 0`, and the epic is `COMPLETED`.
- **Enqueueing.** The real `enqueue_landing` activity, given a forge that
  fails with that same connection error, returns
  `EnqueueResult(rejected=True, …)`. `_land` then records the landing's
  outcome as `DEQUEUED_BY_HUMAN` and the node as KILLED, with no reason. A
  network failure is filed as an Operator's decision.
- **Opening.** Reading `_open_landing`: any `open_landing_pr` failure other
  than a ref conflict is raised after three attempts, and `_reap_finished`
  ends the verified node KILLED.
- **Classification.** `GhClient._classify` files
  `error connecting to api.github.com` as `GH_REFUSED`, the same kind as a
  genuine refusal. That is why this spec branches on no error kind: the
  taxonomy cannot tell an outage from a refusal today.

## User Scenarios & Testing

### User Story 1 - A landing keeps watching through a forge outage (Priority: P1)

As an Operator, when the forge stops answering while a verified story's pull
request is in the queue, the factory keeps watching instead of killing the
story. If the pull request merged during the outage, the story ends MERGED as
soon as the forge answers again. If the outage outlasts the bound I set, I am
paged with the forge's last words and can keep waiting or end the story.

**Independent Test**: In the interpreter's scripted world, run a two-node epic
(us2 `depends_on_merged: [us1]`) whose us1 polls fail with a connection error
for a scripted span and then answer, and read the final status. Run a second
epic whose polls never answer, and read the page and its outcome.

**Acceptance Scenarios**:

1. **Given** a landing whose reads fail for a span shorter than the bound and then answer MERGED, **When** the epic runs to its end, **Then** us1 ends MERGED, us2 is dispatched exactly once and ends MERGED, no page was raised, and us1 opened exactly one pull request and was enqueued exactly once.
2. **Given** a landing whose reads are failing, **When** `epic_status` is queried during the outage, **Then** the node and its landing still read ENQUEUED, and its rendered status line names the time its reads began failing and the forge's last reason.
3. **Given** a landing whose reads fail for longer than the bound, **When** the bound passes, **Then** exactly one escalation is raised. It names the pull request, how long the forge has been unavailable and the forge's last reason, and offers RETRY beside the ending choices.
4. **Given** that page, **When** the Operator answers RETRY and the forge then answers MERGED, **Then** the node ends MERGED, with no second pull request and no second enqueue. **When** the Operator answers KILL instead, or the page expires, **Then** the node ends KILLED as today's landing endings do, its reason (written when the page was raised, as the ref-conflict page writes its own) names the forge's unavailability and last words, and the landing history holds no `DEQUEUED_BY_HUMAN`.
5. **Given** `--forge-unavailable-after-s` passed to `ergane build start`, **When** the epic runs, **Then** that value is the bound the landing pages at. A value below 1 is refused by name at the command, and with the flag absent the bound is 1800 seconds.
6. **Given** a landing still being polled when the epic is killed, a poll that fails once and then answers, and the history of the scenario-1 run plus a pre-fix history made with this story's patch forced off, **When** each runs or is replayed by `Replayer`, **Then** the kill records no reason as before, the single failure lands normally with no page and no unavailable note, and both histories replay with no nondeterminism error.

### User Story 2 - Opening and enqueueing ride out a forge outage too (Priority: P2)

As an Operator, when the forge fails while the factory is opening a verified
story's pull request or asking the queue to land it, the factory keeps trying
under the same bound. It never opens a second pull request, never records my
dequeue that did not happen, and pages me if the outage outlasts the bound.

**Independent Test**: In the interpreter's scripted world, run epics whose
`open_landing_pr` fails, or whose `enqueue_landing` answers rejected, for a
scripted span, on the first landing and on the requeue path. Read the final
status and the recorded forge requests.

**Acceptance Scenarios**:

1. **Given** `open_landing_pr` failing for a span shorter than the bound, **When** it then succeeds, **Then** the node lands MERGED. Every retry reused the same pull request for the branch, so exactly one pull request number appears, and no page was raised.
2. **Given** `enqueue_landing` answering rejected for a span shorter than the bound on a node's first landing, **When** a later request succeeds, **Then** the node lands MERGED, and its landing history holds no `DEQUEUED_BY_HUMAN`.
3. **Given** `enqueue_landing` answering rejected while the pull request is observed MERGED, **When** the next retry is due, **Then** the node ends MERGED, and no further enqueue request is sent after the merge is observed.
4. **Given** `open_landing_pr` or `enqueue_landing` failing for longer than the bound, on the first landing or on the requeue path, **When** the bound passes, **Then** exactly one escalation is raised through the same page as US1, and while the calls are failing the status line names when they began and the forge's last reason. An expired page ends the node KILLED with the forge's last words as its reason, and never with `DEQUEUED_BY_HUMAN`.
5. **Given** a ref-conflict push refusal and a push refused because the worktree belongs to another repository, **When** each happens, **Then** each behaves exactly as before this story: the ref conflict pages through its own escalation at once, and the ownership refusal is not retried.

## Functional Requirements

- **FR-001**: A failed forge read while a node's landing is being polled MUST NOT end the landing, or be recorded as a queue outcome. The landing MUST keep its state, the poll MUST continue on the landing's poll interval, and a later successful read MUST be classified exactly as before.
- **FR-002**: While a node's forge calls are failing, the time they began failing and the forge's last reason MUST be readable from `epic_status` and from the rendered status line. A successful call MUST clear both.
- **FR-003**: Once failures have run continuously for the bound, the factory MUST raise one escalation through the existing escalation child. It MUST name the pull request, the time since the forge was last available and the forge's last reason, and MUST offer RETRY with the ending choices. When the page is raised, that reason MUST be written to the node's `terminal_reason`, as the ref-conflict page writes its own. RETRY MUST start a new bound with nothing re-sent to the forge. An ending answer, or an expired page, MUST end the node as today's landing endings do.
- **FR-004**: The bound MUST be a `LandingConfig` dial, `forge_unavailable_after_s`, settable as `--forge-unavailable-after-s` wherever the other landing dials are. It MUST default to 1800 seconds and refuse a value below 1 at the command.
- **FR-005**: A forge failure while opening a node's pull request, or a rejected enqueue request, on the first landing or on the requeue path, MUST be retried on the landing's poll interval under the same bound, and MUST page as FR-003 when the bound passes. A forge failure MUST NOT be recorded as `DEQUEUED_BY_HUMAN`. Before each enqueue retry the pull request MUST be read, and a MERGED read MUST end the node MERGED with no further enqueue request.
- **FR-006**: A retried open MUST reuse the branch's open pull request, and no landing MAY open a second pull request for one branch. Ref-conflict and ownership push refusals MUST behave as before.
- **FR-007**: Pre-change workflow histories MUST still replay. Every new command emitted only on a forge-failure path MUST be gated on a new `workflow.patched` id. The kill path, queue classification, the stall window and the handling of any exception other than a failed forge call MUST NOT change.

## Out of scope

- **Onboarding's forge reads at epic start**
  (`temporal/a-transient-forge-blip-kills-an-entire-epic-dispatch`). Deferred
  by the Operator on 2026-10-13.
- **Teaching `gh`'s classifier to file a connection error as
  `GH_UNAVAILABLE`.** The rule here does not depend on the error kind, and a
  classifier change is the onboarding fix's to make.
- **An outage that pushes a landing past its stall window.** The stall window
  still runs from enqueue. A landing whose first good read after an outage is
  already past `stall_after_s` still classifies STALLED. Changing what the
  stall window counts is R6's, under
  `landing/a-cancelled-required-check-is-not-a-failing-check-so-a-verified-node-waits-out-the-stall-timer-and-dies`.
- **Watching the pull request while a page is open.** As with every landing
  page today, the landing is not polled while the page waits.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-007]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-005, FR-006]
```
