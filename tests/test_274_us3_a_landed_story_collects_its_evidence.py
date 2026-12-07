"""274-US3: a landed story collects its own CI evidence.

Each test names the edit it fails on. The journal is a real one, the forge is
the unedited `FakeForge` answering from a scripted model, and the policy is a
real `PacketPolicy`. `ergane` was not run at any point (D-081): the intake verb
is driven through `_intake_command` with an `argparse.Namespace` (trap 14).
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment, WorkflowEnvironment

from factory.attestation.attachments import read_attachment_content, read_attachment_events
from factory.attestation.intake import IntakeUnfinished, collect_landed_evidence
from factory.attestation.journal import record_launch
from factory.attestation.models import LaunchRecord, RungSelection
from factory.mergequeue.forge import DeliveryRun, LandedChange, RunArtifact
from factory.verify.models import IntakeRule, PacketPolicy
from tests.fake_forge import FakeForge, RepositoryModel

TARGET = "team/target"
EPIC, NODE = "069", "us9"
SUBJECT = f"{TARGET}:{EPIC}/{NODE}"
HEAD, LANDED, SPEC_REVISION = "b" * 40, "c" * 40, "0" * 40
PACKET_ID = f"{EPIC}:{NODE}:evidence:cli"
WORK_ROOT = Path("/srv/factory/evidence")

RULES = (
    IntakeRule("attestation-rustfmt", "*.json", "code_quality"),
    IntakeRule("attestation-*", "*.json", "integration"),
    IntakeRule("sbom", "*.cdx.json", "sbom"),
)


def rule(*values: str) -> IntakeRule:
    """An intake rule by position, as a manifest declares it."""
    return IntakeRule(*values)


def policy(**extra: Any) -> PacketPolicy:
    values: dict[str, Any] = {"enabled": True, "max_evidence_bytes": 4096,
                              "max_attachment_bytes": 4096, "max_total_attachment_bytes": 65536}
    return PacketPolicy(**{**values, **extra})


def run_(side: str, workflow: str, run_id: int, *, attempt: int = 1, status: str = "completed",
         conclusion: str = "success", head: str = "", jobs: tuple[tuple[str, str], ...] = (("build", "success"),),
         artifacts: tuple[RunArtifact, ...] = ()) -> DeliveryRun:
    return DeliveryRun(side, workflow, run_id, attempt, head or (HEAD if side == "proposal" else LANDED),
                      status, conclusion, jobs, artifacts)


def rustfmt(expired: bool = False) -> RunArtifact:
    return RunArtifact("attestation-rustfmt", 200, expired)


def change(*runs: DeliveryRun) -> LandedChange:
    return LandedChange(77, HEAD, LANDED, runs or (
        run_("proposal", "CI", 503, artifacts=(rustfmt(),)),
        run_("landing", "CI", 702),
    ))


def files(*members: str) -> tuple[tuple[str, str], ...]:
    """One artifact's files: each member path gets its own distinct text."""
    return tuple((member, f"bytes of {member}\n") for member in members)


def world(tmp_path: Path, model: RepositoryModel | None = None, *, launched: bool = True) -> tuple[Path, FakeForge]:
    """A real evidence root holding one launched subject, and the forge it reads."""
    root = tmp_path / "evidence-root"
    root.mkdir()
    if launched:
        record_launch(root / "attestation.db", LaunchRecord(
            TARGET, SPEC_REVISION, "f" * 64, EPIC, "workflow", "run", NODE, "invocation", 1, 1,
            "builder", "attempt", None, None, None, "alias", None, RungSelection(), (), "test"))
    forge_model = model if model is not None else RepositoryModel()
    forge_model.landed_changes[LANDED] = change()
    forge_model.artifact_files[(503, "attestation-rustfmt")] = files("rustfmt.json")
    return root, FakeForge(forge_model)


def collect(root: Path, forge: FakeForge, intake: Any = RULES, packet_id: str = PACKET_ID,
            landed: str = LANDED, **extra: Any) -> Any:
    return collect_landed_evidence(root, policy(intake=intake), forge, target=TARGET, epic_id=EPIC,
                                  node_id=NODE, landed_revision=landed, packet_id=packet_id,
                                  forge_name="forge", **extra)


