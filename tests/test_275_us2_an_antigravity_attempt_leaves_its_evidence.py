"""275-US2: an Antigravity attempt runs and leaves its evidence.

Every scenario drives `run_agent_attempt` — the function production calls —
with `tests/stub_agy.py` standing in for `agy` on the host backend. The stub
replays the event shapes 275 measured: NDJSON on stdout, text on stderr, and
exit 0 on every outcome, including a failed result and a missing login.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from dataclasses import replace
from typing import Any, Callable

import pytest
from temporalio.testing import ActivityEnvironment

from factory.activities.agent_activities import run_agent_attempt
from factory.usage.models import Termination
from factory.workgraph.adapter import ATTEMPT_ARCHIVE_ENV, transcript_dir
from factory.workgraph.models import AttemptContext
from tests.stub_agy import AUTH_REQUIRED, CONVERSATION_ID, USAGE, install_as, last_invocation, write_control

EPIC = "275-an-antigravity-attempt-leaves-its-evidence"
NODE = "us2"
ATTEMPT = 2
SESSION_ID = "f8a2c4e6-1b3d-4f5a-9c8e-7b6d5a4c3e2f"
PROMPT = "You are the implementer persona.\n\n## Scope\n\nImplement US2.\n"
EVENTS_NAME = "antigravity-events.jsonl"
STDERR_NAME = "antigravity-stderr.log"


@pytest.fixture(autouse=True)
def agy_bin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`tests/stub_agy.py` where `agy` would be found, ahead of anything real."""
    install_as(tmp_path / "bin", "agy")
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}")


@pytest.fixture
def factory_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / ".ergane"
    monkeypatch.setenv("ERGANE_ROOT", str(root))
    return root


@pytest.fixture(autouse=True)
def worker_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A scratch HOME carrying no credential any launch could really use."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-master-must-never-reach-an-agent")
    return home


@pytest.fixture
def worktree(tmp_path: Path) -> Path:
    path = tmp_path / "worktrees" / EPIC / NODE
    path.mkdir(parents=True)
    return path


@pytest.fixture
def node_home(factory_root: Path) -> Path:
    from factory.workgraph.adapter import home_path

    return home_path(factory_root, EPIC, NODE)


@pytest.fixture
def context(worktree: Path, node_home: Path, target_repo: Callable[..., Path]) -> AttemptContext:
    return AttemptContext(
        epic_id=EPIC,
        node_id=NODE,
        attempt=ATTEMPT,
        prompt=PROMPT,
        worktree_path=str(worktree),
        home_path=str(node_home),
        proxy_url="http://litellm.test:4000",
        virtual_key="sk-virtual-275-us2",
        model_alias="gemini-4-neon",
        session_id=SESSION_ID,
        timeout_s=60,
        target_repo=str(target_repo("passing")),
        agent="antigravity",
        route="subscription",
    )


def archive(factory_root: Path) -> Path:
    return transcript_dir(factory_root, EPIC, NODE, ATTEMPT)


async def run(context: AttemptContext) -> Termination:
    result = await ActivityEnvironment().run(run_agent_attempt, context)
    assert result.transcript_path == str(archive(Path(os.environ["ERGANE_ROOT"])))
    return result.termination


def user_line(prompt: str) -> bytes:
    return json.dumps({"event": "user", "message": {"content": prompt}}).encode() + b"\n"


def steps(*step_types: str) -> list[dict[str, Any]]:
    return [
        {"type": "step_update", "step_update": {"step_index": index, "state": "DONE", "step_type": step_type}}
        for index, step_type in enumerate(step_types)
    ]


def result(status: str, **fields: Any) -> dict[str, Any]:
    return {"type": "result", "result": {"conversation_id": CONVERSATION_ID, "status": status, **fields}}


def usage_document(factory_root: Path) -> dict[str, Any]:
    return json.loads((archive(factory_root) / f"usage-{SESSION_ID}.json").read_text())


# --- US2-S1, US2-S2: the prompt arrives as one line, then end of input ---------


@pytest.mark.parametrize("size", [len(PROMPT), 131_073])
async def test_the_child_receives_one_user_line_then_end_of_input(
    context: AttemptContext, worktree: Path, node_home: Path, factory_root: Path, size: int
) -> None:
    prompt = PROMPT if size == len(PROMPT) else "x" * (size - len(PROMPT)) + PROMPT

    termination = await run(replace(context, prompt=prompt))

    assert termination == Termination.COMPLETED
    assert last_invocation(worktree)["stdin"] == user_line(prompt)


