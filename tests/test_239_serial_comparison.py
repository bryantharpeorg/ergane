"""US2: complete serial/parallel comparison profiles on corrected source."""

from __future__ import annotations

import copy
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.ci_evidence import prepare_activation as activation
from scripts.ci_evidence import pilot_preflight as pilot
from tests.test_221_activation_patch import _activation_baseline, _packet
from tests.test_239_prospective_pilot import START, _admit, _declaration


ROOT = Path(__file__).resolve().parents[1]
PARALLEL_TEMPLATE = ROOT / "docs/ci/activation-template.yml"
SERIAL_TEMPLATE = ROOT / "docs/ci/pilot-serial-template.yml"


def _step(job: dict[str, Any], name: str) -> dict[str, Any]:
    return next(step for step in job["steps"] if step.get("id") == name)


def _git(root: Path, *arguments: str) -> str:
    process = subprocess.run(
        ["git", "-C", str(root), *arguments],
        capture_output=True,
        text=True,
        check=False,
    )
    assert process.returncode == 0, process.stdout + process.stderr
    return process.stdout.strip()


def _packet_bytes(packet: dict[str, Any]) -> bytes:
    return json.dumps(
        packet, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _comparison_source(destination: Path) -> tuple[Path, str]:
    root = _activation_baseline(
        destination, template_text=PARALLEL_TEMPLATE.read_text(encoding="utf-8")
    )
    (root / activation.WORKFLOW_PATH).write_bytes(PARALLEL_TEMPLATE.read_bytes())
    (root / SERIAL_TEMPLATE.relative_to(ROOT)).write_bytes(SERIAL_TEMPLATE.read_bytes())
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.name", "Comparison Fixture")
    _git(root, "config", "user.email", "comparison@example.invalid")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "corrected parallel source")
    return root, _git(root, "rev-parse", "HEAD")


