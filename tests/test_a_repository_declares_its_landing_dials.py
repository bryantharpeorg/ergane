"""A repository's `landing:` block sets the landing dials of every epic built in it.

Spec 081 made the dials flags of the two start verbs. The roadmap that `ergane
init` sets up is a Temporal schedule and nobody types a flag at one, so on that
path they were still constants. The manifest is where the ladder's dials already
live, and it is read at every dispatch.
"""

from __future__ import annotations

from argparse import Namespace
from dataclasses import asdict, fields
import json

import pytest
from temporalio.exceptions import ApplicationError

from factory.activities import roadmap_activities
from factory.activities.roadmap_activities import (
    ReadLoopConfigInput,
    ReadLoopConfigResult,
    read_loop_config,
)
from factory.cli.landing import LANDING_DIAL_FLAGS
from factory.cli.errors import OperatorError
from factory.cli.nouns.build import render_status
from factory.mergequeue.models import LANDING_DIAL_FLOORS, LandingConfig
from factory.roadmap.models import SpecState
from factory.roadmap.schedule import RoadmapSchedule
from factory.verify.factory_yaml import (
    FactoryConfigError,
    load_landing_dials,
    load_loop_config,
    parse_factory_config,
)
from factory.verify.models import VerificationConfig
from factory.workgraph.workflow import TASK_QUEUE
from tests import test_landing_dials_reach_the_epic as by_hand
from tests.test_scheduled_epics_carry_the_dials import (  # noqa: F401 - fixtures
    TARGET_REPO,
    _await_dispatches,
    _child_input,
    _corpus,
    _worker,
    env,
    world,
)

MANIFEST = 'version: {version}\nruntime: bwrap\ngates:\n  test: "true"\n{landing}'
BLOCK = "landing: {max_recovery_cycles: 3, stall_after_s: 900}\n"
DECLARED = {"max_recovery_cycles": 3, "stall_after_s": 900}


def manifest(landing: str = "", version: int = 2) -> str:
    return MANIFEST.format(version=version, landing=landing)


# --- the block ----------------------------------------------------------------


def test_the_block_keeps_only_what_the_repository_wrote(tmp_path) -> None:
    """Only the declared dials, so a default can still change under the others."""
    (tmp_path / "ergane.yaml").write_text(manifest(BLOCK))
    assert load_landing_dials(tmp_path) == DECLARED
    assert parse_factory_config(manifest()).landing == {}
    # The other loader's answer is unpacked in three by every caller it has.
    assert len(load_loop_config(tmp_path)) == 3


def test_every_dial_can_be_declared_and_the_command_agrees_on_the_floors() -> None:
    names = {field.name for field in fields(LandingConfig)}
    assert set(LANDING_DIAL_FLOORS) | {"merge_method"} == names == set(LANDING_DIAL_FLAGS.values())
    text = "landing:\n  merge_method: rebase\n" + "".join(
        f"  {name}: {floor}\n" for name, floor in LANDING_DIAL_FLOORS.items())
    assert parse_factory_config(manifest(text)).landing == {
        "merge_method": "rebase", **LANDING_DIAL_FLOORS}

    start = by_hand._start_verb_parser()
    for flag, name in LANDING_DIAL_FLAGS.items():
        if name in LANDING_DIAL_FLOORS:
            floor = LANDING_DIAL_FLOORS[name]
            typed = start.parse_args(["graph.json", flag, str(floor)])
            assert getattr(typed, flag.lstrip("-").replace("-", "_")) == floor
            with pytest.raises(SystemExit):
                start.parse_args(["graph.json", f"{flag}={floor - 1}"])


@pytest.mark.parametrize("block, named", [
    ("landing: {stall_after: 900}\n", "'stall_after'"),
    ("landing: {stall_after_s: 0}\n", "'stall_after_s'"),
    ("landing: {max_recovery_cycles: -1}\n", "'max_recovery_cycles'"),
    ("landing: {max_recovery_cycles: true}\n", "'max_recovery_cycles'"),
    ('landing: {poll_interval_s: "60"}\n', "'poll_interval_s'"),
    ("landing: {merge_method: cherry-pick}\n", "'merge_method'"),
    ("landing: {merge_method: [squash]}\n", "'merge_method'"),
    ("landing: {}\n", "landing"),
    ("landing: 900\n", "landing"),
    ("landing:\n", "landing"),
])
def test_a_dial_that_could_not_be_meant_is_refused_by_name(block, named) -> None:
    with pytest.raises(FactoryConfigError) as refusal:
        parse_factory_config(manifest(block))
    assert "landing" in refusal.value.rule
    assert named in str(refusal.value)


def test_a_version_1_manifest_cannot_declare_it() -> None:
    with pytest.raises(FactoryConfigError) as refusal:
        parse_factory_config(manifest(BLOCK, version=1))
    assert "'landing'" in str(refusal.value)


# --- the roadmap a schedule starts ---------------------------------------------


@pytest.fixture
def read_from(tmp_path, world):  # noqa: F811
    """The activity's own reading of a manifest, for the scripted roadmap world.

    The world puts this seam back when it ends, so it is set and not patched.
    """
    def script(block: str) -> None:
        (tmp_path / "ergane.yaml").write_text(manifest(block))
        roadmap_activities._read_loop_config_runner = lambda target_repo: ReadLoopConfigResult(
            config=VerificationConfig(), verify_order=("gates", "diff_check", "judge"),
            landing=load_landing_dials(tmp_path))
    return script


