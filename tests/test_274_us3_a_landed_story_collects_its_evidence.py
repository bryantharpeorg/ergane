"""274 US3: a landed story collects its own CI evidence (US3-S1 to US3-S11).

Every fixture is real: a journal written by `record_launch`, a `FakeForge`
answering from its scripted model, and packets written by the real
`export_packet`. The epic scenarios drive the real `EpicWorkflow` through
`tests/test_interpreter.py`'s `run_epic` with the intake activity stubbed by
name, as the packet activities are stubbed in `tests/test_attestation_lifecycle`.
"""

from __future__ import annotations

import argparse
import os
import sys
import zipfile
from dataclasses import fields
from pathlib import Path

import pytest
import yaml
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment, WorkflowEnvironment

from factory.activities import attestation_activities
from factory.activities.attestation_activities import (
    CollectLandedEvidenceInput,
    FinalizeEpicPacketInput,
    collect_landed_evidence as the_activity,
    finalize_epic_packet,
)
from factory.attestation.archive import read_manifest
from factory.attestation.attachments import read_attachment_events
from factory.attestation.intake import IntakeResult, IntakeUnfinished, collect_landed_evidence
from factory.attestation.journal import read_packets, record_launch
from factory.attestation.models import LaunchRecord, RungSelection
from factory.cli.errors import OperatorError
from factory.cli.nouns import attestation as noun
from factory.mergequeue.forge import DeliveryRun, LandedChange, RunArtifact
from factory.verify.factory_yaml import FactoryConfigError, parse_factory_config
from factory.verify.models import IntakeRule, PacketPolicy, VerificationConfig
from factory.workgraph.models import EpicState, NodeState
from factory.workgraph import workflow as workflow_module
from tests.fake_forge import FakeForge, RepositoryModel
from tests.target_repo import build_target_repo, git
from tests.test_attestation_lifecycle import lifecycle_activities
from tests.test_attestation_policy import manifest
from tests.test_interpreter import ScriptedWorld, failing, make_graph, make_node, passing, run_epic, states

TARGET, EPIC, NODE = "team/repo", "167", "us1"
SUBJECT = f"{TARGET}:{EPIC}/{NODE}"
LANDED, HEAD = "c" * 40, "b" * 40
MERGED, TESTED = "e" * 40, "d" * 40
RULES = (
    {"artifact": "attestation-rustfmt", "files": "*.json", "category": "code_quality"},
    {"artifact": "attestation-*", "files": "*.json", "category": "integration"},
    {"artifact": "sbom", "files": "*.cdx.json", "category": "sbom"},
)
MARKER = "landed-evidence-v1"


# --- fixtures -----------------------------------------------------------------------


def policy(**changes: object) -> PacketPolicy:
    return PacketPolicy(**{
        "enabled": True, "intake": tuple(IntakeRule(**rule) for rule in RULES),
        "max_attachment_bytes": 4096, "max_total_attachment_bytes": 1 << 20, **changes})


def launch(root: Path, node: str = NODE, revision: str = "spec-rev-1", invocation: str = "inv-1",
           target: str = TARGET, epic: str = EPIC) -> Path:
    """Give one subject a launch; the journal is created with its schema."""
    journal = root / "attestation.db"
    record_launch(journal, LaunchRecord(target, revision, "f" * 64, epic, "workflow", "run", node,
        invocation, 1, 1, "builder", "attempt", None, None, None, "alias", None, RungSelection(), (), "test"))
    return journal


def run(side: str, run_id: int, artifacts: tuple[RunArtifact, ...] = (), **changes: object) -> DeliveryRun:
    """One completed, successful run with one successful job, unless changed."""
    values: dict[str, object] = {
        "side": side, "workflow": "CI", "run_id": run_id, "attempt": 1,
        "head_revision": HEAD if side == "proposal" else LANDED,
        "status": "completed", "conclusion": "success", "jobs": (("build", "success"),),
        "artifacts": artifacts,
    }
    return DeliveryRun(**{**values, **changes})  # type: ignore[arg-type]


RUSTFMT = RunArtifact("attestation-rustfmt", 90)


def green(*artifacts: RunArtifact) -> FakeForge:
    """A forge holding one landed change, 77, that both sides tested green."""
    return FakeForge(RepositoryModel(landed_changes={LANDED: LandedChange(77, HEAD, LANDED, (
        run("proposal", 503, artifacts), run("landing", 702)) )}, artifact_files={}))


def forge_with(*runs: DeliveryRun, files: dict | None = None) -> FakeForge:
    return FakeForge(RepositoryModel(
        landed_changes={LANDED: LandedChange(77, HEAD, LANDED, runs)}, artifact_files=files or {}))


