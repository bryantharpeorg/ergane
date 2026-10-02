"""US2 controls for inert protected-CI activation and rollback preparation."""

from __future__ import annotations

import hashlib
import json
import subprocess
import types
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
    }
    for node in nodes:
        role = node.get("role", "routine")
        roles[role].append(node["nodeid"])
    return {
        "schema": "ergane.ci-evidence.test-lanes-inventory/1",
        "candidate": {"commit": "x" * 40, "tree": "y" * 40},
        "policy_digest": "z" * 64,
        "nodes": nodes,
        "roles": roles,
    }


def _apply_patch(path: Path, patch: bytes) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["patch", "-p0"], input=patch, cwd=path, check=False)


def test_activation_patch_prepares_inert_selected_envelope(tmp_path: Path) -> None:
    before = (WORKFLOW.read_bytes(), POLICY.read_bytes())
    output = _prepare(tmp_path)
    assert WORKFLOW.read_bytes() == before[0]
    assert POLICY.read_bytes() == before[1]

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

    selection_step = next(
        step for step in jobs["collect"]["steps"] if step.get("id") == "selection"
    )
    plan_step = next(step for step in jobs["collect"]["steps"] if step.get("id") == "plan")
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

    policy_drift = _packet()
    policy_drift["policy_sha256"] = "0" * 64
    packet["policy_sha256"] = "0" * 64
    with pytest.raises(prepare_activation.ActivationError, match="policy hash"):
        _prepare(tmp_path, policy_drift)

    missing_correctness = _packet()
    del missing_correctness["correctness"]
    with pytest.raises(prepare_activation.ActivationError, match="correctness"):
        _prepare(tmp_path, missing_correctness)

    missing_plausibility = _packet()
    del missing_plausibility["plausibility"]
    with pytest.raises(prepare_activation.ActivationError, match="plausibility"):
        _prepare(tmp_path, missing_plausibility)


def test_active_policy_refuses_non_success_and_missing_workers(tmp_path: Path) -> None:
    _prepare(tmp_path)
    template = yaml.safe_load((REPO_ROOT / "docs/ci/activation-template.yml").read_text())
    final = template["jobs"]["test"]
    preflight = next(step for step in final["steps"] if step.get("id") == "preflight")
    contents = preflight["run"]
    for dependency in ("collect", "worker"):
        assert f"needs.{dependency}.result" in contents
    assert "success" in contents
    assert "skipped" in contents
    assert "cancelled" in contents
    assert "missing" in contents
    for collect_result, worker_result in (
        ("success", "success"),
        ("success", "skipped"),
        ("cancelled", "failure"),
        ("success", "cancelled"),
        ("missing", "failure"),
        ("success", "missing"),
        ("failure", "failure"),
        ("failure", "success"),
    ):
        rendered = contents.replace(
            "${{ needs.collect.result }}", collect_result
        ).replace("${{ needs.worker.result }}", worker_result)
        process = subprocess.run(
            ["bash", "-c", rendered],
            capture_output=True,
            text=True,
            cwd=tmp_path,
            check=False,
        )
        if collect_result == "success" and worker_result == "success":
            assert process.returncode == 0, (collect_result, worker_result, process.stderr)
        else:
            assert process.returncode != 0, (collect_result, worker_result, process.stdout)


def test_rollback_patch_restores_exact_prior_files(tmp_path: Path) -> None:
    before = (WORKFLOW.read_bytes(), POLICY.read_bytes())
    output = _prepare(tmp_path)
    disposable = tmp_path / "candidate"
    disposable.mkdir()
    (disposable / ".github/workflows").mkdir(parents=True)
    target = disposable / ".github/workflows/test.yml"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(before[0])

    forward = _apply_patch(disposable, (output / "forward.patch").read_bytes())
    inverse = _apply_patch(disposable, (output / "rollback.patch").read_bytes())
    assert forward.returncode == 0
    assert inverse.returncode == 0
    assert target.read_bytes() == before[0]
    assert POLICY.read_bytes() == before[1]


