"""Inert review, selection, execution, and rollback controls for US2."""

from __future__ import annotations

import json
import os
import runpy
import shutil
import sys
import subprocess
import types
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.ci_evidence import prepare_activation
from scripts.ci_evidence import test_lanes


REPO_ROOT = Path(__file__).resolve().parents[1]
POLICY = REPO_ROOT / "scripts/ci_evidence/test-lanes.json"
WORKFLOW = REPO_ROOT / ".github/workflows/test.yml"
TEMPLATE = REPO_ROOT / "docs/ci/activation-template.yml"
CORRECTNESS_SCHEMA = "ergane.ci-evidence.activation-proposal/1"


def _sha(path: Path) -> str:
    return prepare_activation._sha256_file(path)


def _git(root: Path, *arguments: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(root), *arguments],
        text=True,
    ).strip()


def _packet(**changes: object) -> dict[str, Any]:
    packet = {
        "schema": CORRECTNESS_SCHEMA,
        "workflow_sha256": _sha(WORKFLOW),
        "policy_sha256": _sha(POLICY),
        "approval": {"status": "approved", "approved_by": "Operator"},
        "correctness": {
            "status": "proved",
            "evidence_sha256": "0" * 64,
        },
        "plausibility": {
            "status": "demonstrated",
            "evidence_sha256": "1" * 64,
        },
    }
    packet.update(changes)
    return packet


def _prepare(tmp_path: Path, packet: dict[str, Any] | None = None) -> Path:
    if packet is None:
        packet = _packet()
    path = tmp_path / "proposal.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(packet), encoding="utf-8")
    return prepare_activation.prepare(REPO_ROOT, path, tmp_path / "review")


def _apply_patch(root: Path, path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), "apply", "-p0", "--verbose", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )


def _git_commit(root: Path, message: str) -> str:
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.name", "Activation Controls")
    _git(root, "config", "user.email", "activation@example.invalid")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", message)
    return _git(root, "rev-parse", "HEAD")


def _prepare_policy(path: Path) -> dict[str, Any]:
    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    policy["path_routing"]["validator_corpus"].append("tests/test_validator_*.py")
    family_members = {
        "219-full-corpus-members": ["tests/test_219_validator_parity.py::test_full_corpus_member"],
        "218-full-profiler": ["tests/test_profile_1.py::test_profile_member_1"],
        "089-real-corpus": ["tests/test_validator_1.py::test_validator_member_1"],
        "102-real-corpus": ["tests/test_validator_0.py::test_validator_member_0_changed"],
        "133-real-corpus-parity": ["tests/test_validator_3.py::test_validator_member_3"],
        "container-real-images": [
            f"tests/test_container_{index}.py::test_container_member_{index}"
            for index in range(4)
        ],
    }
    for family in policy["families"]:
        members = family_members.get(family["id"])
        if members:
            family["members"] = members
            family.pop("nodeid_prefix", None)
    policy["expected_live_skips"]["tests/test_live.py::"] = {
        "reasons": ["live-merge smoke needs declared sample repo and gh authentication"],
        "environment": "This fixture deliberately omits live prerequisites.",
    }
    path.write_text(json.dumps(policy), encoding="utf-8")
    return policy


def _run_aggregate(
    activation_repo: types.SimpleNamespace,
    *,
    work_root: Path | None = None,
    plan_root: Path | None = None,
) -> dict[str, Any]:
    output_root = work_root or Path(activation_repo.fixtures["tested_root"]) / ".activation"
    arguments = [
        "aggregate",
        "--plan",
        str(
            (
                plan_root
                or Path(activation_repo.fixtures["tested_root"]) / ".activation" / "collection"
            )
            / "plan.json"
        ),
        "--workers",
        "4",
        "--repo",
        str(activation_repo.fixtures["tested_root"]),
        "--work-root",
        str(output_root),
        "--output",
        str(output_root / "aggregate.json"),
    ]
    process = subprocess.run(
        [sys.executable, "-m", "scripts.ci_evidence.prepare_activation", *arguments],
        cwd=activation_repo.fixtures["tested_root"],
        capture_output=True,
        text=True,
        check=False,
    )
    return {
        "returncode": process.returncode,
        "output": process.stdout + process.stderr,
    }


