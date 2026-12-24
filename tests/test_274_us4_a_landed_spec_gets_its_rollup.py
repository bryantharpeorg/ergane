"""274 US4: a landed spec gets its rollup (US4-S1 to US4-S8).

Every fixture is real: a git target repository with landed stories, a journal
whose launches span two epic runs, and packet folders written by the real
`export_packet`. The scheduler scenarios drive the real `RoadmapWorkflow`
through `tests/test_roadmap_scheduler.py`'s `RoadmapWorld` with
`roll_up_landed_spec` stubbed by name.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import io
import json
import zipfile
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, AsyncIterator, Callable

import pytest
from temporalio import activity
from temporalio.converter import DataConverter
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import UnsandboxedWorkflowRunner, Worker

from factory.activities.roadmap_activities import SpecRollupInput, SpecRollupResult, roll_up_landed_spec
from factory.attestation.archive import PacketError, export_packet, packet_chain_head, verify_spec_rollup
from factory.attestation.journal import record_launch, record_usage_observation, set_launch_outcome
from factory.attestation.models import LaunchRecord, RungSelection
from factory.attestation.usage import UsageObservation
from factory.cli.errors import OperatorError
from factory.cli.nouns import attestation as noun
from factory.roadmap.models import SpecState
from factory.verify.models import PacketPolicy, VerificationConfig
from factory.workgraph.landed import fingerprint, landed_facts
from factory.workgraph.worktree import landing_branch
from tests.roadmap_script import ScriptedEpicWorkflow, _SCRIPT, landed_status
from tests.target_repo import build_target_repo, git
from tests.test_attestation_lifecycle import oversized, seed_verdict
from tests.test_roadmap_scheduler import (
    HARNESS_REVISION,
    TARGET_REPO,
    RoadmapWorld,
    _BootRevisionInterceptor,
    build_corpus,
)

SPEC = "069-x"
OLD, NEW = "spec-old", "spec-new"
OLD_PRINT, NEW_PRINT = "a" * 64, "b" * 64
REVISED = {OLD: OLD_PRINT}
SPEC_TEXT = (
    "# Feature Specification: 069-x\n\n## User Scenarios & Testing *(mandatory)*\n\n"
    + "".join(
        f"### User Story {number} - Story {number} (Priority: P1)\n\nAs the operator, I want this.\n\n"
        "**Acceptance Scenarios**:\n\n"
        f"{number}. **Given** a thing, **When** I act, **Then** story {number} works.\n\n"
        for number in (1, 2, 3)
    )
    + "## Requirements *(mandatory)*\n\n- **FR-001**: The system MUST do one thing.\n"
)
PACKETS_ON = "version: 2\nruntime: bwrap\ngates:\n  test: \"uv run pytest -q\"\npacket:\n  enabled: true\n  max_evidence_bytes: 4096\n"


def _commit(repo: Path, subject: str, *files: Path) -> str:
    if files:
        git(repo, "add", "-A")
    git(repo, "commit", "--quiet", "--allow-empty", "-m", subject)
    return git(repo, "rev-parse", "HEAD").strip()


@dataclass
class Target:
    """A target repository with landed stories and an evidence root beside it."""

    repo: Path
    root: Path
    landings: dict[str, str] = field(default_factory=dict)

    @property
    def target(self) -> str:
        return str(self.repo)

    @property
    def journal(self) -> Path:
        return self.root / "attestation.db"

    def folder(self, node: str = "") -> Path:
        return self.root / "attestation" / "packets" / self.repo.name / SPEC / node

    def facts(self) -> dict[str, Any]:
        return landed_facts(self.repo, SPEC, default_branch=landing_branch(self.repo), fetch=False)


def _target(tmp_path: Path, stories: tuple[int, ...] = (1, 2, 3), manifest: str = "") -> Target:
    """US3 (when asked for) lands before its spec existed, so it has no fingerprint."""
    repo = build_target_repo(tmp_path / "target")
    world = Target(repo, tmp_path / "evidence")
    if manifest:
        (repo / "ergane.yaml").write_text(manifest, encoding="utf-8")
    for number in stories:
        subject = f"{SPEC}/us{number}: US{number} (#{number})"
        if number == 3:
            world.landings["us3"] = _commit(repo, subject)
    spec = repo / "specs" / SPEC
    spec.mkdir(parents=True)
    (spec / "spec.md").write_text(SPEC_TEXT, encoding="utf-8")
    _commit(repo, "Add the 069-x spec", spec / "spec.md")
    for number in stories:
        if number != 3:
            world.landings[f"us{number}"] = _commit(repo, f"{SPEC}/us{number}: US{number} (#{number})")
    # A later spec edit: a landed story's fingerprint is read at its landing, not at HEAD.
    (spec / "spec.md").write_text(SPEC_TEXT.replace("story 1 works", "story one works"), encoding="utf-8")
    _commit(repo, "Reflow the spec", spec / "spec.md")
    return world


def _launch(world: Target, run: str, node: str, *, revision: str = NEW, ordinal: int = 1, epic: str = SPEC) -> str:
    """Record one launch and its verdict; the call order is the journal's row order."""
    invocation = f"{run}:{node}"
    record_launch(world.journal, LaunchRecord(
        world.target, revision, REVISED.get(revision, NEW_PRINT), epic, f"wf-{run}", run, node, invocation,
        1, ordinal, "builder", "attempt", None, None, None, f"{epic}:{node}", None, RungSelection(), (), "test",
    ))
    seed_verdict(world.root / "verification.db", epic, node, dispatch=run)
    return invocation