def delivered(root: Path) -> dict[str, tuple[Any, bytes]]:
    """The subject's attachments by delivery ID, with the bytes each carries."""
    journal = root / "attestation.db"
    return {record.delivery_id: (record, read_attachment_content(journal, record.event_revision))
            for record in read_attachment_events(journal, SUBJECT)}


# --- US3-S3: the control (T014) -----------------------------------------------


def test_a_landed_storys_rustfmt_attestation_is_attached_as_code_quality(tmp_path: Path) -> None:
    """US3-S3: a succeeded run's matched artifact reaches the story's packet."""
    root, forge = world(tmp_path)
    assert read_attachment_events(root / "attestation.db", SUBJECT) == ()

    result = collect(root, forge)

    assert result.status == "attached", result.reason
    record, content = delivered(root)["proposal-503-1-rustfmt.json"]
    assert (record.category, record.relationship) == ("code_quality", "branch")
    assert content == b"bytes of rustfmt.json\n"
    assert record.content_sha256 == hashlib.sha256(content).hexdigest()


# --- US3-S1, US3-S2: intake rules in the manifest (T015) ---------------------


def manifest(packet: object) -> str:
    import yaml

    return yaml.safe_dump({"version": 2, "runtime": "bwrap",
                           "gates": {"test": "uv run pytest -q"}, "packet": packet}, sort_keys=False)


DECLARED = [
    {"artifact": "attestation-rustfmt", "files": "*.json", "category": "code_quality"},
    {"artifact": "attestation-*", "files": "*.json", "category": "integration"},
    {"artifact": "sbom", "files": "*.cdx.json", "category": "sbom"},
]


def test_intake_rules_load_in_the_order_the_manifest_declares_them(tmp_path: Path) -> None:
    """US3-S1: three rules, in order, as the last field of the packet policy."""
    from factory.verify.factory_yaml import load_packet_policy

    target = tmp_path / "target"; target.mkdir()
    (target / "ergane.yaml").write_text(manifest({"enabled": True, "intake": DECLARED}))

    loaded = load_packet_policy(target)

    assert loaded.intake == RULES
    assert loaded.categories == (), "a rule's category is not a selected category"
    assert PacketPolicy(True, 4096, 2).intake == (), "intake is empty by default"


@pytest.mark.parametrize(("intake", "rule_name", "cause"), [
    ({"artifact": "sbom"}, "packet_intake_type", "not a list"),
    ("sbom", "packet_intake_type", "not a list"),
    ([{"artifact": "sbom", "files": "*.json"}], "packet_intake_rule", "category"),
    ([{"artifact": "sbom", "files": "*.json", "category": "sbom", "extra": 1}], "packet_intake_rule", "extra"),
    (["sbom"], "packet_intake_rule", "mapping"),
    ([{"artifact": " ", "files": "*.json", "category": "sbom"}], "packet_intake_value", "artifact"),
    ([{"artifact": "sbom", "files": "", "category": "sbom"}], "packet_intake_value", "files"),
    ([{"artifact": "sbom", "files": "*.json", "category": None}], "packet_intake_value", "category"),
    ([{"artifact": "sbom", "files": "*.json", "category": "quality"}], "packet_intake_category", "quality"),
    ([{"artifact": "sbom", "files": "*.json", "category": "code_quality"}], "packet_intake_unselected", "code_quality"),
])
def test_a_malformed_or_unselected_intake_rule_is_refused(tmp_path: Path, intake: object,
                                                          rule_name: str, cause: str) -> None:
    """US3-S2: every refusal names `packet`, its own `packet_intake_` rule and its cause."""
    from factory.verify.factory_yaml import FactoryConfigError, load_packet_policy

    target = tmp_path / "target"; target.mkdir()
    (target / "ergane.yaml").write_text(manifest({
        "enabled": True, "categories": ["integration", "sbom"], "intake": intake}))

    with pytest.raises(FactoryConfigError) as raised:
        load_packet_policy(target)

    assert raised.value.rule == "packet"
    assert rule_name in str(raised.value) and cause in str(raised.value)


def test_an_unselected_category_is_refused_only_when_categories_are_declared(tmp_path: Path) -> None:
    """US3-S2: the selection narrows rules only where a selection exists."""
    from factory.verify.factory_yaml import load_packet_policy

    target = tmp_path / "target"; target.mkdir()
    (target / "ergane.yaml").write_text(manifest({"enabled": True, "intake": DECLARED}))
    assert load_packet_policy(target).intake == RULES
