"""US3: real journals, fake forge evidence, interpreter and back-fill controls."""

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml
from temporalio import activity
from temporalio.converter import default as default_data_converter
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment

from factory.activities import attestation_activities as activities
from factory.attestation import intake
from factory.attestation.archive import export_packet, read_manifest
from factory.attestation.attachments import read_attachment_content, read_attachment_events
from factory.attestation.journal import latest_launch, read_packet, record_launch
from factory.cli.errors import OperatorError
from factory.cli.nouns import attestation as noun
from factory.mergequeue.forge import DeliveryRun, ForgeError, LandedChange, RunArtifact
from factory.verify.factory_yaml import FactoryConfigError, parse_factory_config
from factory.verify.models import ArtifactType, IntakeRule, PacketPolicy, VerificationConfig
from factory.workgraph import workflow as workflow_module
from factory.workgraph.models import EpicState, NodeState
from tests import test_interpreter
from tests.fake_forge import FakeForge, RepositoryModel
from tests.target_repo import build_target_repo, git
from tests.test_attestation_lifecycle import (SBOM, evidence_root, lifecycle_activities, packet_files, relocated_stores,
    seed_artifacts, seed_evidence, seed_launch)
from tests.test_interpreter import env, ScriptedWorld, failing, make_graph, make_node, passing, run_epic, states


HEAD = "a" * 40
LANDED = "b" * 40
SUBJECT = "org/repo:069-x/us1"


def evidence_world(root: Path) -> FakeForge:
    seed_launch(root / "attestation.db", "org/repo", "069-x", "us1", "invocation")
    artifact = RunArtifact("attestation-rustfmt", 2)
    runs = (
        DeliveryRun("proposal", "checks", 10, 1, HEAD, "completed", "success", (), (artifact,)),
        DeliveryRun("landing", "checks", 20, 1, LANDED, "completed", "success"),
    )
    return FakeForge(RepositoryModel(
        landed_changes={LANDED: LandedChange(7, HEAD, LANDED, runs)},
        artifact_files={(10, artifact.name): (("rustfmt.json", "{}"),)},
    ))


def test_landed_story_attaches_rule_matched_json(tmp_path: Path) -> None:
    forge = evidence_world(tmp_path)
    from factory.attestation.intake import collect_landed_evidence
    from factory.verify.models import IntakeRule, PacketPolicy

    result = collect_landed_evidence(
        tmp_path, PacketPolicy(enabled=True, intake=(IntakeRule("attestation-*", "*.json", "code_quality"),)),
        forge, target="org/repo", epic_id="069-x", node_id="us1", landed_revision=LANDED,
        packet_id="069-x:us1:evidence:cli", forge_name="fake",
    )
    assert result.status == "attached"
    events = read_attachment_events(tmp_path / "attestation.db", SUBJECT)
    reports = [event for event in events if event.category == "code_quality"]
    assert len(reports) == 1
    assert read_attachment_content(tmp_path / "attestation.db", reports[0].event_revision) == b"{}"


RULES = [
    {"artifact": "attestation-rustfmt", "files": "*.json", "category": "code_quality"},
    {"artifact": "attestation-*", "files": "*.json", "category": "integration"},
    {"artifact": "sbom", "files": "*.cdx.json", "category": "sbom"},
]
POLICY = PacketPolicy(enabled=True, intake=tuple(IntakeRule(**rule) for rule in RULES))


def manifest(**packet):
    return yaml.safe_dump({"version": 2, "runtime": "bwrap", "gates": {"test": "true"}, "packet": packet})


def collect(root, forge, policy=POLICY):
    return intake.collect_landed_evidence(
        root, policy, forge, target="org/repo", epic_id="069-x", node_id="us1",
        landed_revision=LANDED, packet_id="069-x:us1:evidence:cli", forge_name="fake",
    )


def test_manifest_loads_ordered_rules():
    policy = parse_factory_config(manifest(enabled=True, intake=RULES)).packet_policy
    assert policy.intake == POLICY.intake
    assert list(policy.__dataclass_fields__)[-1] == "intake"
    assert parse_factory_config(manifest(enabled=True)).packet_policy.intake == ()


