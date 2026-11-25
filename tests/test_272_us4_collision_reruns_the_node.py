"""272-US4: discard a collision once, preserving the node's lifetime evidence."""
from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import replace

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.activities.agent_activities import PrepareWorktreeInput, ProveSpecRevisionInput, ArchiveAndClearRemoteBranchInput
from factory.activities.merge_activities import (
    SyncLandingBranchInput, SyncLandingBranchResult, OpenLandingPrInput,
    EnqueueLandingInput, PollLandingInput,
)
from factory.mergequeue.models import LandingConfig, PrSnapshot
from factory.activities.notify_activities import SendEscalationInput, SentEscalation
from factory.workgraph import workflow as wm
from factory.workgraph.models import NodeState
from factory.verify.models import VerificationConfig
from factory.workgraph.worktree import PreparedWorktree, SpecRevisionProof
from tests.test_interpreter import (
    ScriptedWorld, env, passing, failing, one_node, make_graph, make_node,
    run_epic, merged_snapshot, EPIC_ID, OpenLandingPr, EnqueueOutcome,
)
from tests.test_moved_base_is_not_charged import (
    NODE_BASE, SIBLING_LANDED, ANOTHER_LANDED, moved_base_conflict,
    moved_base_checks_failed, spend,
)

PATCH = "collision-rerun-v1"
CONFIG = LandingConfig(poll_interval_s=1)