def intake(root: Path, forge: FakeForge, **changes: object) -> object:
    return collect_landed_evidence(root, policy(**changes), forge, target=TARGET, epic_id=EPIC, node_id=NODE,
        landed_revision=LANDED, packet_id=f"{EPIC}:{NODE}:evidence:cli", forge_name="forge.test")


def attached(journal: Path, subject: str = SUBJECT) -> dict:
    """One subject's attachments by delivery ID: category, relationship and revisions."""
    return {record.delivery_id: record for record in read_attachment_events(journal, subject)}


class Downloads(FakeForge):
    """A `FakeForge` that records every artifact it is asked to hand over."""

    def __init__(self, model: RepositoryModel) -> None:
        super().__init__(model)
        self.downloads: list[tuple[int, str]] = []

    def download_run_artifact(self, run_id: int, name: str, destination: Path) -> None:
        self.downloads.append((run_id, name))
        super().download_run_artifact(run_id, name, destination)


class Planted(Downloads):
    """A forge whose one download carries unsafe and unmatched files beside a kept one."""

    def download_run_artifact(self, run_id: int, name: str, destination: Path) -> None:
        super().download_run_artifact(run_id, name, destination)
        (destination / "sub").mkdir(parents=True, exist_ok=True)
        (destination / "sub" / "kept.json").write_text('{"kept": true}')
        (destination / "big.json").write_bytes(b" " * 5000)
        (destination / "plain.txt").write_text("not matched")
        os.symlink("sub/kept.json", destination / "link.json")
        os.symlink("/etc/hostname", destination / "outside.json")


# --- US3-S1 / US3-S2: the manifest ----------------------------------------------------


def test_intake_rules_load_in_order_as_the_policys_last_field() -> None:
    loaded = parse_factory_config(manifest(packet={"enabled": True, "intake": list(RULES)})).packet_policy

    assert loaded.intake == tuple(IntakeRule(**rule) for rule in RULES)
    assert [item.name for item in fields(PacketPolicy)][-1] == "intake"
    assert PacketPolicy(True, 4096, 2).intake == ()
    assert parse_factory_config(manifest(packet={"enabled": True, "intake": []})).packet_policy == PacketPolicy(True)


@pytest.mark.parametrize(("intake", "rule"), [
    (None, "packet_intake_type"),
    ("sbom", "packet_intake_type"),
    (17, "packet_intake_type"),
    ({"artifact": "sbom"}, "packet_intake_type"),
    ([{"artifact": "sbom", "files": "*.json"}], "packet_intake_rule"),
    ([{"artifact": "sbom", "files": "*.json", "category": "sbom", "extra": 1}], "packet_intake_rule"),
    ([{"artifact": "sbom", "files": "*.json", "category": ""}], "packet_intake_value"),
    ([{"artifact": " ", "files": "*.json", "category": "sbom"}], "packet_intake_value"),
    ([{"artifact": "sbom", "files": " ", "category": "sbom"}], "packet_intake_value"),
    ([{"artifact": "sbom", "files": 4, "category": "sbom"}], "packet_intake_value"),
    ([{"artifact": "sbom", "files": "*.json", "category": "quality"}], "packet_intake_category"),
    ([{"artifact": "sbom", "files": "*.json", "category": "uat"}], "packet_intake_unselected"),
])
def test_a_malformed_intake_rule_is_refused_naming_packet(intake: object, rule: str) -> None:
    packet = {"enabled": True, "intake": intake}
    if rule == "packet_intake_unselected":
        packet["categories"] = ["integration"]
    with pytest.raises(FactoryConfigError) as raised:
        parse_factory_config(manifest(packet=packet))
    assert raised.value.rule == "packet" and rule in str(raised.value)
    assert "packet_packet_" not in str(raised.value)


def test_intake_rules_are_validated_in_declared_order() -> None:
    with pytest.raises(FactoryConfigError, match="packet_intake_value"):
        parse_factory_config(manifest(packet={"intake": [
            {"artifact": "", "files": "*.json", "category": "sbom"}, {}]}))
    with pytest.raises(FactoryConfigError, match="packet_intake_unselected"):
        parse_factory_config(manifest(packet={"categories": ["integration"], "intake": [
            RULES[0], {"artifact": "a", "files": "b", "category": "unknown"}]}))