def _packet(world: Target, node: str) -> str:
    return export_packet(world.root, f"{world.target}:{SPEC}/{node}").revision


def _observe(world: Target, invocation: str, request: str, *, spend: float | None = 0.01) -> None:
    record_usage_observation(world.journal, UsageObservation(
        invocation_id=invocation, source="gateway", source_id=request, serving_model="served", model_alias="builder",
        prompt_tokens=10, completion_tokens=1,
        cache_read_tokens=2, cache_write_tokens=3, request_count=1, spend_usd=spend,
    ))


def _seed(world: Target, *, unknown_spend: bool = True) -> dict[str, str]:
    """Two epic runs at one revision. US3 is launched in run-a only; US1 was
    relaunched in run-b and has a two-packet chain; three launches carry usage."""
    _launch(world, "run-a", "us3")
    _launch(world, "run-a", "us1", ordinal=9)
    first = _packet(world, "us1")
    set_launch_outcome(world.journal, "run-a:us1", "merged", None)
    head = _packet(world, "us1")
    for node in ("us1", "us2"):
        _launch(world, "run-b", node)
    _packet(world, "us2")
    _observe(world, "run-a:us1", "request-a")
    _observe(world, "run-b:us1", "request-1")
    _observe(world, "run-b:us2", "request-2", spend=None if unknown_spend else 0.02)
    return {"first": first, "head": head}


def _story(source: object, node: str) -> Any:
    return next(story for story in source.stories if story.node_id == node)


def _tree(root: Path) -> dict[str, tuple[int, int]]:
    # SQLite rewrites a WAL database's `-shm` index through mmap whenever a
    # connection opens, and the kernel stamps its mtime only when that write
    # faults on a page writeback has cleaned: a timing fact, not a write by the
    # code under test (#965, 2026-12-07). The database and its WAL stay pinned.
    return {str(p.relative_to(root)): (p.stat().st_mtime_ns, p.stat().st_size) for p in root.rglob("*")
            if p.is_file() and not p.name.endswith("-shm")}


# --- US4-S1: one execution per epic run --------------------------------------