class CollisionWorld(ScriptedWorld):
    """Extra syncs, fresh bases and distinct PRs without changing the shared fake."""

    def __init__(self, *args, fail=None, answers=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fail = fail
        self.answers = list(answers)
        self.syncs = defaultdict(list)
        self.prepared_counts = defaultdict(int)
        self.pr_nodes = {}
        self.proofs = []
        self.script_archive_report("us1", "archived branch", "deleted origin branch factory/test/us1")

    def script_sync(self, node_id, **kwargs):
        super().script_sync(node_id, **kwargs)
        self.syncs[node_id].append(self.landing_syncs[node_id])

    def activities(self):
        originals = {getattr(fn, "__temporal_activity_definition").name: fn
                     for fn in super().activities()}
        world = self

        @activity.defn(name="prepare_worktree")
        async def prepare(request: PrepareWorktreeInput) -> PreparedWorktree:
            world.prepared_counts[request.node_id] += 1
            result = await originals["prepare_worktree"](request)
            if world.prepared_counts[request.node_id] > 1:
                if world.fail == "prepare":
                    raise ApplicationError("fresh directory refused", non_retryable=True)
                return replace(result, base_ref=SIBLING_LANDED)
            return result

        @activity.defn(name="prove_spec_revision")
        async def prove(request: ProveSpecRevisionInput) -> SpecRevisionProof:
            world.proofs.append(request)
            if world.fail == "spec" and request.prepared.base_ref == SIBLING_LANDED:
                raise ApplicationError("spec.md differs from first snapshot", type="SPEC_REVISION_PROOF_FAILED", non_retryable=True)
            return await originals["prove_spec_revision"](request)

        @activity.defn(name="sync_landing_branch")
        async def sync(request: SyncLandingBranchInput) -> SyncLandingBranchResult:
            if world.syncs[request.node_id]:
                world.landing_syncs[request.node_id] = world.syncs[request.node_id].pop(0)
            return await originals["sync_landing_branch"](request)

        @activity.defn(name="archive_and_clear_remote_branch")
        async def archive(request: ArchiveAndClearRemoteBranchInput) -> list[str]:
            result = await originals["archive_and_clear_remote_branch"](request)
            if world.fail == "archive":
                raise ApplicationError("archive ref refuses overwrite", non_retryable=True)
            return result

        @activity.defn(name="open_landing_pr")
        async def open_pr(request: OpenLandingPrInput) -> OpenLandingPr:
            result = await originals["open_landing_pr"](request)
            generation = sum(r.node_id == request.node_id for r in world.archive_requests)
            result = replace(result, number=result.number + 10000 * generation)
            world.pr_nodes[result.number] = request.node_id
            return result

        @activity.defn(name="enqueue_landing")
        async def enqueue(request: EnqueueLandingInput) -> EnqueueOutcome:
            world._log("enqueue_landing", world.pr_nodes[request.pr_number])
            world.enqueue_requests.append(request)
            return EnqueueOutcome(rejected=False, reason="")

        @activity.defn(name="poll_landing")
        async def poll(request: PollLandingInput) -> PrSnapshot:
            world._log("poll_landing", world.pr_nodes[request.pr_number])
            world.poll_requests.append(request)
            return world._snapshot_for(request.pr_number)

        # Wrap the original send so the actual escalation child's signal path is used.
        send = originals["send_escalation"]

        @activity.defn(name="send_escalation")
        async def page(request: SendEscalationInput) -> SentEscalation:
            if world.answers:
                answer = world.answers.pop(0)
                world._press = answer
                world._expiry_state = "EXPIRED"
                if answer == "PAUSE_EPIC":
                    # The child rejects unoffered live signals. Model a recorded
                    # answer that wins its expiry race, which the parent must refuse.
                    world._press = None
                    world._expiry_state = answer
            return await send(request)

        replacements = [prepare, prove, sync, archive, open_pr, enqueue, poll, page]
        registered = dict(originals)
        registered.update({getattr(fn, "__temporal_activity_definition").name: fn for fn in replacements})
        return list(registered.values())


def collision(env, trigger="conflict", **kwargs):
    world = CollisionWorld({"us1": [passing(), passing()]}, client=env.client, **kwargs)
    if trigger == "conflict":
        world.script_landing("us1", moved_base_conflict(), merged_snapshot())
        world.script_sync("us1", clean=False, base_ref=SIBLING_LANDED, conflicted_files=("src/calc.py",))
    else:
        world.script_landing("us1", moved_base_checks_failed(), moved_base_checks_failed(), merged_snapshot())
        world.script_sync("us1", clean=True, base_ref=SIBLING_LANDED)
    world.script_sync("us1", clean=True, base_ref=ANOTHER_LANDED)
    return world


async def finish(env, world, **kwargs):
    return await asyncio.wait_for(run_epic(env, world, graph=one_node(), landing_config=CONFIG, **kwargs), 45)


@pytest.mark.parametrize("trigger", ["conflict", "checks"])
async def test_collision_archives_then_prepares_then_runs_first_rung(env, trigger):
    world = collision(env, trigger)
    status = await finish(env, world)
    node = status.nodes["us1"]
    assert node.state == NodeState.MERGED
    assert node.reruns == 1
    sequence = world.sequence("us1")
    archive = sequence.index("archive_and_clear_remote_branch")
    assert sequence[archive + 1] == "prepare_worktree"
    assert sequence.index("run_agent_attempt", archive) > archive + 1
    assert all("conflicted-sync recovery" not in p for p in world.prompts_for("us1"))
    assert [k.persona for k in world.key_requests] == ["implementer", "implementer"]
    assert spend(world.observed["us1"]) == (1, 0, 0)
    assert spend(status) == (2, 0, 0)  # lifetime evidence retains both attempts
    assert node.free_rebases == (1 if trigger == "conflict" else 2)
    assert node.recovery_cycles == 0
    assert len(world.criteria_requests) == 1
    assert [r.attempt for r in world.key_requests] == [1, 2]
    assert len({r.lease.key_alias for r in world.teardowns}) == 2
    assert node.launch_ordinal == 2 and node.ladder_ordinal == 2
    assert len(world.landing_requests) == (2 if trigger == "conflict" else 3)
    assert world.enqueue_requests[-1].pr_number != world.enqueue_requests[0].pr_number
    assert {r.base_ref for r in world.output_requests} == {NODE_BASE, SIBLING_LANDED}
    assert len(world.proofs) == 3  # first dispatch, fresh tree, then idempotent re-entry
    assert all(proof.criteria == world.proofs[0].criteria for proof in world.proofs)
    assert node.verified
    [event] = events(world, "landing", "rerun")
    assert ("src/calc.py" if trigger == "conflict" else "lint") in event.detail


def events(world, category, action):
    return [event for request in world.observability_requests for event in request.bundle.events
            if event.category == category and event.action == action]


@pytest.mark.parametrize("failed_step,word", [
    ("archive", "the archive"), ("report", "remote head"),
    ("prepare", "fresh worktree"), ("spec", "spec revision"),
])
async def test_discard_failures_offer_only_endings_and_kill_without_crash(env, failed_step, word):
    world = collision(env, fail=failed_step, press="KILL")
    if failed_step == "report":
        world.script_archive_report("us1", "archived branch", "kept origin branch: archive missing")
    status = await finish(env, world)
    node = status.nodes["us1"]
    [page] = world.escalation_requests
    assert [str(c) for c in page.choices] == ["KILL", "KILL_EPIC"]
    assert word in page.exhausted_bound
    assert events(world, "escalation", "started")[0].reason_class == "landing_rerun_discard_failed"
    assert node.state == NodeState.KILLED
    assert node.terminal_reason is None
    assert node.reruns == 0
    assert len(world.attempts) == 1
    if failed_step == "archive":
        assert len(world.archive_requests) == 1  # fake refuses every invocation
        assert not world.removals
        assert node.branch in node.housekeeping_report
        assert world.proofs[0].prepared.path in node.housekeeping_report
        assert "archive ref refuses overwrite" in node.housekeeping_report
    else:
        assert len(world.archive_requests) == 2
        assert len(world.removals) == 1
        assert "archived branch" in node.housekeeping_report


@pytest.mark.parametrize("report", [[], ["archived branch"], ["could not reach origin"], ["kept origin branch"]])
async def test_every_report_without_a_deleted_remote_head_refuses(env, report):
    world = collision(env, press="KILL")
    world.script_archive_report("us1", *report)
    status = await finish(env, world)
    assert status.nodes["us1"].state == NodeState.KILLED
    assert len(world.prepare_requests) == 1
    assert len(world.attempts) == 1
    assert repr(report) in world.escalation_requests[0].exhausted_bound


@pytest.mark.parametrize("answers", [
    ["PAUSE_EPIC", "KILL"],
    ["PAUSE_EPIC"] * wm._REFUSALS_BEFORE_FAILSAFE,
    ["KILL_EPIC"],
    [None],
])
async def test_failed_discard_keeps_its_page_until_an_ending(env, answers):
    world = collision(env, fail="archive", answers=answers)
    status = await finish(env, world)
    node = status.nodes["us1"]
    assert node.state == NodeState.KILLED
    assert len(world.escalation_requests) == len(answers)
    assert all([str(c) for c in page.choices] == ["KILL", "KILL_EPIC"] for page in world.escalation_requests)
    assert len({page.history_summary for page in world.escalation_requests}) == 1
    assert len({page.exhausted_bound for page in world.escalation_requests}) == 1
    assert len(world.sync_requests) == 1  # original free sync only, never recover the discarded tree
    assert len(world.archive_requests) == 1
    assert not world.removals
    assert len(world.attempts) == 1
    if len(answers) == wm._REFUSALS_BEFORE_FAILSAFE:
        assert "it never offered: PAUSE_EPIC, PAUSE_EPIC, PAUSE_EPIC" in node.terminal_reason
    else:
        assert node.terminal_reason is None


@pytest.mark.parametrize("trigger", ["conflict", "checks"])
@pytest.mark.parametrize("patched", [True, False])
async def test_both_triggers_replay_with_and_without_the_marker(env, monkeypatch, trigger, patched):
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched", lambda name: False if name == PATCH else original(name))
    world = collision(env, trigger)
    status = await finish(env, world)
    assert status.nodes["us1"].reruns == int(patched)
    assert len(world.archive_requests) == int(patched)
    if not patched:
        assert spend(status) == ((1, 1, 1) if trigger == "conflict" else (2, 0, 1))
        assert len(world.sync_requests) == (1 if trigger == "conflict" else 2)
    history = await world.handle.fetch_history()
    patch_payloads = [payload.data for event in history.events
                      if event.HasField("marker_recorded_event_attributes")
                      for detail in event.marker_recorded_event_attributes.details.values()
                      for payload in detail.payloads]
    assert any(PATCH.encode() in data for data in patch_payloads) is patched
    calls = list(world.calls)
    monkeypatch.setattr(wm.workflow, "patched", original)
    await Replayer(workflows=[wm.EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)
    assert world.calls == calls


@pytest.mark.parametrize("trigger", ["conflict", "checks"])
@pytest.mark.parametrize("patched", [True, False])
async def test_spent_free_rebases_keep_the_charged_route(env, monkeypatch, trigger, patched):
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched", lambda name: False if name == PATCH else original(name))
    world = collision(env, trigger)
    config = replace(CONFIG, max_free_rebases=0 if trigger == "conflict" else 1)
    status = await asyncio.wait_for(run_epic(env, world, graph=one_node(), landing_config=config), 45)
    assert status.nodes["us1"].reruns == 0
    assert not world.archive_requests
    assert spend(status) == ((1, 1, 1) if trigger == "conflict" else (2, 0, 1))


async def test_a_second_collision_is_charged_then_escalated(env):
    world = collision(env, press="KILL")
    new_pr = world._pr_number_for("us1") + 10000
    world.landing_snapshots[new_pr] = [moved_base_conflict(), moved_base_conflict()]
    world.syncs["us1"][1] = replace(world.syncs["us1"][0], base_ref=ANOTHER_LANDED)
    status = await finish(env, world)
    node = status.nodes["us1"]
    assert node.reruns == 1 and node.state == NodeState.KILLED
    assert spend(status) == (2, 1, 1)
    assert [k.persona for k in world.key_requests] == ["implementer", "implementer", "debugger"]
    assert len(world.prepare_requests) == 3  # checked fresh tree, then its idempotent reuse
    assert len(world.escalation_requests) == 1
    assert len(world.sync_requests) == 3


async def test_operator_retry_is_a_charged_cycle_even_at_a_rerun_trigger(env):
    world = collision(env, answers=["RETRY"])
    # A refused free sync pages while the free path and rerun remain available.
    first = world.syncs["us1"][0]
    world.syncs["us1"].insert(0, replace(first, refused=True, reason="sync unavailable"))
    status = await finish(env, world)
    assert status.nodes["us1"].reruns == 0
    assert spend(status) == (1, 1, 1)
    assert not world.archive_requests
    assert len(world.escalation_requests) == 1
    assert [k.persona for k in world.key_requests] == ["implementer", "debugger"]
    seq = world.sequence("us1")
    page = seq.index("send_escalation")
    assert seq.index("sync_landing_branch", page) < seq.index("run_agent_attempt", page)


async def test_a_node_code_rejection_after_a_charged_requeue_stays_charged(env):
    world = CollisionWorld({"us1": [passing(), passing()]}, client=env.client, press="KILL")
    from tests.test_moved_base_is_not_charged import unmoved_base_checks_failed
    world.script_landing("us1", unmoved_base_checks_failed(), unmoved_base_checks_failed())
    world.script_sync("us1", clean=True, base_ref=NODE_BASE)
    status = await finish(env, world)
    assert status.nodes["us1"].reruns == 0
    assert spend(status) == (2, 0, 1)
    assert len(world.escalation_requests) == 1
    assert len(world.sync_requests) == 1


async def test_status_carries_compiled_edges_and_only_the_colliding_node_reruns(env):
    from factory.cli.nouns.build import render_status
    from tests.test_temporal_payload_shape import payload_of
    import json

    world = collision(env)
    world._script.update({"us2": [passing()], "us3": [passing()]})
    graph = make_graph([
        make_node("us1", "US1"),
        make_node("us2", "US2", depends_on=["us1"]),
        make_node("us3", "US3", depends_on_merged=["us2"]),
    ])
    status = await asyncio.wait_for(run_epic(env, world, graph=graph, landing_config=CONFIG), 45)
    assert {key: node.reruns for key, node in status.nodes.items()} == {"us1": 1, "us2": 0, "us3": 0}
    for compiled in graph.nodes:
        node = status.nodes[compiled.id]
        assert node.depends_on == tuple(compiled.depends_on)
        assert node.depends_on_merged == tuple(compiled.depends_on_merged)
        if compiled.id != "us1":
            assert node.attempt == 1 and node.recovery_cycles == 0 and node.free_rebases == 0
            assert node.branch.endswith("/" + compiled.id)
    assert {r.node_id for r in world.archive_requests} == {"us1"}
    assert [r.node_id for r in world.prepare_requests].count("us2") == 1
    assert [r.node_id for r in world.prepare_requests].count("us3") == 1
    rendered = render_status(EPIC_ID, json.loads(payload_of(status).data), "COMPLETED")
    assert "shape  3 stories, width 1, longest chain 3 (us1 → us2 → us3), fan-out 1.0" in rendered
    assert "rerun 1" in next(line for line in rendered.splitlines() if line.startswith("us1"))
    assert all("rerun" not in line for line in rendered.splitlines() if line.startswith(("us2", "us3")))
    [event] = events(world, "landing", "rerun")
    assert f"PR #{world._pr_number_for('us1')}" in event.detail
    assert "BASE_MOVED" in event.detail and "after attempt 1" in event.detail and "src/calc.py" in event.detail


def test_old_payloads_default_the_new_fields_and_the_ladder_view_is_local():
    from factory.mergequeue.models import Landing
    from factory.workgraph.models import NodeRecord
    from tests.test_temporal_payload_shape import decode_as, payload_missing

    current = wm.NodeStatus(NodeState.RUNNING, 1, "factory/272/us1", reruns=1,
                            depends_on=("a",), depends_on_merged=("b",))
    old = decode_as(payload_missing(current, "reruns", "depends_on", "depends_on_merged"), wm.NodeStatus)
    assert old.reruns == 0 and old.depends_on == () and old.depends_on_merged == ()
    landing = Landing("us1", "factory/272/us1", requeued_free=True)
    assert decode_as(payload_missing(landing, "requeued_free"), Landing).requeued_free is False
    record = NodeRecord("us1", "factory/272/us1")
    # Distinct objects make slicing observable without inventing AttemptRecords.
    record.history[:] = [object(), object(), object()]
    record.escalations[:] = ["RETRY", "RETRY"]
    record.ladder_history_start = 2
    record.ladder_escalations_start = 1
    assert wm.EpicWorkflow()._ladder_view(record) == (record.history[2:], ["RETRY"])
    assert len(record.history) == 3 and len(record.escalations) == 2


def test_real_archive_commits_mid_merge_markers_and_retires_only_its_remote(tmp_path, monkeypatch):
    import subprocess
    from pathlib import Path
    from factory.workgraph.worktree import (
        ensure, archive_and_clear_remote_branch, archive_branch_prefix,
    )
    from tests.target_repo import build_target_repo, git, git_env

    # Production git calls also ignore the host's configuration and identity.
    for key, value in git_env().items():
        if key != "HOME":
            monkeypatch.setenv(key, value)
    repo = build_target_repo(tmp_path / "target")
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "--bare", str(remote))
    git(repo, "remote", "add", "origin", str(remote))
    (repo / "collision.txt").write_text("original\n")
    git(repo, "add", "collision.txt")
    git(repo, "commit", "-m", "common base")
    git(repo, "push", "origin", "main")
    root = tmp_path / "factory"
    prepared = ensure(repo, "272", "us1", factory_root=root)
    sibling = ensure(repo, "272", "us2", factory_root=root)
    path = Path(prepared.path)
    (path / "collision.txt").write_text("node contribution\n")
    git(path, "add", "collision.txt")
    git(path, "commit", "-m", "node work")
    node_tip = git(path, "rev-parse", "HEAD").strip()
    git(path, "push", "origin", prepared.branch)
    git(repo, "push", "origin", sibling.branch)
    sibling_tip = git(repo, "rev-parse", sibling.branch).strip()
    sibling_files = sorted(p.name for p in Path(sibling.path).iterdir())
    sibling_sidecar = root / "worktrees/272/us2.json"
    sibling_pin = sibling_sidecar.read_bytes()
    (repo / "collision.txt").write_text("landed sibling contribution\n")
    git(repo, "add", "collision.txt")
    git(repo, "commit", "-m", "new landing head")
    git(repo, "push", "origin", "main")
    merged = subprocess.run(["git", "-C", str(path), "merge", "main"],
                            env=git_env(), capture_output=True, text=True)
    assert merged.returncode == 1
    markers = (path / "collision.txt").read_text()
    assert "<<<<<<< HEAD" in markers and "=======" in markers and ">>>>>>> main" in markers
    assert git(path, "ls-files", "--unmerged")

    report = archive_and_clear_remote_branch(repo, "272", "us1", factory_root=root)
    assert report[0] == "archived branch"
    assert report[1].startswith("deleted ")  # first remote-half line, pinned vocabulary
    [archive] = git(repo, "for-each-ref", "--format=%(refname)",
                    f"refs/heads/{archive_branch_prefix('272', 'us1')}").splitlines()
    assert git(repo, "show", f"{archive}:collision.txt") == markers
    git(repo, "merge-base", "--is-ancestor", node_tip, archive)
    assert not path.exists()
    assert not (root / "worktrees/272/us1.json").exists()
    assert not git(repo, "ls-remote", "origin", f"refs/heads/{prepared.branch}").strip()
    assert git(remote, "show", f"{archive}:collision.txt") == markers
    assert git(repo, "rev-parse", sibling.branch).strip() == sibling_tip
    assert git(remote, "rev-parse", sibling.branch).strip() == sibling_tip
    assert sorted(p.name for p in Path(sibling.path).iterdir()) == sibling_files
    assert sibling_sidecar.read_bytes() == sibling_pin
    assert git(Path(sibling.path), "status", "--porcelain") == ""
    fresh = ensure(repo, "272", "us1", factory_root=root)
    assert fresh.base_ref == git(repo, "rev-parse", "refs/remotes/origin/main").strip()
    assert git(Path(fresh.path), "rev-parse", "HEAD").strip() == fresh.base_ref
    assert (Path(fresh.path) / "collision.txt").read_text() == "landed sibling contribution\n"


async def test_rerun_failures_get_the_whole_first_rung_again(env):
    world = collision(env)
    world._script["us1"] = [failing(1), failing(2), passing(), failing(4), passing()]
    status = await finish(env, world, config=VerificationConfig(max_attempts=2))
    assert status.nodes["us1"].state == NodeState.MERGED
    assert [key.persona for key in world.key_requests] == [
        "implementer", "implementer", "debugger", "implementer", "implementer",
    ]
    assert len(status.nodes["us1"].history) == 5
    assert [a.attempt for a in world.salvages] == [3, 5]
    assert [a.attempt for a in world.attempts] == [1, 2, 3, 4, 5]
    assert [a.launch_ordinal for a in world.key_requests] == [1, 2, 3, 4, 5]
    assert len({r.lease.key_alias for r in world.teardowns}) == 5
    assert not world.escalation_requests
    assert len(world.criteria_requests) == 1
    [event] = events(world, "landing", "rerun")
    assert "after attempt 3" in event.detail


async def test_node_code_after_a_reruns_free_rebase_cannot_rerun_twice(env):
    world = collision(env, press="KILL")
    new_pr = world._pr_number_for("us1") + 10000
    world.landing_snapshots[new_pr] = [moved_base_checks_failed(ANOTHER_LANDED)] * 3
    world.script_sync("us1", clean=True, base_ref=ANOTHER_LANDED)
    status = await finish(env, world)
    node = status.nodes["us1"]
    assert node.reruns == 1 and node.state == NodeState.KILLED
    assert spend(status) == (3, 0, 1)
    assert node.free_rebases == 2
    assert len(world.escalation_requests) == 1
    assert [key.persona for key in world.key_requests] == ["implementer"] * 3
    assert len(world.prepare_requests) == 3


def test_marker_is_consulted_only_after_every_other_rerun_condition(monkeypatch):
    from factory.mergequeue.models import Landing
    from factory.workgraph.models import NodeRecord

    seen = []
    monkeypatch.setattr(wm.workflow, "patched", lambda marker: seen.append(marker) or True)
    epic = wm.EpicWorkflow()
    record = NodeRecord("us1", "factory/272/us1")
    landing = Landing("us1", record.branch)
    assert not epic._may_rerun(record, landing, CONFIG, granted=True)
    record.reruns = 1
    assert not epic._may_rerun(record, landing, CONFIG, granted=False)
    record.reruns = 0
    assert not epic._may_rerun(record, replace(landing, free_rebases=CONFIG.max_free_rebases), CONFIG, granted=False)
    assert seen == []
    assert epic._may_rerun(record, landing, CONFIG, granted=False)
    assert seen == [PATCH]