def test_a_policy_with_rules_decodes_inside_a_workflow_sandbox_that_has_not_loaded_its_module() -> None:
    """A child epic's arguments are decoded before the workflow sandbox has
    loaded `factory.verify.models`. The sandbox reads its own module table, in
    which a module appears only once something has imported it there, so a
    rule's name must not be found by looking that module up. Left as a plain
    string, it was not found, and a roadmap could not start a child epic."""
    from dataclasses import replace

    from temporalio.converter import JSONPlainPayloadConverter
    from temporalio.worker.workflow_sandbox._importer import Importer
    from temporalio.worker.workflow_sandbox._restrictions import RestrictionContext, SandboxRestrictions

    policy = replace(PacketPolicy(True, 4096, 2, ("integration", "code_quality"), False, 1024, 4096, "preserve",
        tuple(IntakeRule(**rule) for rule in RULES[:2])))
    payload = JSONPlainPayloadConverter().to_payload(policy)
    outcomes: list[object] = []

    def decode() -> None:
        # The sandbox's module table is active and holds nothing of this repository. The policy is held, not imported, as an argument
        # decoded at a child epic's start is.
        try:
            with Importer(SandboxRestrictions.default, RestrictionContext()).applied():
                outcomes.append(JSONPlainPayloadConverter().from_payload(payload, PacketPolicy))
        except Exception as error:  # the failure is the finding, reported below
            outcomes.append(error)

    decode()

    assert outcomes == [policy]


# --- US3-S3 / US3-S4: the attachments -------------------------------------------------


def test_verdicts_and_rule_matched_files_are_attached_with_their_revisions(tmp_path: Path) -> None:
    """Edit that fails this: download before deciding, attach without a rule, or
    record the proposal side as tested at the landed revision."""
    root = tmp_path / "evidence"; root.mkdir()
    journal = launch(root)
    model = RepositoryModel(
        landed_changes={LANDED: LandedChange(77, HEAD, LANDED, (
            run("proposal", 503, (RUSTFMT, RunArtifact("sbom", 10), RunArtifact("unmatched", 10))),
            run("landing", 702, (RunArtifact("attestation-tests", 30),)),
        ))},
        artifact_files={
            (503, "attestation-rustfmt"): (("rustfmt.json", f'{{"tested_sha": "{TESTED}"}}'), ("notes.txt", "x")),
            (503, "sbom"): (("bom.cdx.json", '{"sbom": 1}'),),
            (702, "attestation-tests"): (("tests.json", '{"commit_sha": "%s"}' % HEAD),),
        })
    forge = Downloads(model)

    result = intake(root, forge)

    assert result.status == "attached", result.reason
    assert forge.downloads == [(503, "attestation-rustfmt"), (503, "sbom"), (702, "attestation-tests")]
    records = attached(journal)
    assert set(records) == {
        "proposal-503-1-verdict.json", "proposal-503-1-rustfmt.json", "proposal-503-1-bom.cdx.json",
        "landing-702-1-verdict.json", "landing-702-1-tests.json"}
    verdict, report, bom = (records[name] for name in (
        "proposal-503-1-verdict.json", "proposal-503-1-rustfmt.json", "proposal-503-1-bom.cdx.json"))
    assert (verdict.category, verdict.relationship, verdict.producer) == ("integration", "branch", "forge.test:CI/verdict")
    assert (verdict.tested_revision, verdict.attempted_revision, verdict.subject_revision) == (TESTED, HEAD, "spec-rev-1")
    assert (verdict.run_id, verdict.submitter, verdict.claimed_status, verdict.landed_revision) == (
        "503.1", "ergane-intake", "success", LANDED)
    assert (report.category, report.relationship, report.producer) == ("code_quality", "branch", "forge.test:CI/attestation-rustfmt")
    # The first matching rule owns an artifact: `attestation-*` would have taken it as integration.
    assert (bom.category, bom.relationship) == ("sbom", "branch")
    landed = records["landing-702-1-verdict.json"]
    assert (landed.relationship, landed.tested_revision, landed.attempted_revision) == ("merge_group", LANDED, HEAD)
    assert (records["landing-702-1-tests.json"].category, records["landing-702-1-tests.json"].tested_revision) == (
        "integration", LANDED)


def test_a_report_naming_no_other_commit_is_recorded_against_the_changes_merge_content(tmp_path: Path) -> None:
    root = tmp_path / "evidence"; root.mkdir()
    journal = launch(root)
    forge = forge_with(run("proposal", 503, (RUSTFMT,)), run("landing", 702),
        files={(503, "attestation-rustfmt"): (("r.json", f'{{"commit_sha": "{HEAD}"}}'),)})

    assert intake(root, forge).status == "attached"

    assert attached(journal)["proposal-503-1-verdict.json"].tested_revision == f"proposal-77-merge@{HEAD}"


@pytest.mark.parametrize("key", ["tested_sha", "commit_sha"])
def test_the_tested_commit_can_be_in_a_later_artifact(tmp_path: Path, key: str) -> None:
    journal = launch(tmp_path)
    forge = forge_with(run("proposal", 503, (RUSTFMT, RunArtifact("attestation-tests", 100))), run("landing", 702),
        files={(503, "attestation-rustfmt"): (("r.json", "{}"),),
               (503, "attestation-tests"): (("tests.json", f'{{"{key}": "{TESTED}"}}'),)})

    result = intake(tmp_path, forge)

    assert result.status == "attached"
    assert {r.tested_revision for r in attached(journal).values() if r.relationship == "branch"} == {TESTED}