@pytest.mark.parametrize("policy, historical", [(POLICY, False), (PacketPolicy(), False), (PacketPolicy(), True)])
def test_packet_policy_decodes_before_its_module_is_imported_in_sandbox(monkeypatch, policy, historical):
    converter = default_data_converter().payload_converter
    payload = converter.to_payload(policy)
    if historical:
        document = json.loads(payload.data)
        del document["intake"]
        payload.data = json.dumps(document).encode()
    # A passed-through EpicInput can refer to PacketPolicy before the sandbox
    # imports factory.verify.models into its own module table.
    with monkeypatch.context() as scoped:
        scoped.delitem(sys.modules, PacketPolicy.__module__)
        decoded = converter.from_payload(payload, PacketPolicy)
    assert decoded == policy
    assert all(isinstance(rule, IntakeRule) for rule in decoded.intake)


@pytest.mark.parametrize("rules, selected, rule", [
    ({}, [], "type"), (None, [], "type"), ("rules", [], "type"),
    ([{}], [], "rule"), ([None], [], "rule"),
    ([{**RULES[0], "extra": "x"}], [], "rule"),
    ([{"artifact": "x", "files": "*"}], [], "rule"),
    ([{**RULES[0], "": "x"}], [], "rule"),
    *[([{**RULES[0], key: value}], [], "value")
      for key in ("artifact", "files", "category") for value in ("", "  ", 1, None)],
    ([{**RULES[0], "category": "unknown"}], [], "category"),
    ([RULES[0]], ["integration"], "unselected"),
])
def test_manifest_refuses_invalid_intake(rules, selected, rule):
    with pytest.raises(FactoryConfigError, match=f"packet_intake_{rule}") as raised:
        parse_factory_config(manifest(enabled=True, categories=selected, intake=rules))
    assert raised.value.rule == "packet"


@pytest.mark.parametrize("revision_key", ["tested_sha", "commit_sha", "absent"])
def test_both_sides_revisions_first_rule_all_members_and_repeat(tmp_path, revision_key):
    forge = evidence_world(tmp_path)
    original = latest_launch(tmp_path / "attestation.db", "org/repo", "069-x", "us1")
    record_launch(tmp_path / "attestation.db", replace(original, invocation_id="new", epic_run_id="new-run",
        launch_ordinal=1, spec_revision="new-spec", spec_fingerprint="c" * 64))
    native = export_packet(tmp_path, SUBJECT)
    tested = "c" * 40
    metadata = {revision_key: tested, "job": "rustfmt"}
    first, second = forge.model.landed_changes[LANDED].runs
    forge.model.landed_changes[LANDED] = replace(forge.model.landed_changes[LANDED], runs=(
        replace(first, attempt=2, jobs=(("rustfmt", "success"),), artifacts=first.artifacts + (
            RunArtifact("attestation-other"), RunArtifact("sbom"), RunArtifact("unmatched", expired=True))),
        replace(second, artifacts=first.artifacts)))
    forge.model.artifact_files.update({
        (10, "attestation-rustfmt"): (("z.json", "{}"), ("nested/a.json", json.dumps(metadata)), ("ignore.txt", "text")),
        (10, "attestation-other"): (("other.json", "{}"),),
        (10, "sbom"): (("app.cdx.json", "{}"), ("ignore.json", "{}")),
        (20, "attestation-rustfmt"): (("landing.json", "{}"),),
    })
    forge.download_run_artifact = Mock(wraps=forge.download_run_artifact)
    result = collect(tmp_path, forge)
    assert result.status == "attached", result.reason
    events = read_attachment_events(tmp_path / "attestation.db", SUBJECT)
    assert len(events) == 7
    assert [event.category for event in events].count("code_quality") == 3
    assert [event.category for event in events].count("sbom") == 1
    assert {call.args[1] for call in forge.download_run_artifact.call_args_list} == {
        "attestation-rustfmt", "attestation-other", "sbom"}
    for event in events:
        assert event.subject_revision == "new-spec"
        assert event.attempted_revision == HEAD
        assert event.landed_revision == LANDED
        assert event.submitter == "ergane-intake"
        assert event.claimed_status == "success"
        if event.relationship == "branch":
            assert event.run_id == "10.2"
            assert event.tested_revision == (f"proposal-7-merge@{HEAD}" if revision_key == "absent" else tested)
        else:
            assert event.relationship == "merge_group"
            assert event.tested_revision == LANDED
    verdicts = [event for event in events if event.producer.endswith("/verdict")]
    assert len(verdicts) == 2
    for event in verdicts:
        document = json.loads(read_attachment_content(tmp_path / "attestation.db", event.event_revision))
        assert document["workflow"] == "checks" and document["conclusion"] == "success"
        assert document["side"] in ("proposal", "landing")
    packet = read_packet(tmp_path / "attestation.db", "069-x:us1:evidence:cli")
    assert packet.status == "completed" and packet.revision == result.revision
    assert read_manifest(tmp_path / packet.archive_path)["predecessor_revision"] == native.revision
    archives = set(tmp_path.rglob("*.zip"))
    again = collect(tmp_path, forge)
    assert again.status == "attached" and again.revision == result.revision
    assert read_attachment_events(tmp_path / "attestation.db", SUBJECT) == events
    assert set(tmp_path.rglob("*.zip")) == archives
    assert list((tmp_path / "attestation/intake-work").iterdir()) == []


