"""`ergane escalations list`: what is waiting on me, asked of Temporal.

041-US2, US2-S4 / FR-008. Making escalation a workflow type buys operability for
free — "what is waiting on me" becomes a query over running workflows instead of
a scrape of `escalations WHERE resolution IS NULL`. A list command that read the
store would satisfy the *sentence* and betray the requirement, so this file is
built to fail such a command.

Two seeded facts make a SQL scrape impossible to pass with:

- **A running escalation whose store row was already settled out of band.** A
  pending-row scrape omits it; the workflow says it is still waiting, and it is.
  This is not a contrived shape: it is the measured asymmetry in
  `interpreter/resolved-escalation-never-clears-in-the-store`, where the channel
  that answered decided whether the row moved.
- **An abandoned pending row with no workflow behind it.** A scrape lists it;
  there is nothing to answer. Fourteen of these were live on 2026-08-14, the
  oldest eight days past its deadline (plan trap 9).

Every question and deadline printed comes back from a real `escalation_status`
query against a real running workflow, and the question text exists nowhere in
the store — the row's `history_summary` says something else on purpose.

The one thing not driven end to end is Temporal's visibility API itself: the
time-skipping test server answers `ListWorkflowExecutions` with `unimplemented`
(probed 2026-08-16, transcript at the bottom of this file), which is the same
constraint that made `roadmap_activities._list_open_epics` a seam guarded by
`tests/test_live_capacity.py`. So `_running_escalation_ids` is exercised against
a client that records the query it was handed — the production function, the
production query string — and the *listing* is driven against real workflows.

Runtime evidence is pasted verbatim at the bottom of this file (constitution
VIII / D-037).
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Awaitable, Callable, NamedTuple

import pytest

from factory.cli import nouns
from factory.cli.expiry import expiry_phrase, seconds_left
from factory.cli.main import main as ergane_main
from factory.cli.nouns.escalations import render
from factory.escalation import client as escalations
from factory.escalation.client import (
    RUNNING_ESCALATIONS_QUERY,
    escalation_has_ended,
    open_escalations,
)
from factory.escalation.workflow import OpenEscalation
from factory.notify.messages import escalation_message, render_blast_radius
from factory.notify.service import SIGNAL_NAME
from factory.verify import store
from factory.verify.models import EscalationChoice

from tests.test_escalation_workflow import (
    ABANDONED_ID,
    DEFAULT_CHOICES,
    PRESS_AT,
    QUESTION,
    TASK_QUEUE,
    a_request,
    adapter,  # noqa: F401 - fixture
    db_path,  # noqa: F401 - fixture
    env,  # noqa: F401 - fixture
    escalation_worker,
    pending_ids,
    seed_abandoned,
    wait_until_settled,
    wait_until_waiting,
)
from tests.test_escalation_workflow import FakeAdapter
from tests.test_notify import make_escalation
from temporalio.client import WorkflowFailureError
from temporalio.testing import WorkflowEnvironment

#: An id nothing has ever run under: the visibility index is eventually
#: consistent, so a list surface has to survive being told about one.
GHOST_ID = "ffff00001111"

#: An escalation that was paged and has a row.
PAGE_ID = "0a1b2c3d4e5f"


class Run(NamedTuple):
    code: int
    stdout: str
    stderr: str

    @property
    def json(self) -> Any:
        return json.loads(self.stdout)


def _invoke(argv: tuple[str, ...]) -> int:
    try:
        code = ergane_main(list(argv))
    except SystemExit as exit_request:
        code = exit_request.code
    return 0 if code is None else int(code)


@pytest.fixture
def run_async(
    capsys: pytest.CaptureFixture[str],
) -> Callable[..., Awaitable[Run]]:
    async def invoke(*argv: str) -> Run:
        code = await asyncio.to_thread(_invoke, argv)
        captured = capsys.readouterr()
        return Run(code, captured.out, captured.err)

    return invoke


@dataclass
class FakeExecution:
    id: str


class RecordingClient:
    """A client that remembers the visibility query it was handed."""

    def __init__(self, ids: tuple[str, ...]) -> None:
        self.ids = ids
        self.queries: list[str] = []

    def list_workflows(self, query: str = "", **_kwargs: Any) -> Any:
        self.queries.append(query)

        async def iterate() -> AsyncIterator[FakeExecution]:
            for workflow_id in self.ids:
                yield FakeExecution(id=workflow_id)

        return iterate()


# ============================================================================
# T011 — US2-S4 / FR-008: the list is a Temporal read
# ============================================================================


async def test_the_running_read_asks_temporal_for_running_escalations() -> None:
    """FR-008: the enumeration is a visibility query, not a table scan.

    The query string is pinned because Temporal's visibility grammar wants the
    title-case status name rather than the SDK enum's `.name` — the same trap
    `_list_open_epics` documents — and because a query that dropped the
    `WorkflowType` clause would enumerate every workflow in the namespace.
    """
    client = RecordingClient(("aaaa11112222", "bbbb33334444"))

    found = await escalations._running_escalation_ids(client)

    assert found == ("aaaa11112222", "bbbb33334444")
    assert client.queries == [RUNNING_ESCALATIONS_QUERY]
    assert 'WorkflowType = "EscalationWorkflow"' in RUNNING_ESCALATIONS_QUERY
    assert 'ExecutionStatus = "Running"' in RUNNING_ESCALATIONS_QUERY


async def test_open_escalations_reports_workflows_and_not_the_store(
    env: WorkflowEnvironment,  # noqa: F811
    db_path: Path,  # noqa: F811
    adapter: FakeAdapter,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US2-S4: every open escalation, with its question and its deadline.

    The two seeded facts below are what make this impossible for a store scrape
    to satisfy: one row is settled while its workflow still waits, and one row is
    pending with no workflow at all.
    """
    seed_abandoned(db_path)

    async with escalation_worker(env):
        first = await escalations.start_escalation(
            env.client, a_request(node_id="us2"), task_queue=TASK_QUEUE
        )
        second = await escalations.start_escalation(
            env.client, a_request(node_id="us3"), task_queue=TASK_QUEUE
        )
        await wait_until_waiting(env.client, first.id)
        await wait_until_waiting(env.client, second.id)

        # Fact 1: this escalation's row is already settled, and it is still
        # waiting. A pending-row scrape would not list it.
        with closing(store.connect(db_path)) as conn:
            assert store.resolve_escalation(
                conn, first.id, EscalationChoice.KILL, resolved_at=PRESS_AT
            )

        # Fact 2: the abandoned row is pending and has no workflow behind it.
        assert ABANDONED_ID in pending_ids(db_path)

        async def running(_client: Any) -> tuple[str, ...]:
            # The visibility index also reports ids that no longer resolve.
            return (first.id, second.id, ABANDONED_ID, GHOST_ID)

        monkeypatch.setattr(escalations, "_running_escalation_ids", running)

        listed = await open_escalations(env.client)
        assert {item.escalation_id for item in listed} == {first.id, second.id}
        assert {item.node_id for item in listed} == {"us2", "us3"}
        assert all(item.question == QUESTION for item in listed)
        assert all(item.expires_at for item in listed)
        assert all(
            item.choices == tuple(str(choice) for choice in DEFAULT_CHOICES)
            for item in listed
        )

        # The question came from the workflow, not from the row: the store's
        # own text for these escalations says something else entirely.
        with closing(store.connect(db_path)) as conn:
            record = store.get_escalation(conn, second.id)
        assert record is not None
        assert QUESTION not in record.history_summary

        # It drains as answers and expiries land (FR-008's second half).
        #
        # `first.result()` is deliberately not awaited here. Awaiting a workflow
        # result is what unlocks time skipping, and the server then fast-forwards
        # to the next timer in the namespace — which is `second`'s hour. The
        # list would drain for the wrong reason, and the assertion below would
        # pass on a bug. `wait_until_settled` already proves `first` is terminal.
        await first.signal(SIGNAL_NAME, args=[first.id, "KILL", "@bryan"])
        await wait_until_settled(env.client, first.id)
        assert {item.escalation_id for item in await open_escalations(env.client)} == {
            second.id
        }

        await second.result()  # its hour runs out
        assert await open_escalations(env.client) == ()


