"""The classifier: a polled `PrSnapshot` into a `QueueOutcome`, purely (plan.md § US1).

This is the reconciliation answer to FR-004 — the interpreter telling *verified*
apart from *merged* — and it is the only place a poll becomes a decision. It is
deliberately pure: `(PrSnapshot, Landing, LandingConfig, now)` in,
`QueueOutcome | QueueDecision | None` out. No filesystem, no `gh`, no clock but the `now` the
caller passes in (constitution IV). That is what makes it unit-testable without
a network and replay-identical under Temporal (SC-001).

The table is the plan's verbatim:

| observation | outcome |
|---|---|
| `merged_at` set | `MERGED` — however it merged |
| `state == CLOSED`, not merged | `DEQUEUED_BY_HUMAN` |
| OPEN, `in_conflict` | `CONFLICT` |
| OPEN, failing required checks, not known to be queued | `CHECKS_FAILED` |
| OPEN, failing required checks, in the merge queue | pending: the queue decides (D-128) |
| OPEN otherwise | pending (`None`) |
| pending beyond `stall_after_s` | `STALLED` |

049's US3 changed one row: it used to compare against one forge's status
vocabulary, so a second forge could only be classified by translating itself
into GitHub's spelling — making that spelling the interchange format, which
moves the coupling rather than removing it (D-046 §3).

Auto-merge absence alone is not a dequeue: a queued PR reports a null arm.
258 adds decisions only on an explicit negative queue-membership reading,
using the latest timeline event newer than this landing's enqueue.

A pull request's own checks ran on the branch head. The queue tests the merge of
that branch with everything ahead of it, and GitHub lands or removes the PR on
the merge group's checks alone. So while GitHub positively reports the PR as
queued, a red check on the PR is not a rejection: a caller that passes
`queue_decides` waits for the queue to merge or remove it (D-128).

The order is the plan's order, and the order is load-bearing: `merged_at` is
checked first so a late-landing PR is reconciled as MERGED rather than re-read
as closed or dequeued, and the stall check is *last*, so a PR that merged
(before or after the window) is never reported as STALLED.

`None` means "keep polling"; queue signals request a bounded resend or page.
The stall guard is
SC-002 — a landing that has sat queue-requested and unanswered past
`stall_after_s` is worth escalating, never a silent wait.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from factory.mergequeue.models import (
    Landing,
    LandingConfig,
    PrSnapshot,
    QueueEvent,
    QueueOutcome,
)


class QueueSignal(StrEnum):
    """Non-outcome answers; neither is added to the closed queue history."""

    EJECTED_UNKNOWN = "EJECTED_UNKNOWN"
    ARM_LOST = "ARM_LOST"


@dataclass(frozen=True)
class QueueDecision:
    """One pure decision with its evidence; never persisted as a queue outcome."""

    outcome: QueueOutcome | QueueSignal
    detail: str

    @property
    def needs_rearm(self) -> bool:
        return isinstance(self.outcome, QueueSignal)

    @property
    def needs_page(self) -> bool:
        return self.outcome == QueueSignal.EJECTED_UNKNOWN


def _latest_queue_event(snapshot: PrSnapshot, landing: Landing) -> QueueEvent | None:
    """Only this enqueue's events count; connection order is not a clock."""
    started = _parse(landing.enqueued_at) if landing.enqueued_at else None
    if started is None:
        return None
    events = [(at, event) for event in snapshot.queue_removals
              if (at := _parse(event.at)) is not None and at > started]
    return max(events, key=lambda item: item[0])[1] if events else None


def _reopened_for_a_retry(event: QueueEvent, landing: Landing) -> bool:
    """Whether this open PR lost its arm to a close that `RETRY` then answered.

    A stall page can ask for exactly that: reopening a PR is one of the two ways
    to start its workflows again, and closing it drops the merge request. Only a
    `RETRY` sets `stall_since`, so nothing else reads a close this way.
    """
    closed = _parse(event.at)
    answered = _parse(landing.stall_since) if landing.stall_since else None
    return (
        event.kind == "AutoMergeDisabledEvent" and event.reason_code == "closed"
        and closed is not None and answered is not None and closed <= answered
    )