async def test_the_packet_made_after_landing_keeps_the_gate_artifacts_of_the_one_before(relocated_stores):
    forge = evidence_world(relocated_stores)
    seed_artifacts("069-x", "us1", {"sbom.json": (ArtifactType.SBOM, SBOM)})
    seed_evidence(relocated_stores / "attestation.db", "evidence")
    native = await ActivityEnvironment().run(activities.finalize_attempt_packet, activities.FinalizeAttemptPacketInput(
        "native", "evidence", "org/repo", "069-x", "us1", 1, "merged"))

    result = collect(relocated_stores, forge)

    assert result.status == "attached", result.reason
    successor = relocated_stores / read_packet(relocated_stores / "attestation.db", "069-x:us1:evidence:cli").archive_path
    assert read_manifest(successor)["predecessor_revision"] == native.record.revision
    for archive in (relocated_stores / native.record.archive_path, successor):
        assert packet_files(archive)["sbom.json"] == SBOM


def test_unselected_integration_skips_verdict_and_head_sha_uses_fallback(tmp_path):
    forge = evidence_world(tmp_path)
    forge.model.artifact_files[(10, "attestation-rustfmt")] = (("report.json", json.dumps({"tested_sha": HEAD, "commit_sha": "bad"})),)
    result = collect(tmp_path, forge, replace(POLICY, categories=("code_quality",), intake=(POLICY.intake[0],)))
    assert result.status == "attached"
    events = read_attachment_events(tmp_path / "attestation.db", SUBJECT)
    assert len(events) == 1 and events[0].category == "code_quality"
    assert events[0].tested_revision == f"proposal-7-merge@{HEAD}"


@pytest.mark.parametrize("cause", ["unfinished", "failure", "missing-proposal", "missing-landing", "expired", "unknown"])
def test_preflight_delivers_nothing(tmp_path, cause):
    forge = evidence_world(tmp_path)
    change = forge.model.landed_changes[LANDED]
    if cause == "unknown":
        (tmp_path / "attestation.db").unlink()
    elif cause.startswith("missing"):
        forge.model.landed_changes[LANDED] = replace(change, runs=tuple(run for run in change.runs if run.side != cause[8:]))
    else:
        # Put the bad evidence last, after the otherwise deliverable run.
        last = replace(change.runs[1],
            status="in_progress" if cause == "unfinished" else "completed",
            conclusion="failure" if cause == "failure" else "success",
            artifacts=(RunArtifact("attestation-other", expired=cause == "expired"),))
        forge.model.landed_changes[LANDED] = replace(change, runs=(change.runs[0], last))
    forge.download_run_artifact = Mock(wraps=forge.download_run_artifact)
    if cause == "unfinished":
        with pytest.raises(intake.IntakeUnfinished, match="20.*in_progress"):
            collect(tmp_path, forge)
    else:
        result = collect(tmp_path, forge)
        assert result.status == "refused"
        assert {"failure": "did not succeed", "expired": "expired", "unknown": "unknown subject"}.get(cause, "has no run") in result.reason
    forge.download_run_artifact.assert_not_called()
    assert read_attachment_events(tmp_path / "attestation.db", SUBJECT) == ()


