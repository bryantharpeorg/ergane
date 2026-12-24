from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
import zipfile
from typing import Any, Sequence

import pytest
from tests import test_interpreter
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment, WorkflowEnvironment

from factory.activities.usage_activities import (
    KEY_ISSUANCE_FAILED,
    TeardownInput,
    issue_attempt_key,
    teardown_attempt,
)
from factory.attestation import read_launches
from factory.usage.models import Termination
from tests.test_attestation_identity import identity_input, stores
from tests.test_usage_activities import ledger_rows


from factory.activities.attestation_activities import CollectPacketEvidenceInput, CollectPacketEvidenceOutput, FinalizeAttemptPacketInput, collect_packet_evidence, finalize_attempt_packet, finalize_epic_packet
from factory.activities import verify_activities
from factory.cli.main import main
from factory.verify.gates import publish_artifact_capture
from factory.verify.models import (UNKNOWN_DISPATCH, ArtifactType, GateArtifact, GateResult, GateStatus, OutputCheck, OverallVerdict,
    PacketPolicy, VerificationConfig, VerificationForm, VerificationResult)
from factory.verify.store import connect as connect_verification, upsert_result
from tests.test_interpreter import KILL_SIGNAL, ScriptedWorld, make_graph, make_node, passing, failing, run_epic, start_epic, states, wait_for_status
from factory.workgraph.models import EpicState, NodeState
from factory.workgraph import workflow as workflow_module
from factory.workgraph.workflow import EpicWorkflow
from factory.attestation.archive import export_epic_packet, PacketError, export_packet, read_manifest, verify_packet
from factory.attestation.journal import journal_path, mark_packet_failed, read_packet, read_packets, record_launch, record_packet_evidence, record_packet_intent
from factory.attestation.models import LaunchRecord, PacketEvidence, PacketRecord, RungSelection
from temporalio import activity
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner


