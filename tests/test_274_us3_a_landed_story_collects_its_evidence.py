"""274-US3: a landed story collects its own CI evidence.

Each test names the edit it fails on. The journal is a real one, the forge is
the unedited `FakeForge` answering from a scripted model, and the policy is a
real `PacketPolicy`. `ergane` was not run at any point (D-081): the intake verb
is driven through `_intake_command` with an `argparse.Namespace` (trap 14).
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment, WorkflowEnvironment

from factory.activities import attestation_activities
from factory.activities.attestation_activities import (
    CollectLandedEvidenceInput,
    CollectLandedEvidenceOutput,
    FinalizePacketOutput,
)

from factory.attestation.attachments import read_attachment_content, read_attachment_events
from factory.attestation.intake import IntakeUnfinished, collect_landed_evidence
from factory.attestation.journal import read_packets, record_launch
from factory.attestation.models import LaunchRecord, RungSelection
from factory.mergequeue.forge import DeliveryRun, LandedChange, RunArtifact
from factory.cli.errors import OperatorError
from factory.verify.factory_yaml import FactoryConfigError
from factory.verify.models import IntakeRule, PacketPolicy
from factory.workgraph.models import EpicState, NodeState
from tests.test_interpreter import EPIC_ID, TARGET_REPO, ScriptedWorld, passing, run_epic, states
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


def two_sided(proposal: DeliveryRun | None = None, landing: DeliveryRun | None = None) -> LandedChange:
    """A landed change with a run on each side, so intake has a story to judge."""
    return LandedChange(77, HEAD, LANDED, (
        proposal if proposal is not None else run_("proposal", "CI", 503),
        landing if landing is not None else run_("landing", "CI", 702),
    ))


def launch(root: Path, node: str, revision: str = SPEC_REVISION, *, target: str = TARGET,
          epic: str = EPIC, invocation: str = "invocation") -> None:
    """Record one launch, as an epic does when it builds a story."""
    record_launch(root / "attestation.db", LaunchRecord(
        str(target), revision, "f" * 64, epic, "workflow", "run", node, invocation, 1, 1,
        "builder", "attempt", None, None, None, "alias", None, RungSelection(), (), "test"))


def world(tmp_path: Path, landed: LandedChange | None = None, artifacts: dict | None = None,
         *, launched: bool = True) -> tuple[Path, RepositoryModel]:
    """A real evidence root holding one launched subject, and the forge model it reads.

    `artifacts` is each artifact's files by `(run_id, name)`.
    """
    root = tmp_path / "evidence-root"
    root.mkdir(exist_ok=True)
    if launched:
        launch(root, NODE)
    model = RepositoryModel(landed_changes={LANDED: landed or change()},
                            artifact_files=artifacts or {(503, "attestation-rustfmt"): files("rustfmt.json")})
    return root, model


def collect(root: Path, forge: Any, intake: Any = RULES, landed: str = LANDED, **policy_extra: Any) -> Any:
    return collect_landed_evidence(root, policy(intake=intake, **policy_extra), forge, target=TARGET, epic_id=EPIC,
                                  node_id=NODE, landed_revision=landed, packet_id=PACKET_ID, forge_name="forge")


def delivered(root: Path) -> dict[str, tuple[Any, bytes]]:
    """The subject's attachments by delivery ID, with the bytes each carries."""
    journal = root / "attestation.db"
    return {record.delivery_id: (record, read_attachment_content(journal, record.event_revision))
            for record in read_attachment_events(journal, SUBJECT)}

# --- US3-S3: the control (T014) -----------------------------------------------


def test_a_landed_storys_rustfmt_attestation_is_attached_as_code_quality(tmp_path: Path) -> None:
    """US3-S3: a succeeded run's matched artifact reaches the story's packet."""
    root, model = world(tmp_path)
    assert read_attachment_events(root / "attestation.db", SUBJECT) == ()

    result = collect(root, FakeForge(model))

    assert result.status == "attached", result.reason
    record, content = delivered(root)["proposal-503-1-attestation-rustfmt_rustfmt.json"]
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


async def test_a_policy_with_intake_rules_decodes_where_its_module_is_not_registered() -> None:
    """US3-S1 / FR-011: the policy travels into a workflow as an argument.

    The workflow module takes `PacketPolicy` from the module it was imported in
    outside the workflow sandbox, so a sandboxed workflow decodes a child's
    policy while that module is not in its module table. The intake field is
    the policy's first annotation that names a class from its own module, so
    its type must resolve without that table. A roadmap handing a child its
    policy waits forever when it does not (US3-S9).
    """
    import sys
    from temporalio.converter import DataConverter

    policy = PacketPolicy(True, 4096, 2, (), False, 1024, 4096, "preserve", RULES)
    payloads = await DataConverter.default.encode([policy])
    registered = sys.modules.pop("factory.verify.models")

    try:
        decoded = await DataConverter.default.decode(payloads, [PacketPolicy])
    finally:
        sys.modules["factory.verify.models"] = registered

    assert decoded[0] == policy, "the rules did not survive the decode"


