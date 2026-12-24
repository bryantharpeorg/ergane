"""A page an operator can no longer answer stops showing buttons.

Only a button press used to edit a page. An escalation that expired, that was
answered with `ergane build resolve`, or whose epic was stopped left its page on
the phone with every button live, while `ergane escalations list` said nothing
was open. The bridge now looks for such pages on a timer. These tests drive that
look with a scratch store, a stand-in bot and a stand-in Temporal client.
"""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Iterator

import pytest
from telegram.error import BadRequest, NetworkError, TimedOut
from temporalio.client import WorkflowExecutionStatus
from temporalio.service import RPCError, RPCStatusCode

from factory.notify import service
from factory.notify.service import BridgeOutcome, CallbackBridge
from factory.verify import store
from factory.verify.models import EscalationChoice, EscalationRecord

from tests.test_notify import RESOLVED_AT, FakeUpdate, make_escalation, press as press_unseen

CHAT_ID = "-1001234"
MESSAGE_ID = 77
PAGE_ID = "0123456789ab"
OTHER_ID = "ba9876543210"

ENDED = [status for status in WorkflowExecutionStatus if status.name not in {"RUNNING", "CONTINUED_AS_NEW"}]


class FakeTemporal:
    """Answers `describe` for the workflows it was told about, and takes signals."""

    def __init__(self) -> None:
        self.answers: dict[str, WorkflowExecutionStatus | Exception] = {}
        self.on_describe: Callable[[], None] = lambda: None

    def get_workflow_handle(self, workflow_id: str) -> Any:
        async def describe(**_kwargs: Any) -> Any:
            answer = self.answers[workflow_id]
            self.on_describe()
            if isinstance(answer, Exception):
                raise answer
            return SimpleNamespace(status=answer)

        async def signal(*_args: Any, **_kwargs: Any) -> None:
            return None

        return SimpleNamespace(describe=describe, signal=signal)


class FakeBot:
    """Records every edit, or refuses it.

    Like Telegram, it refuses an edit that would change nothing.
    """

    def __init__(self) -> None:
        self.edits: list[tuple[int, str]] = []
        self.refusals: dict[int, Exception] = {}
        self.tried: list[int] = []
        self.loses_an_answer = False

    async def edit_message_text(
        self, text: str, *, chat_id: Any, message_id: int, reply_markup: Any = None
    ) -> None:
        self.tried.append(message_id)
        if message_id in self.refusals:
            raise self.refusals[message_id]
        assert chat_id == CHAT_ID
        # Leaving the keyboard out is what takes the buttons away.
        assert reply_markup is None
        if dict(self.edits).get(message_id) == text:
            raise BadRequest(
                "Message is not modified: specified new message content and reply "
                "markup are exactly the same as a current content and reply markup "
                "of the message"
            )
        self.edits.append((message_id, text))
        if self.loses_an_answer:
            self.loses_an_answer = False
            raise TimedOut()


def rpc_error(status: RPCStatusCode) -> RPCError:
    return RPCError("the server said so", status, b"")


def answer_name(answer: WorkflowExecutionStatus | RPCError) -> str:
    return (answer.status if isinstance(answer, RPCError) else answer).name


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "verification.db"


@pytest.fixture
def conn(db_path: Path) -> Iterator[sqlite3.Connection]:
    with closing(store.connect(db_path)) as connection:
        yield connection


@pytest.fixture
def temporal() -> FakeTemporal:
    return FakeTemporal()


@pytest.fixture
def bot(monkeypatch: pytest.MonkeyPatch) -> FakeBot:
    monkeypatch.setenv(service.CHAT_ID_ENV, CHAT_ID)
    return FakeBot()


@pytest.fixture
def bridge(db_path: Path, temporal: FakeTemporal) -> CallbackBridge:
    return CallbackBridge(
        db_path=db_path, client=temporal, now=lambda: RESOLVED_AT, authorized_responders=()
    )


def a_page(
    conn: sqlite3.Connection, escalation_id: str = PAGE_ID, message_id: int | None = MESSAGE_ID
) -> EscalationRecord:
    """One delivered page, recorded the way the send activity records it."""
    record = make_escalation(
        escalation_id=escalation_id, workflow_id=escalation_id, delivered=False
    )
    store.insert_escalation(conn, record)
    store.mark_delivered(conn, escalation_id, message_id)
    return record


def press(choice: EscalationChoice, message_id: int = MESSAGE_ID) -> FakeUpdate:
    """A press on the page that `message_id` is."""
    update = press_unseen(choice)
    update.callback_query.message = SimpleNamespace(message_id=message_id)
    return update


async def look(bridge: CallbackBridge, bot: FakeBot, times: int = 1) -> None:
    for _ in range(times):
        await bridge.retire_pages(service.page_editor(bot, CHAT_ID))


