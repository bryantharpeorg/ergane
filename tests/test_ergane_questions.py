"""`ergane questions list`: the read of what agents have asked, and nothing else.

`build answer <epic>` lists an epic's questions and `build answer <epic> <id>
<text>` answers one, so a permission rule that matches a command's opening words
could not allow the first without the second, and a watcher had to be trusted
with the verb that acts. The listing has a noun of its own now, and the noun has
one verb.

It starts from the running `QuestionWorkflow`s, for the reason `escalations
list` does, and takes the words from the store because the workflow has no query.
A question whose row cannot be found is still a node parked on a human, so it is
listed by its id rather than dropped.

An agent that keeps working while it waits has no `QuestionWorkflow` at all, only
a row naming its epic, and that is the channel its prompt tells it to prefer. The
first cut of this verb answered "no open questions" while one was pending.

The visibility read is driven through a client that yields the ids it is given:
the time-skipping test server has no `ListWorkflowExecutions`
(`tests/test_ergane_escalations.py`).
"""

from __future__ import annotations

import argparse
import asyncio
import json
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Callable, NamedTuple

import pytest
from temporalio.service import RPCError, RPCStatusCode

from factory.activities import notify_activities
from factory.cli import nouns
from factory.cli.main import main as ergane_main
from factory.cli.nouns.questions import add_parser
from factory.env import (
    ERGANE_VERIFICATION_DB_PATH_ENV,
    FACTORY_VERIFICATION_DB_PATH_ENV,
)
from factory.escalation import client as question_reader
from factory.escalation.client import RUNNING_EPICS_QUERY, RUNNING_QUESTIONS_QUERY
from factory.verify.models import QuestionRecord
from factory.verify.store import (
    adopt_question,
    connect,
    insert_question,
    pending_questions,
    resolve_question,
)

WAITING = "aaaa11112222"
OTHER = "bbbb33334444"


class Run(NamedTuple):
    code: int
    stdout: str
    stderr: str


@dataclass
class FakeExecution:
    id: str


class ListingClient:
    """Temporal's visibility index, and the one query an epic answers.

    There is no `signal` here, so a listing that tried to act on anything would
    raise instead of passing. `epics` maps a running epic's workflow id to its
    `epic_status` document, or to the error it answers with.
    """

    def __init__(self, *questions: str, epics: dict[str, Any] | None = None) -> None:
        self.running = {
            RUNNING_QUESTIONS_QUERY: questions,
            RUNNING_EPICS_QUERY: tuple(epics or {}),
        }
        self.epics = epics or {}
        self.queries: list[str] = []

    def list_workflows(self, query: str = "", **_kwargs: Any) -> Any:
        self.queries.append(query)

        async def iterate() -> AsyncIterator[FakeExecution]:
            for workflow_id in self.running[query]:
                yield FakeExecution(id=workflow_id)

        return iterate()

    def get_workflow_handle(self, workflow_id: str) -> Any:
        document = self.epics[workflow_id]

        class Handle:
            async def query(self, name: str) -> Any:
                assert name == "epic_status"
                if isinstance(document, BaseException):
                    raise document
                return document

        return Handle()