# --- US2-S3: the stream, the diagnostics and the final text --------------------


async def test_stdout_and_stderr_are_archived_under_the_runners_own_names(
    context: AttemptContext, worktree: Path, node_home: Path, factory_root: Path
) -> None:
    events = [{"type": "init", "cwd": "/tmp"}, *steps("agent_response"), result("SUCCESS", response="Done.")]
    write_control(node_home, events=events, stderr="agy: diagnostic\n")

    assert await run(context) == Termination.COMPLETED

    folder = archive(factory_root)
    assert (folder / EVENTS_NAME).read_bytes() == "".join(f"{json.dumps(event)}\n" for event in events).encode()
    assert (folder / STDERR_NAME).read_bytes() == b"agy: diagnostic\n"
    assert not (folder / "codex-events.jsonl").exists()
    assert not (folder / "codex-stderr.log").exists()
    assert (folder / "stdout.log").read_bytes() == b"Done.\n"


def test_a_line_that_is_not_a_json_object_is_skipped(tmp_path: Path) -> None:
    """The stream is read by splitting bytes; a malformed or truncated line is not fatal."""
    from factory.workgraph.adapter import AntigravityAdapter

    adapter = AntigravityAdapter()
    (tmp_path / EVENTS_NAME).write_bytes(
        b'not json\n[1, 2]\n{"type":"step_update","step_update":{"step_type":"tool"}}\n{"type":"res'
    )

    assert adapter._antigravity_events({ATTEMPT_ARCHIVE_ENV: str(tmp_path)}) == [
        {"type": "step_update", "step_update": {"step_type": "tool"}}
    ]
    assert adapter._turn_happened(None, tmp_path, {ATTEMPT_ARCHIVE_ENV: str(tmp_path)}) is True
    assert adapter._result_unsuccessful({ATTEMPT_ARCHIVE_ENV: str(tmp_path)}) is True
    assert adapter._antigravity_events({ATTEMPT_ARCHIVE_ENV: str(tmp_path / "missing")}) == []


async def test_a_stream_with_no_result_writes_no_final_text(
    context: AttemptContext, node_home: Path, factory_root: Path
) -> None:
    write_control(node_home, events=[{"type": "init"}])

    termination = await run(context)

    assert termination == Termination.AGENT_ERROR
    assert (archive(factory_root) / "stdout.log").read_bytes() == b""


def test_a_final_text_write_that_fails_is_not_the_attempts_failure(tmp_path: Path) -> None:
    from factory.workgraph.adapter import AntigravityAdapter

    adapter = AntigravityAdapter()
    (tmp_path / EVENTS_NAME).write_text(json.dumps(result("SUCCESS", response="Done.")) + "\n")
    (tmp_path / "stdout.log").mkdir()

    adapter._archive_final_message({ATTEMPT_ARCHIVE_ENV: str(tmp_path)}, tmp_path)

    assert (tmp_path / "stdout.log").is_dir()


# --- US2-S4: a turn is an agent response or a tool step ------------------------


@pytest.mark.parametrize(
    ("step_types", "expected"),
    [
        (("agent_response",), Termination.AGENT_ERROR),
        (("tool",), Termination.AGENT_ERROR),
        (("user_input",), Termination.PRE_AGENT_FAILURE),
        ((), Termination.PRE_AGENT_FAILURE),
    ],
)
async def test_only_an_agent_response_or_tool_step_is_a_turn(
    context: AttemptContext, node_home: Path, step_types: tuple[str, ...], expected: Termination
) -> None:
    """A non-zero exit is classified by the turn: a turn is the story's failure, no turn is pre-agent."""
    write_control(node_home, events=[{"type": "init"}, *steps(*step_types)], exit_code=1)

    assert await run(context) == expected


# --- US2-S5: exit 0 is a completion only behind a SUCCESS result ---------------


async def test_exit_zero_behind_a_success_result_is_completed(
    context: AttemptContext, node_home: Path, factory_root: Path
) -> None:
    write_control(node_home)

    assert await run(context) == Termination.COMPLETED


