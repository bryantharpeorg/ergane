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

- **`open_questions`** is the same answer for `QuestionWorkflow`, which has no
  query: the running workflows say what is waiting, and the store row each one
  wrote supplies the words.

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
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from temporalio.client import (
    WorkflowQueryFailedError,
    WorkflowQueryRejectedError,
)
from temporalio.service import RPCError

from factory.escalation.workflow import (
    CORRELATION_ID_HEX,
    ESCALATION_STATUS_QUERY,
    EscalationRequest,
    EscalationWorkflow,
    OpenEscalation,
)
from factory.verify.models import QuestionRecord
from factory.verify.store import connect_readonly, get_question_by_workflow_id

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


@dataclass(frozen=True)
class OpenQuestion:
    """One running question, in the words of its row if a row could be read.

    Everything but the id is `None` without one, and `note` then says where the
    text was looked for. A question that lost its row is still a node parked on
    a human, so it is reported rather than dropped.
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
    )


async def open_questions(client: Any, store_path: Path) -> tuple[OpenQuestion, ...]:
    """Every question a running workflow is waiting on, soonest deadline first.

    Reads the store and never creates it. One with no known deadline sorts
    first: it may be the one about to close.
    """
    running = await _running_ids(client, RUNNING_QUESTIONS_QUERY)
    found = [_as_open_question(store_path, workflow_id) for workflow_id in running]
    return tuple(
        sorted(found, key=lambda item: (item.expires_at or "", item.question_id))
    )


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
    return OpenQuestion(
        question_id=record.question_id,
        epic_id=record.epic_id,
        node_id=record.node_id,
        attempt=record.attempt,
        question=record.question_text,
        sent_at=record.sent_at,
        expires_at=record.expires_at,
        note=(
            None
            if record.resolution is None
            else f"already recorded as {record.resolution}; its workflow is still running"
        ),
    )