@pytest.fixture
def run(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> Callable[..., Run]:
    def invoke(client: ListingClient, *argv: str) -> Run:
        async def open_client() -> ListingClient:
            return client

        monkeypatch.setattr(nouns, "_open_client", open_client)
        try:
            code = ergane_main(["questions", *argv])
        except SystemExit as exit_request:
            code = exit_request.code
        captured = capsys.readouterr()
        return Run(0 if code is None else int(code), captured.out, captured.err)

    return invoke


@pytest.fixture
def store_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "runtime" / "verification.db"
    monkeypatch.setenv(ERGANE_VERIFICATION_DB_PATH_ENV, str(path))
    monkeypatch.delenv(FACTORY_VERIFICATION_DB_PATH_ENV, raising=False)
    return path


def a_question(workflow_id: str = WAITING, **changes: Any) -> QuestionRecord:
    record = QuestionRecord(
        question_id=workflow_id,
        workflow_id=workflow_id,
        epic_id="014-goto",
        node_id="us2",
        attempt=1,
        question_text="Which spelling does the header use?\nBoth are in the tree.",
        sent_at="2026-08-30T21:51:10Z",
        expires_at="2026-08-30T22:51:10Z",
    )
    return replace(record, **changes)


def record(path: Path, *questions: QuestionRecord) -> None:
    conn = connect(path)
    for question in questions:
        insert_question(conn, question)
    conn.close()


def test_every_waiting_question_is_listed_with_what_it_asks(
    run: Callable[..., Run], store_path: Path
) -> None:
    soon = datetime.now(timezone.utc) + timedelta(hours=3)
    record(
        store_path,
        a_question(OTHER, epic_id="101-sealed", node_id="us4", attempt=3),
        a_question(expires_at=soon.strftime("%Y-%m-%dT%H:%M:%SZ")),
        # Pending in the store with nothing running behind it: not a question.
        a_question("cccc55556666", node_id="us9"),
    )
    client = ListingClient(WAITING, OTHER)

    listed = run(client, "list")

    assert listed.code == 0, listed.stderr
    lines = listed.stdout.splitlines()
    # Soonest deadline first, and the whole question under each.
    assert lines[0].startswith(f"{OTHER}  101-sealed/us4  attempt 3  expires 2026-08-30T")
    assert "(passed " in lines[0]
    assert lines[1:3] == [
        "  Which spelling does the header use?",
        "  Both are in the tree.",
    ]
    assert lines[3].startswith(f"{WAITING}  014-goto/us2  attempt 1  expires ")
    assert "(in 2h" in lines[3]
    assert "us9" not in listed.stdout
    assert client.queries == [RUNNING_QUESTIONS_QUERY, RUNNING_EPICS_QUERY]
    assert 'WorkflowType = "QuestionWorkflow"' in RUNNING_QUESTIONS_QUERY
    assert 'WorkflowType = "EpicWorkflow"' in RUNNING_EPICS_QUERY
    for query in client.queries:
        assert 'ExecutionStatus = "Running"' in query


def test_a_ferried_question_is_listed_under_the_id_that_answers_it(
    run: Callable[..., Run], store_path: Path
) -> None:
    """An adopted row keeps its own id; only its workflow id is the running one."""
    record(store_path, a_question(question_id="dddd77778888"))

    listed = run(ListingClient(WAITING), "list")

    assert listed.stdout.startswith("dddd77778888  014-goto/us2")


def test_a_question_with_no_row_is_still_listed(
    run: Callable[..., Run], store_path: Path
) -> None:
    record(store_path, a_question(OTHER))

    listed = run(ListingClient(OTHER, WAITING), "list")

    assert listed.code == 0, listed.stderr
    lines = listed.stdout.splitlines()
    assert lines[0].startswith(WAITING), "no known deadline is not a distant one"
    assert f"text not on record (looked in {store_path})" in lines[1]
    assert any(line.startswith(OTHER) for line in lines)


EPIC = "epic-014-goto"


def at(state: str, attempt: int) -> dict[str, Any]:
    """What a running epic answers about the node `a_question` was asked by."""
    return {"nodes": {"us2": {"state": state, "attempt": attempt}}}


def test_a_question_asked_in_flight_is_listed_with_no_workflow_behind_it(
    run: Callable[..., Run], store_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The row is the ferry's own, written by the function the agent's monitor calls."""

    async def undeliverable(_record: QuestionRecord) -> None:
        return None

    monkeypatch.setattr(notify_activities, "_send_question", undeliverable)
    question_id = asyncio.run(
        notify_activities.ferry_send_question(
            EPIC, "014-goto", "us2", 1, "Which spelling does the header use?"
        )
    )
    client = ListingClient(epics={EPIC: at("RUNNING", 1)})

    human = run(client, "list")
    machine = run(client, "list", "--json")

    assert human.code == 0, human.stderr
    lines = human.stdout.splitlines()
    assert lines[0].startswith(f"{question_id}  014-goto/us2  attempt 1  expires ")
    assert lines[1] == "  Which spelling does the header use?"
    assert "asked in flight" in lines[2]
    (document,) = json.loads(machine.stdout)
    assert document["question_id"] == question_id
    assert "asked in flight" in document["note"]


@pytest.mark.parametrize(
    ("epics", "listed"),
    [
        ({EPIC: at("RUNNING", 1)}, True),
        # The agent has ended on its question and the workflow is taking over.
        ({EPIC: at("WAITING_OPERATOR", 1)}, True),
        # The epic cannot be asked, or does not know the node: neither is "no".
        ({EPIC: RPCError("deadline", RPCStatusCode.DEADLINE_EXCEEDED, b"")}, True),
        ({EPIC: {"nodes": {}}}, True),
        # Whatever asked is over, and nothing reads the answer.
        ({EPIC: at("RUNNING", 2)}, False),
        ({EPIC: at("VERIFYING", 1)}, False),
        ({EPIC: at("MERGED", 1)}, False),
        ({"epic-101-sealed": at("RUNNING", 1)}, False),
        ({}, False),
    ],
)
def test_a_question_asked_in_flight_is_open_while_its_agent_may_be_running(
    epics: dict[str, Any],
    listed: bool,
    run: Callable[..., Run],
    store_path: Path,
) -> None:
    record(store_path, a_question(workflow_id=EPIC, question_id="dddd77778888"))

    answer = run(ListingClient(epics=epics), "list")

    assert answer.code == 0, answer.stderr
    assert ("dddd77778888" in answer.stdout) is listed
    assert answer.stdout.startswith("no open questions") is not listed


def test_a_question_adopted_between_the_two_readings_is_listed_once(
    store_path: Path,
) -> None:
    """Its agent gave up after the rows were read, and a workflow took the row."""
    record(store_path, a_question(workflow_id=EPIC, question_id="dddd77778888"))
    with closing(connect(store_path)) as conn:
        before = pending_questions(conn)
        adopt_question(conn, "dddd77778888", workflow_id=WAITING)
    epics = {EPIC: at("WAITING_OPERATOR", 1)}

    async def ids(*running: str) -> list[str]:
        found = await question_reader.open_questions(
            ListingClient(*running, epics=epics), store_path, before
        )
        return [item.question_id for item in found]

    assert asyncio.run(ids(WAITING)) == ["dddd77778888"]
    # The workflow had not started when the workflows were listed.
    assert asyncio.run(ids()) == ["dddd77778888"]


def test_a_missing_store_costs_the_text_and_not_the_question(
    run: Callable[..., Run], store_path: Path
) -> None:
    listed = run(ListingClient(WAITING), "list")

    assert WAITING in listed.stdout
    assert str(store_path) in listed.stdout
    assert listed.code == 1, "a question asked in flight could not be looked for"
    assert not store_path.parent.exists(), "a listing created the store it read"


def test_a_store_that_cannot_be_read_says_so(
    run: Callable[..., Run], store_path: Path
) -> None:
    store_path.parent.mkdir()
    store_path.write_text("not a database, but long enough to be read as one" * 40)

    listed = run(ListingClient(WAITING), "list")

    assert WAITING in listed.stdout
    assert f"cannot read {store_path}" in listed.stdout
    assert listed.code == 3
    assert f"cannot read {store_path}" in listed.stderr


def test_a_settled_row_does_not_hide_a_question_still_running(
    run: Callable[..., Run], store_path: Path
) -> None:
    record(store_path, a_question())
    conn = connect(store_path)
    assert resolve_question(
        conn, WAITING, answer_text="yes", resolved_at="2026-08-30T22:00:00Z"
    )
    conn.close()

    listed = run(ListingClient(WAITING), "list")

    assert "already recorded as ANSWERED" in listed.stdout


def test_json_carries_the_same_questions(
    run: Callable[..., Run], store_path: Path
) -> None:
    record(store_path, a_question(OTHER))

    listed = run(ListingClient(OTHER, WAITING), "list", "--json")

    assert listed.code == 0, listed.stderr
    missing, found = json.loads(listed.stdout)
    assert found["question_id"] == OTHER
    assert found["epic_id"] == "014-goto"
    assert found["question"].startswith("Which spelling")
    assert found["seconds_left"] < 0
    assert found["note"] is None
    assert missing["question_id"] == WAITING
    assert missing["question"] is None and missing["seconds_left"] is None
    assert str(store_path) in missing["note"]


def test_nothing_waiting_names_the_store_that_was_read(
    run: Callable[..., Run], store_path: Path
) -> None:
    record(store_path)

    human = run(ListingClient(), "list")
    machine = run(ListingClient(), "list", "--json")

    assert (human.code, human.stdout) == (0, f"no open questions (read {store_path})\n")
    assert (machine.code, json.loads(machine.stdout), machine.stderr) == (0, [], "")


@pytest.mark.parametrize("flags", [(), ("--json",)])
def test_nothing_waiting_is_never_claimed_without_a_store(
    flags: tuple[str, ...], run: Callable[..., Run], store_path: Path
) -> None:
    """Only a row knows of a question asked in flight, so no store is no answer."""
    refused = run(ListingClient(), "list", *flags)

    assert (refused.code, refused.stdout) == (1, "")
    assert str(store_path) in refused.stderr
    assert not store_path.parent.exists()


def test_an_empty_document_from_a_store_nobody_named_is_qualified(
    run: Callable[..., Run], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(ERGANE_VERIFICATION_DB_PATH_ENV, raising=False)
    monkeypatch.delenv(FACTORY_VERIFICATION_DB_PATH_ENV, raising=False)
    monkeypatch.chdir(tmp_path)
    record(tmp_path / ".factory" / "verification.db")

    machine = run(ListingClient(), "list", "--json")

    assert (machine.code, json.loads(machine.stdout)) == (0, [])
    assert "may not be the store the worker writes" in machine.stderr


def test_the_noun_offers_the_read_and_nothing_that_acts() -> None:
    """The property a permission rule on `ergane questions` rests on."""
    parser = argparse.ArgumentParser(prog="ergane")
    group = parser.add_subparsers(dest="noun")
    add_parser(group)
    commands = next(
        action
        for action in group.choices["questions"]._actions
        if isinstance(action, argparse._SubParsersAction)
    )

    assert set(commands.choices) == {"list"}
    assert [
        action.dest
        for action in commands.choices["list"]._actions
        if action.dest != "help"
    ] == ["as_json"], "an argument here would be somewhere to put an answer"