def _queue_decision(snapshot: PrSnapshot, landing: Landing) -> QueueDecision | None:
    """Interpret an explicit ejection observation, never a missing queue read."""
    if (snapshot.state != "OPEN" or snapshot.merged_at is not None
            or snapshot.auto_merge_requested or snapshot.in_merge_queue is not False):
        return None
    event = _latest_queue_event(snapshot, landing)
    if event is None:
        return QueueDecision(
            QueueSignal.ARM_LOST,
            "queue removed this PR: no removal event since enqueue; arm lost again",
        )
    if _reopened_for_a_retry(event, landing):
        return QueueDecision(
            QueueSignal.ARM_LOST,
            "queue removed this PR: it was closed and reopened, which drops the arm",
        )
    detail = f"queue removed this PR: {event.reason}"
    if event.kind == "RemovedFromMergeQueueEvent":
        if event.reason == "failed_checks":
            return QueueDecision(QueueOutcome.CHECKS_FAILED, detail)
        if event.reason == "manual":
            return QueueDecision(QueueOutcome.DEQUEUED_BY_HUMAN, detail)
        return QueueDecision(QueueSignal.EJECTED_UNKNOWN, detail)
    if (event.kind == "AutoMergeDisabledEvent"
            and event.reason_code not in {"manually_disabled", "closed"}):
        return QueueDecision(QueueSignal.EJECTED_UNKNOWN, detail)
    return None


def classify(
    snapshot: PrSnapshot,
    landing: Landing,
    config: LandingConfig,
    *,
    now: str,
    queue_decides: bool = False,
) -> QueueOutcome | QueueDecision | None:
    """One polled snapshot → an outcome, queue signal, or pending (`None`).

    Pure: nothing is read or written, and the only clock is `now`, an ISO-8601
    string in the workflow's `Z` spelling. `landing` is read for the stall
    window (which began at its `enqueued_at`, or at the `RETRY` in `stall_since`)
    and mutated nowhere.

    `queue_decides` defers a red pull-request check to the merge queue while the
    PR is positively in it. It is an argument because an epic already running
    when this rule arrived must keep the answers its history recorded.
    """
    # Merged wins over everything, however it merged (plan.md row 1).
    if snapshot.merged_at is not None:
        return QueueOutcome.MERGED

    # Closed and unmerged: the operator took it out of the queue (row 2).
    if snapshot.state == "CLOSED":
        return QueueOutcome.DEQUEUED_BY_HUMAN

    ejection = _queue_decision(snapshot, landing)

    # The positive rejection signals a poll CAN see: a target that has moved
    # under the proposal is a conflict the node can recover from; failing
    # required checks are a rejection worth a recovery cycle. The conflict fact
    # arrives in the factory's vocabulary, whichever forge observed it.
    if snapshot.in_conflict:
        return replace(ejection, outcome=QueueOutcome.CONFLICT) if ejection else QueueOutcome.CONFLICT
    queue_holds_it = queue_decides and snapshot.in_merge_queue is True
    if (
        snapshot.failing_required_checks or snapshot.required_check_failures
    ) and not queue_holds_it:
        return replace(ejection, outcome=QueueOutcome.CHECKS_FAILED) if ejection else QueueOutcome.CHECKS_FAILED

    # Positive conflict/required-check signals above retain their precedence,
    # including 247's terminal execution handling. Membership, not the arm bit,
    # distinguishes an ejected PR from one still riding the queue.
    if ejection is not None:
        return ejection

    if _pending_past_stall(snapshot, landing, config):
        return QueueOutcome.STALLED

    return None


def _pending_past_stall(
    snapshot: PrSnapshot,
    landing: Landing,
    config: LandingConfig,
) -> bool:
    """Whether the wait for the queue has exceeded `stall_after_s`.

    The wait is measured from `enqueued_at` — the moment the landing entered the
    queue — or from the `RETRY` that last restarted it (`stall_since`), to the
    poll's `observed_at`. A landing with no `enqueued_at` (never
    actually enqueued) is not waiting and cannot stall. A landing whose last
    outcome was already STALLED and is polled again has already been escalated;
    it stays STALLED rather than reverting to pending.
    """
    if landing.enqueued_at is None:
        return False
    if landing.outcomes and landing.outcomes[-1].outcome == QueueOutcome.STALLED:
        return True
    started = _parse(landing.stall_since or landing.enqueued_at)
    observed = _parse(snapshot.observed_at)
    if started is None or observed is None:
        return False
    return (observed - started).total_seconds() >= config.stall_after_s


def _parse(instant: str) -> datetime | None:
    """Parse the factory's ISO-8601 `Z` spelling; None if unreadable.

    The workflow stamps `…Z`; a value that will not parse is not a clock a stall
    can be measured against, and reading it as a stall would escalate a landing
    whose wait was never recorded.
    """
    try:
        return datetime.fromisoformat(instant.replace("Z", "+00:00"))
    except ValueError:
        return None