def test_one_execution_per_epic_run_under_the_last_recorded_launch(tmp_path: Path) -> None:
    from factory.attestation.spec_rollup import build_spec_rollup_input

    world = _target(tmp_path)
    chain = _seed(world)
    source = build_spec_rollup_input(world.root, world.target, SPEC)

    assert sorted(execution.execution_id for execution in source.executions) == ["run-a", "run-b"]
    for execution in source.executions:
        assert (execution.spec_revision, execution.spec_fingerprint, execution.spec_name) == (NEW, NEW_PRINT, SPEC)
        assert execution.target == world.target
        assert {story.execution_id for story in execution.stories} <= {execution.execution_id}
    # Row order, not `launch_ordinal`: run-a's US1 launch carries the greater ordinal.
    assert (source.spec_revision, source.execution_id) == (NEW, "run-b")

    under_a = next(e for e in source.executions if e.execution_id == "run-a")
    under_b = next(e for e in source.executions if e.execution_id == "run-b")
    assert [story.node_id for story in under_a.stories] == ["us3"]  # launched in run-a only
    assert [story.node_id for story in under_b.stories] == ["us2", "us1", "us1"]  # landing history order
    assert chain["first"] != chain["head"]
    for node in ("us1", "us2"):
        folder = world.folder(node)
        listed = [story for story in under_b.stories if story.node_id == node]
        assert {story.revision_id for story in listed} == {path.stem for path in folder.glob("*.zip")}
        head = packet_chain_head(folder)
        chosen = next(story for story in listed if story.packet_revision == head)
        assert (chosen.packet_status, chosen.packet_id) == ("included", f"{head}.zip")
        assert chosen.packet_digest == hashlib.sha256((folder / f"{head}.zip").read_bytes()).hexdigest()
        assert chosen.packet_bytes == (folder / f"{head}.zip").read_bytes()
    # US1 was exported twice: the chain head is the later export, the first its predecessor.
    assert packet_chain_head(world.folder("us1")) == chain["head"] != chain["first"]
    assert {story.packet_revision for story in under_b.stories if story.node_id == "us1"} == {chain["first"], chain["head"]}
    assert source.selections == {node: packet_chain_head(world.folder(node)) for node in ("us1", "us2")}


# --- US4-S2: each landed story, its packets, fingerprint and provenance -----


def test_landed_stories_carry_every_packet_the_chain_head_their_fingerprint_and_provenance(tmp_path: Path) -> None:
    from factory.attestation.spec_rollup import build_spec_rollup_input

    world = _target(tmp_path)
    _seed(world)
    facts = world.facts()
    executions = {e.execution_id: e for e in build_spec_rollup_input(world.root, world.target, SPEC).executions}
    assert sorted(facts) == ["US1", "US2", "US3"]

    for node in ("us1", "us2"):
        fact = facts[node.upper()]
        landed = fingerprint(world.repo, fact.commit, SPEC, fact.story_key)
        story = _story(executions["run-b"], node)
        assert (story.content_fingerprint, story.provenance, story.execution_id) == (landed.digest, "observed", "run-b")
    # US3 landed before its spec existed: its content at that commit is unknown, never invented.
    missing = _story(executions["run-a"], "us3")
    assert (missing.packet_status, missing.packet_bytes, missing.packet_revision) == ("missing", None, None)
    assert (missing.content_fingerprint, missing.provenance, missing.execution_id) == ("absent", "observed", "run-a")
    assert not world.folder("us3").exists()


# --- US4-S3: usage under its execution, complete only when every metric is known


def test_usage_is_listed_under_its_execution_with_the_launch_phase(tmp_path: Path) -> None:
    from factory.attestation.spec_rollup import build_spec_rollup_input

    world = _target(tmp_path)
    _seed(world)
    _launch(world, "run-c", "us1", epic="another-spec")  # another spec's launch: never listed
    _observe(world, "run-c:us1", "request-other")
    by_run = {e.execution_id: e for e in build_spec_rollup_input(world.root, world.target, SPEC).executions}
    assert set(by_run) == {"run-a", "run-b"}

    listed = {(e.execution_id, record.invocation_id): record for e in by_run.values() for record in e.usage}
    assert sorted(listed) == [("run-a", "run-a:us1"), ("run-b", "run-b:us1"), ("run-b", "run-b:us2")]
    assert {record.builder_or_judge for record in listed.values()} == {"builder"}
    assert {record.source_id for record in listed.values()} == {"request-a", "request-1", "request-2"}
    complete = {key: record.metrics_complete for key, record in listed.items()}
    assert complete == {("run-a", "run-a:us1"): True, ("run-b", "run-b:us1"): True, ("run-b", "run-b:us2"): False}
    assert listed[("run-b", "run-b:us2")].metrics["spend_usd"] is None