@pytest.mark.parametrize(("intake", "rule_name", "cause"), [
    ({"artifact": "sbom"}, "packet_intake_type", "must be a list"),
    ("sbom", "packet_intake_type", "must be a list"),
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

# --- US3-S3: verdicts, rule-matched files, and what is never downloaded -------


class RememberingForge(FakeForge):
    """The unedited fake, keeping the names it was asked to download."""

    def __init__(self, model: RepositoryModel) -> None:
        super().__init__(model)
        self.downloads: list[tuple[int, str]] = []

    def download_run_artifact(self, run_id: int, name: str, destination: Path) -> None:
        self.downloads.append((run_id, name))
        super().download_run_artifact(run_id, name, destination)


RUST = "proposal-503-1-attestation-rustfmt_"


def rich_world(tmp_path: Path) -> tuple[Path, RememberingForge]:
    """Two runs, each holding one artifact a rule matches and one no rule does."""
    root, model = world(tmp_path, LandedChange(77, HEAD, LANDED, (
        run_("proposal", "CI", 503, artifacts=(RunArtifact("attestation-rustfmt", 200), RunArtifact("logs", 50))),
        run_("landing", "CI", 702, artifacts=(RunArtifact("sbom", 300), RunArtifact("sbom.sig", 10))),
    )), {
        (503, "attestation-rustfmt"): files("rustfmt.json", "lint.json", "readme.txt"),
        (702, "sbom"): files("target.cdx.json", "notes.md"),
        (503, "logs"): files("debug.log"),
        (702, "sbom.sig"): files("sig.bin"),
    })
    return root, RememberingForge(model)


def test_each_runs_verdict_is_integration_and_each_matched_file_takes_its_first_rules_category(tmp_path: Path) -> None:
    """US3-S3: verdicts are integration, files take their first matching rule's
    category, an unmatched member is left out, and an artifact no rule matches
    is never downloaded."""
    root, forge = rich_world(tmp_path)

    result = collect(root, forge)

    assert result.status == "attached", result.reason
    got = delivered(root)
    assert sorted(got) == sorted([
        "proposal-503-1-verdict", "landing-702-1-verdict",
        RUST + "rustfmt.json", RUST + "lint.json", "landing-702-1-sbom_target.cdx.json",
    ])
    assert {name: record.category for name, (record, _) in got.items()} == {
        "proposal-503-1-verdict": "integration", "landing-702-1-verdict": "integration",
        # The rustfmt artifact is matched by two rules; the first owns its files,
        # so `lint.json` is code quality, not integration.
        RUST + "rustfmt.json": "code_quality", RUST + "lint.json": "code_quality",
        "landing-702-1-sbom_target.cdx.json": "sbom",
    }
    assert forge.downloads == [(503, "attestation-rustfmt"), (702, "sbom")]
    assert json.loads(got["proposal-503-1-verdict"][1]) == {
        "workflow": "CI", "side": "proposal", "run_id": 503, "attempt": 1,
        "head_revision": HEAD, "conclusion": "success", "jobs": [["build", "success"]],
    }
    producers = {name: record.producer for name, (record, _) in got.items()}
    assert producers[RUST + "rustfmt.json"] == "forge:CI/attestation-rustfmt"
    assert producers["proposal-503-1-verdict"] == "forge:CI/verdict"
    assert result.attached == 5 and result.revision


def test_a_verdict_is_left_out_when_the_packet_does_not_select_integration(tmp_path: Path) -> None:
    """US3-S3: `categories` narrows a verdict like any other attachment."""
    root, forge = rich_world(tmp_path)

    # A policy that selects sbom alone may declare only a rule naming it.
    collect(root, forge, (rule("sbom", "*.cdx.json", "sbom"),), categories=("sbom",))

    assert sorted(delivered(root)) == ["landing-702-1-sbom_target.cdx.json"]


@pytest.mark.parametrize(("pattern", "taken"), [
    ("sub/*.json", ("attestation-rustfmt_sub_b.json",)),
    # A pattern with no separator reaches a member in a folder, and only a
    # member of that shape.
    ("*.json", ("attestation-rustfmt_a.json", "attestation-rustfmt_sub_b.json")),
    ("a.json", ("attestation-rustfmt_a.json",)),
])
def test_members_are_attached_by_the_files_pattern_of_their_rules(tmp_path: Path, pattern: str,
                                                                taken: tuple[str, ...]) -> None:
    """US3-S3: a member is taken when its path under the artifact matches `files`."""
    root, model = world(tmp_path, two_sided(run_("proposal", "CI", 503, artifacts=(rustfmt(),))),
                        {(503, "attestation-rustfmt"): files("a.json", "sub/b.json", "c.txt", "d.jsx")})

    collect(root, FakeForge(model), (rule("attestation-*", pattern, "coverage"),))

    assert sorted(delivered(root)) == sorted(["landing-702-1-verdict", "proposal-503-1-verdict", *("proposal-503-1-" + n for n in taken)])


def test_only_a_matched_artifacts_files_are_attached_by_an_empty_rule_list(tmp_path: Path) -> None:
    """US3-S3: with no rule, nothing is downloaded; the verdict alone is taken."""
    root, forge = rich_world(tmp_path)

    collect(root, forge, intake=())

    assert sorted(delivered(root)) == ["landing-702-1-verdict", "proposal-503-1-verdict"]
    assert forge.downloads == []


# --- US3-S4: what the attachments say when they are read back ----------------


SHA = "e" * 40


def json_files(*documents: str) -> tuple[tuple[str, str], ...]:
    return tuple((f"{number}.json", document) for number, document in enumerate(documents))


@pytest.mark.parametrize(("documents", "expected"), [
    (['{"tested_sha": "%s"}' % SHA], SHA),
    (['{"commit_sha": "%s", "note": "x"}' % SHA], SHA),
    (['{"tested_sha": "%s", "commit_sha": "%s"}' % (HEAD, SHA)], SHA),
    (['{"tested_sha": "not-a-revision", "commit_sha": "%s"}' % SHA], SHA),
    # The first file names only the change's head; the second names another revision.
    (['{"tested_sha": "%s"}' % HEAD, '{"commit_sha": "%s"}' % SHA], SHA),
    (['{"tested_sha": "%s"}' % HEAD], "proposal-77-merge@" + HEAD),
    (['{"commit_sha": "%s"}' % HEAD], "proposal-77-merge@" + HEAD),
    (['{"other": "%s"}' % SHA], "proposal-77-merge@" + HEAD),
    (["not json at all"], "proposal-77-merge@" + HEAD),
    (['{"job": {"commit_sha": "%s"}}' % SHA], SHA),
    (['{"tested_sha": "%s"}' % HEAD, "not json", "not json"], "proposal-77-merge@" + HEAD),
])
def test_proposal_evidence_is_branch_evidence_tested_at_the_revision_its_json_names(tmp_path: Path, documents: list[str],
                                                                                   expected: str) -> None:
    """US3-S4: the tested revision is the first 40-hex `tested_sha` or
    `commit_sha` in the run's JSON files that is not the change's head; a run
    naming none is the proposal's merge of the head."""
    root, model = world(tmp_path, two_sided(run_("proposal", "CI", 503, artifacts=(rustfmt(),))),
                        {(503, "attestation-rustfmt"): json_files(*documents)})

    collect(root, FakeForge(model))

    record = delivered(root)[RUST + "0.json"][0]
    assert (record.relationship, record.attempted_revision, record.tested_revision) == ("branch", HEAD, expected)
    assert (record.landed_revision, record.subject_revision) == (LANDED, SPEC_REVISION)


def test_landing_evidence_is_merge_group_evidence_tested_at_the_landed_revision(tmp_path: Path) -> None:
    """US3-S4: the landing side is tested at its own head, from the change head."""
    root, model = world(tmp_path, two_sided(landing=run_("landing", "CI", 702, attempt=3, artifacts=(RunArtifact("sbom", 10),))),
                        {(702, "sbom"): files("target.cdx.json")})

    collect(root, FakeForge(model))

    record = delivered(root)["landing-702-3-sbom_target.cdx.json"][0]
    assert (record.relationship, record.attempted_revision, record.tested_revision) == ("merge_group", HEAD, LANDED)
    assert (record.run_id, record.landed_revision) == ("702.3", LANDED)


def test_an_attachment_carries_its_run_its_submitter_and_a_job_or_run_conclusion(tmp_path: Path) -> None:
    """US3-S4: a member named for a job claims that job's conclusion; a member
    named for no job, and the verdict, claim the run's."""
    root, model = world(tmp_path, two_sided(
        run_("proposal", "CI", 503, jobs=(("rustfmt", "skipped"), ("build", "success")), artifacts=(rustfmt(),))),
        {(503, "attestation-rustfmt"): files("rustfmt.json", "build.json", "report.json")})

    collect(root, FakeForge(model))

    got = delivered(root)
    claimed = {name: record.claimed_status for name, (record, _) in got.items()}
    assert claimed == {RUST + "rustfmt.json": "skipped", RUST + "build.json": "success",
                        RUST + "report.json": "success",
                        "proposal-503-1-verdict": "success", "landing-702-1-verdict": "success"}
    record = got[RUST + "rustfmt.json"][0]
    assert (record.run_id, record.submitter) == ("503.1", "ergane-intake")
    assert record.content_sha256 == hashlib.sha256(b"bytes of rustfmt.json\n").hexdigest()


def test_the_subject_revision_is_the_launch_recorded_last(tmp_path: Path) -> None:
    """US3-S4: a relaunched story is attached under its newest launch's revision."""
    root, model = world(tmp_path)
    launch(root, NODE, SHA, invocation="invocation-2")

    collect(root, FakeForge(model))

    assert {record.subject_revision for record, _ in delivered(root).values()} == {SHA}


# --- US3-S5: a run that has not finished -------------------------------------


@pytest.mark.parametrize("side", ["proposal", "landing"])
def test_an_unfinished_run_raises_and_attaches_nothing(tmp_path: Path, side: str) -> None:
    """US3-S5: `IntakeUnfinished`, naming the run, while any chosen run has not
    finished. The other side's run is complete, so the waiting run is the cause."""
    waiting = run_(side, "CI", 900, status="in_progress", conclusion="")
    root, model = world(tmp_path, two_sided(*[waiting], landing=run_("landing", "CI", 702)) if side == "proposal"
                        else two_sided(landing=waiting))
    forge = RememberingForge(model)

    with pytest.raises(IntakeUnfinished, match=side):
        collect(root, forge)

    assert forge.downloads == [] and delivered(root) == {}
    assert read_packets(root / "attestation.db") == ()


# --- US3-S6: refusals --------------------------------------------------------


def runs_world(tmp_path: Path, runs: tuple[DeliveryRun, ...]) -> tuple[Path, RememberingForge]:
    """A story whose landed change has exactly `runs`."""
    root, model = world(tmp_path, LandedChange(77, HEAD, LANDED, tuple(runs)),
                        {(503, "attestation-rustfmt"): files("rustfmt.json"), (900, "attestation-rustfmt"): files("rustfmt.json")})
    return root, RememberingForge(model)


@pytest.mark.parametrize(("runs", "named"), [
    ((run_("proposal", "CI", 503, conclusion="failure"), run_("landing", "CI", 702)), ("proposal", "503", "failure")),
    ((run_("proposal", "CI", 503, conclusion=""), run_("landing", "CI", 702)), ("proposal", "503", "not success")),
    ((run_("landing", "CI", 702), run_("landing", "Lint", 703)), ("no run", "proposal")),
    ((run_("proposal", "CI", 503), run_("proposal", "Lint", 504)), ("no run", "landing")),
    ((), ("no run", "proposal")),
])
def test_a_failed_run_or_a_side_with_no_run_refuses_and_attaches_nothing(
    tmp_path: Path, runs: tuple[DeliveryRun, ...], named: tuple[str, ...]
) -> None:
    """US3-S6: a run that did not succeed, or a side with no run, is a refusal
    that names the cause."""
    root, forge = runs_world(tmp_path, runs)

    result = collect(root, forge)

    assert result.status == "refused" and (result.attached, result.revision) == (0, "")
    assert all(word in result.reason for word in named), result.reason
    assert forge.downloads == [] and delivered(root) == {}
    assert read_packets(root / "attestation.db") == ()


def test_an_expired_matched_artifact_refuses_and_attaches_nothing(tmp_path: Path) -> None:
    """US3-S6: an expired artifact a rule matches is a refusal naming it."""
    root, forge = runs_world(tmp_path, (
        run_("proposal", "CI", 503, artifacts=(rustfmt(expired=True),)), run_("landing", "CI", 702)))

    result = collect(root, forge)

    assert result.status == "refused" and "attestation-rustfmt" in result.reason and "run 503" in result.reason
    assert forge.downloads == [] and delivered(root) == {}


def test_an_expired_artifact_no_rule_matches_is_no_refusal(tmp_path: Path) -> None:
    """US3-S6: only the expiry of an artifact a rule matches refuses the story."""
    root, forge = rich_world(tmp_path)
    forge.model.artifact_files.pop((702, "sbom.sig"))
    forge.model.landed_changes[LANDED] = replace(
        forge.model.landed_changes[LANDED],
        runs=(run_("proposal", "CI", 503, artifacts=(rustfmt(), RunArtifact("logs", 9, expired=True))),
              run_("landing", "CI", 702, artifacts=(RunArtifact("sbom", 300),))))

    assert collect(root, forge).status == "attached"
    assert forge.downloads == [(503, "attestation-rustfmt"), (702, "sbom")]


def test_a_story_with_no_launch_is_refused_before_the_forge_is_asked(tmp_path: Path) -> None:
    """The subject must exist in the journal before anything is read."""
    root, model = world(tmp_path, launched=False)
    forge = RememberingForge(model)
    forge.model.landed_changes.clear()

    result = collect(root, forge)

    assert result.status == "refused" and "no launch" in result.reason and SUBJECT in result.reason


# --- US3-S7: files intake will not read --------------------------------------


class PlantingForge(FakeForge):
    """The unedited fake, plus files a forge might hand over unwelcome ones.

    Each `(kind, member)` is planted under the first artifact's folder after
    its scripted files: `link` is a link to a file outside the download folder,
    `link-in` a link whose target is inside it, `away` a link to a folder
    outside it holding `escaped.json`, and `big` a file of 5000 bytes.
    """

    def __init__(self, model: RepositoryModel, planted: tuple[str, ...], outside: Path) -> None:
        super().__init__(model)
        self.planted, self.outside = planted, outside

    def download_run_artifact(self, run_id: int, name: str, destination: Path) -> None:
        super().download_run_artifact(run_id, name, destination)
        folder = destination
        for kind in self.planted:
            if kind == "link":
                self.outside.write_text("outside\n"); (folder / "link.json").symlink_to(self.outside)
            elif kind == "link-in":
                (folder / "alias.json").symlink_to("kept.json")
            elif kind == "away":
                (folder / "away").symlink_to(self.outside.parent, target_is_directory=True)
                (folder / "away" / "escaped.json").write_text("escaped\n")
            elif kind == "big":
                (folder / "big.json").write_text("x" * 5000)


def planted_world(tmp_path: Path, planted: tuple[str, ...], **policy_extra: Any) -> tuple[Path, PlantingForge]:
    root, model = world(tmp_path)
    return root, PlantingForge(model, planted, tmp_path / "outside.json")


def test_links_escaping_and_oversized_files_are_skipped_and_reported_and_the_rest_attached(tmp_path: Path) -> None:
    """US3-S7: a link, a file that resolves outside the download folder and a
    file larger than `max_attachment_bytes` are each skipped and reported."""
    root, forge = planted_world(tmp_path, ("link", "away", "big"))

    result = collect(root, forge)

    assert result.status == "attached", result.reason
    assert sorted(delivered(root)) == sorted([RUST + "rustfmt.json", "proposal-503-1-verdict", "landing-702-1-verdict"])
    # A linked folder is reported as the link it is and is never walked into.
    assert sorted(result.skipped) == sorted([
        "proposal: attestation-rustfmt/away is a link",
        "proposal: attestation-rustfmt/big.json is larger than the limit max_attachment_bytes",
        "proposal: attestation-rustfmt/link.json is a link",
    ])
    assert "escaped" not in "".join(name for name in delivered(root))


def test_a_file_reached_through_a_linked_folder_resolves_outside_and_is_not_read(tmp_path: Path) -> None:
    """US3-S7: a regular file whose path leaves the download folder once
    resolved is refused by the guard that reads each file, wherever the link
    that leads to it sits."""
    from factory.attestation.intake import _unreadable

    folder = tmp_path / "download"
    (folder / "artifact").mkdir(parents=True)
    (tmp_path / "elsewhere").mkdir()
    (folder / "artifact" / "away").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    escaped = folder / "artifact" / "away" / "escaped.json"
    escaped.write_text("{}")
    kept = folder / "artifact" / "kept.json"
    kept.write_text("{}")

    assert not escaped.is_symlink() and escaped.is_file(), "the fixture must be a regular file behind a link"
    assert _unreadable(escaped, folder / "artifact", 4096) == "resolves outside its download folder"
    assert _unreadable(kept, folder / "artifact", 4096) is None


def test_a_link_is_skipped_wherever_it_points(tmp_path: Path) -> None:
    """US3-S7: a link is a link, whether it leaves the download folder or not."""
    root, forge = planted_world(tmp_path, ("link-in",))

    result = collect(root, forge)

    assert result.status == "attached", result.reason
    assert result.skipped == ("proposal: attestation-rustfmt/alias.json is a link",)
    assert sorted(delivered(root)) == sorted([RUST + "rustfmt.json", "proposal-503-1-verdict", "landing-702-1-verdict"])


def test_the_intake_work_folder_is_removed_after_intake(tmp_path: Path) -> None:
    """Trap 10: downloads live under the evidence root and leave nothing behind."""
    root, forge = planted_world(tmp_path, ())
    seen: list[Path] = []
    inner = forge.download_run_artifact

    def remember(run_id: int, name: str, destination: Path) -> None:
        seen.append(destination); inner(run_id, name, destination)

    forge.download_run_artifact = remember  # type: ignore[method-assign]

    collect(root, forge)

    work = root / "attestation" / "intake-work"
    assert seen and all(path.is_relative_to(work) for path in seen)
    assert list(work.iterdir()) == []


# --- US3-S8: a completed intake, made again ----------------------------------


def test_a_completed_intake_repeated_changes_nothing_and_keeps_the_packet_revision(tmp_path: Path) -> None:
    """US3-S8: every delivery is a no-op and the re-export is the same packet."""
    root, forge = rich_world(tmp_path)
    first = collect(root, forge)
    assert first.status == "attached"
    before = {name: (record.event_revision, content) for name, (record, content) in delivered(root).items()}
    archive = read_packets(root / "attestation.db")[0].archive_path
    written = (root / archive).read_bytes()

    again = collect(root, forge)

    assert again.status == "attached" and again.revision == first.revision
    assert {name: (record.event_revision, content) for name, (record, content) in delivered(root).items()} == before
    assert len(list((root / "attestation" / "packets").rglob("*.zip"))) == 1
    assert (root / archive).read_bytes() == written
    packet = read_packets(root / "attestation.db")[0]
    assert (packet.packet_id, packet.status, packet.revision) == (PACKET_ID, "completed", first.revision)


def test_the_packet_intake_publishes_is_a_successor_of_the_native_packet(tmp_path: Path) -> None:
    """FR-015: intake's packet follows the packet the node's end made."""
    from factory.attestation.archive import export_packet

    root, forge = rich_world(tmp_path)
    native = export_packet(root, SUBJECT)

    result = collect(root, forge)

    successor = export_packet(root, SUBJECT)
    assert successor.revision != native.revision
    assert successor.predecessor_revision == native.revision


# --- US3-S9, US3-S10: intake at an epic's end --------------------------------

MARKER = "landed-evidence-v1"
INTAKE = (IntakeRule("attestation-*", "*.json", "integration"),)
all_passing = {"us1": [passing()], "us2": [passing()], "us3": [passing()]}


@pytest.fixture
async def env() -> Any:
    environment = await WorkflowEnvironment.start_time_skipping()
    yield environment
    await environment.shutdown()


def intake_world(env: WorkflowEnvironment, script: Any, behaviour: Any) -> Any:
    """`script`, with the intake activity stubbed by name: `behaviour(request)`
    answers each call after it is logged. The epic packet is stubbed too, so the
    order of the two is read from one log."""
    base = script.activities

    @activity.defn(name="collect_landed_evidence")
    async def observed_intake(request: CollectLandedEvidenceInput) -> CollectLandedEvidenceOutput:
        script._log("collect_landed_evidence", request.node_id)
        script.intake_requests.append(request)
        answer = behaviour(request)
        return await answer if inspect.isawaitable(answer) else answer

    @activity.defn(name="finalize_epic_packet")
    async def observed_epic_packet(request: Any) -> FinalizePacketOutput:
        script._log("finalize_epic_packet")
        return FinalizePacketOutput()

    script.intake_requests = []
    script.activities = lambda: base() + [observed_intake, observed_epic_packet]
    return script


async def intake_requests(env: WorkflowEnvironment, behaviour: Any = None, *, script: Any = None,
                          intake: Any = INTAKE, enabled: bool = True) -> tuple[Any, Any]:
    """Run an epic to its end under the given packet policy and hand back its
    status, with what intake was asked."""
    world = intake_world(env, script or ScriptedWorld(all_passing, client=env.client),
                         behaviour or (lambda request: CollectLandedEvidenceOutput(request.node_id)))
    status = await run_epic(env, world, packet_policy=policy(enabled=enabled, intake=intake or ()))
    return status, world


async def test_each_merged_node_has_intake_run_once_with_its_merge_commit_before_the_epic_packet(env: WorkflowEnvironment) -> None:
    """US3-S9: once per MERGED node, in graph order, with its merge commit."""
    status, world = await intake_requests(env)

    assert [(request.node_id, request.landed_revision) for request in world.intake_requests] == [
        ("us1", "merge-commit-sha"), ("us2", "merge-commit-sha"), ("us3", "merge-commit-sha")]
    asked = world.intake_requests
    assert {request.target for request in asked} == {TARGET_REPO} and {request.epic_id for request in asked} == {EPIC_ID}
    assert len({request.epic_run_id for request in asked}) == 1 and asked[0].epic_run_id
    first = world.calls.index("collect_landed_evidence")
    assert first < world.calls.index("finalize_epic_packet")
    assert world.calls.count("finalize_epic_packet") == 1
    assert status.epic_state == EpicState.COMPLETED and set(states(status).values()) == {NodeState.MERGED}


async def test_intake_runs_only_behind_its_marker_and_only_when_rules_are_declared(env: WorkflowEnvironment,
                                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """US3-S9, US3-S10: the marker is consulted when rules exist, and never when
    packets are off or no rule is declared."""
    import factory.workgraph.workflow as wm

    consulted: list[str] = []
    original = wm.workflow.patched
    monkeypatch.setattr(wm.workflow, "patched", lambda name: (consulted.append(name), original(name))[1])

    await intake_requests(env)
    assert consulted.count(MARKER) == 1

    for label, options in (("no rule is declared", {"intake": ()}), ("packets are off", {"enabled": False})):
        consulted.clear()
        status, world = await intake_requests(env, **options)

        assert MARKER not in consulted, label
        assert world.intake_requests == [] and status.epic_state == EpicState.COMPLETED, label


async def test_an_intake_failure_or_refusal_changes_no_node_state_and_not_the_epic_outcome(env: WorkflowEnvironment) -> None:
    """US3-S9: intake is evidence, never a verdict; its failure is a warning."""
    refused = lambda request: CollectLandedEvidenceOutput(request.node_id, status="refused", reason="no run on the landing side")  # noqa: E731
    status, world = await intake_requests(env, refused)
    assert status.epic_state == EpicState.COMPLETED and set(states(status).values()) == {NodeState.MERGED}
    assert len(world.intake_requests) == 3

    failing = lambda request: (_ for _ in ()).throw(ApplicationError("the forge would not answer", non_retryable=True))  # noqa: E731
    status, world = await intake_requests(env, failing)
    assert status.epic_state == EpicState.COMPLETED and len(world.intake_requests) == 3
    assert {node.state for node in status.nodes.values()} == {NodeState.MERGED}


async def test_intake_waits_for_an_unfinished_run_through_eight_retries(env: WorkflowEnvironment) -> None:
    """FR-016: about thirty minutes of retries, so nine attempts in all."""
    attempts: list[str] = []

    async def unfinished(request: CollectLandedEvidenceInput) -> CollectLandedEvidenceOutput:
        attempts.append(request.node_id)
        raise ApplicationError("a run is in progress", type="IntakeUnfinished")

    status, world = await intake_requests(env, unfinished)

    assert attempts == ["us1"] * 9 + ["us2"] * 9 + ["us3"] * 9
    assert status.epic_state == EpicState.COMPLETED and set(states(status).values()) == {NodeState.MERGED}


async def test_a_killed_epic_runs_no_intake_and_still_ends(env: WorkflowEnvironment) -> None:
    """The spec's edge case: a killed epic runs no intake. The epic must still end,
    with the policy under which intake would otherwise run."""
    from tests.test_interpreter import KILL_SIGNAL

    script = ScriptedWorld(all_passing, client=env.client, signal_during={"us1": KILL_SIGNAL}, await_cancel=True)
    world = intake_world(env, script, lambda request: CollectLandedEvidenceOutput(request.node_id))

    status = await run_epic(env, world, packet_policy=policy(intake=INTAKE))

    assert status.epic_state == EpicState.KILLED
    assert world.intake_requests == [] and "collect_landed_evidence" not in world.calls


# --- FR-016: the activity -----------------------------------------------------


async def test_the_activity_reads_the_journal_root_and_the_targets_forge(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The activity runs intake for the worker's journal root, through the forge
    the target declares, under a packet id naming the epic run. A refusal is data;
    an unfinished run is a retryable error of type `IntakeUnfinished`."""
    root, model = world(tmp_path)
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(root / "attestation.db"))
    monkeypatch.setenv("FACTORY_ATTESTATION_DB", str(root / "attestation.db"))
    resolved: list[str] = []
    monkeypatch.setattr(attestation_activities, "resolve_forge_for_repo",
                        lambda *, repo_path: resolved.append(repo_path) or RememberingForge(model))
    monkeypatch.setattr(attestation_activities, "_forge_name", lambda repo_path: "the-declared-forge")
    request = CollectLandedEvidenceInput("team/target", EPIC, NODE, LANDED, "run-7", policy(intake=RULES))

    output = await ActivityEnvironment().run(attestation_activities.collect_landed_evidence, request)

    assert resolved == ["team/target"]
    assert (output.node_id, output.status, output.attached) == (NODE, "attached", 3)  # two verdicts, one file
    assert delivered(root)[RUST + "rustfmt.json"][0].producer == "the-declared-forge:CI/attestation-rustfmt"
    packet = read_packets(root / "attestation.db")[0]
    assert packet.packet_id == f"{EPIC}:{NODE}:evidence:run-7" and packet.status == "completed"

    waiting = replace(LANDED and model.landed_changes[LANDED],
                       runs=(run_("proposal", "CI", 503, status="queued", conclusion=""), run_("landing", "CI", 702)))
    model.landed_changes[LANDED] = waiting
    with pytest.raises(ApplicationError, match="proposal run 503") as raised:
        await ActivityEnvironment().run(attestation_activities.collect_landed_evidence, request)
    assert raised.value.type == "IntakeUnfinished"

    model.landed_changes[LANDED] = replace(waiting, runs=(run_("landing", "CI", 702),))
    output = await ActivityEnvironment().run(attestation_activities.collect_landed_evidence, request)
    assert (output.status, output.reason) == ("refused", "no run tested the change on its proposal side")


def test_the_forge_name_is_the_one_the_target_declares(tmp_path: Path) -> None:
    """Constitution IX: the forge name is read from the manifest, never assumed.
    A manifest that declares one is honoured; one that cannot be read for any
    reason but its `forge` key resolves the default; a bad `forge` key is refused."""
    from factory.verify.factory_yaml import DEFAULT_FORGE_NAME

    target = tmp_path / "target"; target.mkdir()
    (target / "ergane.yaml").write_text(manifest({"enabled": True}) + f"forge: {DEFAULT_FORGE_NAME}\n")
    assert attestation_activities._forge_name(str(target)) == DEFAULT_FORGE_NAME

    (target / "ergane.yaml").write_text(
        manifest({"enabled": True}) + "forge: a-forge-nothing-is-registered-under\n")
    with pytest.raises(FactoryConfigError) as raised:
        attestation_activities._forge_name(str(target))
    assert raised.value.rule == "forge"

    (target / "ergane.yaml").write_text("version: 7\n")
    assert attestation_activities._forge_name(str(target)) == DEFAULT_FORGE_NAME
    assert attestation_activities._forge_name(str(tmp_path / "nowhere")) == DEFAULT_FORGE_NAME


# --- US3-S11: the back-fill verb ----------------------------------------------


def back_fill(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, facts: dict[str, Any], *stories: str,
              absent: tuple[str, ...] = (), declared: bool = True, recorded: str = TARGET,
              flag: str = TARGET) -> tuple[Any, list[str], list[tuple[str, ...]]]:
    """Run `ergane attestation intake` for one spec, with landed facts and the
    forge door answered in place of git and the network. A story in `absent` is
    one the forge holds no landed change for. Returns the command's result, what
    it printed, and what each read was asked."""
    from factory.cli.nouns import attestation as cli
    from factory.workgraph.landed import LandedFact, LandedKind

    root, model = world(tmp_path)
    model.landed_changes = {}
    target = tmp_path / "target"; target.mkdir(exist_ok=True)
    # A landed story was built, so the journal holds its launch, under the
    # target each epic recorded it: `recorded`.
    (target / "ergane.yaml").write_text(manifest(
        {"enabled": True, "intake": [{"artifact": "attestation-*", "files": "*.json", "category": "integration"}]}
        if declared else {"enabled": True}))
    for node, commit in facts.items():
        launch(root, node, target=recorded, epic="069-demo", invocation=node)
        if node not in absent:
            model.landed_changes[commit] = LandedChange(9, HEAD, commit, (run_("proposal", "CI", 1), run_("landing", "CI", 2)))
    asked: list[tuple[str, ...]] = []
    printed: list[str] = []
    monkeypatch.setattr(cli, "landing_branch", lambda repo: asked.append(("landing_branch", str(repo))) or "trunk")
    monkeypatch.setattr(cli, "landed_facts", lambda repo, spec, **kw: asked.append(("landed_facts", repo, spec, kw)) or {
        node: LandedFact(node, commit, LandedKind.OBSERVED) for node, commit in facts.items()})
    monkeypatch.setattr(cli, "resolve_forge_for_repo",
                        lambda *, repo_path: asked.append(("forge", repo_path)) or FakeForge(model))
    monkeypatch.setattr("builtins.print", lambda line="": printed.append(str(line)), raising=False)
    arguments = argparse.Namespace(spec=str(tmp_path / "specs" / "069-demo"), root=root, target_repo=str(target),
                                  target=flag, story=list(stories))
    return cli._intake_command(arguments), printed, asked


def test_the_back_fill_runs_intake_for_every_landed_story_and_prints_one_line_each(tmp_path: Path,
                                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """US3-S11: every landed story on the landing branch, in order, once each."""
    code, printed, asked = back_fill(tmp_path, monkeypatch, {"us2": "2" * 40, "us1": "1" * 40})

    assert code == 0
    # The local read comes first; the forge, the one call that can leave the
    # machine, is resolved last, once there is a story to intake.
    assert asked[:2] == [("landing_branch", str(tmp_path / "target")),
                         ("landed_facts", str(tmp_path / "target"), "069-demo", {"default_branch": "trunk", "fetch": False})]
    assert asked[2:] == [("forge", str(tmp_path / "target"))]
    assert [(line.split()[0], line.split()[2].rstrip(":")) for line in printed] == [("us2", "attached"), ("us1", "attached")]
    assert all(line.split()[1] == fact[:12] for line, fact in zip(printed, ("2" * 40, "1" * 40)))
    assert {packet.packet_id for packet in read_packets(tmp_path / "evidence-root" / "attestation.db")} == {
        "069-demo:us1:evidence:cli", "069-demo:us2:evidence:cli"}


def test_the_back_fill_is_narrowed_by_story_and_fails_when_a_story_was_refused(tmp_path: Path,
                                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    """US3-S11: `--story` narrows the run; a refusal makes the command fail."""
    facts = {"us1": "1" * 40, "us2": "2" * 40, "us3": "3" * 40}
    code, printed, asked = back_fill(tmp_path, monkeypatch, facts, "us3")
    assert code == 0 and [(line.split()[0], line.split()[2].rstrip(":")) for line in printed] == [("us3", "attached")]

    code, printed, asked = back_fill(tmp_path, monkeypatch, facts, "us1", "us2", absent=("us2",))
    assert code == 1 and [(line.split()[0], line.split()[2].rstrip(":")) for line in printed] == [("us1", "attached"), ("us2", "refused")]
    assert "refused: the forge cannot report the change" in printed[-1] and "0 merged changes" in printed[-1]


def test_the_back_fill_defaults_the_recorded_target_to_the_resolved_target_repo(tmp_path: Path,
                                                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """With `--target` omitted, the command addresses the resolved
    `--target-repo`: a journal that recorded that string is found, and one that
    recorded another string refuses the story rather than attaching to a subject
    that does not exist."""
    fact = {"us1": "1" * 40}
    code, printed, _ = back_fill(tmp_path, monkeypatch, fact, recorded=str(tmp_path / "target"), flag="")
    assert code == 0 and printed[0].startswith("us1 111111111111 attached: 2 attached, 0 skipped, packet ")

    # Another journal, whose launch for the story recorded a different target.
    other = tmp_path / "other"
    other.mkdir()
    code, printed, _ = back_fill(other, monkeypatch, fact, recorded="elsewhere/target", flag="")
    assert code == 1 and "no launch is recorded" in printed[0]
    assert str(tmp_path / "other" / "target") + ":069-demo/us1" in printed[0]


def test_the_back_fill_refuses_a_target_without_intake_rules(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A target that turns packets off, or declares no rule, has nothing to back-fill."""
    with pytest.raises(OperatorError, match="intake"):
        back_fill(tmp_path, monkeypatch, {"us1": "1" * 40}, declared=False)