@pytest.fixture()
def activation_repo(tmp_path: Path) -> types.SimpleNamespace:
    root = tmp_path / "activation-repository"
    root.mkdir()
    (root / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
    for relative in ("tests",):
        (root / relative).mkdir(parents=True)
    shutil.copytree(
        REPO_ROOT / "scripts/ci_evidence",
        root / "scripts/ci_evidence",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    policy = _prepare_policy(root / "scripts/ci_evidence/test-lanes.json")
    (root / "pyproject.toml").write_text(
        "[project]\n"
        'name = "activation-fixture"\n'
        'version = "0.0.0"\n'
        'dependencies = ["pytest", "pyyaml"]\n\n'
        "[tool.pytest.ini_options]\n"
        'testpaths = ["tests"]\n'
        'addopts = ""\n'
        "markers = [\n"
        + "\n".join(
            f'  "{name}: fixture marker",'
            for name in policy["lane_markers"] + policy["live_markers"]
        )
        + "\n]\n",
        encoding="utf-8",
    )
    (root / "uv.lock").write_text("", encoding="utf-8")
    for index in range(4):
        if index == 2:
            validator_content = (
                "import pytest\n"
                "def test_validator_member_2(): assert True\n"
            )
        else:
            validator_content = (
                "import pytest\n"
                "@pytest.mark.extended_regression\n"
                "@pytest.mark.validator_corpus\n"
                f"def test_validator_member_{index}(): assert True\n"
            )
        (root / "tests" / f"test_validator_{index}.py").write_text(validator_content)
        (root / "tests" / f"test_container_{index}.py").write_text(
            "import pytest\n"
            "@pytest.mark.extended_regression\n"
            "@pytest.mark.container_image\n"
            f'def test_container_member_{index}(): assert True\n',
            encoding="utf-8",
        )
        (root / "tests" / f"test_profile_{index}.py").write_text(
            "import pytest\n"
            f'def test_profile_member_{index}(): assert True\n',
            encoding="utf-8",
        )
    (root / "tests" / "test_profile_1.py").write_text(
        "import pytest\n"
        "@pytest.mark.extended_regression\n"
        "def test_profile_member_1(): assert True\n",
        encoding="utf-8",
    )
    (root / "tests" / "test_219_validator_parity.py").write_text(
        "import pytest\n"
        "@pytest.mark.extended_regression\n"
        "@pytest.mark.validator_corpus\n"
        "@pytest.mark.parametrize('value', [1])\n"
        "def test_full_corpus_member(value): assert True\n",
        encoding="utf-8",
    )
    (root / "tests" / "test_routine.py").write_text(
        "def test_existing_routine(): assert True\n",
        encoding="utf-8",
    )
    (root / "tests" / "test_live.py").write_text(
            "import pytest\n"
            "@pytest.mark.live_merge\n"
            "def test_live_merge():\n"
            "    pytest.skip('live-merge smoke needs declared sample repo and gh authentication')\n",
        encoding="utf-8",
    )
    (root / "uv.lock").unlink(missing_ok=True)
    lock = subprocess.run(
        ["uv", "lock"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert lock.returncode == 0, lock.stdout + lock.stderr
    _git_commit(root, "base")
    base = _git(root, "rev-parse", "HEAD")
    (root / "tests" / "test_new.py").write_text(
        "def test_new_routine(): assert True\n",
        encoding="utf-8",
    )
    (root / "tests" / "test_validator_0.py").write_text(
        "import pytest\n"
        "@pytest.mark.extended_regression\n"
        "@pytest.mark.validator_corpus\n"
        'def test_validator_member_0_changed(): assert True\n',
        encoding="utf-8",
    )
    sync = subprocess.run(
        ["uv", "sync", "--locked", "--no-install-project"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert sync.returncode == 0, sync.stdout + sync.stderr
    _git_commit(root, "candidate")
    head = _git(root, "rev-parse", "HEAD")
    source = root / ".event-source"
    _git(root, "worktree", "add", str(source), head)
    _git(root, "-c", "user.name=Activation Controls", "-c", "user.email=activation@example.invalid", "commit", "--allow-empty", "-qm", "tested checkout")
    tested = _git(root, "rev-parse", "HEAD")
    fixtures = {
        "base": base,
        "head": head,
        "source": source,
        "tested_sha": tested,
        "tested": tested,
        "tested_root": root,
    }
    return types.SimpleNamespace(root=root, fixtures=fixtures)


def _select(
    tmp_path: Path,
    root: Path,
    fixtures: dict[str, str],
    event_name: str = "pull_request",
    selection_repository: Path | None = None,
    selection_head: str | None = None,
    **event_changes: object,
) -> dict[str, Any]:
    selection_repository = selection_repository or Path(fixtures["source"])
    head = selection_head or fixtures["head"]
    policy, digest = test_lanes.load_policy(selection_repository)
    event = tmp_path / f"event-{event_name}.json"
    event_identity = (
        {"pull_request": {"base": {"sha": fixtures["base"]}, "head": {"sha": head}}}
        if event_name == "pull_request"
        else {"merge_group": {"base_sha": fixtures["base"], "head_sha": head}}
    )
    event.write_text(
        json.dumps(event_identity | {"policy_digest": digest} | event_changes),
        encoding="utf-8",
    )
    selection = test_lanes.select(
        selection_repository,
        event,
        fixtures["base"],
        head,
        tmp_path / f"selection-{event_name}.json",
    )
    inventory = test_lanes.inventory(
        Path(root), tmp_path / f"lane-inventory-{event_name}.json"
    )
    return {
        "selection": selection,
        "inventory": inventory,
        "event_path": event,
        "event": json.loads(event.read_text(encoding="utf-8")),
    }


def test_inert_patch_binds_exact_envelopes_and_push_routes(
    tmp_path: Path, activation_repo: types.SimpleNamespace
) -> Path:
    """T007: patch preparation is inert and selection refuses foreign work."""
    review = _prepare(tmp_path)
    disposable = tmp_path / "disposable"
    disposable.mkdir()
    (disposable / ".github" / "workflows").mkdir(parents=True)
    (disposable / ".github" / "workflows" / "test.yml").write_bytes(WORKFLOW.read_bytes())
    applied = _apply_patch(disposable, review / "forward.patch")
    assert applied.returncode == 0, applied.stdout + applied.stderr
    template = yaml.safe_load((disposable / ".github/workflows/test.yml").read_text(encoding="utf-8"))
    assert template["jobs"]["collect"]["if"] == (
        "github.event_name == 'pull_request' || github.event_name == 'merge_group'"
    )
    assert template["jobs"]["collect"]["steps"][0]["with"]["ref"] == "${{ github.sha }}"
    source_checkout = next(
        step
        for step in template["jobs"]["collect"]["steps"]
        if step.get("id") == "source-checkout"
    )
    assert source_checkout["with"]["ref"] == "${{ github.event.pull_request.head.sha }}"
    assert template["jobs"]["worker"]["strategy"]["matrix"]["partition"] == [0, 1, 2, 3]
    assert template["jobs"]["worker"]["strategy"]["max-parallel"] == 4
    assert "concurrency" not in template
    merge_group_checkout = next(
        step
        for step in template["jobs"]["collect"]["steps"]
        if step.get("id") == "source-checkout-merge-group"
    )
    assert merge_group_checkout["with"]["ref"] == "${{ github.event.merge_group.head_sha }}"
    assert WORKFLOW.read_bytes() == (REPO_ROOT / ".github/workflows/test.yml").read_bytes()
    assert POLICY.read_bytes() == (REPO_ROOT / "scripts/ci_evidence/test-lanes.json").read_bytes()

    fixtures = activation_repo.fixtures
    documents = _select(tmp_path, activation_repo.root, fixtures)
    print("SELECT-DEBUG", documents["selection"]["reasons"], documents["selection"]["candidate"], flush=True)
    (review / "selection.json").write_text(
        json.dumps(documents["selection"]),
        encoding="utf-8",
    )
    envelope = prepare_activation.validate_envelope(documents["inventory"], documents["selection"])
    routine = documents["inventory"]["envelopes"]["routine"]["nodeids"]
    extended = {
        node["nodeid"]
        for node in documents["inventory"]["nodes"]
        if "validator_corpus" in node.get("markers", [])
    }
    assert documents["selection"]["identity_verified"] is True
    assert documents["selection"]["run_validator_corpus"] is True
    assert envelope == sorted(routine + sorted(extended))
    retained = sorted(
        {node["nodeid"] for node in documents["inventory"]["nodes"]} - set(envelope)
    )
    all_ids = {node["nodeid"] for node in documents["inventory"]["nodes"]}
    assert set(retained) == all_ids - set(envelope)
    assert not set(retained) & set(envelope)
    assert set(retained) | set(envelope) == all_ids

    filtered = deepcopy(documents["inventory"])
    filtered["nodes"] = [node for node in filtered["nodes"] if node["nodeid"] not in retained]
    with pytest.raises(
        prepare_activation.ActivationError,
        match="lost complete coverage",
    ):
        prepare_activation.validate_envelope(filtered, documents["selection"])

    foreign = deepcopy(documents["selection"])
    foreign["candidate"]["tree"] = "0" * 40
    with pytest.raises(
        prepare_activation.ActivationError,
        match="drifted",
    ):
        prepare_activation.validate_envelope(documents["inventory"], foreign)

    merge_documents = _select(
        tmp_path, activation_repo.root, fixtures, event_name="merge_group"
    )
    merge_envelope = prepare_activation.validate_envelope(
        merge_documents["inventory"],
        merge_documents["selection"],
        event_name="merge_group",
    )
    assert merge_envelope == envelope
    assert merge_documents["selection"]["candidate"]["commit"] == fixtures["head"]
    assert merge_documents["selection"]["identity_verified"] is True
    (review / "merge-selection.json").write_text(
        json.dumps(merge_documents["selection"]),
        encoding="utf-8",
    )
    merge_plan = prepare_activation._plan(
        types.SimpleNamespace(
            repo=activation_repo.root,
            selection=review / "merge-selection.json",
            checkout_sha=fixtures["tested_sha"],
            source_repo=str(fixtures["source"]),
            source_head=fixtures["head"],
            event_sha=fixtures["head"],
            event_name="merge_group",
            event_file=merge_documents["event_path"],
            workflow="test",
            run_id="merge-1",
            run_attempt=1,
            output=review / "merge-plan",
        )
    )
    assert set(
        nodeid
        for entry in merge_plan["partitions"]
        for nodeid in entry["nodeids"]
    ) == set(envelope)

    plan = prepare_activation._plan(
        types.SimpleNamespace(
            repo=activation_repo.root,
            selection=review / "selection.json",
        checkout_sha=fixtures["tested_sha"],
            source_repo=str(fixtures["source"]),
            source_head=fixtures["head"],
            event_sha=fixtures["head"],
            event_name="pull_request",
            event_file=documents["event_path"],
            workflow="test",
            run_id="run-1",
            run_attempt=1,
            output=review / "plan",
        )
    )
    stored_plan = prepare_activation._read_json(review / "plan/plan.json", "plan")
    assert stored_plan["workers"] == 4
    assigned = {
        nodeid
        for entry in stored_plan["partitions"]
        for nodeid in entry["nodeids"]
    }
    binding = prepare_activation._read_json(review / "plan/activation-binding.json", "binding")
    assert assigned == set(envelope)
    assert binding["deselected_sha256"] == prepare_activation.partition._sha256(retained)


def test_activation_is_authority_bound_and_serial_route_remains(tmp_path: Path) -> None:
    """T008: missing authority or drift refuses without live mutation."""
    before = WORKFLOW.read_bytes()
    for name, packet in (
        ("missing-approval", _packet(approval={"status": "pending", "approved_by": "Operator"})),
        ("missing-correctness", (lambda value: (value.pop("correctness"), value)[1])(_packet())),
        ("missing-plausibility", (lambda value: (value.pop("plausibility"), value)[1])(_packet())),
        ("workflow-drift", _packet(workflow_sha256="0" * 64)),
        ("policy-drift", _packet(policy_sha256="0" * 64)),
    ):
        with pytest.raises(prepare_activation.ActivationError, match="authorized|drift"):
            _prepare(tmp_path / name, packet)
    assert WORKFLOW.read_bytes() == before
    review = _prepare(tmp_path / "authorized")
    packet = prepare_activation._read_json(review / "review-packet.json", "packet")
    assert packet["authority"] == {
        "automatic_application": False,
        "execution_authorized": False,
            "live_file_edited": False,
            "live_rule_edited": False,
            "pilot_authorized": False,
        }
    template = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))
    workflow = template["jobs"]["test"]
    serial = next(step for step in workflow["steps"] if step.get("id") == "serial")
    aggregate = next(step for step in workflow["steps"] if step.get("id") == "aggregate")
    assert serial["run"] == "uv run pytest -q"
    assert serial["if"] == "github.event_name == 'push'"
    assert aggregate["run"] == (
        "uv run python -m scripts.ci_evidence.prepare_activation aggregate "
        "--plan .activation/collection/plan.json --workers 4 --repo . "
        "--work-root .activation --output .activation/aggregate.json"
    )
    assert aggregate["if"] == (
        "always() && (github.event_name == 'pull_request' || "
        "github.event_name == 'merge_group')"
    )


def _run_worker(
    review: Path,
    activation_repo: types.SimpleNamespace,
    index: int,
    *,
    remove: str | None = None,
    plan_root: Path | None = None,
    output: Path | None = None,
    run_id: str = "run-1",
    checkout_sha: str | None = None,
    source_head: str | None = None,
    event_sha: str | None = None,
) -> dict[str, Any]:
    fixtures = activation_repo.fixtures
    output = output or Path(fixtures["tested_root"]) / ".activation" / f"worker-{index}"
    arguments = [
        "worker",
        "--plan",
        str((plan_root or Path(fixtures["tested_root"]) / ".activation" / "collection") / "plan.json"),
        "--partition-index",
        str(index),
        "--repo",
        str(fixtures["tested_root"]),
        "--checkout-sha",
        checkout_sha or fixtures["tested_sha"],
        "--source-head",
        source_head or fixtures["head"],
        "--event-sha",
        event_sha or fixtures["head"],
        "--workflow",
        "test",
        "--run-id",
        run_id,
        "--run-attempt",
        "1",
        "--job-id",
        f"worker-{index}",
        "--runner",
        "fixture-runner",
        "--timeout-seconds",
        "30",
        "--output",
        str(output),
    ]
    process = subprocess.run(
        [sys.executable, "-m", "scripts.ci_evidence.prepare_activation", *arguments],
        env=os.environ
        | {
            "GITHUB_RUN_ID": run_id,
            "GITHUB_RUN_ATTEMPT": "1",
        },
        cwd=fixtures["tested_root"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert process.returncode == 0, process.stdout + process.stderr
    result = prepare_activation._read_json(output / "result.json", "worker result")
    if remove:
        target = output / remove
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
    return result


def test_pipeline_requires_four_complete_workers_and_no_cancel(
        tmp_path: Path,
        activation_repo: types.SimpleNamespace,
):
    """T009: worker completion and dependency state are executable facts."""
    fixtures = activation_repo.fixtures
    review = _prepare(tmp_path)
    documents = _select(tmp_path, activation_repo.root, fixtures)
    (review / "selection.json").write_text(json.dumps(documents["selection"]), encoding="utf-8")
    prepare_activation._plan(
        types.SimpleNamespace(
            repo=activation_repo.root,
            selection=review / "selection.json",
            checkout_sha=fixtures["tested_sha"],
            source_repo=str(fixtures["source"]),
            source_head=fixtures["head"],
            event_sha=fixtures["head"],
            event_name="pull_request",
            event_file=documents["event_path"],
            workflow="test",
            run_id="run-1",
            run_attempt=1,
            output=Path(fixtures["tested_root"]) / ".activation" / "collection",
        )
    )
    results = [_run_worker(review, activation_repo, index) for index in range(4)]
    aggregate = _run_aggregate(activation_repo)
    assert aggregate["returncode"] == 0, aggregate["output"]
    report = prepare_activation._read_json(
        Path(fixtures["tested_root"]) / ".activation" / "aggregate.json",
        "aggregate",
    )
    assert report["verdict"] == "PASS"
    assert len(report["worker_records"]) == 4
    assert set(report["selected_nodeids"]) == set(
        prepare_activation.validate_envelope(documents["inventory"], documents["selection"])
    )
    assert all(result["process"]["observed_exit_code"] == 0 for result in results)
    assert all(result["terminal_state"] == "complete" for result in results)
    (Path(fixtures["tested_root"]) / ".activation" / "aggregate.json").unlink()

    template = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))
    assert "concurrency" not in template
    assert template.get("on", template.get(True))["merge_group"] is None
    preflight = next(
        step
        for step in template["jobs"]["test"]["steps"]
        if step.get("id") == "preflight"
    )
    for dependency in ("collect", "worker"):
        assert f"needs.{dependency}.result" in preflight["run"]
    for state in ("skipped", "cancelled", "missing", "failure"):
        assert state in preflight["run"]

    for remove in (None, "record", "worker-root", "lane-results.json"):
        mutable = tmp_path / f"negative-{remove or 'complete'}"
        shutil.copytree(Path(fixtures["tested_root"]) / ".activation", mutable)
        if remove:
            target = (
                mutable / "worker-3" if remove == "worker-root" else mutable / "worker-3" / remove
            )
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()
            assert not target.exists(), target
            aggregate = _run_aggregate(
                activation_repo,
                work_root=mutable,
            )
            assert aggregate["returncode"] != 0, aggregate["output"]
            assert "worker 3" in aggregate["output"]
            continue


def test_rollback_restores_serial_policy_without_publication_change(tmp_path: Path) -> None:
    """T010: the inverse restores every accepted protected file byte-for-byte."""
    owned_paths = [Path(".github/workflows/test.yml"), *prepare_activation.POLICY_OWNER_PATHS]
    original = {path: (REPO_ROOT / path).read_bytes() for path in owned_paths}
    manifest = _prepare(tmp_path)
    disposable = tmp_path / "forward-rollback"
    disposable.mkdir()
    (disposable / ".github/workflows").mkdir(parents=True)
    target = disposable / ".github/workflows/test.yml"
    target.write_bytes(original[Path(".github/workflows/test.yml")])
    for path in prepare_activation.POLICY_OWNER_PATHS:
        destination = disposable / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(original[path])
    assert _apply_patch(disposable, manifest / "forward.patch").returncode == 0
    assert target.read_bytes() != original[Path(".github/workflows/test.yml")]
    for path in prepare_activation.POLICY_OWNER_PATHS:
        assert _apply_patch(
            disposable,
            manifest / "policy-forward" / path,
        ).returncode == 0, path
        assert (disposable / path).read_bytes() != original[path]
    assert _apply_patch(disposable, manifest / "rollback.patch").returncode == 0
    assert target.read_bytes() == original[Path(".github/workflows/test.yml")]
    for path in prepare_activation.POLICY_OWNER_PATHS:
        assert _apply_patch(
            disposable,
            manifest / "policy-rollback" / path,
        ).returncode == 0, path
        assert (disposable / path).read_bytes() == original[path]

    assert not (disposable / ".github/workflows/regression.yml").exists()
    assert not (disposable / ".github/workflows/release.yml").exists()


def test_rendered_pipeline_uses_separate_artifact_roots(
    tmp_path: Path,
    activation_repo: types.SimpleNamespace,
) -> None:
    """The literal collect/worker/aggregate steps survive artifact transfer."""
    collection = _rendered_collection(tmp_path, activation_repo, "pull_request")
    envelope = set(collection["selection"]["selected_families"])
    assert collection["event"]["event_name"] == "pull_request"
    assert collection["plan"]["workers"] == 4

    collector_root = tmp_path / "collector"
    shutil.copytree(Path(activation_repo.fixtures["tested_root"]) / ".activation", collector_root)
    work_root = tmp_path / "aggregate"
    (work_root / ".activation" / "collection").mkdir(parents=True)
    for name in ("activation-binding.json", "inventory.json", "plan.json", "selection.json"):
        shutil.copyfile(
            collector_root / "collection" / name,
            work_root / ".activation" / "collection" / name,
        )
    for index in range(4):
        worker_root = tmp_path / f"worker-{index}"
        _run_worker(
            work_root,
            activation_repo,
            index,
            plan_root=work_root / ".activation" / "collection",
            output=Path(activation_repo.fixtures["tested_root"]) / ".activation" / f"worker-{index}",
        )
        shutil.copytree(
            Path(activation_repo.fixtures["tested_root"]) / ".activation" / f"worker-{index}",
            work_root / ".activation" / f"worker-{index}",
        )
    process = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.ci_evidence.prepare_activation",
            "aggregate",
            "--plan",
            str(work_root / ".activation/collection/plan.json"),
            "--workers",
            "4",
            "--repo",
            str(activation_repo.fixtures["tested_root"]),
            "--work-root",
            str(work_root / ".activation"),
            "--output",
            str(work_root / "aggregate.json"),
        ],
        cwd=activation_repo.fixtures["tested_root"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert process.returncode == 0, process.stdout + process.stderr
    report = prepare_activation._read_json(work_root / "aggregate.json", "aggregate")
    assert report["verdict"] == "PASS"
    assert len(collection["plan"]["partitions"]) == 4
    assert len(report["worker_records"]) == 4
    assert collection["selection"]["identity_verified"] is True
    assert envelope == {
        "219-full-corpus-members",
        "089-real-corpus",
        "102-real-corpus",
        "133-real-corpus-parity",
    }
    merge_collection = _rendered_collection(tmp_path, activation_repo, "merge_group")
    assert merge_collection["event"]["event_name"] == "merge_group"
    assert merge_collection["selection"]["identity_verified"] is True
    assert merge_collection["selection"]["selected_families"] == collection["selection"]["selected_families"]
    assert merge_collection["plan"]["workers"] == 4


def test_native_event_identity_and_runtime_skip_fail_closed(
        tmp_path: Path,
        activation_repo: types.SimpleNamespace,
):
    """Native pairs validate and undeclared runtime skips cannot pass."""
    fixtures = activation_repo.fixtures
    root = Path(fixtures["tested_root"])
    event = tmp_path / "native-event.json"
    event.write_text(
        json.dumps(
            {
                "merge_group": {
                    "base_sha": fixtures["base"],
                    "head_sha": fixtures["tested_sha"],
                }
            }
        ),
        encoding="utf-8",
    )
    base, head = prepare_activation._event_identity(
        types.SimpleNamespace(
            event_file=event,
            event_name="merge_group",
        )
    )
    assert (base, head) == (fixtures["base"], fixtures["tested_sha"])

    documents = _select(tmp_path, root, fixtures, event_name="merge_group")
    undeclared = root / "tests" / "test_undeclared_runtime_skip.py"
    undeclared.write_text(
        "import pytest\n\n\ndef test_undeclared_runtime_skip():\n"
        "    pytest.skip('runtime fixture skip')\n",
        encoding="utf-8",
    )
    _git(root, "add", str(undeclared))
    _git(root, "-c", "user.name=Controls", "-c", "user.email=controls@example.invalid", "commit", "-qm", "undeclared skip")
    undeclared_sha = _git(root, "rev-parse", "HEAD")
    inventory = test_lanes.inventory(
        root,
        tmp_path / "undeclared-inventory.json",
    )
    assert undeclared_sha in inventory["candidate"]["commit"]
    assert any(node["nodeid"] == "tests/test_undeclared_runtime_skip.py::test_undeclared_runtime_skip" for node in inventory["nodes"])
    undeclared_source = tmp_path / "undeclared-source"
    _git(root, "worktree", "add", "--detach", str(undeclared_source), undeclared_sha)
    plan_document = _select(
        tmp_path,
        root,
        fixtures | {"tested_sha": undeclared_sha},
        event_name="merge_group",
        selection_repository=undeclared_source,
        selection_head=undeclared_sha,
    )
    assert plan_document["selection"]["candidate"]["commit"] == undeclared_sha
    plan = prepare_activation._plan(
        types.SimpleNamespace(
            repo=root,
            selection=tmp_path / "selection-merge_group.json",
            checkout_sha=undeclared_sha,
            source_repo=str(root),
            source_head=undeclared_sha,
            event_sha=undeclared_sha,
            event_name="merge_group",
            event_file=plan_document["event_path"],
            workflow="test",
            run_id="undeclared-skip",
            run_attempt=1,
            output=tmp_path / "undeclared-plan",
        )
    )
    for worker_index in range(4):
        _run_worker(
            tmp_path,
            activation_repo,
            worker_index,
            plan_root=tmp_path / "undeclared-plan",
            run_id="undeclared-skip",
            checkout_sha=undeclared_sha,
            source_head=undeclared_sha,
            event_sha=undeclared_sha,
        )
    active_work_root = Path(fixtures["tested_root"]) / ".activation"
    undeclared_aggregate = _run_aggregate(
            activation_repo,
            work_root=active_work_root,
            plan_root=tmp_path / "undeclared-plan",
        )
    assert undeclared_aggregate["returncode"] != 0
    assert "tests/test_undeclared_runtime_skip.py::test_undeclared_runtime_skip" in (
        undeclared_aggregate["output"]
    )
    assert "runtime fixture skip" in undeclared_aggregate["output"]
    template = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))
    preflight = next(
        step for step in template["jobs"]["test"]["steps"] if step.get("id") == "preflight"
    )
    for state in ("skipped", "cancelled", "missing", "failure"):
        rendered = preflight["run"]
        for index, dependency in enumerate(("collect", "worker")):
            rendered = rendered.replace(
                f"${{{{ needs.{dependency}.result }}}}", state if index == 1 or state != "success" else "success"
            )
        process = subprocess.run(
            rendered,
            shell=True,
            executable="/bin/bash",
            capture_output=True,
            text=True,
            check=False,
        )
        assert process.returncode != 0, state
        assert f"required dependency was {state}" in process.stdout + process.stderr

    missing_worker = tmp_path / "missing-worker"
    shutil.copytree(active_work_root, missing_worker)
    shutil.rmtree(missing_worker / "worker-3")
    missing = _run_aggregate(
        activation_repo,
        work_root=missing_worker,
        plan_root=tmp_path / "undeclared-plan",
    )
    assert "worker 3 result is missing" in missing["output"]
    assert missing["returncode"] != 0

    missing_plan_work = tmp_path / "missing-plan"
    shutil.copytree(active_work_root, missing_plan_work)
    shutil.copytree(tmp_path / "undeclared-plan", missing_plan_work / "collection")
    (missing_plan_work / "collection/plan.json").unlink()
    missing_plan = _run_aggregate(
        activation_repo,
        work_root=missing_plan_work,
        plan_root=missing_plan_work / "collection",
    )
    assert missing_plan["returncode"] != 0

    failed_work = tmp_path / "failed-worker"
    shutil.copytree(active_work_root, failed_work)
    shutil.copytree(tmp_path / "undeclared-plan", failed_work / "collection")
    failed_result = failed_work / "worker-1/result.json"
    failed_report = prepare_activation._read_json(failed_result, "failed result")
    failed_report["trusted_job_conclusion"] = "failure"
    prepare_activation._write_json(failed_result, failed_report)
    failed = _run_aggregate(
        activation_repo,
        work_root=failed_work,
        plan_root=failed_work / "collection",
    )
    assert failed["returncode"] != 0
    assert "worker 1" in failed["output"]


def test_policy_owners_accept_only_the_reviewed_stage(tmp_path: Path) -> None:
    """All four accepted owners preserve their baseline and govern active stage."""
    review = _prepare(tmp_path)
    workflow = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))
    disposable = tmp_path / "policy-module"
    disposable.mkdir()
    shutil.copyfile(TEMPLATE, disposable / ".github-copy.yml")
    (disposable / "docs/ci").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(TEMPLATE, disposable / "docs/ci/activation-template.yml")
    for path in prepare_activation.POLICY_OWNER_PATHS:
        source = REPO_ROOT / path
        destination = disposable / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(source.read_bytes())
        assert _apply_patch(
            disposable,
            review / "policy-forward" / path,
        ).returncode == 0, path
        namespace = runpy.run_path(str(disposable / path))
        function_name = prepare_activation.POLICY_OWNERS[path][0].replace("def ", "", 1).split("(")[0]
        function = namespace[function_name]
        if path.name == "test_220_shadow_workflow.py":
            function(workflow)
            namespace["_shadow_policy"](workflow)
        elif path.name == "test_229_planning_only_ci.py":
            function(tmp_path)
        else:
            function(workflow)
        mutated = deepcopy(yaml.safe_load(TEMPLATE.read_text(encoding="utf-8")))
        mutated["jobs"]["foreign"] = {}
        with pytest.raises(AssertionError):
            namespace["_activation_policy"](mutated)