def test_every_observation_of_a_launch_is_listed_and_counted(tmp_path: Path) -> None:
    from factory.attestation.spec_rollup import roll_up_spec

    world = _target(tmp_path, (1, 2))
    _seed(world, unknown_spend=False)
    _observe(world, "run-b:us1", "request-1b")  # one launch makes many requests
    rollup = roll_up_spec(world.root, world.target, SPEC).rollup

    assert [record.source_id for record in rollup.usage_history if record.invocation_id == "run-b:us1"] == ["request-1", "request-1b"]
    assert len(rollup.usage_history) == 4
    assert (rollup.known_totals["gateway"]["prompt_tokens"], rollup.known_totals["gateway"]["request_count"]) == (40, 4)
    assert rollup.totals_complete is True


# --- US4-S4: the archive under _spec, by digest, written once ---------------


def test_roll_up_spec_writes_a_verified_archive_by_digest_once_and_never_under_the_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from factory.attestation.spec_rollup import roll_up_spec

    world = _target(tmp_path)
    chain = _seed(world)
    cwd = tmp_path / "elsewhere"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    result = roll_up_spec(world.root, world.target, SPEC)

    archive = result.export.archive
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert (archive.parent, archive.name) == (world.folder("_spec"), f"{digest}.zip")
    assert result.export.revision == digest
    manifest = verify_spec_rollup(archive)
    assert manifest["spec_revision"] == NEW and manifest["included_executions"] == ["run-a", "run-b"]
    assert manifest["selected_revisions"] == {"us2": packet_chain_head(world.folder("us2")), "us1": chain["head"]}
    assert manifest["excluded_executions"] == []
    assert manifest["completeness"]["stories/us3.zip"]["status"] == "missing"
    assert (result.export.complete, result.export.content_digest) == (False, manifest["content_digest"])
    report = json.loads(zipfile.ZipFile(archive).read("report.md"))
    assert [item["node_id"] for item in report["predecessor_content"]] == ["us1"]
    assert {item["invocation_id"] for item in report["usage_history"]} == {"run-a:us1", "run-b:us1", "run-b:us2"}
    assert sorted(p.name for p in archive.parent.iterdir()) == [archive.name]
    assert list(cwd.iterdir()) == []

    before = _tree(world.root)
    again = roll_up_spec(world.root, world.target, SPEC)
    assert (again.export.archive, again.export.revision, again.export.complete) == (result.export.archive, result.export.revision, result.export.complete)
    assert _tree(world.root) == before
    assert list(cwd.iterdir()) == []
    # No journal is a refusal that names it, never an empty rollup.
    with pytest.raises(PacketError, match="no launches recorded"):
        roll_up_spec(tmp_path / "no-evidence", world.target, SPEC)
    assert not (tmp_path / "no-evidence").exists()


def test_a_rollup_with_every_packet_and_metric_is_complete(tmp_path: Path) -> None:
    from factory.attestation.spec_rollup import roll_up_spec

    world = _target(tmp_path, (1, 2))
    _seed(world, unknown_spend=False)
    result = roll_up_spec(world.root, world.target, SPEC)
    manifest = verify_spec_rollup(result.export.archive)
    assert result.export.complete is True
    assert {status["status"] for status in manifest["completeness"].values()} == {"included"}
    assert result.rollup.totals_complete is True
    assert result.rollup.unknown_usage_contributors == 0