@pytest.mark.parametrize("unsafe", ["link", "directory_link", "oversized"])
def test_unsafe_json_cannot_supply_the_tested_commit(tmp_path: Path, unsafe: str) -> None:
    outside = tmp_path / "outside"; outside.mkdir()
    report = f'{{"tested_sha": "{TESTED}"}}'
    (outside / "a.json").write_text(report)

    class Unsafe(FakeForge):
        def download_run_artifact(self, run_id: int, name: str, destination: Path) -> None:
            super().download_run_artifact(run_id, name, destination)
            if unsafe == "link":
                (destination / "a.json").symlink_to(outside / "a.json")
            elif unsafe == "directory_link":
                (destination / "a").symlink_to(outside, target_is_directory=True)
            else:
                (destination / "a.json").write_text(report + " " * 5000)

    journal = launch(tmp_path)
    forge = Unsafe(forge_with(run("proposal", 503, (RUSTFMT,)), run("landing", 702),
        files={(503, "attestation-rustfmt"): (("safe.json", "{}"),)}).model)

    result = intake(tmp_path, forge)

    assert result.status == "attached" and len(result.skipped) == 1
    assert {r.tested_revision for r in attached(journal).values() if r.relationship == "branch"} == {
        f"proposal-77-merge@{HEAD}"}
    assert (outside / "a.json").read_text() == report
    assert list((tmp_path / "attestation" / "intake-work").iterdir()) == []


def test_intake_uses_the_latest_subject_and_succeeds_the_native_packet(tmp_path: Path) -> None:
    from factory.attestation.archive import export_packet

    journal = launch(tmp_path)
    native = export_packet(tmp_path, SUBJECT)
    launch(tmp_path, revision="spec-rev-2", invocation="later")

    result = intake(tmp_path, green())

    assert result.status == "attached"
    assert {r.subject_revision for r in attached(journal).values()} == {"spec-rev-2"}
    packet = read_packets(journal)[0]
    assert read_manifest(tmp_path / packet.archive_path)["predecessor_revision"] == native.revision


def test_verdicts_are_left_out_when_categories_leaves_integration_out(tmp_path: Path) -> None:
    root = tmp_path / "evidence"; root.mkdir()
    journal = launch(root)
    forge = forge_with(run("proposal", 503, (RUSTFMT,)), run("landing", 702),
        files={(503, "attestation-rustfmt"): (("r.json", "{}"),)})

    result = intake(root, forge, categories=("code_quality",))

    assert result.status == "attached"
    assert set(attached(journal)) == {"proposal-503-1-r.json"}


# --- US3-S5 / US3-S6: unfinished and refused ------------------------------------------


@pytest.mark.parametrize("status", ["in_progress", "queued", ""])
def test_an_unfinished_run_raises_and_attaches_nothing(tmp_path: Path, status: str) -> None:
    root = tmp_path / "evidence"; root.mkdir()
    journal = launch(root)
    forge = Downloads(forge_with(run("proposal", 503, (RUSTFMT,)), run("landing", 702, status=status),
        files={(503, "attestation-rustfmt"): (("r.json", "{}"),)}).model)

    with pytest.raises(IntakeUnfinished, match="landing run 702 is"):
        intake(root, forge)

    assert attached(journal) == {} and forge.downloads == []
    assert not any((root / "attestation" / "intake-work").glob("intake-*"))
    [record] = read_packets(journal)
    assert record.status == "pending"


@pytest.mark.parametrize(("runs", "cause"), [
    ((run("proposal", 503, (RUSTFMT,)), run("landing", 702, conclusion="failure")), "landing run 702 concluded failure"),
    ((run("proposal", 503, (RUSTFMT,)), run("landing", 702, conclusion="")), "landing run 702 concluded nothing"),
    ((run("proposal", 503, (RUSTFMT,)),), "no landing-side run"),
    ((run("landing", 702),), "no proposal-side run"),
    ((run("proposal", 503, (RunArtifact("attestation-rustfmt", 90, True),)), run("landing", 702)),
     "artifact attestation-rustfmt has expired"),
])
def test_failed_missing_or_expired_evidence_is_refused_with_nothing_attached(
    tmp_path: Path, runs: tuple[DeliveryRun, ...], cause: str,
) -> None:
    """Every run here still holds a downloadable `attestation-rustfmt` file, so
    "nothing downloaded" is a decision intake made, not an empty shelf."""
    root = tmp_path / "evidence"; root.mkdir()
    journal = launch(root)
    forge = Downloads(forge_with(*runs, files={(503, "attestation-rustfmt"): (("r.json", "{}"),)}).model)

    result = intake(root, forge)

    assert (result.status, result.attached, result.revision) == ("refused", (), "")
    assert cause in result.reason
    assert attached(journal) == {} and forge.downloads == []
    [record] = read_packets(journal)
    assert (record.status, record.error, record.node_id) == ("failed", result.reason, NODE)