async def test_a_real_server_says_whether_an_escalation_has_ended(
    env: WorkflowEnvironment,  # noqa: F811
    db_path: Path,  # noqa: F811
    adapter: FakeAdapter,  # noqa: F811
) -> None:
    """What the bridge asks before it takes the buttons off an unanswered page.

    Cancelling is what a stopped epic does to its escalation.
    """
    async with escalation_worker(env):
        handle = await escalations.start_escalation(
            env.client, a_request(), task_queue=TASK_QUEUE
        )
        await wait_until_waiting(env.client, handle.id)
        assert await escalation_has_ended(env.client, handle.id) is False

        await handle.cancel()
        with pytest.raises(WorkflowFailureError):
            await handle.result()
        assert await escalation_has_ended(env.client, handle.id) is True

    # Not proof of an ending: a client in the wrong namespace is told the same.
    assert await escalation_has_ended(env.client, GHOST_ID) is None


async def test_ergane_escalations_list_prints_what_is_waiting(
    env: WorkflowEnvironment,  # noqa: F811
    db_path: Path,  # noqa: F811
    adapter: FakeAdapter,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    run_async: Callable[..., Awaitable[Run]],
) -> None:
    """US2-S4 through the operator's actual verb, exit code and all."""
    seed_abandoned(db_path)

    async with escalation_worker(env):
        handle = await escalations.start_escalation(
            env.client, a_request(), task_queue=TASK_QUEUE
        )
        await wait_until_waiting(env.client, handle.id)

        async def running(_client: Any) -> tuple[str, ...]:
            return (handle.id, ABANDONED_ID)

        async def open_client() -> Any:
            return env.client

        monkeypatch.setattr(escalations, "_running_escalation_ids", running)
        monkeypatch.setattr(nouns, "_open_client", open_client)

        listed = await run_async("escalations", "list")
        assert listed.code == 0, listed.stderr
        assert handle.id in listed.stdout
        assert QUESTION in listed.stdout
        assert ABANDONED_ID not in listed.stdout, (
            "the abandoned row reached the operator's list: this is a store "
            "scrape wearing a workflow query's clothes (FR-008)"
        )

        as_json = await run_async("escalations", "list", "--json")
        assert as_json.code == 0, as_json.stderr
        document = as_json.json
        assert [item["escalation_id"] for item in document] == [handle.id]
        assert document[0]["question"] == QUESTION
        assert document[0]["choices"] == list(DEFAULT_CHOICES)
        assert isinstance(document[0]["seconds_left"], int)

        # Drained once it is answered.
        await handle.signal(SIGNAL_NAME, args=[handle.id, "KILL", "@bryan"])
        await wait_until_settled(env.client, handle.id)
        await handle.result()
        drained = await run_async("escalations", "list")
        assert drained.code == 0, drained.stderr
        assert handle.id not in drained.stdout
        assert "no open escalations" in drained.stdout