def test_a_gap_nobody_asked_about_makes_a_rollup_partial_and_strict_still_accepts_it(tmp_path: Path) -> None:
    from factory.attestation.spec_rollup import roll_up_spec

    world = _target(tmp_path, (1, 2))
    _seed(world, unknown_spend=False)
    seed_verdict(world.root / "verification.db", SPEC, "us2", [oversized("coverage.xml")], dispatch="run-b")
    _packet(world, "us2")

    result = roll_up_spec(world.root, world.target, SPEC)

    completeness = verify_spec_rollup(result.export.archive, strict=True)["completeness"]
    assert {name: item["status"] for name, item in completeness.items()} == {"stories/us1.zip": "included", "stories/us2.zip": "partial"}
    assert result.export.complete is False


def test_neither_a_rollup_nor_the_packets_inside_it_carry_the_checkout_path(tmp_path: Path) -> None:
    from factory.attestation.spec_rollup import roll_up_spec

    world = _target(tmp_path, (1, 2))
    _seed(world)
    result = roll_up_spec(world.root, world.target, SPEC)
    assert result.export.manifest["target"] == world.repo.name
    assert sorted(result.export.nested_bytes) == ["stories/us1.zip", "stories/us2.zip"]
    archives = [result.export.archive.read_bytes(), *result.export.nested_bytes.values()]
    for archive in map(zipfile.ZipFile, map(io.BytesIO, archives)):
        assert all(str(tmp_path).encode() not in archive.read(name) for name in archive.namelist())


async def test_a_rollup_without_usage_reaches_the_workflow_as_a_bool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every packet is there and no usage is. The result must decode, or the roadmap run jams."""
    from factory.activities import roadmap_activities

    world = _target(tmp_path, (1, 2), PACKETS_ON)
    for node in ("us1", "us2"):
        _launch(world, "run-a", node)
        _packet(world, node)
    monkeypatch.setattr(roadmap_activities, "journal_path", lambda: world.journal)
    result = await roll_up_landed_spec(SpecRollupInput(world.target, SPEC))
    assert result.status == "written", result.reason
    manifest = verify_spec_rollup(Path(result.archive))
    assert {status["status"] for status in manifest["completeness"].values()} == {"included"}

    payloads = await DataConverter.default.encode([result])
    [decoded] = await DataConverter.default.decode(payloads, [SpecRollupResult])
    assert decoded.complete is False
    assert decoded == result


# --- US4-S5: other-revision executions are excluded, not refused ------------


def test_an_execution_of_another_revision_is_listed_excluded_and_the_rollup_is_incomplete(tmp_path: Path) -> None:
    from factory.attestation.spec_rollup import build_spec_rollup_input, roll_up_spec

    world = _target(tmp_path, (1, 2))
    _launch(world, "run-a", "us1", revision=OLD)
    old_packet = _packet(world, "us1")
    _launch(world, "run-b", "us2")
    _observe(world, "run-a:us1", "request-old")
    source = build_spec_rollup_input(world.root, world.target, SPEC)
    assert [(e.execution_id, e.spec_revision, e.spec_fingerprint) for e in source.executions] == [
        ("run-a", OLD, OLD_PRINT), ("run-b", NEW, NEW_PRINT)
    ]
    # The earlier execution still holds the story and its packet, at its own revision.
    earlier, chosen = source.executions
    assert (_story(earlier, "us1").packet_revision, _story(earlier, "us1").packet_status) == (old_packet, "included")
    assert [story.packet_status for story in chosen.stories] == ["missing", "missing"]
    assert source.selections == {}

    result = roll_up_spec(world.root, world.target, SPEC)
    manifest = verify_spec_rollup(result.export.archive)
    assert manifest["included_executions"] == ["run-b"]
    assert manifest["excluded_executions"] == [["run-a", "spec-revision-mismatch"]]
    assert manifest["completeness"]["stories/us1.zip"]["status"] == "missing"
    assert result.export.complete is False


# --- US4-S6: the roadmap runs the activity once for a landed spec ------------


@dataclass
class RollupCalls:
    seen: list[Any] = field(default_factory=list)

    def stub(self, *, fail: bool = False) -> Callable[[], Any]:
        @activity.defn(name="roll_up_landed_spec")
        async def roll_up_landed_spec(request: SpecRollupInput) -> SpecRollupResult:
            self.seen.append(request)
            if fail:
                raise ApplicationError("the rollup was refused", "test", non_retryable=True)
            return SpecRollupResult(status="written", archive="a.zip", complete=True)

        return roll_up_landed_spec


class PacketsOnWorld(RoadmapWorld):
    def _read_loop_config(self, target_repo: str) -> Any:
        from factory.activities.roadmap_activities import ReadLoopConfigResult

        return ReadLoopConfigResult(VerificationConfig(), ("gates",), packet_policy=PacketPolicy(True, 4096))


@asynccontextmanager
async def _scheduler(env: WorkflowEnvironment, world: RoadmapWorld, specs_root: str, stub: Any, statuses: dict[str, Any] | None = None) -> AsyncIterator[Any]:
    """`run_roadmap`'s worker, with the one activity its list predates."""
    from factory.activities.notify_activities import (
        record_roadmap_failure,
        reset_roadmap_failures,
        send_escalation,
        send_roadmap_notice,
    )
    from factory.activities.roadmap_activities import (
        clone_target,
        count_open_epics,
        derive_spec,
        drift_for_spec,
        landed_for_spec,
        onboard_target,
        preflight_spec,
        read_loop_config,
        tree_revision_activity,
        worker_revision_activity,
    )
    from factory.roadmap.workflow import RoadmapWorkflow, read_corpus_activity, read_spec_text_activity, roadmap_workflow_id

    _SCRIPT.statuses = statuses or {"001-alpha": landed_status()}  # every node MERGED
    world.apply()
    try:
        async with Worker(
            env.client,
            task_queue="workgraph",
            workflows=[RoadmapWorkflow, ScriptedEpicWorkflow],
            activities=[
                stub, clone_target, derive_spec, drift_for_spec, landed_for_spec, preflight_spec, onboard_target,
                count_open_epics, read_corpus_activity, read_spec_text_activity, read_loop_config,
                tree_revision_activity, worker_revision_activity, record_roadmap_failure, reset_roadmap_failures,
                send_roadmap_notice, send_escalation,
            ],
            interceptors=[_BootRevisionInterceptor(HARNESS_REVISION)],
            workflow_runner=UnsandboxedWorkflowRunner(),
        ):
            yield await env.client.start_workflow(
                RoadmapWorkflow.run,
                _input(specs_root),
                id=roadmap_workflow_id(specs_root),
                task_queue="workgraph",
            )
    finally:
        world.restore()
        _SCRIPT.statuses = {}