def _prospective_receipt(
    tmp_path: Path, source_commit: str
) -> tuple[dict[str, Any], bytes, Path]:
    _, _, review_dir, review_packet, review_bytes, _, _ = _admit(
        tmp_path / "prospective"
    )
    declaration = _declaration(review_dir, review_packet, source_commit)
    receipt = pilot.admit_prospective(
        declaration, START, review_packet, review_bytes
    )
    receipt_bytes = json.dumps(
        receipt, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    path = tmp_path / "prospective-receipt.json"
    path.write_bytes(receipt_bytes)
    return receipt, receipt_bytes, path


def _review(
    tmp_path: Path,
) -> tuple[Path, str, Path, dict[str, Any], bytes, Path]:
    source, source_commit = _comparison_source(tmp_path / "source")
    receipt, receipt_bytes, receipt_path = _prospective_receipt(tmp_path, source_commit)
    proposal = tmp_path / "proposal.json"
    proposal.write_text(
        json.dumps(
            _packet(
                workflow_sha256=activation._sha256_file(
                    source / activation.WORKFLOW_PATH
                ),
                policy_sha256=activation._sha256_file(
                    source / "scripts/ci_evidence/test-lanes.json"
                ),
            )
        ),
        encoding="utf-8",
    )
    review = activation.prepare_comparison(
        source,
        proposal,
        receipt_path,
        source_commit,
        tmp_path / "comparison-review",
    )
    raw = (review / "comparison-review.json").read_bytes()
    return source, source_commit, review, json.loads(raw), raw, receipt_path


@pytest.mark.parametrize("profile,path", [("serial", SERIAL_TEMPLATE), ("parallel", PARALLEL_TEMPLATE)])
def test_both_profiles_retain_complete_contracts_and_exact_checkouts(tmp_path, profile, path):
    source, _ = _comparison_source(tmp_path / f"source-{profile}")
    validated = activation.validate_comparison_templates(source)

    assert validated[profile]["name"] == profile
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert workflow["name"] == "test"
    assert list(workflow["jobs"]) == ["route", "test", "collect", "worker", "full"]
    required = workflow["jobs"]["test"]
    assert required["if"] == "always()"
    assert required["needs"] == ["route", "collect", "worker", "full"]
    assert workflow.get("on", workflow.get(True)) == {
        "pull_request": None,
        "merge_group": None,
        "push": {"branches": ["ergane-buildout", "main"]},
    }
    for name in ("route", "test", "collect", "worker", "full"):
        job = workflow["jobs"][name]
        assert job["timeout-minutes"] <= 60
        assert not job.get("continue-on-error", False)
        if name != "test":
            assert (step := _step(job, "checkout"))
            assert step["with"] == {"ref": "${{ github.sha }}", "fetch-depth": 0}
        for step in job["steps"]:
            assert not step.get("continue-on-error", False)
    for name in ("worker", "full"):
        assert workflow["jobs"][name]["strategy"]["fail-fast"] is False
        assert _step(workflow["jobs"][name], "upload")["if"] == "always()"
        assert (
            _step(workflow["jobs"][name], "upload")["with"]["if-no-files-found"]
            == "error"
        )
    for name in ("plan", "full-plan"):
        plan_command = _step(workflow["jobs"]["collect"], name)["run"]
        assert "--profile hosted-8" in plan_command
        assert "--checkout-sha" in plan_command
        assert "${{ steps.checkout.outputs.commit }}" in plan_command
    assert _step(workflow["jobs"]["worker"], "test")["run"] == _step(
        workflow["jobs"]["full"], "test"
    )["run"]
    assert "--profile hosted-8" in _step(workflow["jobs"]["worker"], "test")["run"]
    assert "uv sync --locked" in workflow["jobs"]["worker"]["steps"][2]["run"]
    assert validated["serial"]["max_parallel"] == 1
    assert validated["parallel"]["max_parallel"] == 8


def test_profile_validator_refuses_drift_missing_and_unsafe_fanout(tmp_path):
    source, _ = _comparison_source(tmp_path / "source")
    activation.validate_comparison_templates(source)

    live = source / activation.WORKFLOW_PATH
    original = live.read_bytes()
    live.write_bytes(original + b"\n")
    try:
        with pytest.raises(activation.ActivationError, match="live parallel workflow"):
            activation.validate_comparison_templates(source)
    finally:
        live.write_bytes(original)

    serial = source / SERIAL_TEMPLATE.relative_to(ROOT)
    original_serial = serial.read_bytes()
    for mutation in (
        b"max-parallel: 2",
        b"fetch-depth: 1",
        b"if-no-files-found: warn",
    ):
        serial.write_bytes(original_serial.replace(b"max-parallel: 1", mutation, 1))
        try:
            with pytest.raises(activation.ActivationError):
                activation.validate_comparison_templates(source)
        finally:
            serial.write_bytes(original_serial)

    foreign = copy.deepcopy(yaml.safe_load(original_serial))
    foreign["jobs"]["worker"]["strategy"]["max-parallel"] = 1
    with pytest.raises(activation.ActivationError, match="foreign profile"):
        activation.validate_comparison_document(foreign, "hosted-foreign")


@pytest.mark.parametrize("profile,path", [
    ("serial", SERIAL_TEMPLATE),
    ("parallel", PARALLEL_TEMPLATE),
])
def test_rendered_boundaries_refuse_missing_failed_cancelled_and_skipped(profile, path):
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    command = _step(workflow["jobs"]["test"], "preflight")["run"]
    assert "prepare_activation dependencies" in command
    for event, route, required in (
        ("push", "planning_checks", ["route", "collect", "full"]),
        ("pull_request", "active", ["route", "collect", "worker"]),
        ("merge_group", "active", ["route", "collect", "worker"]),
    ):
        states = dict.fromkeys(("route", "collect", "worker", "full"), "skipped")
        states.update(dict.fromkeys(required, "success"))
        def render(values):
            rendered = command.replace("${{ github.event_name }}", event)
            rendered = rendered.replace("${{ needs.route.outputs.route }}", route)
            for name, value in values.items():
                rendered = rendered.replace("${{ needs." + name + ".result }}", value)
            return rendered

        rendered = render(states)
        assert subprocess.run(
            ["bash", "-c", rendered], capture_output=True, text=True
        ).returncode == 0
        for name in required:
            for value in ("failure", "cancelled", "missing", "skipped"):
                broken = render(states | {name: value})
                assert subprocess.run(
                    ["bash", "-c", broken], capture_output=True, text=True
                ).returncode != 0


def test_comparison_review_round_trips_and_binds_the_finite_cohort(tmp_path):
    source, source_commit, review, packet, raw, receipt_path = _review(tmp_path)
    receipt = json.loads(receipt_path.read_bytes())
    receipt_bytes = receipt_path.read_bytes()
    bound = pilot.bind_comparison_review(
        receipt, receipt_bytes, packet, raw, source
    )
    assert bound == packet
    assert packet["schema"] == activation.COMPARISON_REVIEW_SCHEMA
    assert packet["prospective_receipt_sha256"] == receipt["receipt_sha256"]
    assert packet["source"]["commit"] == source_commit
    assert packet["protection_snapshot"] == {
        "workflow_sha256": packet["baseline"]["workflow_sha256"],
        "required_check": "test",
        "full_parallel_push_protection": True,
    }
    assert packet["qualification"]["status"] == "PENDING"
    assert packet["authority"] == {
        "automatic_application": False,
        "execution_authorized": False,
        "live_file_edited": False,
        "live_rule_edited": False,
        "pilot_authorized": False,
        "hosted_comparison_authorized": False,
    }

    workflow = source / activation.WORKFLOW_PATH
    original = workflow.read_bytes()
    sentinel = source / "owned-unrelated.txt"
    sentinel.write_bytes(b"unrelated production fix\n")
    sentinel_mode = sentinel.stat().st_mode
    for profile in ("serial", "parallel"):
        subprocess.run(
            ["git", "-C", str(source), "apply", "-p0",
             "--allow-empty",
             str(review / f"{profile}-forward.patch")],
            check=True,
        )
        assert workflow.read_bytes() == (SERIAL_TEMPLATE if profile == "serial" else PARALLEL_TEMPLATE).read_bytes()
        subprocess.run(
            ["git", "-C", str(source), "apply", "-p0",
             "--allow-empty",
             str(review / f"{profile}-rollback.patch")],
            check=True,
        )
        assert workflow.read_bytes() == original
        assert sentinel.read_bytes() == b"unrelated production fix\n"
        assert sentinel.stat().st_mode == sentinel_mode

    foreign_commit = "0" * 40
    foreign = copy.deepcopy(packet)
    foreign["source"]["commit"] = foreign_commit
    foreign_raw = _packet_bytes(foreign)
    with pytest.raises(pilot.Refusal, match="source commit"):
        pilot.bind_comparison_review(
            receipt, receipt_bytes, foreign, foreign_raw, source
        )

    substituted = copy.deepcopy(packet)
    substituted["profiles"]["serial"]["forward_patch"]["sha256"] = "0" * 64
    substituted_raw = _packet_bytes(substituted)
    with pytest.raises(pilot.Refusal, match="profile patch"):
        pilot.bind_comparison_review(
            receipt, receipt_bytes, substituted, substituted_raw, source
        )

    foreign_target = copy.deepcopy(packet)
    foreign_target["target"]["repository"] = "example/foreign"
    foreign_target_raw = _packet_bytes(foreign_target)
    with pytest.raises(pilot.Refusal, match="target"):
        pilot.bind_comparison_review(
            receipt, receipt_bytes, foreign_target, foreign_target_raw, source
        )

    drifted = raw.replace(b'"status": "PENDING"', b'"status": "PASS"')
    with pytest.raises(pilot.Refusal, match="review bytes"):
        pilot.bind_comparison_review(receipt, receipt_bytes, packet, drifted, source)


def test_comparison_review_refuses_receipt_drift_and_foreign_source(tmp_path):
    source, _, review, packet, raw, receipt_path = _review(tmp_path)
    receipt_bytes = receipt_path.read_bytes()
    receipt = json.loads(receipt_bytes)
    assert pilot.bind_comparison_review(
        receipt, receipt_bytes, packet, raw, source
    ) == packet

    modified_receipt = copy.deepcopy(receipt)
    modified_receipt["frozen"]["cohort"]["label"] = "foreign-cohort"
    with pytest.raises(pilot.Refusal, match="receipt bytes"):
        pilot.bind_comparison_review(
            modified_receipt, receipt_bytes, packet, raw, source
        )

    foreign_source = tmp_path / "foreign-source"
    foreign_source.mkdir()
    _git(foreign_source, "init", "-q", "-b", "main")
    _git(foreign_source, "config", "user.name", "Foreign")
    _git(foreign_source, "config", "user.email", "foreign@example.invalid")
    (foreign_source / "source.txt").write_text("foreign\n")
    _git(foreign_source, "add", "-A")
    _git(foreign_source, "commit", "-qm", "foreign")
    with pytest.raises(pilot.Refusal, match="source commit"):
        pilot.bind_comparison_review(
            receipt, receipt_bytes, packet, raw, foreign_source
        )


def test_pending_qualification_does_not_invent_success_or_timing(tmp_path):
    _, _, review, packet, _, _ = _review(tmp_path)
    assert packet["qualification"] == {
        "status": "PENDING",
        "required_evidence": [
            "complete_parallel_builder_pass",
            "complete_local_serial_pass",
            "unchanged_native_gate",
            "independent_kimi",
            "remaining_comparison_cells",
            "actual_raw_outcomes",
            "actual_runner_minutes",
        ],
        "unknown_money": "unknown",
    }
    assert not (review / "qualification-result.json").exists()
    assert "seconds" not in json.dumps(packet["qualification"])
    assert '"runner_minutes":' not in json.dumps(packet["qualification"])