@pytest.mark.parametrize(
    ("asked", "silence"),
    [(None, "KILL"), (EscalationChoice.PAUSE_EPIC, "PAUSE_EPIC")],
)
async def test_the_list_says_what_silence_will_do(
    env: WorkflowEnvironment,  # noqa: F811
    db_path: Path,  # noqa: F811
    adapter: FakeAdapter,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    run_async: Callable[..., Awaitable[Run]],
    asked: EscalationChoice | None,
    silence: str,
) -> None:
    """Two pages could read alike and end differently: one kills, one pauses."""
    async with escalation_worker(env):
        handle = await escalations.start_escalation(
            env.client, a_request(default_choice=asked), task_queue=TASK_QUEUE
        )
        await wait_until_waiting(env.client, handle.id)

        async def running(_client: Any) -> tuple[str, ...]:
            return (handle.id,)

        async def open_client() -> Any:
            return env.client

        monkeypatch.setattr(escalations, "_running_escalation_ids", running)
        monkeypatch.setattr(nouns, "_open_client", open_client)

        listed = await run_async("escalations", "list")
        as_json = await run_async("escalations", "list", "--json")
        await handle.cancel()

    assert listed.code == 0, listed.stderr
    assert (
        f"choices: {', '.join(DEFAULT_CHOICES)}; "
        f"the node waits for the answer, and silence applies {silence}"
    ) in listed.stdout
    assert as_json.json[0]["default_choice"] == silence


# ============================================================================
# One page, read in a terminal
# ============================================================================