def _input(specs_root: str) -> Any:
    from factory.roadmap.workflow import RoadmapInput

    return RoadmapInput(
        specs_root=specs_root, target_repo=TARGET_REPO, proxy_url="http://litellm.test", max_concurrent_epics=1
    )


async def test_the_roadmap_rolls_up_a_landed_spec_once_and_survives_a_refusal(tmp_path: Path) -> None:
    from tests.roadmap_script import _SCRIPT

    specs_root = str(build_corpus(tmp_path, {
        "001-alpha": dict(state=SpecState.READY),
        # A dependent waits on alpha's landing: it is dispatched only if the landing survives.
        "002-bravo": dict(state=SpecState.READY, depends_on_landed=["001-alpha"]),
    }))
    outcomes: dict[str, list[str]] = {}
    async with await WorkflowEnvironment.start_time_skipping() as env:
        cases = (("written", PacketsOnWorld(), False), ("refused", PacketsOnWorld(), True), ("off", RoadmapWorld(), False))
        for label, world, fail in cases:
            _SCRIPT.on_dispatch = lambda spec_dir: outcomes.setdefault(label, []).append(spec_dir)
            calls = RollupCalls()
            async with _scheduler(env, world, specs_root, calls.stub(fail=fail)) as handle:
                status = await handle.result()
            # Once for each landed spec, in the run that reaped it: bravo's run begins after
            # continue-as-new and records its own dispatch's packet setting.
            expected = [] if label == "off" else [("001-alpha", TARGET_REPO), ("002-bravo", TARGET_REPO)]
            assert [(r.spec_dir, r.target_repo) for r in calls.seen] == expected
            assert [(spec.spec_dir, spec.landed) for spec in status.specs] == [("001-alpha", True), ("002-bravo", True)]
    assert outcomes == {label: ["001-alpha", "002-bravo"] for label in ("written", "refused", "off")}

    # A finished child that did not land is not rolled up, though its dispatch had packets on.
    from tests.roadmap_script import failed_status

    async with await WorkflowEnvironment.start_time_skipping() as env:
        calls = RollupCalls()
        async with _scheduler(env, PacketsOnWorld(), specs_root, calls.stub(), statuses={"001-alpha": failed_status()}) as handle:
            status = await handle.result()
    assert calls.seen == [] and [(spec.spec_dir, spec.landed) for spec in status.specs] == [("001-alpha", False), ("002-bravo", False)]