def test_a_forge_that_cannot_report_the_change_is_refused(tmp_path: Path) -> None:
    """`FakeForge` refuses a landed revision no change landed as."""
    root = tmp_path / "evidence"; root.mkdir()
    journal = launch(root)
    forge = Downloads(RepositoryModel())

    result = intake(root, forge)

    assert result.status == "refused" and "could not report the runs of" in result.reason
    assert attached(journal) == {}


def test_an_expired_artifact_no_rule_matches_is_never_downloaded_and_attaches_the_rest(tmp_path: Path) -> None:
    root = tmp_path / "evidence"; root.mkdir()
    journal = launch(root)
    forge = Downloads(forge_with(run("proposal", 503, (RunArtifact("logs", 90, True), RUSTFMT)), run("landing", 702),
        files={(503, "attestation-rustfmt"): (("r.json", "{}"),), (503, "logs"): (("l.log", "x"),)}).model)

    result = intake(root, forge)

    assert result.status == "attached", result.reason
    assert forge.downloads == [(503, "attestation-rustfmt")] and set(attached(journal)) == {
        "proposal-503-1-verdict.json", "proposal-503-1-r.json", "landing-702-1-verdict.json"}


def test_a_subject_with_no_launch_is_refused(tmp_path: Path) -> None:
    root = tmp_path / "evidence"; root.mkdir()
    launch(root)

    result = collect_landed_evidence(root, policy(), green(), target=TARGET, epic_id=EPIC, node_id="us9",
        landed_revision=LANDED, packet_id="p", forge_name="forge.test")

    assert (result.status, result.reason) == ("refused", f"unknown subject: {TARGET}:{EPIC}/us9")


def test_matched_files_too_large_together_are_refused_after_download_with_nothing_attached(tmp_path: Path) -> None:
    """The one refusal that can only be known once the files are in hand: each
    file fits on its own, and together they are larger than the packet allows."""
    root = tmp_path / "evidence"; root.mkdir()
    journal = launch(root)
    forge = forge_with(run("proposal", 503, (RUSTFMT,)), run("landing", 702),
        files={(503, "attestation-rustfmt"): (("a.json", "{}"), ("b.json", "{}"))})

    result = intake(root, forge, max_attachment_bytes=100, max_total_attachment_bytes=300)

    assert result.status == "refused" and "larger than max_total_attachment_bytes" in result.reason
    assert attached(journal) == {}
    [record] = read_packets(journal)
    assert record.status == "failed"


# --- US3-S7 / US3-S8: skipped files, and a repeat -------------------------------------


def test_links_escaping_and_oversized_files_are_skipped_reported_and_the_rest_attached(tmp_path: Path) -> None:
    root = tmp_path / "evidence"; root.mkdir()
    journal = launch(root)

    forge = Planted(forge_with(run("proposal", 503, (RUSTFMT,)), run("landing", 702),
        files={(503, "attestation-rustfmt"): (("r.json", "{}"),)}).model)

    result = intake(root, forge)

    assert result.status == "attached", result.reason
    # Each run's verdict first, then its files in sorted order; the landing run kept no artifact.
    # A member's path inside its delivery ID has its separator replaced, so the ID is one safe name.
    assert result.attached == (
        "proposal-503-1-verdict.json", "proposal-503-1-r.json", "proposal-503-1-sub_kept.json", "landing-702-1-verdict.json")
    assert set(result.skipped) == {
        "link.json: link", "outside.json: link", "big.json: larger than max_attachment_bytes"}
    assert set(attached(journal)) == set(result.attached)


def test_a_completed_intake_repeated_changes_nothing(tmp_path: Path) -> None:
    root = tmp_path / "evidence"; root.mkdir()
    journal = launch(root)
    forge = forge_with(run("proposal", 503, (RUSTFMT,)), run("landing", 702),
        files={(503, "attestation-rustfmt"): (("r.json", "{}"),)})

    first = intake(root, forge)
    before = {record.delivery_id: record.event_revision for record in read_attachment_events(journal, SUBJECT)}
    packet = read_packets(journal)[0]
    archive = root / packet.archive_path
    digest = archive.read_bytes()

    again = intake(root, forge)

    assert first.status == again.status == "attached" and again.revision == first.revision
    assert {record.delivery_id: record.event_revision for record in read_attachment_events(journal, SUBJECT)} == before
    assert read_packets(journal)[0] == packet and archive.read_bytes() == digest
    with zipfile.ZipFile(archive) as zipped:
        assert "attachments/code_quality/proposal-503-1-r.json" in zipped.namelist()
        assert read_manifest(archive)["predecessor_revision"] is None


# --- US3-S9 / US3-S10: the epic -------------------------------------------------------