def test_unsafe_files_are_skipped_and_folder_removed(tmp_path, monkeypatch):
    forge = evidence_world(tmp_path)
    outside = tmp_path / "outside.json"
    outside.write_text("secret")
    download = forge.download_run_artifact
    def unsafe(run_id, name, destination):
        download(run_id, name, destination)
        (destination / "link.json").symlink_to(outside)
        (destination / "linked-dir").symlink_to(tmp_path, target_is_directory=True)
        (destination / "large.json").write_bytes(b"x" * 2049)
        (destination / "escape.json").write_text("{}")
    forge.download_run_artifact = unsafe
    resolve = Path.resolve
    monkeypatch.setattr(Path, "resolve", lambda path, *a, **kw: outside if path.name == "escape.json" else resolve(path, *a, **kw))
    result = collect(tmp_path, forge, replace(POLICY, max_attachment_bytes=2048))
    assert result.status == "attached", result.reason
    assert len(result.attached) == 3
    assert len(result.skipped) == 4
    assert any("outside download folder" in reason for reason in result.skipped)
    assert any("larger than" in reason for reason in result.skipped)
    assert sum("link" in reason for reason in result.skipped) == 2
    assert outside.read_text() == "secret"
    assert list((tmp_path / "attestation/intake-work").iterdir()) == []


def test_download_failure_removes_folder_without_delivery(tmp_path):
    forge = evidence_world(tmp_path)
    def broken(run_id, name, destination):
        (destination / "partial.json").write_text("{}")
        raise ForgeError("FORGE_NOT_FOUND", "download unavailable")
    forge.download_run_artifact = broken
    result = collect(tmp_path, forge)
    assert result.status == "refused" and "download unavailable" in result.reason
    assert read_attachment_events(tmp_path / "attestation.db", SUBJECT) == ()
    assert list((tmp_path / "attestation/intake-work").iterdir()) == []


async def test_activity_uses_journal_root_declared_forge_and_retryable_unfinished(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "ergane.yaml").write_text(manifest(enabled=True, intake=RULES))
    forge = evidence_world(tmp_path)
    seed_launch(tmp_path / "attestation.db", str(repo), "069-x", "us1", "activity")
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(tmp_path / "attestation.db"))
    monkeypatch.setattr(activities, "resolve_forge_for_repo", lambda *, repo_path: forge if repo_path == str(repo) else None)
    request = activities.CollectLandedEvidenceInput(str(repo), "069-x", "us1", LANDED, "epic-run", POLICY)
    change = forge.model.landed_changes[LANDED]
    forge.model.landed_changes[LANDED] = replace(change, runs=(replace(change.runs[0], status="queued"), change.runs[1]))
    with pytest.raises(ApplicationError) as raised:
        await ActivityEnvironment().run(activities.collect_landed_evidence, request)
    assert raised.value.type == "IntakeUnfinished" and not raised.value.non_retryable
    forge.model.landed_changes[LANDED] = change
    result = await ActivityEnvironment().run(activities.collect_landed_evidence, request)
    assert result.status == "attached"
    assert read_packet(tmp_path / "attestation.db", "069-x:us1:evidence:epic-run").revision == result.revision
    forge.model.landed_changes[LANDED] = replace(change, runs=())
    assert (await ActivityEnvironment().run(activities.collect_landed_evidence, request)).status == "refused"