@pytest.fixture
def paged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A store this command is told to read, holding one page nobody answered."""
    path = tmp_path / "verification.db"
    monkeypatch.setenv("ERGANE_VERIFICATION_DB_PATH", str(path))
    with closing(store.connect(path)) as conn:
        store.insert_escalation(conn, make_escalation(escalation_id=PAGE_ID))
    return path


async def test_show_prints_what_each_button_does(
    paged: Path, run_async: Callable[..., Awaitable[Run]]
) -> None:
    shown = await run_async("escalations", "show", PAGE_ID)

    assert shown.code == 0, shown.stderr
    # The words the page itself carries, from the one renderer that writes them.
    assert escalation_message(make_escalation(escalation_id=PAGE_ID)) in shown.stdout
    assert render_blast_radius(make_escalation().choices) in shown.stdout
    # The row is evidence and not the workflow, so it cannot say who is waiting.
    assert "no answer is recorded" in shown.stdout
    assert str(paged) in shown.stdout


async def test_show_says_when_the_answer_is_already_in(
    paged: Path, run_async: Callable[..., Awaitable[Run]]
) -> None:
    with closing(store.connect(paged)) as conn:
        store.resolve_escalation(
            conn, PAGE_ID, EscalationChoice.KILL, resolved_at=PRESS_AT
        )

    shown = await run_async("escalations", "show", PAGE_ID)

    assert shown.code == 0, shown.stderr
    assert "KILL" in shown.stdout.splitlines()[-1]
    assert PRESS_AT in shown.stdout.splitlines()[-1]


async def test_show_reads_a_store_an_older_worker_still_owns(
    paged: Path, run_async: Callable[..., Awaitable[Run]]
) -> None:
    """A reader does not migrate, so a new column must not be what it asks for."""
    with closing(store.connect(paged)) as conn:
        for column in ("message_id", "retired_at"):
            conn.execute(f"ALTER TABLE escalations DROP COLUMN {column}")
        conn.commit()

    shown = await run_async("escalations", "show", PAGE_ID)

    assert shown.code == 0, shown.stderr


async def test_show_refuses_an_id_that_is_not_on_record(
    paged: Path, run_async: Callable[..., Awaitable[Run]]
) -> None:
    shown = await run_async("escalations", "show", GHOST_ID)

    assert shown.code == 1
    assert GHOST_ID in shown.stderr
    assert str(paged) in shown.stderr


async def test_show_does_not_make_the_store_it_did_not_find(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    run_async: Callable[..., Awaitable[Run]],
) -> None:
    missing = tmp_path / "nowhere" / "verification.db"
    monkeypatch.setenv("ERGANE_VERIFICATION_DB_PATH", str(missing))

    shown = await run_async("escalations", "show", PAGE_ID)

    assert shown.code == 1
    assert str(missing) in shown.stderr
    assert not missing.parent.exists()


# ============================================================================
# The window that is left, beside the instant it closes
# ============================================================================
#
# On 2026-08-30 an operator session read `expires 2026-08-30T22:51:10Z`, had no
# clock to hold it against, and pressed RETRY sixty minutes later believing three
# had passed. The instant alone cannot be read without one; the remainder can.

EXPIRES_AT = "2026-08-30T22:51:10Z"


def at(clock: str) -> datetime:
    return datetime.fromisoformat(f"2026-08-30T{clock}").replace(tzinfo=timezone.utc)


def waiting(expires_at: str = EXPIRES_AT) -> OpenEscalation:
    return OpenEscalation(
        escalation_id="c065e771c072",
        epic_id="101-the-sandbox-is-portable-and-sealed",
        node_id="us2",
        question="retry, or kill?",
        expires_at=expires_at,
        resolution=None,
        choices=None,
    )


def test_the_listing_says_how_much_of_the_window_is_left() -> None:
    line = render([waiting()], at("21:51:21"))

    assert f"expires {EXPIRES_AT} (in 59m)  retry, or kill?" in line


def test_the_listing_says_when_the_window_has_already_closed() -> None:
    line = render([waiting()], at("22:55:40"))

    assert f"expires {EXPIRES_AT} (passed 4m ago)" in line


def test_an_older_worker_that_reports_no_default_is_not_given_one() -> None:
    """A worker from before the field answers without it, and the list still reads."""
    document = dataclasses.asdict(waiting())
    document.pop("default_choice", None)
    document["choices"] = ["RETRY", "KILL"]

    item = escalations._as_open_escalation(document)

    assert item.default_choice is None
    listed = render([item], at("21:51:21"))
    assert "choices: RETRY, KILL; the node waits for the answer" in listed
    assert "silence" not in listed


@pytest.mark.parametrize(
    ("clock", "remainder"),
    [
        ("22:50:30", "(in 40s)"),
        ("20:46:00", "(in 2h05m)"),
        ("22:51:10", "(passed 0s ago)"),
    ],
)
def test_the_remainder_is_rounded_down_and_never_up(clock: str, remainder: str) -> None:
    assert expiry_phrase(EXPIRES_AT, at(clock)) == f"{EXPIRES_AT} {remainder}"


def test_a_window_of_days_is_said_in_days() -> None:
    assert expiry_phrase("2026-09-02T02:00:00Z", at("22:00:00")).endswith("(in 2d04h)")


@pytest.mark.parametrize("unread", ["", "soon", "2026-08-30T22:51:10"])
def test_an_instant_that_cannot_be_compared_is_printed_as_it_is(unread: str) -> None:
    """No zone is no comparison: guessing one would be hours wrong in silence."""
    assert expiry_phrase(unread, at("21:51:21")) == unread
    assert seconds_left(unread, at("21:51:21")) is None


def test_the_json_remainder_is_signed_seconds() -> None:
    assert seconds_left(EXPIRES_AT, at("22:51:00")) == 10
    assert seconds_left(EXPIRES_AT, at("22:51:20")) == -10


# ============================================================================
# EVIDENCE — pasted verbatim (constitution VIII / D-037)
# ============================================================================

TEST_SERVER_HAS_NO_VISIBILITY_API = """
$ uv run python probe_list.py     # two workflows running on the time-skipping server
query='WorkflowType = "Waiter"' -> ERROR RPCError: Method temporal.api.workflowservice.v1.WorkflowService/ListWorkflowExecutions is unimplemented
query='ExecutionStatus = "Running"' -> ERROR RPCError: Method temporal.api.workflowservice.v1.WorkflowService/ListWorkflowExecutions is unimplemented
query='WorkflowType = "Waiter" AND ExecutionStatus = "Running"' -> ERROR RPCError: Method temporal.api.workflowservice.v1.WorkflowService/ListWorkflowExecutions is unimplemented
query='' -> ERROR RPCError: Method temporal.api.workflowservice.v1.WorkflowService/ListWorkflowExecutions is unimplemented
query peek: waiting
h1 result: answered
after-list ERROR RPCError Method temporal.api.workflowservice.v1.WorkflowService/ListWorkflowExecutions is unimplemented
h2 result (timer skip): expired
"""

RED_BEFORE_THE_IMPLEMENTATION = """
Written before `factory/escalation/client.py` and the `escalations` noun exist.