@pytest.fixture
async def env() -> WorkflowEnvironment:
    environment = await WorkflowEnvironment.start_time_skipping()
    yield environment
    await environment.shutdown()


@pytest.fixture
def evidence_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "evidence-root"; root.mkdir()
    monkeypatch.setattr("tests.test_interpreter.WORKTREE_ROOT", str(root / "worktrees"))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(root / "attestation.db"))
    return root


def intake_world(script: ScriptedWorld, seen: list[CollectLandedEvidenceInput], fail: str = "") -> None:
    """Register a stub named `collect_landed_evidence`, and log the epic packet.

    `lifecycle_activities` supplies the real packet activities, among them
    `finalize_epic_packet`. That one is swapped for a wrapper of the same name
    which logs and delegates, so the order of the two is in the call log. No
    name is registered twice.
    """
    lifecycle_activities(script)

    @activity.defn(name="collect_landed_evidence")
    async def observed_intake(request: CollectLandedEvidenceInput):
        seen.append(request)
        script._log("collect_landed_evidence", request.node_id)
        if fail == "exception":
            raise ApplicationError("intake refused", non_retryable=True)
        if fail == "refusal":
            return IntakeResult("refused", "artifact expired")
        return IntakeResult("attached", "", ("a",))

    @activity.defn(name="finalize_epic_packet")
    async def observed_epic_packet(request: FinalizeEpicPacketInput):
        script._log("finalize_epic_packet", "_epic")
        return await finalize_epic_packet(request)

    base = script.activities
    script.activities = lambda: [
        observed_epic_packet if getattr(item, "__name__", "") == "finalize_epic_packet" else item
        for item in base()
    ] + [observed_intake]


def intake_policy() -> PacketPolicy:
    return PacketPolicy(enabled=True, max_evidence_bytes=4096, intake=(IntakeRule("a-*", "*.json", "sbom"),))


async def test_each_merged_node_gets_intake_once_in_graph_order_before_the_epic_packet(
    env: WorkflowEnvironment, evidence_root: Path,
) -> None:
    graph = make_graph([make_node("us1", "US1"), make_node("us2", "US2", depends_on=["us1"]),
        make_node("us3", "US3", depends_on=["us2"])])
    script = ScriptedWorld({"us1": [passing()], "us2": [passing()], "us3": [failing(1), failing(2), failing(3)]},
        client=env.client, scenarios=True)
    seen: list[CollectLandedEvidenceInput] = []
    intake_world(script, seen)

    status = await run_epic(env, script, graph=graph, config=VerificationConfig(max_attempts=3),
        packet_policy=intake_policy())

    run_id = script.handle.result_run_id
    assert [(request.node_id, request.landed_revision, request.epic_run_id, request.target) for request in seen] == [
        ("us1", "merge-commit-sha", run_id, "/srv/factory/targets/library"),
        ("us2", "merge-commit-sha", run_id, "/srv/factory/targets/library")]
    assert all(request.packet_policy == intake_policy() and request.target for request in seen)
    assert [name for name in script.calls if name in {"collect_landed_evidence", "finalize_epic_packet"}] == [
        "collect_landed_evidence", "collect_landed_evidence", "finalize_epic_packet"]
    assert states(status) == {"us1": NodeState.MERGED, "us2": NodeState.MERGED, "us3": NodeState.KILLED}
    assert status.epic_state == EpicState.COMPLETED and "unscripted" not in script.calls


@pytest.mark.parametrize("failure", ["exception", "refusal"])
async def test_a_refused_intake_changes_no_node_state_and_no_outcome(
    env: WorkflowEnvironment, evidence_root: Path, failure: str,
) -> None:
    script = ScriptedWorld({"us1": [passing()]}, client=env.client)
    intake_world(script, [], fail=failure)

    status = await run_epic(env, script, graph=make_graph([make_node("us1", "US1")]), packet_policy=intake_policy())

    assert states(status) == {"us1": NodeState.MERGED} and status.epic_state == EpicState.COMPLETED


async def test_an_epic_without_intake_rules_never_consults_the_marker(
    env: WorkflowEnvironment, evidence_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = workflow_module.workflow.patched
    asked: list[str] = []

    def guarded(name: str) -> bool:
        asked.append(name)
        assert name != MARKER, "an epic with no intake rules consulted the intake marker"
        return original(name)

    monkeypatch.setattr(workflow_module.workflow, "patched", guarded)
    # The second case is the one that matters: rules are declared, but packets are off.
    for packet_policy in (PacketPolicy(enabled=True, max_evidence_bytes=4096),
                          PacketPolicy(intake=(IntakeRule("a", "*.json", "sbom"),)),
                          PacketPolicy()):
        script = ScriptedWorld({"us1": [passing()]}, client=env.client)
        lifecycle_activities(script)

        status = await run_epic(env, script, graph=make_graph([make_node("us1", "US1")]),
            packet_policy=packet_policy, workflow_id=f"epic-{len(asked)}")

        assert states(status) == {"us1": NodeState.MERGED} and status.epic_state == EpicState.COMPLETED
    assert MARKER not in asked


# --- the activity (FR-016) -----------------------------------------------------------


def activity_setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeForge) -> CollectLandedEvidenceInput:
    launch(tmp_path)
    monkeypatch.setattr(attestation_activities, "journal_path", lambda: tmp_path / "attestation.db")
    monkeypatch.setattr(attestation_activities, "resolve_forge_for_repo", lambda **_: forge)
    return CollectLandedEvidenceInput(target=TARGET, epic_id=EPIC, node_id=NODE, landed_revision=LANDED,
        epic_run_id="run-1", packet_policy=policy())


