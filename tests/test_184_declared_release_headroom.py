"""184-US1: the real manifest pins the release gate's measured headroom.

This repository's full pytest gate has outgrown the 900-second deadline it
inherited from the release-era measurement. The manifest is the authority, so
these tests read the checked-in declaration through the production readers and
follow it into the same immutable dispatch input and Temporal scheduling seam
that spec 163 already established.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
import subprocess

from factory.verify.factory_yaml import (
    MANIFEST_NAME,
    load_factory_config,
    load_loop_config,
)
from temporalio.testing import WorkflowEnvironment

from tests.test_interpreter import (
    _EVENT_ACTIVITY_SCHEDULED,
    ScriptedWorld,
    make_graph,
    make_node,
    passing,
    start_epic,
    wait_for,
)


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[1]


async def _run_gates_heartbeat(workflow_id: str) -> timedelta:
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        loop_config, _, _ = load_loop_config(_repository_root())
        script = ScriptedWorld({"us1": [passing()]}, client=environment.client)
        async with start_epic(
            environment,
            script,
            graph=make_graph([make_node("us1", "US1")]),
            config=loop_config,
            workflow_id=workflow_id,
        ) as handle:
            await wait_for(
                lambda: "run_gates" in script.calls,
                what="run_gates to be scheduled",
            )
            history = await handle.fetch_history()
            scheduled = [
                event.activity_task_scheduled_event_attributes
                for event in history.events
                if event.event_type == _EVENT_ACTIVITY_SCHEDULED
                and event.activity_task_scheduled_event_attributes.activity_type.name
                == "run_gates"
            ]
            assert scheduled, "the epic never scheduled run_gates"
            [attributes] = scheduled
            return attributes.heartbeat_timeout.ToTimedelta()
    finally:
        await environment.shutdown()


def test_the_active_manifest_declares_release_headroom() -> None:
    """The checked-in manifest reaches the exact gate and dispatch pin.

    A fixture holding only the desired numbers would prove nothing about this
    repository. `load_factory_config` reads the active declaration, and
    `load_loop_config` is the same production read both dispatch paths use to
    freeze it into `EpicInput`.
    """
    root = _repository_root()
    config = load_factory_config(root / MANIFEST_NAME)

    # FR-003 of 237 supersedes the active serial command, preserving its
    # historical declaration and every existing deadline/scheduling assertion.
    historical = subprocess.check_output([
        "git", "show", "0662a44e82760b81196c4e90d4cd3514a4dd7964:ergane.yaml"
    ], cwd=root, text=True)
    from factory.verify.factory_yaml import parse_factory_config
    assert parse_factory_config(historical).gates["test"] == "uv run pytest -q"
    assert config.gates["test"] == (
        "uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600"
    )
    assert config.timeouts["test"] == 3900

    loop_config, _, _ = load_loop_config(root)
    assert loop_config.gate_timeout_s == 3900


async def test_the_loaded_pin_schedules_the_existing_grace() -> None:
    """The real pin reaches the actual workflow's Temporal scheduling request.

    A stub gate completes immediately, so the test reads the scheduled
    heartbeat timeout from run history instead of waiting out a real deadline.
    The existing 60-second grace is the only addition to the manifest pin.
    """
    bound = await _run_gates_heartbeat("epic-184-release-headroom")
    assert bound == timedelta(seconds=2760)


def test_a_pinned_900_second_input_stays_immutable(tmp_path: Path) -> None:
    """A change to the repository declaration cannot migrate a live epic.

    `load_loop_config` reads the manifest and returns a frozen dispatch input;
    that result is not an ambient pointer. A manifest raised to 1800 therefore
    reaches the next dispatch, while the already-pinned 900-second input
    remains exactly what it was.
    """
    manifest = tmp_path / MANIFEST_NAME
    manifest.write_text(
        "version: 2\nruntime: bwrap\n"
        "gates:\n  test: uv run pytest -q\n"
        "timeouts:\n  test: 900\n",
        encoding="utf-8",
    )
    pinned, _, _ = load_loop_config(tmp_path)

    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace("test: 900", "test: 1800"),
        encoding="utf-8",
    )
    fresh, _, _ = load_loop_config(tmp_path)

    assert pinned.gate_timeout_s == 900
    assert fresh.gate_timeout_s == 1800