def packet_report(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        return archive.read("report.md").decode()


@pytest.fixture
async def env() -> WorkflowEnvironment:
    environment = await WorkflowEnvironment.start_time_skipping()
    yield environment
    await environment.shutdown()


@pytest.fixture
def evidence_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "evidence-root"
    root.mkdir()
    monkeypatch.setattr(test_interpreter, "WORKTREE_ROOT", str(root / "worktrees"))
    journal = root / "attestation.db"
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setenv("FACTORY_ATTESTATION_DB", str(journal))
    return root


def seed_launch(journal: Path, target: str, epic_id: str, node_id: str, invocation: str, attempt: int = 1, run: str = "run") -> None:
    record_launch(journal, LaunchRecord(target, "rev", "f" * 64, epic_id, "workflow", run, node_id, invocation,
        attempt, attempt, "builder", "attempt", None, None, None, "alias", None, RungSelection(), (), "test"))


def seed_evidence(journal: Path, evidence_id: str, attempt: int = 1) -> None:
    record_packet_evidence(journal, PacketEvidence(evidence_id, "example", "167", "US1", attempt, "failed", "retained", (), "retained", True))


@pytest.fixture
def relocated_stores(evidence_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A worker whose journal, verdicts and gate artifacts each live in a folder of their own."""
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    for prefix in ("ERGANE", "FACTORY"):
        monkeypatch.setenv(f"{prefix}_ROOT", str(runtime))
        monkeypatch.setenv(f"{prefix}_VERIFICATION_DB_PATH", str(tmp_path / "verdicts" / "verification.db"))
    return evidence_root


def seed_verdict(store: Path, epic_id: str, node_id: str, artifacts: Sequence[GateArtifact] = (), *,
                 attempt: int = 1, dispatch: str = "run") -> None:
    """Record one attempt's passing verdict, naming the gate artifacts it declared."""
    with closing(connect_verification(store)) as connection:
        upsert_result(connection, VerificationResult(
            epic_id=epic_id, node_id=node_id, attempt=attempt, form=VerificationForm.PHASE, dispatch=dispatch,
            gate_results=(GateResult(name="test", command="true", status=GateStatus.PASS, exit_code=0, duration_s=0.1,
                output_tail="", artifacts=tuple(artifacts)),),
            output_check=OutputCheck(write_scope="worktree", has_diff=True, expected_artifacts=[], artifacts_present=True, passed=True),
            judge=None, judge_unavailable=False, criteria_drift=False, verdict=OverallVerdict.PASS, criteria_sha256="c" * 64,
            spec_ref=f"{epic_id}/{node_id}", started_at="2026-01-01T00:00:00Z", finished_at="2026-01-01T00:01:00Z"))


def oversized(path: str) -> GateArtifact:
    """What a gate records for a report too large for it to keep, which an ordinary one is."""
    return GateArtifact(gate="test", path=path, type=ArtifactType.COVERAGE, present=True, size=100_000, stored_path=None,
        status="oversized", provenance="produced", dispatch="run", capture_id="a" * 64, digest=None, reason="too large to keep")


def seed_artifacts(epic_id: str, node_id: str, artifacts: dict[str, tuple[ArtifactType, bytes]], *,
                   attempt: int = 1, dispatch: str = "run") -> list[GateArtifact]:
    """Store one attempt's gate artifacts, and the verdict naming them, where the worker's own activities do."""
    request = verify_activities.RunGatesInput(worktree_path="", epic_id=epic_id, node_id=node_id, attempt=attempt, dispatch=dispatch)
    captured = [publish_artifact_capture(
        verify_activities._artifact_destination(request), dispatch=dispatch, gate="test", path=path, artifact_type=kind,
        capture_id=hashlib.sha256(f"{dispatch}:{attempt}:{path}".encode()).hexdigest(), payload=payload,
    ) for path, (kind, payload) in artifacts.items()]
    seed_verdict(verify_activities._store_path(), epic_id, node_id, captured, attempt=attempt, dispatch=dispatch)
    return captured


def packet_files(path: Path) -> dict[str, bytes]:
    """The gate artifacts one packet carries, by archive name."""
    with zipfile.ZipFile(path) as archive:
        return {name.removeprefix("attachments/"): archive.read(name) for name in archive.namelist() if name.startswith("attachments/")}


async def finalize_story(root: Path, *, attempt: int = 1, **fields: Any) -> PacketRecord:
    """Finalize 167/US1's packet the way the workflow asks for it."""
    journal = root / "attestation.db"
    seed_launch(journal, "org/repo", "167", "US1", "invocation", attempt)
    seed_evidence(journal, "evidence", attempt)
    published = await ActivityEnvironment().run(finalize_attempt_packet, FinalizeAttemptPacketInput(
        "packet", "evidence", "org/repo", "167", "US1", attempt, "merged", **fields))
    assert (published.record.status, published.record.error) == ("completed", None)
    return published.record


SBOM = b'{"bomFormat": "CycloneDX", "components": []}\n'


async def test_a_finalized_packet_carries_the_attempts_gate_artifacts_byte_for_byte(relocated_stores: Path) -> None:
    coverage = b"covered line\n" * 400  # larger than the evidence listing's own bound below
    seed_artifacts("167", "US1", {"reports/sbom.json": (ArtifactType.SBOM, SBOM), ".coverage": (ArtifactType.COVERAGE, coverage),
        "blob.bin": (ArtifactType.OPAQUE, b"opaque")})
    seed_artifacts("167", "US1", {"other-dispatch.json": (ArtifactType.SBOM, SBOM)}, dispatch="another-run")
    seed_artifacts("167", "US1", {"other-attempt.json": (ArtifactType.SBOM, SBOM)}, attempt=2)

    record = await finalize_story(relocated_stores, max_evidence_bytes=1024)

    archive = relocated_stores / record.archive_path
    files = packet_files(archive)
    assert sorted(files.values()) == sorted([SBOM, coverage])
    assert files["sbom.json"] == SBOM
    manifest = read_manifest(archive)
    assert {item["status"] for item in manifest["completeness"].values()} == {"included"}


async def test_an_export_that_selects_nothing_keeps_what_the_finalized_packet_held(relocated_stores: Path, tmp_path: Path,
        capsys: pytest.CaptureFixture[str]) -> None:
    seed_artifacts("167", "US1", {"sbom.json": (ArtifactType.SBOM, SBOM)})
    record = await finalize_story(relocated_stores)

    assert main(["attestation", "export", "--root", str(relocated_stores), "--subject", "org/repo:167/US1",
        "--output", str(tmp_path / "copy.zip")]) == 0

    assert json.loads(capsys.readouterr().out)["revision"] == record.revision
    assert packet_files(tmp_path / "copy.zip") == {"sbom.json": SBOM}


async def test_a_target_that_declares_no_artifacts_gets_the_packet_it_always_got(relocated_stores: Path) -> None:
    seed_artifacts("167", "US1", {})
    record = await finalize_story(relocated_stores)
    manifest = read_manifest(relocated_stores / record.archive_path)
    assert set(manifest["entries"]) == {"report.md"} and manifest["completeness"] == {}


async def test_a_gate_artifact_whose_bytes_are_gone_is_named_not_fatal(relocated_stores: Path) -> None:
    lost, kept = seed_artifacts("167", "US1", {"sbom.json": (ArtifactType.SBOM, SBOM), "scan.json": (ArtifactType.SCAN, b"[]")})
    Path(lost.stored_path).unlink()

    record = await finalize_story(relocated_stores)

    archive = relocated_stores / record.archive_path
    assert packet_files(archive) == {"scan.json": b"[]"}
    completeness = read_manifest(archive)["completeness"]
    assert {key.split("|")[1]: item["status"] for key, item in completeness.items()} == {"sbom.json": "missing", "scan.json": "included"}


@pytest.fixture
def worker_defaults(evidence_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A worker told where to keep its journal and nothing else, so every other store is where it is by default."""
    work = tmp_path / "work"
    (work / ".factory").mkdir(parents=True)
    monkeypatch.chdir(work)
    forget_the_stores(monkeypatch)
    return evidence_root


def forget_the_stores(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    """Take the variables naming the gates' stores out of the environment, as an operator's own shell lacks them."""
    for prefix in ("ERGANE", "FACTORY"):
        for name in names or ("ROOT", "VERIFICATION_DB_PATH"):
            monkeypatch.delenv(f"{prefix}_{name}", raising=False)


async def test_a_worker_that_moved_only_its_journal_still_finds_the_gate_artifacts(worker_defaults: Path) -> None:
    seed_artifacts("167", "US1", {"sbom.json": (ArtifactType.SBOM, SBOM)})
    record = await finalize_story(worker_defaults)
    assert packet_files(worker_defaults / record.archive_path) == {"sbom.json": SBOM}


@pytest.mark.parametrize("place", ["named", "factory-root"])
def test_an_old_store_beside_the_journal_does_not_hide_the_one_that_knows_the_run(
        relocated_stores: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, place: str) -> None:
    if place == "factory-root":
        monkeypatch.setenv("ERGANE_VERIFICATION_DB_PATH", str(tmp_path / "runtime" / "verification.db"))
    seed_artifacts("167", "US1", {"sbom.json": (ArtifactType.SBOM, SBOM)})
    seed_launch(relocated_stores / "attestation.db", "org/repo", "167", "US1", "invocation")
    seed_verdict(relocated_stores / "verification.db", "167", "US1", dispatch="a-build-before")
    if place == "factory-root":
        monkeypatch.chdir(tmp_path)
        forget_the_stores(monkeypatch, "VERIFICATION_DB_PATH")

    assert packet_files(export_packet(relocated_stores, "org/repo:167/US1").archive) == {"sbom.json": SBOM}


async def test_a_packet_that_finds_no_verdict_says_so(worker_defaults: Path) -> None:
    record = await finalize_story(worker_defaults)

    archive = worker_defaults / record.archive_path
    [gap] = read_manifest(archive)["completeness"].values()
    assert (gap["status"], gap["required"]) == ("missing", False)
    assert "no verdict" in gap["reason"] and gap["reason"] in packet_report(archive)
    assert export_packet(worker_defaults, "org/repo:167/US1").complete is False


@pytest.mark.parametrize("unreachable", [("ROOT", "VERIFICATION_DB_PATH"), ("ROOT",)], ids=["verdicts-and-bytes", "bytes"])
async def test_an_export_out_of_reach_of_the_gates_stores_keeps_what_the_packet_before_held(
        relocated_stores: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unreachable: tuple[str, ...]) -> None:
    seed_artifacts("167", "US1", {"sbom.json": (ArtifactType.SBOM, SBOM), "blob.bin": (ArtifactType.OPAQUE, b"opaque")})
    record = await finalize_story(relocated_stores)
    monkeypatch.chdir(tmp_path)
    forget_the_stores(monkeypatch, *unreachable)

    result = export_packet(relocated_stores, "org/repo:167/US1", strict=True)

    assert packet_files(result.archive) == {"sbom.json": SBOM}
    # Nothing is new when only the bytes are out of reach; without the verdict there is a gap to name.
    assert (result.revision == record.revision, result.complete) == ((True, True) if unreachable == ("ROOT",) else (False, False))


async def test_an_export_takes_no_artifact_of_an_earlier_build_or_an_unnamed_opaque_one(relocated_stores: Path) -> None:
    [blob] = seed_artifacts("167", "US1", {"blob.bin": (ArtifactType.OPAQUE, b"opaque")})
    journal = relocated_stores / "attestation.db"
    seed_launch(journal, "org/repo", "167", "US1", "first")
    named = (blob.gate, blob.path, blob.dispatch, blob.capture_id)
    assert packet_files(export_packet(relocated_stores, "org/repo:167/US1", selectors=(named,)).archive) == {"blob.bin": b"opaque"}
    assert packet_files(export_packet(relocated_stores, "org/repo:167/US1").archive) == {}

    seed_artifacts("167", "US1", {"sbom.json": (ArtifactType.SBOM, SBOM)}, attempt=2)
    assert packet_files(export_packet(relocated_stores, "org/repo:167/US1").archive) == {"sbom.json": SBOM}
    # A rebuild that has no verdict yet, and an attempt that never got one, hold nothing of the packet before.
    assert packet_files(export_packet(relocated_stores, "org/repo:167/US1", attempt=3).archive) == {}
    seed_launch(journal, "org/repo", "167", "US1", "second", run="rebuild")
    assert packet_files(export_packet(relocated_stores, "org/repo:167/US1").archive) == {}


def test_a_store_found_elsewhere_that_cannot_be_read_costs_the_export_nothing(relocated_stores: Path) -> None:
    seed_launch(relocated_stores / "attestation.db", "org/repo", "167", "US1", "invocation")
    store = verify_activities._store_path()
    store.parent.mkdir()
    store.write_bytes(b"not a database, or one of another age\n" * 100)
    assert export_packet(relocated_stores, "org/repo:167/US1").complete is False


def test_a_store_found_elsewhere_whose_rows_do_not_decode_costs_the_export_nothing(relocated_stores: Path) -> None:
    """Another version of Ergane may have written it."""
    seed_artifacts("167", "US1", {"sbom.json": (ArtifactType.SBOM, SBOM)})
    seed_launch(relocated_stores / "attestation.db", "org/repo", "167", "US1", "invocation")
    with closing(sqlite3.connect(verify_activities._store_path())) as conn, conn:
        conn.execute("UPDATE verification_results SET gate_results = '[{\"status\": \"PASS\"}]'")

    result = export_packet(relocated_stores, "org/repo:167/US1")

    assert packet_files(result.archive) == {} and result.complete is False


def test_an_artifact_named_from_an_older_build_is_found_beside_the_journal(relocated_stores: Path) -> None:
    """The verdicts of the newest run are kept elsewhere and know nothing of it."""
    [old] = seed_artifacts("167", "US1", {"old.json": (ArtifactType.SBOM, SBOM)}, dispatch="a-build-before")
    seed_verdict(relocated_stores / "verification.db", "167", "US1", [old], dispatch="a-build-before")
    verify_activities._store_path().unlink()
    seed_artifacts("167", "US1", {"new.json": (ArtifactType.SBOM, SBOM)})
    seed_launch(relocated_stores / "attestation.db", "org/repo", "167", "US1", "invocation")

    named = (old.gate, old.path, old.dispatch, old.capture_id)
    result = export_packet(relocated_stores, "org/repo:167/US1", selectors=(named,), strict=True)

    assert packet_files(result.archive) == {"old.json": SBOM}


@pytest.mark.parametrize("typed", ["relative", "symlink"])
def test_an_artifact_beside_the_journal_is_carried_however_the_root_is_typed(
        evidence_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, typed: str) -> None:
    monkeypatch.setenv("ERGANE_ROOT", str(evidence_root))
    monkeypatch.setenv("ERGANE_VERIFICATION_DB_PATH", str(evidence_root / "verification.db"))
    seed_artifacts("167", "US1", {"sbom.json": (ArtifactType.SBOM, SBOM)})
    seed_launch(evidence_root / "attestation.db", "org/repo", "167", "US1", "invocation")
    forget_the_stores(monkeypatch, "ROOT", "VERIFICATION_DB_PATH")
    link = tmp_path / "link"
    link.symlink_to(evidence_root)
    monkeypatch.chdir(evidence_root if typed == "relative" else tmp_path)

    result = export_packet(Path(".") if typed == "relative" else link, "org/repo:167/US1")

    assert packet_files(result.archive) == {"sbom.json": SBOM}


def test_an_artifact_named_like_a_report_category_leaves_the_archive_extractable(relocated_stores: Path) -> None:
    """Reports attached by hand go in `attachments/<category>/`."""
    [artifact] = seed_artifacts("167", "US1", {"coverage": (ArtifactType.COVERAGE, b"98%")})
    seed_launch(relocated_stores / "attestation.db", "org/repo", "167", "US1", "invocation")

    result = export_packet(relocated_stores, "org/repo:167/US1")

    assert packet_files(result.archive) == {f"{artifact.capture_id}-coverage": b"98%"}


def test_an_epic_packet_keeps_a_private_path_out_of_a_nodes_reason(evidence_root: Path) -> None:
    nodes = [{"node_id": "us1", "state": "killed", "reason": "git failed in /home/someone/repo/.worktrees/x"}]

    result = export_epic_packet(evidence_root, "org/repo", "167", nodes)

    report = packet_report(result.archive)
    assert "us1 — killed: git failed in [PRIVATE_PATH]" in report and "/home/" not in report


def test_a_report_lists_only_the_verdicts_of_its_own_story(relocated_stores: Path) -> None:
    seed_launch(relocated_stores / "attestation.db", "org/repo", "167", "US1", "invocation")
    store = verify_activities._store_path()
    # An epic and node are not a story: another target's story can carry the same two names.
    for attempt, run in ((1, "run"), (7, "another-targets-run"), (4, UNKNOWN_DISPATCH)):
        seed_verdict(store, "167", "US1", attempt=attempt, dispatch=run)

    report = packet_report(export_packet(relocated_stores, "org/repo:167/US1").archive)

    assert "attempt 1:" in report and "attempt 4:" in report  # the last was written before verdicts named a run
    assert "attempt 7:" not in report


def test_strict_refuses_an_oversized_artifact_only_when_it_was_asked_for(relocated_stores: Path) -> None:
    seed_launch(relocated_stores / "attestation.db", "org/repo", "167", "US1", "invocation")
    report = oversized("coverage.xml")
    seed_verdict(verify_activities._store_path(), "167", "US1", [report])
    named = (report.gate, report.path, report.dispatch, report.capture_id)

    with pytest.raises(PacketError, match="incomplete.*coverage.xml.*=oversized"):
        export_packet(relocated_stores, "org/repo:167/US1", selectors=(named,), strict=True)
    asked = export_packet(relocated_stores, "org/repo:167/US1", selectors=(named,))
    with pytest.raises(PacketError, match="incomplete.*coverage.xml.*=oversized"):
        verify_packet(asked.archive, strict=True)

    unasked = export_packet(relocated_stores, "org/repo:167/US1", strict=True)
    assert unasked.complete is False
    assert verify_packet(unasked.archive, strict=True)["completeness"]["|".join(named)]["status"] == "oversized"


def test_a_carried_artifact_is_labelled_as_the_unredacted_bytes_it_is(relocated_stores: Path) -> None:
    source = b"<source>/home/alice/repo</source>"
    seed_artifacts("167", "US1", {"coverage.xml": (ArtifactType.COVERAGE, source)})
    seed_launch(relocated_stores / "attestation.db", "org/repo", "167", "US1", "invocation")

    archive = export_packet(relocated_stores, "org/repo:167/US1").archive

    assert packet_files(archive) == {"coverage.xml": source}
    entries = read_manifest(archive)["entries"]
    assert (entries["attachments/coverage.xml"]["sensitivity"], entries["report.md"]["sensitivity"]) == ("unredacted", "text")
    assert "not redacted" in packet_report(archive) and "Opaque" not in packet_report(archive)


def test_an_explicit_finalize_uses_the_attempt_the_evidence_was_kept_for(relocated_stores: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for attempt in (1, 2, 3):
        seed_artifacts("167", "US1", {"sbom.json": (ArtifactType.SBOM, b"attempt %d" % attempt)}, attempt=attempt)
    journal = relocated_stores / "attestation.db"
    seed_launch(journal, "org/repo", "167", "US1", "invocation", 2)
    seed_evidence(journal, "evidence", 2)
    record_packet_intent(journal, PacketRecord("packet", "org/repo", "167", "US1", "org/repo:167/US1", "merged", "failed", "evidence", "retry me"))

    assert main(["attestation", "finalize", "--root", str(relocated_stores), "--packet-id", "packet"]) == 0

    record = json.loads(capsys.readouterr().out)
    assert packet_files(relocated_stores / record["archive_path"]) == {"sbom.json": b"attempt 2"}


def lifecycle_activities(script: ScriptedWorld) -> list[Any]:
    base_activities = script.activities
    script.activities = lambda: base_activities() + script.extra_activities

    @activity.defn(name="collect_packet_evidence")
    async def observed_collect(request: CollectPacketEvidenceInput):
        worktree = Path(f"{test_interpreter.WORKTREE_ROOT}/{request.epic_id}/{request.node_id}")
        worktree.mkdir(parents=True, exist_ok=True); (worktree / "diff.patch").write_text(f"diff for {request.node_id}\n")
        seed_launch(journal_path(), request.target, request.epic_id, request.node_id, request.evidence_id, request.attempt)
        script._log("collect_packet_evidence", request.node_id); return await collect_packet_evidence(request)

    @activity.defn(name="finalize_attempt_packet")
    async def observed_finalize(request: FinalizeAttemptPacketInput):
        script._log("finalize_packet", request.node_id); return await finalize_attempt_packet(request)

    script.extra_activities = [observed_collect, observed_finalize, finalize_epic_packet]
    return script.activities()


@pytest.mark.parametrize(
    ("outcome", "expected_state"),
    [
        ("merged", NodeState.MERGED),
        ("passed-without-landing", NodeState.PASSED),
        ("failed", NodeState.KILLED),
        ("killed", NodeState.KILLED),
    ],
)
async def test_terminal_lifecycle_captures_then_finalizes_the_node_packet(
    env: WorkflowEnvironment,
    evidence_root: Path,
    outcome: str,
    expected_state: NodeState,
) -> None:
    attempts = [passing()] if outcome in {"merged", "passed-without-landing"} else [failing(1), failing(2), failing(3)]
    script = ScriptedWorld({"us1": attempts}, client=env.client)
    lifecycle_activities(script)
    status = await run_epic(env, script, graph=make_graph([make_node("us1", "US1")]),
        halt_after_pass=outcome == "passed-without-landing", config=VerificationConfig(max_attempts=3),
        packet_policy=PacketPolicy(enabled=True, max_evidence_bytes=4096))

    assert states(status) == {"us1": expected_state}
    capture = script.sequence("us1", without=("poll_usage",))
    assert capture.index("collect_packet_evidence") < capture.index("remove_worktree")
    assert capture.index("teardown_attempt:implementer") < capture.index("finalize_packet")
    # An epic does not wait for a merged node's packet, so the worker may still be
    # writing it here. One that is never finished stays "pending" and fails below.
    for _ in range(100):
        packets = [packet for packet in read_packets(evidence_root / "attestation.db") if packet.node_id == "us1"]
        if all(packet.status != "pending" for packet in packets):
            break
        await asyncio.sleep(0.1)
    assert [(packet.status, packet.error) for packet in packets] == [("completed", None)]
    assert packets[0].outcome == "killed" if outcome == "failed" else ("merged" if expected_state is NodeState.MERGED else outcome)
    assert packets[0].revision and packets[0].archive_path and (evidence_root / packets[0].archive_path).is_file()


async def test_epic_packet_lists_unlaunched_and_launched_nodes(
    env: WorkflowEnvironment,
    evidence_root: Path,
) -> None:
    graph = make_graph([make_node("us1", "US1"), make_node("us2", "US2", depends_on=["us1"]),
        make_node("us3", "US3", depends_on_merged=["us1"])])
    script = ScriptedWorld({"us1": [failing(1), failing(2), failing(3)]}, client=env.client)
    lifecycle_activities(script)
    status = await run_epic(env, script, graph=graph, config=VerificationConfig(max_attempts=3),
        packet_policy=PacketPolicy(enabled=True, max_evidence_bytes=4096))

    assert status.epic_state == EpicState.COMPLETED
    assert states(status)["us2"] == NodeState.KILLED
    assert states(status)["us3"] == NodeState.KILLED
    epic = [packet for packet in read_packets(evidence_root / "attestation.db") if packet.node_id == "_epic"][-1]
    assert epic.status == "completed"
    manifest = read_manifest(evidence_root / epic.archive_path)
    report = packet_report(evidence_root / epic.archive_path)
    assert (manifest["subject"], "us1 — killed" in report, "us2 — not-run (`missing`): us1 did not verify" in report,
        "us3 — not-run (`missing`): us1 did not merge" in report) == ("library:demo-loans/_epic", True, True, True)


@pytest.mark.parametrize("stage", ["collection", "finalization"])
async def test_packet_failure_preserves_outcome_and_explicit_retry_completes(
    env: WorkflowEnvironment,
    evidence_root: Path,
    stage: str,
) -> None:
    journal = evidence_root / "attestation.db"
    attempts = [passing()] if stage == "collection" else [failing(1), failing(2), failing(3)]
    script = ScriptedWorld({"us1": attempts}, client=env.client)
    failed = []

    @activity.defn(name="collect_packet_evidence")
    async def fail_collection(request: CollectPacketEvidenceInput) -> CollectPacketEvidenceOutput:
        failed.append(request)
        seed_launch(journal, request.target, request.epic_id, request.node_id, request.evidence_id, request.attempt)
        record_packet_intent(journal, PacketRecord(request.packet_id, request.target, request.epic_id, request.node_id,
            f"{request.target}:{request.epic_id}/{request.node_id}", request.outcome, "pending", request.evidence_id, "planned collection failure"))
        script._log("collect_packet_evidence", request.node_id)
        raise ApplicationError("planned collection failure", non_retryable=True)

    @activity.defn(name="finalize_attempt_packet")
    async def fail_finalization(request: FinalizeAttemptPacketInput) -> PacketRecord:
        failed.append(request)
        mark_packet_failed(journal, request.packet_id, "planned publication failure")
        raise ApplicationError("planned publication failure", non_retryable=True)

    lifecycle_activities(script)
    script.extra_activities = ([fail_collection, *script.extra_activities[1:]] if stage == "collection"
        else [script.extra_activities[0], fail_finalization])

    status = await run_epic(env, script, graph=make_graph([make_node("us1", "US1")]),
        halt_after_pass=stage == "collection", config=VerificationConfig(max_attempts=3),
        packet_policy=PacketPolicy(enabled=True, max_evidence_bytes=4096, max_attempts=1))

    expected = NodeState.PASSED if stage == "collection" else NodeState.KILLED
    assert status.epic_state == EpicState.COMPLETED and states(status) == {"us1": expected}
    lifecycle_sequence = script.sequence("us1")
    assert lifecycle_sequence.index("teardown_attempt:implementer") < lifecycle_sequence.index("collect_packet_evidence")
    assert read_packet(journal, failed[0].packet_id).status == "failed"
    if stage == "finalization":
        script.extra_activities = []
        retried = await ActivityEnvironment().run(finalize_attempt_packet, failed[0])
        redelivered = await ActivityEnvironment().run(finalize_attempt_packet, failed[0])
        assert retried == redelivered and retried.record.status == "completed"
    assert script.calls.count("issue_attempt_key:implementer") == (1 if stage == "collection" else 3)


async def test_kill_landing_packet_survives_workflow_replay_without_new_work(
    env: WorkflowEnvironment,
    evidence_root: Path,
) -> None:
    script = ScriptedWorld({"us1": [passing()]}, client=env.client)
    lifecycle_activities(script)
    async with start_epic(env, script, graph=make_graph([make_node("us1", "US1")]),
        packet_policy=PacketPolicy(enabled=True, max_evidence_bytes=4096)) as handle:
        await wait_for_status(handle, lambda status: states(status).get("us1") == NodeState.ENQUEUED,
            what="us1's landing to enqueue")
        await handle.signal(KILL_SIGNAL)
        status = await handle.result()
        history = await handle.fetch_history()

    packets = [packet for packet in read_packets(evidence_root / "attestation.db")
        if packet.packet_id.startswith("demo-loans:us1:1:passed-without-landing")]
    assert status.epic_state == EpicState.KILLED and [packet.status for packet in packets] == ["completed"]
    before = len(script.calls)
    await Replayer(workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)
    assert len(script.calls) == before


async def test_a_second_dispatch_of_one_epic_records_its_own_packets(
    env: WorkflowEnvironment,
    evidence_root: Path,
) -> None:
    """A completed packet row is never rewritten, so a name both dispatches share
    left the second one's packets with no record at all."""
    run_ids = []
    for workflow_id in ("first-dispatch", "second-dispatch"):
        script = ScriptedWorld({"us1": [passing()]}, client=env.client)
        lifecycle_activities(script)
        async with start_epic(env, script, graph=make_graph([make_node("us1", "US1")]),
            workflow_id=workflow_id, halt_after_pass=True,
            packet_policy=PacketPolicy(enabled=True, max_evidence_bytes=4096)) as handle:
            assert states(await handle.result()) == {"us1": NodeState.PASSED}
            run_ids.append((await handle.describe()).run_id)

    packets = read_packets(evidence_root / "attestation.db")
    for node_id in ("us1", "_epic"):
        recorded = [packet for packet in packets if packet.node_id == node_id]
        assert [packet.status for packet in recorded] == ["completed", "completed"]
        assert {run_id for run_id in run_ids for packet in recorded if run_id in packet.packet_id} == set(run_ids)
        # The epic's own packet still finds each node's published revision.
        assert all((evidence_root / packet.archive_path).is_file() for packet in recorded)


async def test_a_history_from_before_packets_named_their_run_still_replays(
    env: WorkflowEnvironment,
    evidence_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_patched = workflow_module.workflow.patched
    script = ScriptedWorld({"us1": [passing()]}, client=env.client)
    lifecycle_activities(script)
    with monkeypatch.context() as patch:
        patch.setattr(workflow_module.workflow, "patched",
            lambda patch_id: patch_id != workflow_module.PACKET_NAMES_ITS_RUN and real_patched(patch_id))
        async with start_epic(env, script, graph=make_graph([make_node("us1", "US1")]), halt_after_pass=True,
            packet_policy=PacketPolicy(enabled=True, max_evidence_bytes=4096)) as handle:
            await handle.result()
            history = await handle.fetch_history()

    assert {packet.packet_id for packet in read_packets(evidence_root / "attestation.db")} == {
        "demo-loans:us1:1:passed-without-landing", "demo-loans:_epic"}
    assert workflow_module.PACKET_NAMES_ITS_RUN not in history.to_json()
    await Replayer(workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)


@pytest.mark.parametrize(
    ("termination", "outcome"),
    [
        (Termination.TIMEOUT, "timeout"),
        (Termination.KILLED, "cancelled"),
        (Termination.QUESTION, "question"),
        (Termination.PRE_AGENT_FAILURE, "pre_agent_failure"),
    ],
)
async def test_terminal_paths_without_verification_or_usage(
    stores: tuple[Any, Any, Any],
    termination: Termination,
    outcome: str,
) -> None:
    ledger, journal, proxy = stores
    environment = ActivityEnvironment()
    lease = await environment.run(issue_attempt_key, identity_input())
    record = await environment.run(
        teardown_attempt,
        TeardownInput(
            lease=lease,
            termination=termination,
            launch_outcome=outcome,
            launch_reason="no verification was reached",
        ),
    )
    stored = ledger_rows(ledger)[0]

    assert record.prompt_tokens is None
    assert record.completion_tokens is None
    assert record.request_count is None
    assert record.final_usage_confirmed is False
    assert stored["request_count"] is None
    launch = read_launches(journal)[0]
    assert launch.outcome == outcome
    assert launch.outcome_reason == "no verification was reached"
    assert launch.usage_id == record.id
    assert proxy.calls_to("/key/generate") == [proxy.calls_to("/key/generate")[0]]


async def test_question_reuse_is_recorded_without_spending_a_rung(
    stores: tuple[Any, Any, Any],
) -> None:
    ledger, journal, proxy = stores
    environment = ActivityEnvironment()
    question = await environment.run(
        issue_attempt_key,
        identity_input(
            invocation_id="run-one:question:1",
            launch_ordinal=2,
            ladder_ordinal=1,
        ),
    )
    record = await environment.run(
        teardown_attempt,
        TeardownInput(
            lease=question,
            termination=Termination.QUESTION,
            launch_outcome="question",
        ),
    )

    launch = read_launches(journal)[0]
    assert launch.ladder_ordinal == 1
    assert launch.launch_ordinal == 2
    assert launch.outcome == "question"
    assert record.request_count is None
    assert record.prompt_tokens is None
    assert len(proxy.calls_to("/key/generate")) == 1


async def test_failed_issuance_is_recorded_and_not_attributed_to_a_usage(
    stores: tuple[Any, Any, Any],
) -> None:
    ledger, journal, proxy = stores
    proxy.fail_next("/key/generate", status=503)
    environment = ActivityEnvironment()

    with pytest.raises(ApplicationError) as raised:
        await environment.run(issue_attempt_key, identity_input())

    assert raised.value.type == KEY_ISSUANCE_FAILED
    launches = read_launches(journal)
    assert len(launches) == 1
    assert launches[0].outcome == "issuance_failed"
    assert launches[0].usage_id is None
    assert launches[0].ladder_ordinal == 1
    assert not Path(ledger).is_file()