@pytest.mark.parametrize("outcome", ["attached", "refused", "failure", "marker-off"])
async def test_epic_collects_merged_nodes_in_graph_order_before_epic_packet(
    env, evidence_root, monkeypatch, outcome,
):
    script = ScriptedWorld({"us2": [passing()], "us1": [passing()], "us3": [failing(1)]}, client=env.client)
    lifecycle_activities(script)
    calls = []
    markers = []
    original = workflow_module.workflow.patched
    def patched(name):
        markers.append(name)
        return False if name == "landed-evidence-v1" and outcome == "marker-off" else original(name)
    monkeypatch.setattr(workflow_module.workflow, "patched", patched)

    @activity.defn(name="collect_landed_evidence")
    async def observed(request: activities.CollectLandedEvidenceInput) -> intake.IntakeResult:
        calls.append(request)
        script._log("intake", request.node_id)
        if outcome == "failure":
            raise ApplicationError("forge unavailable", non_retryable=True)
        return intake.IntakeResult(outcome, "fixture refusal" if outcome == "refused" else "")

    @activity.defn(name="finalize_epic_packet")
    async def epic_packet(request: activities.FinalizeEpicPacketInput) -> activities.FinalizePacketOutput:
        script._log("epic_packet", "_epic")
        return await activities.finalize_epic_packet(request)

    script.extra_activities = [item for item in script.extra_activities if item != activities.finalize_epic_packet] + [observed, epic_packet]
    status = await run_epic(env, script,
        graph=make_graph([make_node("us2", "US2"), make_node("us1", "US1"), make_node("us3", "US3")]),
        config=VerificationConfig(max_attempts=1), packet_policy=POLICY)
    assert status.epic_state == EpicState.COMPLETED
    assert states(status) == {"us2": NodeState.MERGED, "us1": NodeState.MERGED, "us3": NodeState.KILLED}
    assert "landed-evidence-v1" in markers
    assert [request.node_id for request in calls] == ([] if outcome == "marker-off" else ["us2", "us1"])
    assert all(request.landed_revision == "merge-commit-sha" and request.epic_run_id and request.packet_policy == POLICY for request in calls)
    history = await env.client.get_workflow_handle(test_interpreter.WORKFLOW_ID).fetch_history()
    scheduled = [event.activity_task_scheduled_event_attributes for event in history.events if event.HasField("activity_task_scheduled_event_attributes")]
    names = [event.activity_type.name for event in scheduled]
    assert names[-1] == "finalize_epic_packet"
    if calls:
        assert names[-3:] == ["collect_landed_evidence", "collect_landed_evidence", "finalize_epic_packet"]
    for event in scheduled:
        if event.activity_type.name == "collect_landed_evidence":
            assert event.start_to_close_timeout.seconds == 600
            assert event.retry_policy.initial_interval.seconds == 60
            assert event.retry_policy.maximum_interval.seconds == 300
            assert event.retry_policy.backoff_coefficient == 2
            assert event.retry_policy.maximum_attempts == 9


@pytest.mark.parametrize("policy", [PacketPolicy(), replace(POLICY, enabled=False), PacketPolicy(enabled=True)])
async def test_epic_without_intake_never_consults_marker(env, evidence_root, monkeypatch, policy):
    script = ScriptedWorld({"us1": [passing()]}, client=env.client)
    if policy.enabled:
        lifecycle_activities(script)
    original = workflow_module.workflow.patched
    def patched(name):
        assert name != "landed-evidence-v1"
        return original(name)
    monkeypatch.setattr(workflow_module.workflow, "patched", patched)
    status = await run_epic(env, script, graph=make_graph([make_node("us1", "US1")]), packet_policy=policy)
    assert status.epic_state == EpicState.COMPLETED and states(status) == {"us1": NodeState.MERGED}


def cli_world(tmp_path, target_override):
    repo = build_target_repo(tmp_path / "repo")
    (repo / "ergane.yaml").write_text(manifest(enabled=True, intake=RULES) + "landing_branch: delivery\n")
    spec = repo / "specs/069-x"
    spec.mkdir(parents=True)
    text = "# Feature Specification: x\n\n## User Scenarios & Testing\n\n"
    for number in (1, 2):
        text += f"### User Story {number} - Story (Priority: P1)\n\nAs a user, I need this.\n\n**Acceptance Scenarios**:\n\n1. **Given** x, **When** y, **Then** z.\n\n"
    text += "## Requirements\n\n- **FR-001**: The system MUST work.\n"
    (spec / "spec.md").write_text(text)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "spec")
    git(repo, "checkout", "-qb", "delivery")
    revisions = []
    for number in (1, 2):
        git(repo, "commit", "--allow-empty", "-qm", f"069-x/us{number}: US{number} (#{number})")
        revisions.append(git(repo, "rev-parse", "HEAD").strip())
    # HEAD is deliberately not the declared landing branch.
    git(repo, "checkout", "-q", "main")
    forge = evidence_world(tmp_path)
    change = forge.model.landed_changes.pop(LANDED)
    for revision in revisions:
        forge.model.landed_changes[revision] = replace(change, landed_revision=revision, runs=(
            change.runs[0], replace(change.runs[1], head_revision=revision)))
    label = target_override or str(repo.resolve())
    seed_launch(tmp_path / "attestation.db", label, "069-x", "us1", "cli-1")
    return repo, forge, label, revisions


