"""US2 controls for inert protected-CI activation and rollback preparation."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.ci_evidence import prepare_activation
from scripts.ci_evidence.test_lanes import select

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "test.yml"
POLICY = REPO_ROOT / "scripts" / "ci_evidence" / "test-lanes.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _packet() -> dict[str, Any]:
    return {
        "schema": "ergane.ci-evidence.activation-proposal/1",
        "workflow_sha256": _sha256(WORKFLOW),
        "policy_sha256": _sha256(POLICY),
        "approval": {"status": "approved", "approved_by": "operator"},
        "correctness": {"status": "proved", "evidence_sha256": "a" * 64},
        "plausibility": {"status": "demonstrated", "evidence_sha256": "b" * 64},
    }


def _prepare(tmp_path: Path, packet: dict[str, Any] | None = None) -> Path:
    packet_path = tmp_path / "correctness-packet.json"
    packet_path.write_text(json.dumps(packet or _packet()), encoding="utf-8")
    output = tmp_path / "activation"
    prepare_activation.prepare(REPO_ROOT, packet_path, output)
    return output


def _inventory_document(nodes: list[dict[str, Any]]) -> dict[str, Any]:
    roles: dict[str, list[str]] = {
        "routine": [],
        "extended_regression": [],
        "live": [],
        "deselected": [],
    }
    for node in nodes:
        role = node.get("role", "routine")
        if role == "routine":
            roles["routine"].append(node["nodeid"])
        elif node["role"] == "extended_regression":
            roles["extended_regression"].append(node["nodeid"])
        elif node["role"] == "live":
            roles["live"].append(node["nodeid"])
    return {
        "schema": "ergane.ci-evidence.test-lanes-inventory/1",
        "candidate": {"commit": "x" * 40, "tree": "y" * 40},
        "policy_digest": "z" * 64,
        "nodes": nodes,
        "roles": roles,
    }


def _apply_patch(path: Path, patch: bytes) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["patch", "-p0"],
        input=patch,
        cwd=path,
        check=False,
    )


def test_activation_patch_prepares_inert_selected_envelope(tmp_path: Path) -> None:
    before = (WORKFLOW.read_bytes(), POLICY.read_bytes())
    output = _prepare(tmp_path)
    assert WORKFLOW.read_bytes() == before[0]
    assert POLICY.read_bytes() == before[1]
    assert output.name == "activation"

    disposable = tmp_path / "candidate"
    disposable.mkdir()
    (disposable / ".github/workflows").mkdir(parents=True)
    (disposable / "scripts/ci_evidence").mkdir(parents=True)
    (disposable / ".github/workflows/test.yml").write_bytes(before[0])
    (disposable / "scripts/ci_evidence/test-lanes.json").write_bytes(before[1])

    result = _apply_patch(disposable, (output / "forward.patch").read_bytes())
    assert result.returncode == 0
    assert (disposable / ".github/workflows/test.yml").read_bytes() == (
        REPO_ROOT / "docs/ci/activation-template.yml"
    ).read_bytes()

    template = yaml.safe_load((disposable / ".github/workflows/test.yml").read_text())
    triggers = template.get("on", template.get(True))
    assert list(triggers) == ["pull_request", "merge_group", "push"]
    assert triggers["push"] == {"branches": ["ergane-buildout", "main"]}
    jobs = template["jobs"]
    assert list(jobs) == ["collect", "worker", "test"]
    worker = jobs["worker"]
    assert worker["strategy"]["max-parallel"] == 4
    assert worker["strategy"]["matrix"]["partition"] == [0, 1, 2, 3]
    assert worker["needs"] == ["collect"]
    test = jobs["test"]
    assert test["needs"] == ["collect", "worker"]
    assert "concurrency" not in template
    assert jobs["test"]["if"] in (None, "always()")

    plan_step = next(
        step for step in jobs["collect"]["steps"] if step.get("id") == "plan"
    )
    selection_step = next(step for step in jobs["collect"]["steps"] if step.get("id") == "selection")
    assert "prepare_activation" not in selection_step["run"]
    assert "scripts.ci_evidence.test_lanes" in selection_step["run"]
    assert "--event-json" in selection_step["run"]
    assert "--base" in selection_step["run"]
    assert "--head" in selection_step["run"]
    assert "scripts.ci_evidence.prepare_activation" in plan_step["run"]

    policy = (REPO_ROOT / "docs/ci/activation-policy.md").read_text()
    assert "scripts/ci_evidence/test-lanes.json" in policy
    assert "routine_only" in policy
    assert "all_extended" in policy


def test_hash_drift_or_missing_authority_refuses(tmp_path: Path) -> None:
    packet = _packet()
    packet["approval"]["status"] = "pending"
    packet["correctness"]["status"] = "unproved"

    with pytest.raises(prepare_activation.ActivationError, match="approval"):
        _prepare(tmp_path, packet)

    packet["approval"]["status"] = "approved"
    packet["correctness"]["status"] = "proved"
    packet["workflow_sha256"] = "0" * 64
    with pytest.raises(prepare_activation.ActivationError, match="workflow hash"):
        _prepare(tmp_path, packet)


def test_active_policy_refuses_non_success_and_missing_workers(tmp_path: Path) -> None:
    _prepare(tmp_path)
    template = yaml.safe_load((REPO_ROOT / "docs/ci/activation-template.yml").read_text())
    final = template["jobs"]["test"]
    preflight = next(step for step in final["steps"] if step.get("id") == "preflight")
    contents = preflight["run"]
    for dependency in ("collect", "worker"):
        assert f"needs.{dependency}.result" in contents, contents
    assert "success" in contents
    assert "skipped" in contents
    assert "cancelled" in contents
    policy = (REPO_ROOT / "docs/ci/activation-policy.md").read_text()
    assert "skipped" in policy
    assert "cancelled" in policy
    assert "missing" in policy


def test_rollback_patch_restores_exact_prior_files(tmp_path: Path) -> None:
    before = WORKFLOW.read_bytes()
    output = _prepare(tmp_path)
    disposable = tmp_path / "candidate"
    disposable.mkdir()
    (disposable / ".github/workflows").mkdir(parents=True)
    target = disposable / ".github/workflows/test.yml"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(before)

    forward = _apply_patch(disposable, (output / "forward.patch").read_bytes())
    inverse = _apply_patch(disposable, (output / "rollback.patch").read_bytes())
    assert forward.returncode == 0
    assert inverse.returncode == 0
    assert target.read_bytes() == before
    assert POLICY.read_bytes() == (
        REPO_ROOT / "scripts" / "ci_evidence" / "test-lanes.json"
    ).read_bytes()


def test_selection_identity_and_envelope_fail_closed(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    (repo / "scripts/ci_evidence").mkdir(parents=True)
    (repo / "pyproject.toml").write_text("", encoding="utf-8")
    policy_target = repo / "scripts/ci_evidence/test-lanes.json"
    policy_target.write_bytes(POLICY.read_bytes())

    def git(*args: str, cwd: Path = repo) -> str:
        return subprocess.check_output(
            ["git", "-C", str(cwd), *args],
            text=True,
        ).strip()

    git("init", "-b", "main")
    git("config", "user.name", "Activation Controls")
    git("config", "user.email", "activation@example.invalid")
    (repo / "docs").mkdir()
    (repo / "tests").mkdir()
    (repo / "tests/test_102_unprovable_criteria.py").write_text("routine", encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "base")
    base = git("rev-parse", "HEAD")
    (repo / "tests/test_102_unprovable_criteria.py").write_text("routine change", encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "candidate")
    head = git("rev-parse", "HEAD")
    _, policy_digest = prepare_activation._accepted_policy_identity(repo)
    event = tmp_path / "event.json"
    event.write_text(
        json.dumps({"pull_request": {"base": {"sha": base}, "head": {"sha": head}}, "policy_digest": policy_digest}),
        encoding="utf-8",
    )
    selection = select(repo, event, base, head, tmp_path / "selection.json")
    assert selection["identity_verified"] is True
    assert selection["run_routine"] is True
    assert selection["run_all_extended"] is False

    nodes = [
        {"nodeid": "tests/test_new.py::test_new", "markers": []},
        {"nodeid": "tests/test_validator.py::test_validator", "markers": ["extended_regression", "validator_corpus"], "role": "extended_regression", "family": "102-real-corpus"},
        {"nodeid": "tests/test_container.py::test_image", "markers": ["extended_regression", "container_image"], "role": "extended_regression", "family": "container-real-images"},
        {"nodeid": "tests/test_live.py::test_live", "markers": ["live_merge"], "role": "live"},
    ]
    assert "102-real-corpus" in selection["selected_families"]
    assert "container-real-images" not in selection["selected_families"]
    selection["selected_families"] = ["102-real-corpus"]
    selection["deselected_ids"] = ["tests/test_container.py::test_image"]
    inventory_document = _inventory_document(nodes)
    inventory_document["candidate"] = selection["candidate"]
    inventory_document["policy_digest"] = selection["policy_digest"]
    envelope = prepare_activation.validate_envelope(inventory_document, selection)
    assert envelope == [
        "tests/test_live.py::test_live",
        "tests/test_new.py::test_new",
        "tests/test_validator.py::test_validator",
    ]
