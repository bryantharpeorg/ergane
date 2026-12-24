"""Starting an escalation, and asking Temporal what is waiting on the operator.

041-US2. The client side of `EscalationWorkflow` and its question sibling: the
things a *process* does with one, kept out of the workflow module because none
runs in workflow scope and one of them cannot (`secrets` is not deterministic).

- **`start_escalation`** mints the correlation id and uses it as the workflow
  id (FR-004, plan trap 3). A workflow id has to exist before `start_workflow`,
  so the starter mints it; the workflow reads it back from `workflow.info()`
  rather than being handed it twice. A workflow *parent* starting a child uses
  `factory.escalation.workflow.child_correlation_id()` instead, which is
  replay-safe.

- **`open_escalations`** answers "what is waiting on me" from running
  workflows, not from a store scrape (FR-008). That distinction is the point of
  making escalation a workflow type, and the two ways a scrape gets it wrong are
  both live facts rather than hypotheticals: a row settled by a channel that
  answered out of band is invisible to a pending-row query while its workflow is
  still waiting, and fourteen rows sat pending on 2026-08-14 with nothing behind
  them at all.

- **`escalation_has_ended`** is the same question about one escalation, for the
  bridge: a page whose workflow is over has nobody to press it for.

- **`open_questions`** is the same answer for questions, which take two shapes.
  One that ended its attempt has a `QuestionWorkflow`: that has no query, so the
  running workflows say what is waiting and the store row each one wrote supplies
  the words. One an agent asked while it kept working (the ferry, 008-US3) has no
  workflow at all, only a row naming its epic. Such a row is open while that epic
  is running and its node has not moved past the attempt that asked.

The escalation listing is two reads on purpose. Temporal's visibility index says which
escalations are running; each workflow's own query says what it is asking and
until when. Visibility is eventually consistent and can name an execution that
has already finished or never resolves, so the query is what decides — an
escalation is open when its own workflow says it has no resolution yet.
"""

from __future__ import annotations

import logging
import secrets
import sqlite3
from collections.abc import Collection, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from temporalio.client import (
    WorkflowExecutionStatus,
    WorkflowQueryFailedError,
    WorkflowQueryRejectedError,
)
from temporalio.service import RPCError, RPCStatusCode

from factory.escalation.workflow import (
    CORRELATION_ID_HEX,
    ESCALATION_STATUS_QUERY,
    EscalationRequest,
    EscalationWorkflow,
    OpenEscalation,
)
from factory.verify.models import QuestionRecord
from factory.verify.store import connect_readonly, get_question_by_workflow_id
from factory.workgraph.models import NodeState

logger = logging.getLogger(__name__)

#: The visibility query that means "escalations a human still has to answer".
#:
#: Pinned as a literal for the reason `roadmap_activities._list_open_epics`
#: pins its own: Temporal's visibility grammar wants the title-case status name,
#: and the SDK's `WorkflowExecutionStatus` enum does not round-trip to it by
#: `.name`, `.value` or `str()`. The `WorkflowType` clause is not optional
#: either — without it this enumerates every workflow in the namespace, epics
#: included.
RUNNING_ESCALATIONS_QUERY = (
    'WorkflowType = "EscalationWorkflow" AND ExecutionStatus = "Running"'
)

#: The same question of the free-text channel, pinned for the same reasons.
RUNNING_QUESTIONS_QUERY = (
    'WorkflowType = "QuestionWorkflow" AND ExecutionStatus = "Running"'
)

#: The epics that can still have an agent waiting on a question it asked in flight.
RUNNING_EPICS_QUERY = (
    'WorkflowType = "EpicWorkflow" AND ExecutionStatus = "Running"'
)

#: Where a node is while the agent that asked in flight runs, and where the park
#: leaves it if that agent then ends on the question. The hand-over from the one
#: to the other is not instant, and a question must not vanish in between.
_ASKING_STATES = frozenset(
    {NodeState.KEY_ISSUED, NodeState.RUNNING, NodeState.WAITING_OPERATOR}
)


@dataclass(frozen=True)
class OpenQuestion:
    """One open question, in the words of its row if a row could be read.

    Everything but the id is `None` without one, and `note` then says where the
    text was looked for. A question that lost its row is still a node parked on
    a human, so it is reported rather than dropped. `note` also marks a question
    asked in flight, whose agent does not wait for the deadline.
    """

    question_id: str
    epic_id: str | None = None
    node_id: str | None = None
    attempt: int | None = None
    question: str | None = None
    sent_at: str | None = None
    expires_at: str | None = None
    note: str | None = None