@pytest.mark.parametrize(
    "events",
    [
        [*steps("agent_response"), result("ERROR", response="the gate failed", error="gate")],
        [*steps("agent_response"), result("CANCELED")],
        [*steps("agent_response")],
        [],
    ],
    ids=["error", "canceled", "no-result", "empty"],
)
async def test_exit_zero_without_a_success_result_is_not_completed(
    context: AttemptContext, node_home: Path, events: list[dict[str, Any]]
) -> None:
    write_control(node_home, events=events)

    assert await run(context) == Termination.AGENT_ERROR


# --- US2-S6: a logged-out runner is an authentication failure ------------------


@pytest.mark.parametrize("stderr_text", [f"{AUTH_REQUIRED}\nhttps://accounts.google.com/signin\n", "Authentication required"])
async def test_authentication_required_on_stderr_is_an_auth_failure(
    context: AttemptContext, node_home: Path, factory_root: Path, stderr_text: str
) -> None:
    write_control(
        node_home,
        events=[result("ERROR", error="authentication failed or timed out")],
        stderr=stderr_text,
    )

    assert await run(context) == Termination.AUTH_FAILURE
    assert "Authentication required" in (archive(factory_root) / STDERR_NAME).read_text()


# --- US2-S7: the result's usage is the attempt's usage document ---------------


async def test_the_results_usage_becomes_the_usage_document(
    context: AttemptContext, node_home: Path, factory_root: Path
) -> None:
    write_control(node_home)

    assert await run(context) == Termination.COMPLETED
    document = usage_document(factory_root)
    aggregate = document["aggregate"]

    assert document["source"] == "antigravity"
    assert document["status"] == "complete"
    assert document["conversation_id"] == CONVERSATION_ID
    assert aggregate == {
        "prompt_tokens": USAGE["input_tokens"],
        "completion_tokens": USAGE["output_tokens"] + USAGE["thinking_tokens"],
        "cache_read_tokens": USAGE["cache_read_tokens"],
        "cache_write_tokens": None,
        "request_count": None,
        "spend_usd": 0.0,
    }


async def test_a_result_without_integer_counts_is_not_complete(
    context: AttemptContext, node_home: Path, factory_root: Path
) -> None:
    write_control(node_home, events=[result("SUCCESS", usage={**USAGE, "input_tokens": True})])

    await run(context)

    assert usage_document(factory_root)["status"] == "partial"


@pytest.mark.parametrize("events", [[{"type": "init"}, *steps("agent_response")], []], ids=["no-result", "empty"])
async def test_a_stream_with_no_result_is_unknown_usage_never_zero(
    context: AttemptContext, node_home: Path, factory_root: Path, events: list[dict[str, Any]]
) -> None:
    write_control(node_home, events=events)

    await run(context)

    document = usage_document(factory_root)
    assert document["status"] == "unknown"
    assert document["source"] == "antigravity"
    assert document["conversation_id"] is None
    assert document["aggregate"] == {
        "prompt_tokens": None,
        "completion_tokens": None,
        "cache_read_tokens": None,
        "cache_write_tokens": None,
        "request_count": None,
        "spend_usd": 0.0,
    }


# --- packets: the raw stream stays private --------------------------------------


async def test_a_packet_excludes_the_antigravity_raw_files(tmp_path: Path) -> None:
    from factory.attestation.archive import PacketError, _open_bounded, export_packet
    from factory.attestation.archive import ArchiveLimits
    from factory.verify.models import ArtifactType
    from tests.test_attestation_archive import SUBJECT, _capture_artifact, _read_zip, _write

    root = tmp_path / "evidence"
    _write(root)
    raw = root / "artifacts" / "167" / "US3" / EVENTS_NAME
    raw.write_text('{"type":"result","result":{"response":"/home/private/alice/secret"}}\n')
    selector = _capture_artifact(
        root, 11, raw, kind=ArtifactType.OPAQUE, declared_path=EVENTS_NAME
    )

    packet = export_packet(root, SUBJECT, output=root / "raw.zip", selectors=(selector,))

    assert packet.items[0].status == "refused"
    assert "raw CLI transcript" in packet.items[0].reason
    assert b"alicesecret" not in b"".join(_read_zip(root / "raw.zip")[1].values())
    with pytest.raises(PacketError, match="raw CLI transcripts are excluded"):
        _open_bounded(
            root / "artifacts" / "167" / "US3" / ".antigravity" / "events.jsonl",
            root / "artifacts",
            ArchiveLimits(),
        )