@pytest.mark.parametrize("target_override", [None, "recorded-target"])
def test_cli_backfill_uses_declared_branch_and_runs_all_stories(tmp_path, monkeypatch, capsys, target_override):
    repo, forge, label, revisions = cli_world(tmp_path, target_override)
    seed_launch(tmp_path / "attestation.db", label, "069-x", "us2", "cli-2")
    monkeypatch.setattr(noun, "resolve_forge_for_repo", lambda *, repo_path: forge if repo_path == str(repo) else None)
    reader = Mock(wraps=noun.landed_facts)
    monkeypatch.setattr(noun, "landed_facts", reader)
    command = argparse.Namespace(spec_dir=Path("specs/069-x"), root=tmp_path, target_repo=repo, target=target_override, story=[])
    assert noun._intake_command(command) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 2 and lines[0].startswith("US1: attached ") and lines[1].startswith("US2: attached ")
    assert reader.call_args.kwargs == {"default_branch": "delivery", "fetch": False}
    for number, revision in enumerate(revisions, 1):
        packet = read_packet(tmp_path / "attestation.db", f"069-x:us{number}:evidence:cli")
        assert packet.status == "completed"
        events = read_attachment_events(tmp_path / "attestation.db", f"{label}:069-x/us{number}")
        assert any(event.tested_revision == revision and event.relationship == "merge_group" for event in events)


def test_cli_story_filter_and_refusal_exit(tmp_path, monkeypatch, capsys):
    repo, forge, _, _ = cli_world(tmp_path, "org/repo")
    monkeypatch.setattr(noun, "resolve_forge_for_repo", lambda **kwargs: forge)
    command = argparse.Namespace(spec_dir=Path("specs/069-x"), root=tmp_path, target_repo=repo, target="org/repo", story=["US1"])
    assert noun._intake_command(command) == 0
    assert len(capsys.readouterr().out.splitlines()) == 1
    command.story = []
    with pytest.raises(OperatorError, match="refused"):
        noun._intake_command(command)
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 2 and lines[0].startswith("US1: attached") and "US2: refused unknown subject" in lines[1]


@pytest.mark.parametrize("packet", [{"enabled": False, "intake": RULES}, {"enabled": True}])
def test_cli_refuses_off_or_no_rules(tmp_path, packet):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "ergane.yaml").write_text(manifest(**packet))
    with pytest.raises(OperatorError, match="packet intake"):
        noun._intake_command(argparse.Namespace(spec_dir="069-x", root=tmp_path, target_repo=repo, target=None, story=[]))


def test_intake_parser_requires_root_and_target_repo():
    parser = argparse.ArgumentParser()
    noun.add_attestation_parser(parser.add_subparsers())
    with pytest.raises(SystemExit):
        parser.parse_args(["attestation", "intake", "specs/069-x"])
    arguments = parser.parse_args(["attestation", "intake", "specs/069-x", "--root", "R", "--target-repo", "P", "--story", "US1", "--story", "US2"])
    assert arguments.run == noun._intake_command and arguments.story == ["US1", "US2"]


def test_job_conclusion_and_distinct_artifacts_with_same_member(tmp_path):
    forge = evidence_world(tmp_path)
    change = forge.model.landed_changes[LANDED]
    first, second = change.runs
    forge.model.landed_changes[LANDED] = replace(change, runs=(
        replace(first, jobs=(("rustfmt", "skipped"),), artifacts=(RunArtifact("attestation-rustfmt"), RunArtifact("attestation-other"))), second))
    forge.model.artifact_files[(10, "attestation-rustfmt")] = (("report.json", "{}"),)
    forge.model.artifact_files[(10, "attestation-other")] = (("report.json", "{}"),)
    result = collect(tmp_path, forge, replace(POLICY, require_complete=True, categories=("integration", "code_quality", "security"), intake=POLICY.intake[:2]))
    assert result.status == "attached", result.reason
    events = read_attachment_events(tmp_path / "attestation.db", SUBJECT)
    reports = [event for event in events if event.delivery_id.endswith("report.json")]
    assert len(reports) == 2 and len({event.delivery_id for event in reports}) == 2
    assert {event.claimed_status for event in reports} == {"skipped", "success"}
    assert next(event for event in reports if event.category == "code_quality").claimed_status == "skipped"