async def dispatched_by(env, world, specs_root, **typed):  # noqa: F811
    """One child's `EpicInput`, from the arguments a schedule starts a roadmap on."""
    arguments = RoadmapSchedule(
        specs_root=str(specs_root), target_repo=TARGET_REPO, landing_branch="main",
        proxy_url="http://proxy.test/v1", schedule_id="roadmap", workflow_id="roadmap",
        cadence_s=300, max_concurrent_epics=1, max_concurrent_nodes=1,
    ).arguments()
    records: list = []
    async with _worker(env, world, records):
        handle = await env.client.start_workflow(
            "RoadmapWorkflow", {**arguments, **typed},
            id=f"roadmap-{specs_root.name}", task_queue=TASK_QUEUE)
        await _await_dispatches(records, 1)
        await handle.result()
    return _child_input(records[0])


async def test_a_scheduled_roadmaps_epics_land_on_the_repositorys_dials(
    env, tmp_path, world, read_from,  # noqa: F811
) -> None:
    read_from(BLOCK)
    root = _corpus(tmp_path, "scheduled", {"001-alpha": dict(state=SpecState.READY)})

    child = await dispatched_by(env, world, root)

    assert child.landing_config == LandingConfig(**DECLARED)
    # What `ergane build status` marks `set` rather than `default`.
    assert sorted(child.landing_overrides) == sorted(DECLARED)
    nothing_ran = {"epic_state": "RUNNING", "nodes": {},
                   "landing_config": asdict(child.landing_config),
                   "landing_overrides": child.landing_overrides}
    printed = render_status("001-alpha", json.loads(json.dumps(nothing_ran)), "RUNNING")
    marks = {line.split()[0]: line.split()[-1] for line in printed.splitlines()
             if line.strip().startswith("--")}
    assert marks["--stall-after-s"] == marks["--max-recovery-cycles"] == "set"
    assert marks["--merge-method"] == "default"


async def test_a_dial_typed_at_roadmap_start_wins_over_the_repositorys(
    env, tmp_path, world, read_from,  # noqa: F811
) -> None:
    read_from(BLOCK)
    root = _corpus(tmp_path, "typed", {"001-alpha": dict(state=SpecState.READY)})

    child = await dispatched_by(
        env, world, root,
        landing_config=asdict(LandingConfig(stall_after_s=1800, poll_interval_s=60)),
        landing_overrides=["stall_after_s", "poll_interval_s"])

    # Sixty is the default too, and typing it still counts.
    assert child.landing_config == LandingConfig(stall_after_s=1800, max_recovery_cycles=3)
    assert sorted(child.landing_overrides) == [
        "max_recovery_cycles", "poll_interval_s", "stall_after_s"]


async def test_a_repository_that_declares_nothing_gets_todays_dials(
    env, tmp_path, world, read_from,  # noqa: F811
) -> None:
    read_from("")
    root = _corpus(tmp_path, "undeclared", {"001-alpha": dict(state=SpecState.READY)})

    child = await dispatched_by(env, world, root)

    assert child.landing_config == LandingConfig()
    assert tuple(child.landing_overrides) == ()


async def test_the_dispatch_read_carries_the_block_or_refuses_it(tmp_path, monkeypatch) -> None:
    # A scripted world's restore can delete this seam outright; None reads for real.
    monkeypatch.setattr(roadmap_activities, "_read_loop_config_runner", None, raising=False)
    (tmp_path / "ergane.yaml").write_text(manifest(BLOCK))
    assert (await read_loop_config(ReadLoopConfigInput(target_repo=str(tmp_path)))).landing == DECLARED

    (tmp_path / "ergane.yaml").write_text(manifest("landing: {stall_after_s: 0}\n"))
    with pytest.raises(ApplicationError) as refusal:
        await read_loop_config(ReadLoopConfigInput(target_repo=str(tmp_path)))
    assert refusal.value.non_retryable


# --- the two start commands ------------------------------------------------------


@pytest.fixture
def declaring(monkeypatch):
    """Compile the same graph as spec 081's tests, against a target with `block`."""
    written = by_hand._write_graph

    def script(block: str) -> None:
        def write(tmp_path):
            path = written(tmp_path)
            (tmp_path / "target" / "ergane.yaml").write_text(manifest(block))
            return path
        monkeypatch.setattr(by_hand, "_write_graph", write)
    return script


def start_through_workgraph_cli(tmp_path, monkeypatch, **dials):
    from factory.controlplane import resolve
    from factory.workgraph import cli

    recorder = by_hand._RecordingClient()

    async def connect():
        return recorder

    async def no_findings(graph):
        return []

    monkeypatch.setattr(cli, "_connect", connect)
    monkeypatch.setattr(cli, "_run_preflight", no_findings)
    monkeypatch.setattr(resolve, "resolve_proxy_url", lambda: by_hand._Resolved())
    assert cli.start_command(Namespace(
        graph=str(by_hand._write_graph(tmp_path)), max_concurrent_nodes=1, **dials)) == 0
    return recorder.started[0][0][1]


@pytest.mark.parametrize("start", [
    pytest.param(by_hand._capture_epic_input, id="ergane-build-start"),
    pytest.param(start_through_workgraph_cli, id="factory-workgraph-cli"),
])
def test_an_epic_started_by_hand_lays_its_flags_over_the_block(
    tmp_path, monkeypatch, declaring, start,
) -> None:
    declaring(BLOCK)

    epic_input = start(tmp_path, monkeypatch, stall_after_s=120)

    assert epic_input.landing_config == LandingConfig(stall_after_s=120, max_recovery_cycles=3)
    assert sorted(epic_input.landing_overrides) == ["max_recovery_cycles", "stall_after_s"]


def test_a_block_it_cannot_use_stops_a_start_by_hand(tmp_path, monkeypatch, declaring) -> None:
    declaring("landing: {stall_after_s: 0}\n")
    with pytest.raises(OperatorError, match="landing"):
        by_hand._capture_epic_input(tmp_path, monkeypatch)