$ uv run pytest tests/test_escalation_workflow.py tests/test_ergane_escalations.py -q
tests/test_ergane_escalations.py:49: in <module>
    from factory.escalation import client as escalations
E   ImportError: cannot import name 'escalations' from 'factory.notify'
    (.../factory/notify/__init__.py)
=========================== short test summary info ============================
ERROR tests/test_escalation_workflow.py
ERROR tests/test_ergane_escalations.py
!!!!!!!!!!!!!!!!!!! Interrupted: 2 errors during collection !!!!!!!!!!!!!!!!!!!!
2 errors in 0.11s
"""

MUTATIONS = """
The mutation this file exists for: `open_escalations` re-implemented as the
store scrape FR-008 forbids — `pending_escalations()` mapped onto
`OpenEscalation`, with `history_summary` standing in for the question. It is
the most plausible wrong implementation, not a strawman: it is what
`ergane build resolve` already does one epic at a time, and the sentence
"every unanswered escalation appears with its question and its deadline" is
satisfied by it.

Both seeded facts fire, in opposite directions.

$ uv run pytest tests/test_ergane_escalations.py -q --tb=line
.FF                                                                      [100%]
E   AssertionError: assert {'4afd69f7b07...abab12345678'} == {'4afd69f7b07...8b6d0238d7e9'}
      Extra items in the left set:
      'abab12345678'
      Extra items in the right set:
      '8b6d0238d7e9'
.../tests/test_ergane_escalations.py:197: AssertionError

E   AssertionError: assert 'us2 has exhausted its ladder - retry, kill, or pause the epic?' in
    'abab12345678  027-gate-suite-fake-time/us2  expires 2026-08-06T15:55:00Z  a node that finished over a week ago\\n
     2eab1...-workflow/us2   expires 2026-08-16T15:37:19Z  attempt 1 FAIL (gates)\\nattempt 2 FAIL (judge)\\nattempt 3 FAIL (gates)\\n'
.../tests/test_ergane_escalations.py:254: AssertionError
FAILED tests/test_ergane_escalations.py::test_open_escalations_reports_workflows_and_not_the_store
FAILED tests/test_ergane_escalations.py::test_ergane_escalations_list_prints_what_is_waiting
2 failed, 1 passed in 1.14s

Read the second failure's actual output rather than the assertion: the operator
is being shown `abab12345678  027-gate-suite-fake-time/us2  expires
2026-08-06T15:55:00Z`, an escalation for a node that finished over a week ago,
and the escalation that is genuinely waiting has lost its question to a wall of
attempt history. That is the live store's `idx_esc_pending`, printed.
"""


FINAL_SUITE = """
$ uv run pytest -q
2673 passed, 44 skipped, 4 warnings in 290.23s (0:04:50)
"""