def test_selection_identity_and_envelope_fail_closed(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    (repo / "scripts/ci_evidence").mkdir(parents=True)
    (repo / "pyproject.toml").write_text("", encoding="utf-8")
    policy_target = repo / "scripts/ci_evidence/test-lanes.json"
    policy_target.write_bytes(POLICY.read_bytes())

    def git(*args: str, cwd: Path = repo) -> str:
        return subprocess.check_output(["git", "-C", str(cwd), *args], text=True).strip()

    git("init", "-b", "main")
    git("config", "user.name", "Activation Controls")
    git("config", "user.email", "activation@example.invalid")
    (repo / "tests").mkdir()
    (repo / "tests/test_102_unprovable_criteria.py").write_text("routine", encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "base")
    base = git("rev-parse", "HEAD")
    (repo / "tests/test_new.py").write_text("def test_new(): pass\n", encoding="utf-8")
    (repo / "tests/test_102_unprovable_criteria.py").write_text(
        "def test_changed_validator(): pass\n", encoding="utf-8"
    )
    git("add", ".")
    git("commit", "-m", "candidate")
    head = git("rev-parse", "HEAD")
    _, policy_digest = prepare_activation._accepted_policy_identity(repo)
    event = tmp_path / "event.json"
    event.write_text(
        json.dumps(
            {
                "pull_request": {"base": {"sha": base}, "head": {"sha": head}},
                "policy_digest": policy_digest,
            }
        ),
        encoding="utf-8",
    )
    selection = select(repo, event, base, head, tmp_path / "selection.json")
    assert selection["identity_verified"] is True
    assert selection["run_routine"] is True
    assert selection["run_all_extended"] is False
    assert "102-real-corpus" in selection["selected_families"]
    assert "container-real-images" not in selection["selected_families"]

    nodes = [
        {"nodeid": "tests/test_new.py::test_new", "markers": []},
        {
            "nodeid": "tests/test_102_unprovable_criteria.py::test_changed_validator",
            "markers": ["extended_regression", "validator_corpus"],
            "role": "extended_regression",
            "family": "102-real-corpus",
        },
        {
            "nodeid": "tests/test_container.py::test_image",
            "markers": ["extended_regression", "container_image"],
            "role": "extended_regression",
            "family": "container-real-images",
        },
        {"nodeid": "tests/test_live.py::test_live", "markers": ["live_merge"], "role": "live"},
    ]
    selection["deselected_ids"] = ["tests/test_container.py::test_image"]
    inventory_document = _inventory_document(nodes)
    inventory_document["candidate"] = {
        "commit": "1" * 40,
        "tree": "2" * 40,
    }
    inventory_document["policy_digest"] = selection["policy_digest"]
    envelope = prepare_activation.validate_envelope(inventory_document, selection)
    assert envelope == [
        "tests/test_102_unprovable_criteria.py::test_changed_validator",
        "tests/test_live.py::test_live",
        "tests/test_new.py::test_new",
    ]

    foreign = inventory_document | {
        "candidate": {"commit": "0" * 40, "tree": "1" * 40},
    }
    foreign["policy_digest"] = "3" * 64
    with pytest.raises(prepare_activation.ActivationError, match="foreign"):
        prepare_activation.validate_envelope(foreign, selection)

    (repo / "README.md").write_text("changed\n", encoding="utf-8")
    git("add", ".")
    ambiguous_head = git("rev-parse", "HEAD")
    ambiguous_event = tmp_path / "ambiguous-event.json"
    ambiguous_event.write_text(
        json.dumps(
            {
                "pull_request": {"base": {"sha": base}, "head": {"sha": ambiguous_head}},
                "policy_digest": policy_digest,
            }
        ),
        encoding="utf-8",
    )
    ambiguous = select(
        repo,
        ambiguous_event,
        base,
        ambiguous_head,
        tmp_path / "ambiguous-selection.json",
    )
    assert ambiguous["identity_verified"] is False
    assert ambiguous["run_all_extended"] is True
    assert ambiguous["selected_families"] == [
        "219-full-corpus-members",
        "218-full-profiler",
        "089-real-corpus",
        "102-real-corpus",
        "133-real-corpus-parity",
        "container-real-images",
    ]


def test_worker_records_and_aggregate_require_all_work_to_finish(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "scripts/ci_evidence").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / "pyproject.toml").write_text(
        "[tool.pytest.ini_options]\n"
        'testpaths = ["tests"]\n'
        "markers = [\n"
        '  "extended_regression: measured",\n'
        '  "validator_corpus: measured",\n'
        '  "container_image: measured",\n'
        '  "live_merge: measured",\n'
        '  "live_capacity: measured",\n'
        '  "live_epic: measured",\n'
        '  "live_onramp: measured",\n'
        '  "live_proxy: measured",\n'
        '  "live_telegram: measured",\n'
        "]\n",
        encoding="utf-8",
    )
    (repo / "scripts/ci_evidence/test-lanes.json").write_bytes(POLICY.read_bytes())
    (repo / "scripts/ci_evidence/groups.json").write_text(
        '{"version": 1, "default_grouping": "module", "coupled_groups": [], "corpus_splits": []}',
        encoding="utf-8",
    )
    (repo / "uv.lock").write_text("\n", encoding="utf-8")
    fixtures = {
        "tests/test_102_unprovable_criteria.py": (
            "import pytest\n"
            "@pytest.mark.extended_regression\n"
            "@pytest.mark.validator_corpus\n"
            "def test_the_real_corpus_verdict_is_unchanged(): pass\n"
        ),
        "tests/test_container_image_builds.py": (
            "import pytest\n"
            "@pytest.mark.extended_regression\n"
            "@pytest.mark.container_image\n"
            "def test_the_committed_dockerfile_builds(): pass\n"
        ),
        "tests/test_218_profile_validator.py": (
            "import pytest\n"
            "@pytest.mark.extended_regression\n"
            "def test_scenario_1_profile_names_named_work_and_actual_identity(): pass\n"
        ),
        "tests/test_089_validate_checks_fixes.py": (
            "import pytest\n"
            "@pytest.mark.extended_regression\n"
            "@pytest.mark.validator_corpus\n"
            "def test_validate_fixes_less_specs_in_real_corpus_unchanged(): pass\n"
        ),
        "tests/test_133_us4_corpus_parity.py": (
            "import pytest\n"
            "@pytest.mark.extended_regression\n"
            "@pytest.mark.validator_corpus\n"
            "def test_both_faces_agree_over_every_corpus_spec(): pass\n"
        ),
        "tests/test_219_validator_parity.py": (
            "import pytest\n"
            "@pytest.mark.extended_regression\n"
            "@pytest.mark.validator_corpus\n"
            "@pytest.mark.parametrize('value', [1])\n"
            "def test_full_corpus_member(value): pass\n"
        ),
    }
    for path, content in fixtures.items():
        (repo / path).write_text(content, encoding="utf-8")

    def git(*args: str, cwd: Path = repo) -> str:
        return subprocess.check_output(["git", "-C", str(cwd), *args], text=True).strip()

    git("init", "-b", "source")
    git("config", "user.name", "Activation Controls")
    git("config", "user.email", "activation@example.invalid")
    git("add", ".")
    git("commit", "-m", "base")
    (repo / "tests/test_new.py").write_text("def test_new(): pass\n", encoding="utf-8")
    for path in (
        "tests/test_102_unprovable_criteria.py",
        "tests/test_133_us4_corpus_parity.py",
        "tests/test_219_validator_parity.py",
    ):
        (repo / path).write_text(
            (repo / path).read_text(encoding="utf-8") + "# targeted change\n",
            encoding="utf-8",
        )
    git("add", ".")
    git("commit", "-m", "candidate")
    source = git("rev-parse", "HEAD")
    base = git("rev-parse", "HEAD^")
    git("switch", "-c", "tested")
    (repo / "tested-marker.txt").write_text("tested-checkout\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "tested checkout")
    tested = git("rev-parse", "HEAD")

    _, policy_digest = prepare_activation._accepted_policy_identity(repo)
    payload = {
        "pull_request": {
            "base": {"sha": base},
            "head": {"sha": source},
        },
        "policy_digest": policy_digest,
    }
    event = tmp_path / "event.json"
    event.write_text(json.dumps(payload), encoding="utf-8")
    source_worktree = tmp_path / "source-worktree"
    git("worktree", "add", str(source_worktree), "source")

    def cli(arguments: list[str]) -> None:
        result = subprocess.run(
            [
                "uv",
                "run",
                "python",
                "-m",
                "scripts.ci_evidence.prepare_activation",
                *arguments,
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr

    event_identity = tmp_path / "event-identity.json"
    cli(
        [
            "event",
            "--event-file",
            str(event),
            "--event-name",
            "pull_request",
            "--repo",
            str(source_worktree),
            "--output",
            str(event_identity),
        ]
    )
    cli(
        [
            "select",
            "--repo",
            str(source_worktree),
            "--event-json",
            str(event_identity),
            "--base",
            base,
            "--head",
            source,
            "--output",
            str(tmp_path / "selection.json"),
        ]
    )
    selection = prepare_activation._read_json(tmp_path / "selection.json", "selection")
    assert selection["identity_verified"] is True

    output = tmp_path / "plans"
    cli(
        [
            "plan",
            "--repo",
            str(repo),
            "--selection",
            str(tmp_path / "selection.json"),
            "--checkout-sha",
            tested,
            "--source-repo",
            str(source_worktree),
            "--source-head",
            source,
            "--event-sha",
            source,
            "--event-name",
            "pull_request",
            "--event-file",
            str(event_identity),
            "--run-id",
            "run-1",
            "--run-attempt",
            "1",
            "--output",
            str(output),
        ]
    )
    plan = prepare_activation._read_json(output / "plan.json", "plan")
    assert plan["workers"] == 4
    assert len(plan["partitions"]) == 4

    work_root = output
    for index in range(4):
        cli(
            [
                "worker",
                "--plan",
                str(output / "plan.json"),
                "--partition-index",
                str(index),
                "--repo",
                str(repo),
                "--checkout-sha",
                tested,
                "--source-head",
                source,
                "--event-sha",
                source,
                "--workflow",
                "test",
                "--run-id",
                "run-1",
                "--run-attempt",
                "1",
                "--job-id",
                f"worker-{index}",
                "--runner",
                "local",
                "--timeout-seconds",
                "30",
                "--output",
                str(work_root / f"worker-{index}"),
            ]
        )

    aggregate_output = work_root / "aggregate.json"
    cli(
        [
            "aggregate",
            "--plan",
            str(output / "plan.json"),
            "--workers",
            "4",
            "--repo",
            str(repo),
            "--work-root",
            str(work_root),
            "--output",
            str(aggregate_output),
        ]
    )
    report = prepare_activation._read_json(aggregate_output, "aggregate")
    assert report["verdict"] == "PASS"
    assert len(report["worker_records"]) == 4

    (work_root / "worker-3" / "lane-results.json").unlink()
    aggregate_output.unlink()
    with pytest.raises(prepare_activation.ActivationError, match="worker 3 lane evidence"):
        prepare_activation._aggregate(
            types.SimpleNamespace(
                plan=output / "plan.json",
                workers=4,
                repo=repo,
                work_root=work_root,
                output=aggregate_output,
            )
        )