async def test_the_activity_records_under_the_epic_run_and_returns_a_refusal_as_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    forge = forge_with(run("proposal", 503, (RUSTFMT,)), run("landing", 702, conclusion="failure"))
    request = activity_setup(tmp_path, monkeypatch, forge)

    refused = await ActivityEnvironment().run(the_activity, request)

    assert refused.status == "refused" and attached(tmp_path / "attestation.db") == {}
    [record] = read_packets(tmp_path / "attestation.db")
    assert (record.packet_id, record.status) == (f"{EPIC}:{NODE}:evidence:run-1", "failed")


async def test_the_activity_raises_a_retryable_error_while_a_run_is_unfinished(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    forge = forge_with(run("proposal", 503), run("landing", 702, status="in_progress"))
    request = activity_setup(tmp_path, monkeypatch, forge)

    with pytest.raises(ApplicationError) as raised:
        await ActivityEnvironment().run(the_activity, request)

    assert raised.value.type == "IntakeUnfinished"
    assert "landing run 702 is in_progress" in str(raised.value)


async def test_the_activity_produces_the_packet_of_a_landed_story(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    forge = forge_with(run("proposal", 503, (RUSTFMT,)), run("landing", 702), files={(503, "attestation-rustfmt"): (("r.json", "{}"),)})
    request = activity_setup(tmp_path, monkeypatch, forge)

    result = await ActivityEnvironment().run(the_activity, request)

    assert result.status == "attached"
    assert read_packets(tmp_path / "attestation.db")[0].status == "completed"


# --- US3-S11: the back-fill verb -----------------------------------------------------

MANIFEST = "version: 2\nruntime: bwrap\ngates:\n  test: \"uv run pytest -q\"\n"
INTAKE = "\n".join("    " + line for line in yaml.safe_dump(list(RULES)).rstrip("\n").splitlines())


def backfill_world(tmp_path: Path, packet: str) -> tuple[Path, Path]:
    """A target whose two stories, `us1` and `us2`, landed; and an empty evidence root."""
    repo = build_target_repo(tmp_path / "target")
    (repo / "ergane.yaml").write_text(f"{MANIFEST}packet:\n{packet}", encoding="utf-8")
    # `landed_facts` reads the spec at the landing branch's head, as a landed spec has one.
    (repo / "specs" / "069-x").mkdir(parents=True)
    (repo / "specs" / "069-x" / "spec.md").write_text(SPEC, encoding="utf-8")
    git(repo, "add", "-A"); git(repo, "commit", "--quiet", "-m", "Add the 069-x spec")
    for number in (1, 2):
        git(repo, "commit", "--quiet", "--allow-empty", "-m", f"069-x/us{number}: US{number} (#{number})")
    return repo, tmp_path / "evidence"


SPEC = (
    "# Feature Specification: 069-x\n\n## Requirements *(mandatory)*\n\n"
    "- **FR-001**: The system MUST do one thing.\n"
)
ON = f"  enabled: true\n  intake:\n{INTAKE}\n"
NO_RULES = "  enabled: true\n"


def intake_verb(root: Path, repo: Path, *options: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    noun.add_attestation_parser(parser.add_subparsers(dest="noun", required=True))
    return parser.parse_args(["attestation", "intake", "specs/069-x",
        "--root", str(root), "--target-repo", str(repo), *options])


def test_intake_backfills_every_landed_story_and_fails_when_one_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Only `us1`'s change is scripted, so `us2` — landed first, so read first — is refused."""
    repo, root = backfill_world(tmp_path, ON)
    landed_revision = git(repo, "log", "--format=%H", "--grep=^069-x/us1: ", "-1").strip()
    forge = FakeForge(RepositoryModel(landed_changes={
        landed_revision: LandedChange(1, HEAD, landed_revision, (run("proposal", 503), run("landing", 702)))}))
    monkeypatch.setattr(noun, "resolve_forge_for_repo", lambda **_: forge)
    launch(root, "us1", invocation="i1", target=str(repo), epic="069-x")
    launch(root, "us2", invocation="i2", target=str(repo), epic="069-x")

    with pytest.raises(OperatorError, match="at least one landed story of 069-x"):
        noun._intake_command(intake_verb(root, repo))

    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 2 and [line.split(":")[0] for line in lines] == ["069-x/us2", "069-x/us1"]
    assert lines[0].startswith("069-x/us2: refused (") and "landing run 702" not in lines[0]
    assert lines[1].startswith("069-x/us1: attached (2 attached, 0 skipped, packet ")

    # Narrowed to the story that can be collected, the verb passes and says so once.
    assert noun._intake_command(intake_verb(root, repo, "--story", "US1")) == 0
    assert capsys.readouterr().out.startswith("069-x/us1: attached (")
    # With no `--target`, the recorded target is the target clone the epic ran against.
    assert set(attached(root / "attestation.db", f"{repo}:069-x/us1")) == {
        "proposal-503-1-verdict.json", "landing-702-1-verdict.json"}
    # The producer names the forge's repository, which is not the clone's path.
    [producer] = {record.producer for record in attached(root / "attestation.db", f"{repo}:069-x/us1").values()
                  if record.delivery_id.endswith("verdict.json")}
    assert producer == f"{forge.model.address}:CI/verdict"
    [record] = [record for record in read_packets(root / "attestation.db") if record.status == "completed"]
    assert record.packet_id == "069-x:us1:evidence:cli"

    # `--target` records a subject under another target string than the clone's path.
    launch(root, "us1", invocation="i3", target="other/repo", epic="069-x")
    assert noun._intake_command(intake_verb(root, repo, "--story", "US1", "--target", "other/repo")) == 0
    assert set(attached(root / "attestation.db", "other/repo:069-x/us1")) == {
        "proposal-503-1-verdict.json", "landing-702-1-verdict.json"}


def test_intake_resolves_a_relative_target_repo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    repo, root = backfill_world(tmp_path, ON)
    revision = git(repo, "log", "--format=%H", "--grep=^069-x/us1: ", "-1").strip()
    forge = FakeForge(RepositoryModel(landed_changes={
        revision: LandedChange(1, HEAD, revision, (run("proposal", 503), run("landing", 702)))}))
    launch(root, target=str(repo), epic="069-x")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(noun, "resolve_forge_for_repo", lambda **_: forge)

    assert noun._intake_command(intake_verb(root, Path("target"), "--story", "us1")) == 0

    assert capsys.readouterr().out.startswith("069-x/us1: attached (")
    assert attached(root / "attestation.db", f"{repo}:069-x/us1")


def test_intake_prints_each_story_even_when_a_run_is_unfinished(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    repo, root = backfill_world(tmp_path, ON)
    revisions = {node: git(repo, "log", "--format=%H", f"--grep=^069-x/{node}: ", "-1").strip()
                 for node in ("us1", "us2")}
    forge = FakeForge(RepositoryModel(landed_changes={
        revision: LandedChange(1, HEAD, revision, (run("proposal", 503), run("landing", 702,
            status="in_progress" if node == "us2" else "completed")))
        for node, revision in revisions.items()}))
    for node in revisions:
        launch(root, node, invocation=node, target=str(repo), epic="069-x")
    monkeypatch.setattr(noun, "resolve_forge_for_repo", lambda **_: forge)

    with pytest.raises(OperatorError):
        noun._intake_command(intake_verb(root, repo))

    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 2
    assert lines[0].startswith("069-x/us2: unfinished (")
    assert lines[1].startswith("069-x/us1: attached (")


@pytest.mark.parametrize(("packet", "message"), [
    (NO_RULES, "declares no packet intake rules"),
    (f"  enabled: true\n  intake: []\n", "declares no packet intake rules"),
    (f"  enabled: false\n  intake:\n{INTAKE}\n", "turns packets off"),
])
def test_intake_refuses_a_target_that_declares_no_intake_or_turns_packets_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, packet: str, message: str,
) -> None:
    repo, root = backfill_world(tmp_path, packet)
    monkeypatch.setattr(noun, "resolve_forge_for_repo", lambda **_: pytest.fail("no forge is consulted"))

    with pytest.raises(OperatorError, match=message):
        noun._intake_command(intake_verb(root, repo))


def test_the_intake_verb_follows_attach_and_its_command_follows_attachs() -> None:
    parser = argparse.ArgumentParser()
    noun.add_attestation_parser(parser.add_subparsers(dest="noun", required=True))

    def verbs_of(parser: argparse.ArgumentParser) -> argparse._SubParsersAction:
        return next(action for action in parser._actions if isinstance(action, argparse._SubParsersAction))

    attestation = verbs_of(parser).choices["attestation"]
    names = [action.dest for action in verbs_of(attestation)._choices_actions]
    defined = list(vars(noun))

    assert names[names.index("attach") + 1] == "intake"
    assert defined[defined.index("_attach_command") + 1] == "_intake_command"