def mint_correlation_id() -> str:
    """A fresh correlation id, from a process that is not a workflow.

    12 hex digits: the width that lets `esc:<id>:<choice>` fit inside Telegram's
    64-byte `callback_data` without ever carrying a workflow id (002 R11). The
    workflow-scope sibling is `factory.escalation.workflow.child_correlation_id`,
    which mints the same width deterministically.
    """
    return secrets.token_hex(CORRELATION_ID_HEX // 2)


async def start_escalation(
    client: Any,
    request: EscalationRequest,
    *,
    task_queue: str,
    escalation_id: str | None = None,
) -> Any:
    """Start one escalation and hand back its handle.

    The handle's `id` is the correlation id, which is also what a press carries
    and what `ergane escalations list` shows — one id, minted here, for the
    whole lifecycle. Callers that already recorded a row (042's probe writes one
    before it can reach Temporal) pass its id in rather than minting a second.

    The caller names the task queue: this module has no opinion about which
    worker serves an escalation, and importing the epic's queue constant here
    would make the transport's client depend on the interpreter.
    """
    return await client.start_workflow(
        EscalationWorkflow.run,
        request,
        id=escalation_id or mint_correlation_id(),
        task_queue=task_queue,
    )


async def open_escalations(client: Any) -> tuple[OpenEscalation, ...]:
    """Every escalation still waiting on a human, oldest deadline first (FR-008).

    Sourced from running workflows. A row that some channel settled while its
    workflow is still waiting is still open, and a pending row with no workflow
    behind it is not an escalation at all — which is exactly the pair of facts a
    `SELECT ... WHERE resolution IS NULL` gets backwards.
    """
    open_now: list[OpenEscalation] = []
    for escalation_id in await _running_escalation_ids(client):
        status = await _escalation_status(client, escalation_id)
        if status is not None and status.resolution is None:
            open_now.append(status)
    return tuple(
        sorted(open_now, key=lambda item: (item.expires_at, item.escalation_id))
    )


#: The states of a workflow that will take no more signals.
_ENDED = frozenset(
    {
        WorkflowExecutionStatus.COMPLETED,
        WorkflowExecutionStatus.FAILED,
        WorkflowExecutionStatus.CANCELED,
        WorkflowExecutionStatus.TERMINATED,
        WorkflowExecutionStatus.TIMED_OUT,
    }
)


async def escalation_has_ended(client: Any, workflow_id: str) -> bool | None:
    """Whether the workflow behind one escalation is over.

    `None` when Temporal knows no such workflow. That is not proof that it is
    over: a client in the wrong namespace is told the same about one that is
    still waiting, and so is a client in a namespace that does not exist. Raises
    `RPCError` when Temporal did not answer.
    """
    try:
        description = await client.get_workflow_handle(workflow_id).describe()
    except RPCError as error:
        if error.status is RPCStatusCode.NOT_FOUND:
            return None
        raise
    return description.status in _ENDED


async def _running_escalation_ids(client: Any) -> tuple[str, ...]:
    """The ids Temporal's visibility index reports as running escalations."""
    return await _running_ids(client, RUNNING_ESCALATIONS_QUERY)


async def _running_ids(client: Any, query: str) -> tuple[str, ...]:
    found: list[str] = []
    async for execution in client.list_workflows(query):
        found.append(execution.id)
    return tuple(found)


async def _escalation_status(
    client: Any, escalation_id: str
) -> OpenEscalation | None:
    """Ask one escalation what it is waiting for, or `None` if it cannot say.

    `None` covers every way an id from the visibility index can fail to resolve
    into an answer — an execution that has been terminated, one whose run has
    aged out, one the index reported a beat after it closed. None of them is an
    error worth failing an operator's list over: the whole point of the list is
    the escalations that *did* answer.
    """
    try:
        document = await client.get_workflow_handle(escalation_id).query(
            ESCALATION_STATUS_QUERY
        )
    except (RPCError, WorkflowQueryFailedError, WorkflowQueryRejectedError) as exc:
        logger.debug(
            "escalation %s did not answer its status query (%s)",
            escalation_id,
            type(exc).__name__,
        )
        return None
    return _as_open_escalation(document)


def _as_open_escalation(document: Any) -> OpenEscalation:
    """One query result, however the converter handed it back.

    A query with no declared result type comes back as a plain mapping (the
    shape `ergane build status` reads); a typed one comes back as the dataclass.
    Both are accepted so the reader does not depend on which.
    """
    if isinstance(document, OpenEscalation):
        return document
    return OpenEscalation(
        escalation_id=document["escalation_id"],
        epic_id=document["epic_id"],
        node_id=document["node_id"],
        question=document["question"],
        expires_at=document["expires_at"],
        resolution=document.get("resolution"),
        choices=(
            None
            if "choices" not in document
            else tuple(document["choices"] or ())
        ),
        default_choice=document.get("default_choice"),
    )


async def open_questions(
    client: Any, store_path: Path, unanswered: Sequence[QuestionRecord]
) -> tuple[OpenQuestion, ...]:
    """Every question an agent is waiting on, soonest deadline first.

    `unanswered` is the store's pending rows, read *before* this call. A question
    asked in flight is adopted by a workflow when its agent gives up, and rows
    read after the workflows were listed could belong to one that had not started
    yet, so the question would be in neither reading.

    Reads the store and never creates it. A question with no known deadline sorts
    first: it may be the one about to close.
    """
    running = await _running_ids(client, RUNNING_QUESTIONS_QUERY)
    found = [_as_open_question(store_path, workflow_id) for workflow_id in running]
    found += await _asked_in_flight(
        client, unanswered, listed={item.question_id for item in found}
    )
    return tuple(
        sorted(found, key=lambda item: (item.expires_at or "", item.question_id))
    )


async def _asked_in_flight(
    client: Any, unanswered: Sequence[QuestionRecord], *, listed: Collection[str]
) -> list[OpenQuestion]:
    """The pending rows no workflow waits on, whose agent may still be running.

    A row that names anything but a running epic is a leftover: whatever asked it
    is gone. So is one whose epic says the node has left the attempt that asked.
    An epic that does not answer proves neither, so its rows are kept.
    """
    rows = [row for row in unanswered if row.question_id not in listed]
    if not rows:
        return []
    running = set(await _running_ids(client, RUNNING_EPICS_QUERY))
    rows = [row for row in rows if row.workflow_id in running]
    nodes = {
        epic: await _epic_nodes(client.get_workflow_handle(epic), epic)
        for epic in sorted({row.workflow_id for row in rows})
    }

    found: list[OpenQuestion] = []
    for row in rows:
        node = nodes[row.workflow_id].get(row.node_id)
        if node is None:
            note = "asked in flight; its epic did not say whether the agent is still running"
        elif _still_asking(node, row):
            note = (
                "asked in flight; the agent may go on without an answer before the "
                "deadline, so answer soon, with `ergane answer`"
            )
        else:
            continue
        found.append(_from_row(row, note=note))
    return found


def _still_asking(node: Mapping[str, Any], row: QuestionRecord) -> bool:
    """Whether an epic's account of a node leaves room for the agent that asked."""
    return node.get("attempt") == row.attempt and node.get("state") in _ASKING_STATES


async def asking_attempt_is_over(epic: Any, row: QuestionRecord) -> bool:
    """Whether the epic says the attempt that asked in flight has ended.

    `epic` is a handle on the epic the row names. One that does not answer proves
    nothing, so then this is `False`.
    """
    node = (await _epic_nodes(epic, row.workflow_id)).get(row.node_id)
    return node is not None and not _still_asking(node, row)


async def _epic_nodes(epic: Any, workflow_id: str) -> Mapping[str, Any]:
    """The nodes one epic reports, or none of them when it cannot be asked."""
    try:
        document = await epic.query("epic_status")
    except (RPCError, WorkflowQueryFailedError, WorkflowQueryRejectedError) as exc:
        logger.debug(
            "epic %s did not answer its status query (%s)",
            workflow_id,
            type(exc).__name__,
        )
        return {}
    return document.get("nodes") or {}


def _as_open_question(store_path: Path, workflow_id: str) -> OpenQuestion:
    """One running question joined to the row that names its workflow.

    By workflow id and not by question id: a question re-asked after a crash
    adopts the row it already had, id included.
    """
    record: QuestionRecord | None = None
    note = f"text not on record (looked in {store_path})"
    if store_path.exists():
        try:
            with closing(connect_readonly(store_path)) as conn:
                record = get_question_by_workflow_id(conn, workflow_id)
        except sqlite3.Error as error:
            note = f"text not on record (cannot read {store_path}: {error})"
    if record is None:
        return OpenQuestion(question_id=workflow_id, note=note)
    return _from_row(
        record,
        note=(
            None
            if record.resolution is None
            else f"already recorded as {record.resolution}; its workflow is still running"
        ),
    )


def _from_row(record: QuestionRecord, *, note: str | None) -> OpenQuestion:
    return OpenQuestion(
        question_id=record.question_id,
        epic_id=record.epic_id,
        node_id=record.node_id,
        attempt=record.attempt,
        question=record.question_text,
        sent_at=record.sent_at,
        expires_at=record.expires_at,
        note=note,
    )