# --- through the runnable service ------------------------------------------


class FakeApplication:
    """The three things `run_bridge` asks of the library: enter, poll, stop."""

    def __init__(self, bot: FakeBot) -> None:
        self.bot = bot
        self.updater = self
        self.polling = False

    async def __aenter__(self) -> FakeApplication:
        return self

    async def __aexit__(self, *_exc: object) -> None:
        return None

    def add_handler(self, _handler: Any) -> None:
        return None

    async def start(self) -> None:
        return None

    async def start_polling(self) -> None:
        self.polling = True

    async def stop(self) -> None:
        self.polling = False


async def test_the_running_bridge_retires_a_page_nobody_pressed(
    bridge: CallbackBridge,
    bot: FakeBot,
    conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from telegram.ext import Application

    store.insert_escalation(conn, make_escalation(delivered=False))
    conn.execute("UPDATE escalations SET delivered = 1, message_id = ?", (MESSAGE_ID,))
    conn.commit()
    store.expire_escalation(conn, PAGE_ID, resolved_at=RESOLVED_AT)
    application = FakeApplication(bot)
    builder = SimpleNamespace(
        token=lambda _token: SimpleNamespace(build=lambda: application)
    )
    monkeypatch.setattr(Application, "builder", lambda: builder)

    running = asyncio.create_task(service.run_bridge(bridge, "not-a-real-token"))
    try:
        for _ in range(500):
            if bot.edits or running.done():
                break
            await asyncio.sleep(0.01)
        assert [message for message, _ in bot.edits] == [MESSAGE_ID]
        assert application.polling and not running.done()
    finally:
        running.cancel()
        await asyncio.gather(running, return_exceptions=True)
    assert not application.polling


async def test_a_look_that_fails_does_not_end_the_looking(
    bridge: CallbackBridge, bot: FakeBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    looks: list[int] = []
    second = asyncio.Event()

    async def fails(_edit: Any) -> None:
        looks.append(1)
        if len(looks) == 2:
            second.set()
        raise sqlite3.OperationalError("the disk is gone")

    monkeypatch.setattr(bridge, "retire_pages", fails)

    looking = asyncio.create_task(service.keep_retiring_pages(bridge, bot, interval_s=0))
    try:
        await asyncio.wait_for(second.wait(), timeout=30)
        assert not looking.done()
    finally:
        looking.cancel()
        await asyncio.gather(looking, return_exceptions=True)


async def test_without_a_chat_the_bridge_says_so_and_looks_no_further(
    bridge: CallbackBridge,
    bot: FakeBot,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.delenv(service.CHAT_ID_ENV)

    await asyncio.wait_for(service.keep_retiring_pages(bridge, bot), timeout=30)

    assert service.CHAT_ID_ENV in caplog.text


# --- which pages are retired, and what they then say -------------------------


@pytest.mark.parametrize(
    ("settle", "said"),
    [
        (
            lambda conn: store.expire_escalation(conn, PAGE_ID, resolved_at=RESOLVED_AT),
            "EXPIRED",
        ),
        (
            lambda conn: store.resolve_escalation(
                conn, PAGE_ID, EscalationChoice.KILL, resolved_at=RESOLVED_AT
            ),
            "Resolved: KILL.",
        ),
    ],
    ids=["expired", "answered from the command line"],
)
async def test_a_settled_page_is_retired_once(
    settle: Callable[[sqlite3.Connection], bool],
    said: str,
    bridge: CallbackBridge,
    bot: FakeBot,
    conn: sqlite3.Connection,
) -> None:
    record = a_page(conn)
    assert settle(conn)

    await look(bridge, bot, times=2)

    [(message_id, text)] = bot.edits
    assert message_id == MESSAGE_ID
    assert said in text
    # Nothing in the row says a button was pressed, and nobody pressed one.
    assert "button" not in text
    assert record.node_id in text and record.history_summary in text


@pytest.mark.parametrize("ended", [*ENDED, rpc_error(RPCStatusCode.NOT_FOUND)], ids=answer_name)
async def test_a_page_nothing_is_waiting_on_is_retired_once(
    ended: WorkflowExecutionStatus | Exception,
    bridge: CallbackBridge,
    temporal: FakeTemporal,
    bot: FakeBot,
    conn: sqlite3.Connection,
) -> None:
    """A stopped epic cancels its escalation and leaves the row pending."""
    a_page(conn)
    temporal.answers[PAGE_ID] = ended

    await look(bridge, bot, times=2)

    [(message_id, text)] = bot.edits
    assert message_id == MESSAGE_ID
    assert "no answer is needed" in text
    # The row is evidence of what was answered, and nothing was.
    record = store.get_escalation(conn, PAGE_ID)
    assert record is not None and record.resolution is None


@pytest.mark.parametrize(
    "unproven",
    [
        WorkflowExecutionStatus.RUNNING,
        rpc_error(RPCStatusCode.UNAVAILABLE),
        rpc_error(RPCStatusCode.PERMISSION_DENIED),
    ],
    ids=answer_name,
)
async def test_a_page_that_may_still_be_answered_keeps_its_buttons(
    unproven: WorkflowExecutionStatus | Exception,
    bridge: CallbackBridge,
    temporal: FakeTemporal,
    bot: FakeBot,
    conn: sqlite3.Connection,
) -> None:
    a_page(conn)
    temporal.answers[PAGE_ID] = unproven
    # A page that cannot be judged must not hide the one after it.
    a_page(conn, OTHER_ID, MESSAGE_ID + 1)
    temporal.answers[OTHER_ID] = WorkflowExecutionStatus.TERMINATED

    await look(bridge, bot)

    assert [message for message, _ in bot.edits] == [MESSAGE_ID + 1]


@pytest.mark.parametrize(
    ("deadline", "now"),
    [
        ("2026-08-04T12:00:00Z", "2026-08-04T11:01:00Z"),
        # The workflow's own timer has not quite run out yet.
        ("2026-08-04T12:00:00Z", "2026-08-04T12:00:01Z"),
        ("not an instant", RESOLVED_AT),
    ],
    ids=["its hour is running", "its hour has only just ended", "its deadline is unreadable"],
)
async def test_a_workflow_temporal_does_not_know_may_still_be_waiting(
    deadline: str,
    now: str,
    db_path: Path,
    temporal: FakeTemporal,
    bot: FakeBot,
    conn: sqlite3.Connection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A bridge in the wrong namespace is told that no workflow exists.

    Closing the page would tell the operator that no answer is needed while the
    workflow goes on to apply its default, and the buttons cannot be put back.
    """
    a_page(conn)
    conn.execute("UPDATE escalations SET expires_at = ?", (deadline,))
    conn.commit()

    def bridge() -> CallbackBridge:
        return CallbackBridge(
            db_path=db_path, client=temporal, now=lambda: now, authorized_responders=()
        )

    temporal.answers[PAGE_ID] = rpc_error(RPCStatusCode.NOT_FOUND)
    await look(bridge(), bot, times=2)

    assert bot.tried == []
    assert PAGE_ID in caplog.text and "namespace" in caplog.text

    # Put right and restarted, the bridge still has a page that a press can answer.
    temporal.answers[PAGE_ID] = WorkflowExecutionStatus.RUNNING
    put_right = bridge()
    await look(put_right, bot)
    assert bot.tried == []
    assert await put_right.handle(press(EscalationChoice.RETRY)) is BridgeOutcome.RESOLVED


async def test_a_page_answered_while_its_workflow_was_ending_says_the_answer(
    bridge: CallbackBridge,
    temporal: FakeTemporal,
    bot: FakeBot,
    conn: sqlite3.Connection,
) -> None:
    """The row settles just before the workflow closes, so a row read before the
    workflow was asked is out of date by the time the workflow says it ended."""
    a_page(conn)
    temporal.answers[PAGE_ID] = WorkflowExecutionStatus.COMPLETED
    temporal.on_describe = lambda: store.resolve_escalation(
        conn, PAGE_ID, EscalationChoice.RETRY, resolved_at=RESOLVED_AT
    )

    await look(bridge, bot)

    [(_, text)] = bot.edits
    assert "Resolved: RETRY." in text


async def test_a_page_with_no_message_on_record_is_left_alone(
    bridge: CallbackBridge, bot: FakeBot, conn: sqlite3.Connection
) -> None:
    """Every page sent before its message id was kept, and every other transport."""
    a_page(conn, message_id=None)
    store.expire_escalation(conn, PAGE_ID, resolved_at=RESOLVED_AT)

    await look(bridge, bot)

    assert bot.tried == []


async def test_looking_creates_no_store(
    bridge: CallbackBridge, bot: FakeBot, db_path: Path
) -> None:
    await look(bridge, bot)

    assert not db_path.exists()


# --- a press, and the looking beside it ---------------------------------------


async def test_a_pressed_page_is_not_edited_again(
    bridge: CallbackBridge, bot: FakeBot, conn: sqlite3.Connection
) -> None:
    a_page(conn)
    update = press(EscalationChoice.RETRY)

    assert await bridge.handle(update) is BridgeOutcome.RESOLVED
    await look(bridge, bot)

    assert len(update.callback_query.edits) == 1
    assert bot.tried == []


@pytest.mark.parametrize("sent_again", ["before the press", "after the press"])
async def test_a_page_sent_twice_loses_the_buttons_of_the_second_too(
    bridge: CallbackBridge, bot: FakeBot, conn: sqlite3.Connection, sent_again: str
) -> None:
    """A worker that dies between the send and its report sends the page again."""
    second = MESSAGE_ID + 1
    a_page(conn)
    if sent_again == "before the press":
        store.mark_delivered(conn, PAGE_ID, second)

    assert await bridge.handle(press(EscalationChoice.RETRY)) is BridgeOutcome.RESOLVED
    if sent_again == "after the press":
        store.mark_delivered(conn, PAGE_ID, second)
    await look(bridge, bot, times=2)

    assert bot.tried == [second]


async def test_a_press_in_progress_keeps_its_page_to_itself(
    bridge: CallbackBridge, bot: FakeBot, conn: sqlite3.Connection
) -> None:
    """The row is settled before the press edits its page, and a look can fall
    between the two."""
    a_page(conn)
    update = press(EscalationChoice.RETRY)
    answer = update.callback_query.answer

    async def answer_slowly(text: str | None = None, **kwargs: Any) -> None:
        await look(bridge, bot)
        await answer(text, **kwargs)

    update.callback_query.answer = answer_slowly

    assert await bridge.handle(update) is BridgeOutcome.RESOLVED

    assert len(update.callback_query.edits) == 1
    assert bot.tried == []


async def test_a_press_that_could_not_edit_its_page_leaves_it_to_the_looking(
    bridge: CallbackBridge, bot: FakeBot, conn: sqlite3.Connection
) -> None:
    a_page(conn)
    update = press(EscalationChoice.RETRY)

    async def refuse(*_args: Any, **_kwargs: Any) -> None:
        raise NetworkError("down")

    update.callback_query.edit_message_text = refuse

    assert await bridge.handle(update) is BridgeOutcome.RESOLVED
    await look(bridge, bot, times=2)

    [(_, text)] = bot.edits
    assert "Resolved: RETRY." in text


# --- when the transport will not edit ---------------------------------------


async def test_a_refused_edit_is_tried_a_few_times_and_blocks_no_other_page(
    bridge: CallbackBridge,
    bot: FakeBot,
    conn: sqlite3.Connection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A page its reader deleted can never be edited."""
    a_page(conn)
    a_page(conn, OTHER_ID, MESSAGE_ID + 1)
    for escalation_id in (PAGE_ID, OTHER_ID):
        store.expire_escalation(conn, escalation_id, resolved_at=RESOLVED_AT)
    bot.refusals[MESSAGE_ID] = BadRequest("no")

    await look(bridge, bot, times=service.PAGE_EDIT_TRIES + 5)

    assert bot.tried.count(MESSAGE_ID) == service.PAGE_EDIT_TRIES
    assert [message for message, _ in bot.edits] == [MESSAGE_ID + 1]
    assert PAGE_ID in caplog.text


async def test_an_outage_uses_up_no_tries(
    bridge: CallbackBridge, bot: FakeBot, conn: sqlite3.Connection
) -> None:
    a_page(conn)
    store.expire_escalation(conn, PAGE_ID, resolved_at=RESOLVED_AT)
    bot.refusals[MESSAGE_ID] = NetworkError("down")

    await look(bridge, bot, times=service.PAGE_EDIT_TRIES + 5)
    assert bot.edits == []
    bot.refusals.clear()
    await look(bridge, bot)

    assert [message for message, _ in bot.edits] == [MESSAGE_ID]


async def test_an_edit_whose_answer_was_lost_is_found_to_have_landed(
    bridge: CallbackBridge, bot: FakeBot, conn: sqlite3.Connection
) -> None:
    a_page(conn)
    store.expire_escalation(conn, PAGE_ID, resolved_at=RESOLVED_AT)
    bot.loses_an_answer = True

    await look(bridge, bot, times=4)

    # The edit that landed, and the one that found it had.
    assert bot.tried == [MESSAGE_ID, MESSAGE_ID]
    assert store.live_pages(conn) == {}


async def test_an_edit_that_could_not_be_written_down_is_found_to_have_landed(
    bridge: CallbackBridge,
    bot: FakeBot,
    conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    a_page(conn)
    store.expire_escalation(conn, PAGE_ID, resolved_at=RESOLVED_AT)

    def locked(*_args: Any, **_kwargs: Any) -> None:
        raise sqlite3.OperationalError("database is locked")

    with monkeypatch.context() as patched:
        patched.setattr(service, "mark_page_retired", locked)
        with pytest.raises(sqlite3.OperationalError):
            await look(bridge, bot)
    await look(bridge, bot, times=3)

    assert bot.tried == [MESSAGE_ID, MESSAGE_ID]
    assert store.live_pages(conn) == {}