def _run_template_command(
    command: str,
    root: Path,
    *,
    event_file: Path | None = None,
    event_name: str | None = None,
    sha: str | None = None,
    run_id: str = "run-1",
    attempt: int = 1,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    values = {
        "github.event_name": event_name,
        "github.event_path": str(event_file) if event_file else "",
        "github.sha": sha,
        "steps.checkout.outputs.commit": sha,
        "github.run_id": run_id,
        "github.run_attempt": str(attempt),
        "github.workspace": str(root),
    }
    rendered = command
    for key, value in values.items():
        rendered = rendered.replace(f"${{{{ {key} }}}}", str(value))
    if env:
        rendered_env = {}
        for name, expression in env.items():
            rendered_name = expression
            for key, value in values.items():
                rendered_name = rendered_name.replace(f"${{{{ {key} }}}}", str(value))
            rendered_env[name] = rendered_name
    else:
        rendered_env = {}
    environment = os.environ | {"UV_NO_SYNC": "1"} | rendered_env
    return subprocess.run(
        rendered,
        cwd=root,
        shell=True,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def _rendered_collection(
    tmp_path: Path,
    activation_repo: types.SimpleNamespace,
    event_name: str = "pull_request",
) -> dict[str, Any]:
    fixtures = activation_repo.fixtures
    root = Path(fixtures["tested_root"])
    shutil.rmtree(root / ".activation", ignore_errors=True)
    (root / ".activation").mkdir()
    event = tmp_path / f"rendered-event-{event_name}.json"
    event_identity = (
        {"pull_request": {"base": {"sha": fixtures["base"]}, "head": {"sha": fixtures["head"]}}}
        if event_name == "pull_request"
        else {"merge_group": {"base_sha": fixtures["base"], "head_sha": fixtures["head"]}}
    )
    _, policy = test_lanes.load_policy(root)
    event.write_text(json.dumps(event_identity | {"policy_digest": policy}), encoding="utf-8")
    steps = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))["jobs"]["collect"]["steps"]
    for step_id in ("event", "select", "plan"):
        process = _run_template_command(
            next(step for step in steps if step.get("id") == step_id)["run"],
            root,
            event_file=event,
            event_name=event_name,
            sha=fixtures["tested_sha"],
            env=next(step for step in steps if step.get("id") == step_id).get("env"),
        )
        assert process.returncode == 0, f"{step_id}: {process.stdout}\n{process.stderr}"
    return {
        "event": prepare_activation._read_json(root / ".activation/event.json", "event"),
        "selection": prepare_activation._read_json(root / ".activation/selection.json", "selection"),
        "plan": prepare_activation._read_json(root / ".activation/collection/plan.json", "plan"),
        "binding": prepare_activation._read_json(root / ".activation/collection/activation-binding.json", "binding"),
    }
