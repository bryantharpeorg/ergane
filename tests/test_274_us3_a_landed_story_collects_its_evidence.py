from pathlib import Path

from factory.attestation.attachments import read_attachment_content, read_attachment_events
from factory.mergequeue.forge import DeliveryRun, LandedChange, RunArtifact
from tests.fake_forge import FakeForge, RepositoryModel
from tests.test_attestation_lifecycle import seed_launch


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