# --- US4-S7: packets off writes nothing --------------------------------------


def test_the_activity_writes_nothing_and_says_so_when_packets_are_off(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world = _target(tmp_path)
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(world.journal))
    off = asyncio.run(roll_up_landed_spec(SpecRollupInput(world.target, SPEC)))
    assert (off.status, off.reason, off.archive, off.complete) == ("off", "packets are off", "", False)
    assert not world.root.exists()


def test_the_activity_rolls_up_retained_evidence_and_returns_a_refusal_as_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    on = _target(tmp_path / "on", manifest=PACKETS_ON)
    refused = asyncio.run(roll_up_landed_spec(SpecRollupInput(on.target, SPEC)))
    assert (refused.status, refused.archive, refused.complete) == ("refused", "", False)
    assert "no launches recorded" in refused.reason  # no journal: refused as data, not raised
    assert not on.root.exists()

    _seed(on)
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(on.journal))
    written = asyncio.run(roll_up_landed_spec(SpecRollupInput(on.target, SPEC)))
    archive = next(on.folder("_spec").glob("*.zip"))
    assert (written.status, written.archive, written.complete) == ("written", str(archive), False)
    verify_spec_rollup(archive)


# --- US4-S8: `rollup --spec` builds its own input ---------------------------


def _parse(*args: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    noun.add_attestation_parser(parser.add_subparsers(dest="noun", required=True))
    return parser.parse_args(["attestation", "rollup", *args])


def test_rollup_spec_builds_its_own_input_and_two_sources_or_none_are_refused(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from factory.cli.nouns.attestation import _rollup_command

    world = _target(tmp_path)
    _seed(world)
    args = _parse("--spec", f"specs/{SPEC}", "--target-repo", str(world.repo), "--root", str(world.root))
    assert _rollup_command(args) == 0
    printed = json.loads(capsys.readouterr().out)
    archive = Path(printed["archive"])
    assert archive.parent == world.folder("_spec") and sorted(p.name for p in archive.parent.iterdir()) == [archive.name]
    assert printed["revision"] == archive.stem == hashlib.sha256(archive.read_bytes()).hexdigest()
    assert printed["complete"] is False
    assert printed["manifest"]["included_executions"] == sorted(["run-a", "run-b"])
    assert [item["node_id"] for item in printed["rollup"]["selected_content"]] == ["us3", "us2", "us1"]

    # An explicit target that has no launches is refused under that name, not the default's.
    with pytest.raises(OperatorError, match="other/team"):
        _rollup_command(_parse("--spec", SPEC, "--target-repo", str(world.repo), "--root", str(world.root), "--target", "other/team"))
    # `--input` as today: it names its own output.
    with pytest.raises(OperatorError, match="--output"):
        _rollup_command(_parse("--input", "execution-rows.json", "--target", "team/repo"))
    with pytest.raises(OperatorError, match="--output"):
        _rollup_command(_parse("--spec", SPEC, "--target-repo", str(world.repo), "--root", str(world.root), "--output", "out.zip"))
    for refused in (("--spec", "s", "--input", "i.json", "--target-repo", "r", "--root", "e"), ("--target-repo", "r", "--root", "e")):
        with pytest.raises(SystemExit):
            _parse(*refused)
