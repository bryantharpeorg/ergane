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
POLICY_DOCUMENT = REPO_ROOT / "docs/ci/activation-policy.md"
CORRECTNESS_SCHEMA = "ergane.ci-evidence.activation-proposal/1"
GROUPS_SCHEMA = "ergane.ci-evidence.partition-groups/1"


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


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _arguments(command: str, values: dict[str, object]) -> list[str]:
    return [command, *(part for flag, value in values.items() for part in (flag, str(value)))]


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
    review: Path,
    activation_repo: types.SimpleNamespace,
    *,
    remove: str | None = None,
) -> dict[str, Any]:
    arguments = _arguments("aggregate", {
        "--plan": review / "plan/plan.json",
        "--workers": 4,
        "--repo": activation_repo.fixtures["tested_root"],
        "--work-root": review,
        "--output": review / "aggregate.json",
    })
    process = subprocess.run(
        [sys.executable, "-m", "scripts.ci_evidence.prepare_activation", *arguments],
        cwd=activation_repo.fixtures["tested_root"],
        # The fixture's actual repo root is the current working directory.
        capture_output=True,
        text=True,
        check=False,
    )
    if remove == "aggregate":
        (review / "aggregate.json").unlink(missing_ok=True)
    return {
        "returncode": process.returncode,
        "output": process.stdout + process.stderr,
    }


def _rendered_command(
    command: str,
    *,
    root: Path,
    event_name: str,
    event_file: Path,
    sha: str,
    render_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    rendered = command.replace("${{ github.event_name }}", event_name)
    rendered = rendered.replace("${{ github.event_path }}", str(event_file))
    rendered = rendered.replace("${{ steps.checkout.outputs.commit }}", sha)
    rendered = rendered.replace("${{ github.workspace }}", str(root))
    rendered = rendered.replace("${{ github.repository }}", str(root))
    rendered = rendered.replace("${{ github.run_id }}", "run-1")
    rendered = rendered.replace("${{ github.run_attempt }}", "1")
    environment = dict(os.environ)
    environment.update({
        "GITHUB_RUN_ID": "run-1",
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_OUTPUT": str(root / "github-output.txt"),
        "GITHUB_ENV": str(root / "github-env.txt"),
    })
    if render_env:
        environment.update(
            {
                key: value
                .replace("${{ github.workspace }}", str(root))
                .replace("${{ steps.checkout.outputs.commit }}", sha)
                .replace("${{ github.event.after }}", sha)
                .replace("${{ runner.name || runner.os }}", "local")
                for key, value in render_env.items()
            }
        )
    return subprocess.run(
        rendered,
        cwd=root,
        shell=True,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def test_push_route_records_serial_producer(
    tmp_path: Path, activation_repo: types.SimpleNamespace
) -> None:
    head = activation_repo.fixtures["head"]
    event_file = tmp_path / "push-event.json"
    event_file.write_text(json.dumps({"after": head}), encoding="utf-8")
    steps = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))["jobs"]["test"]["steps"]
    serial = next(step for step in steps if step.get("id") == "serial")
    process = _rendered_command(
        serial["run"],
        root=activation_repo.fixtures["tested_root"],
        event_name="push",
        event_file=event_file,
        sha=head,
        render_env=serial["env"],
    )
    assert process.returncode == 0, process.stdout + process.stderr
    packet = prepare_activation._read_json(
        activation_repo.fixtures["tested_root"] / ".activation/serial/packet.json",
        "push serial packet",
    )
    assert packet["identity"]["checkout_sha"] == head
    assert packet["terminal"]["state"] == "complete"
    upload = next(step for step in steps if step.get("id") == "upload-serial")
    assert upload["if"] == "always() && github.event_name == 'push'"
    assert upload["with"]["path"] == ".activation/serial"
    assert upload["with"]["if-no-files-found"] == "error"


@pytest.fixture()
def activation_repo(tmp_path: Path) -> types.SimpleNamespace:
    root = tmp_path / "activation-repository"
    root.mkdir()
    (root / ".gitignore").write_text(".venv/\n__pycache__/\n", encoding="utf-8")
    for relative in ("tests",):
        (root / relative).mkdir(parents=True)
    shutil.copytree(
        REPO_ROOT / "scripts/ci_evidence",
        root / "scripts/ci_evidence",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    policy = _prepare_policy(root / "scripts/ci_evidence/test-lanes.json")
    markers = "\n".join(
        f'  "{name}: fixture marker",'
        for name in policy["lane_markers"] + policy["live_markers"]
    )
    _write(
        root / "pyproject.toml",
        '[project]\nname = "activation-fixture"\nversion = "0.0.0"\n'
        'requires-python = ">=3.11"\ndependencies = ["pytest>=9.1.1"]\n\n'
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\naddopts = ""\n'
        f"markers = [\n{markers}\n]\n",
    )
    for index in range(4):
        validator_markers = "" if index == 2 else "@pytest.mark.extended_regression\n@pytest.mark.validator_corpus\n"
        _write(root / "tests" / f"test_validator_{index}.py", f"import pytest\n{validator_markers}def test_validator_member_{index}(): assert True\n")
        _write(root / "tests" / f"test_container_{index}.py", f"import pytest\n@pytest.mark.extended_regression\n@pytest.mark.container_image\ndef test_container_member_{index}(): assert True\n")
        _write(root / "tests" / f"test_profile_{index}.py", f"import pytest\ndef test_profile_member_{index}(): assert True\n")
    _write(root / "tests" / "test_profile_1.py", "import pytest\n@pytest.mark.extended_regression\ndef test_profile_member_1(): assert True\n")
    _write(root / "tests" / "test_219_validator_parity.py", "import pytest\n@pytest.mark.extended_regression\n@pytest.mark.validator_corpus\n@pytest.mark.parametrize('value', [1])\ndef test_full_corpus_member(value): assert True\n")
    _write(root / "tests" / "test_routine.py", "def test_existing_routine(): assert True\n")
    _write(root / "tests" / "test_live.py", "import pytest\n@pytest.mark.live_merge\ndef test_live_merge():\n    pytest.skip('live-merge smoke needs declared sample repo and gh authentication')\n")
    subprocess.run(["uv", "lock"], cwd=root, check=True, capture_output=True, text=True)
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
    head = _git_commit(root, "candidate")
    _git(root, "switch", "-C", "tested", base)
    _git(root, "merge", head, "--no-ff", "--no-edit", "-m", "tested checkout")
    tested = _git(root, "rev-parse", "HEAD")
    source = tmp_path / "event-source"
    _git(root, "worktree", "add", str(source), head)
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
    **event_changes: object,
) -> dict[str, Any]:
    selection_repository = (
        Path(fixtures["source"]) if event_name == "pull_request" else Path(fixtures["tested_root"])
    )
    head = fixtures["head"] if event_name == "pull_request" else fixtures["tested_sha"]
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


def _plan_for(
    review: Path,
    repo: Path,
    fixtures: dict[str, str],
    documents: dict[str, Any],
    event_name: str,
) -> dict[str, Any]:
    native = event_name == "merge_group"
    head = fixtures["tested_sha"] if native else fixtures["head"]
    source = str(repo) if native else str(fixtures["source"])
    selection = review / f"{event_name}-selection.json"
    _write(selection, json.dumps(documents["selection"]))
    return prepare_activation._plan(
        types.SimpleNamespace(
            repo=repo,
            selection=selection,
            checkout_sha=fixtures["tested_sha"],
            source_repo=source,
            source_head=head,
            event_sha=head,
            event_name=event_name,
            event_file=documents["event_path"],
            workflow="test",
            run_id="run-1",
            run_attempt=1,
            output=review / f"{event_name}-plan",
        )
    )


def test_event_command_accepts_real_tuple_identity(
    tmp_path: Path, activation_repo: types.SimpleNamespace
) -> None:
    fixtures = activation_repo.fixtures
    for event_name, repository, head in (
        ("pull_request", fixtures["source"], fixtures["head"]),
        ("merge_group", fixtures["tested_root"], fixtures["tested_sha"]),
    ):
        event_file = tmp_path / f"real-{event_name}.json"
        payload = (
            {"pull_request": {"base": {"sha": fixtures["base"]}, "head": {"sha": head}}}
            if event_name == "pull_request"
            else {"merge_group": {"base_sha": fixtures["base"], "head_sha": head}}
        )
        event_file.write_text(json.dumps(payload), encoding="utf-8")
        output = tmp_path / f"event-output-{event_name}.json"
        process = subprocess.run(
            [
                sys.executable,
                "-m",
                "scripts.ci_evidence.prepare_activation",
                "event",
                "--event-file",
                str(event_file),
                "--event-name",
                event_name,
                "--repo",
                str(repository),
                "--output",
                str(output),
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        assert process.returncode == 0, process.stdout + process.stderr
        report = prepare_activation._read_json(output, "event output")
        assert report["identity_available"] is True, report
        assert (report["base"], report["head"]) == (fixtures["base"], head)


def test_planning_route_failure_is_consumed_by_required_test(tmp_path: Path) -> None:
    planning = runpy.run_path(str(REPO_ROOT / "tests/test_229_planning_only_ci.py"))
    fixture = planning["_new_fixture"](tmp_path / "planning-fixture")
    fixture.source = planning["_planning_change"](fixture)
    planning["_merge_into_tested"](fixture)
    event_file = planning["_event_file"](
        tmp_path / "planning-event", "merge_group", fixture
    )
    report = tmp_path / "planning-pass.json"
    passing = types.SimpleNamespace(
        event_name="merge_group",
        event_file=event_file,
        repo_root=fixture.root,
        checked_out=fixture.tested,
        report=report,
    )
    assert prepare_activation._route(passing) == 0
    assert prepare_activation._read_json(report, "route report")["verdict"] == "pass"

    negative = planning["_new_fixture"](tmp_path / "planning-negative")
    planning["_apply_mutation"](negative, "planning-deletion")
    event_file = planning["_event_file"](
        tmp_path / "planning-negative-event", "merge_group", negative
    )
    report = tmp_path / "planning-fail.json"
    failing = types.SimpleNamespace(
        event_name="merge_group",
        event_file=event_file,
        repo_root=negative.root,
        checked_out=negative.tested,
        report=report,
    )
    assert prepare_activation._route(failing) == 2
    failed = prepare_activation._read_json(report, "route report")
    assert failed["route"] == "planning_checks"
    assert failed["verdict"] == "fail"

    test_job = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))["jobs"]["test"]
    preflight = next(
        step for step in test_job["steps"] if step.get("id") == "route-preflight"
    )
    for step_id in ("download-collection", "download-workers"):
        step = next(step for step in test_job["steps"] if step.get("id") == step_id)
        assert step["if"] == (
            "needs.route.outputs.route == 'active' && "
            "(github.event_name == 'pull_request' || github.event_name == 'merge_group')"
        )
    push_preflight = preflight["run"]
    push_preflight = push_preflight.replace("${{ github.event_name }}", "push")
    push_preflight = push_preflight.replace("${{ needs.route.result }}", "failure")
    push_process = subprocess.run(
        ["bash", "-c", push_preflight],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert push_process.returncode == 0, push_process.stdout + push_process.stderr
    rendered = preflight["run"]
    rendered = rendered.replace("${{ needs.route.result }}", "failure")
    rendered = rendered.replace("${{ needs.route.outputs.route }}", "planning_checks")
    process = subprocess.run(
        ["bash", "-c", rendered],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert process.returncode != 0, process.stdout + process.stderr


def test_unknown_identity_fallback_runs_one_real_child(
    tmp_path: Path, activation_repo: types.SimpleNamespace
) -> None:
    fixtures = activation_repo.fixtures
    root = Path(fixtures["tested_root"])
    event_file = tmp_path / "malformed-event.json"
    event_file.write_text("not json", encoding="utf-8")
    route_report = tmp_path / "unknown-route.json"
    assert prepare_activation._route(
        types.SimpleNamespace(
            event_name="pull_request",
            event_file=event_file,
            repo_root=root,
            checked_out=fixtures["tested_sha"],
            report=route_report,
        )
    ) == 0
    route = prepare_activation._read_json(route_report, "route report")
    assert route["route"] == "full_pytest"
    assert route["identity_available"] is False

    steps = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))["jobs"]["test"]["steps"]
    serial = next(step for step in steps if step.get("id") == "serial")
    fallback = next(step for step in steps if step.get("id") == "fallback")
    assert serial["if"] == "github.event_name == 'push'"
    assert fallback["if"] == (
        "github.event_name != 'push' && needs.route.outputs.route == 'full_pytest'"
    )
    report_root = root / ".activation" / "route"
    report_root.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(route_report, report_root / "planning-only-route.json")
    process = subprocess.run(
        ["bash", "-c", fallback["run"]],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert process.returncode == 0, process.stdout + process.stderr
    fallback = root / ".activation" / "fallback"
    report = prepare_activation._read_json(fallback / "report.json", "fallback report")
    assert report["exit_code"] == 0
    assert report["identity_available"] is False
    assert report["source_head"] is None
    assert report["event_sha"] is None
    output = (fallback / "output.txt").read_text()
    assert "passed" in output


def test_inert_patch_binds_exact_envelopes_and_push_routes(
    tmp_path: Path, activation_repo: types.SimpleNamespace
) -> Path:
    review = _prepare(tmp_path)
    disposable = tmp_path / "disposable"
    disposable.mkdir()
    (disposable / ".github" / "workflows").mkdir(parents=True)
    (disposable / ".github" / "workflows" / "test.yml").write_bytes(WORKFLOW.read_bytes())
    applied = _apply_patch(disposable, review / "forward.patch")
    assert applied.returncode == 0, applied.stdout + applied.stderr
    template = yaml.safe_load((disposable / ".github/workflows/test.yml").read_text(encoding="utf-8"))
    assert list(template["jobs"]) == ["route", "test", "collect", "worker"]
    assert template["jobs"]["route"]["outputs"] == {
        "route": "${{ steps.route.outputs.route }}",
        "base": "${{ steps.source-head.outputs.base }}",
        "head": "${{ steps.source-head.outputs.head }}",
    }
    route_command = next(
        step for step in template["jobs"]["route"]["steps"] if step.get("id") == "route"
    )["run"]
    assert "prepare_activation route" in route_command
    assert "planning_only.py" not in route_command
    assert template["jobs"]["collect"]["if"] == (
        "always() && needs.route.outputs.route == 'active' "
        "&& (github.event_name == 'pull_request' || github.event_name == 'merge_group')"
    )
    assert template["jobs"]["collect"]["steps"][0]["with"]["ref"] == "${{ github.sha }}"
    checkout_refs = {
        "source-checkout": "${{ github.event.pull_request.head.sha }}",
        "source-checkout-merge-group": "${{ github.event.merge_group.head_sha }}",
    }
    for step_id, expected_ref in checkout_refs.items():
        step = next(step for step in template["jobs"]["collect"]["steps"] if step.get("id") == step_id)
        assert step["with"]["ref"] == expected_ref
    assert template["jobs"]["worker"]["strategy"]["matrix"]["partition"] == [0, 1, 2, 3]
    assert template["jobs"]["worker"]["strategy"]["max-parallel"] == 4
    assert "concurrency" not in template
    assert WORKFLOW.read_bytes() == (REPO_ROOT / ".github/workflows/test.yml").read_bytes()
    assert POLICY.read_bytes() == (REPO_ROOT / "scripts/ci_evidence/test-lanes.json").read_bytes()

    fixtures = activation_repo.fixtures
    documents = _select(tmp_path, activation_repo.root, fixtures)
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

    ambiguous_event = tmp_path / "ambiguous-event.json"
    ambiguous_event.write_text("not json", encoding="utf-8")
    ambiguous_selection = test_lanes.select(
        Path(fixtures["source"]),
        ambiguous_event,
        fixtures["base"],
        fixtures["head"],
        tmp_path / "ambiguous-selection.json",
    )
    assert ambiguous_selection["identity_verified"] is False
    assert ambiguous_selection["run_routine"] is True
    assert ambiguous_selection["run_all_extended"] is True
    assert prepare_activation.validate_envelope(
        documents["inventory"], ambiguous_selection
    ) == sorted(all_ids)
    assert prepare_activation._partition_arguments(ambiguous_selection) == ("-q",)

    filtered_inventory = deepcopy(documents["inventory"])
    filtered_inventory["nodes"] = filtered_inventory["nodes"][: len(envelope)]
    with pytest.raises(prepare_activation.ActivationError, match="post-filtered"):
        prepare_activation.validate_envelope(filtered_inventory, documents["selection"])
    foreign_inventory = deepcopy(documents["inventory"])
    foreign_inventory["schema"] = "foreign"
    with pytest.raises(prepare_activation.ActivationError, match="foreign"):
        prepare_activation.validate_envelope(foreign_inventory, documents["selection"])

    merge_documents = _select(
        tmp_path, activation_repo.root, fixtures, event_name="merge_group"
    )
    merge_envelope = prepare_activation.validate_envelope(
        merge_documents["inventory"],
        merge_documents["selection"],
        event_name="merge_group",
    )
    assert merge_envelope == envelope
    assert merge_documents["selection"]["candidate"]["commit"] == fixtures["tested_sha"]
    assert merge_documents["selection"]["identity_verified"] is True
    merge_plan = _plan_for(
        review, activation_repo.root, fixtures, merge_documents, "merge_group"
    )
    assert set(
        nodeid
        for entry in merge_plan["partitions"]
        for nodeid in entry["nodeids"]
    ) == set(envelope)

    _plan_for(review, activation_repo.root, fixtures, documents, "pull_request")
    stored_plan = prepare_activation._read_json(
        review / "pull_request-plan/plan.json", "plan"
    )
    assert stored_plan["workers"] == 4
    assigned = {
        nodeid
        for entry in stored_plan["partitions"]
        for nodeid in entry["nodeids"]
    }
    binding = prepare_activation._read_json(
        review / "pull_request-plan/activation-binding.json", "binding"
    )
    assert assigned == set(envelope)
    assert binding["deselected_sha256"] == prepare_activation.partition._sha256(retained)


def test_activation_is_authority_bound_and_serial_route_remains(tmp_path: Path) -> None:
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
    assert serial["run"].endswith("-- -q")
    assert "record_serial.py" in serial["run"]
    assert serial["if"] == "github.event_name == 'push'"
    assert aggregate["run"] == (
        "uv run python -m scripts.ci_evidence.prepare_activation aggregate "
        "--plan .activation/collection/plan.json --workers 4 --repo . "
        "--work-root .activation --output .activation/aggregate.json"
    )
    assert aggregate["if"] == (
        "github.event_name != 'push' && needs.route.outputs.route == 'active'"
    )


def _run_worker(
    review: Path,
    activation_repo: types.SimpleNamespace,
    index: int,
    *,
    remove: str | None = None,
) -> dict[str, Any]:
    fixtures = activation_repo.fixtures
    output = review / f"worker-{index}"
    arguments = _arguments("worker", {
        "--plan": review / "plan/plan.json",
        "--partition-index": index,
        "--repo": fixtures["tested_root"],
        "--checkout-sha": fixtures["tested_sha"],
        "--source-head": fixtures["head"],
        "--event-sha": fixtures["head"],
        "--workflow": "test",
        "--run-id": "run-1",
        "--run-attempt": 1,
        "--job-id": f"worker-{index}",
        "--runner": "fixture-runner",
        "--timeout-seconds": 30,
        "--output": output,
    })
    process = subprocess.run(
        [sys.executable, "-m", "scripts.ci_evidence.prepare_activation", *arguments],
        env=os.environ
        | {
            "GITHUB_RUN_ID": "run-1",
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
    fixtures = activation_repo.fixtures
    review = _prepare(tmp_path)
    documents = _select(tmp_path, activation_repo.root, fixtures)
    _plan_for(review, activation_repo.root, fixtures, documents, "pull_request")
    shutil.copytree(
        review / "pull_request-plan",
        review / "plan",
    )
    for artifact in ("activation-binding.json", "inventory.json", "plan.json", "selection.json"):
        shutil.copyfile(review / "plan" / artifact, review / artifact)
    results = [_run_worker(review, activation_repo, index) for index in range(4)]
    aggregate = _run_aggregate(review, activation_repo)
    assert aggregate["returncode"] == 0, aggregate["output"]
    report = prepare_activation._read_json(review / "aggregate.json", "aggregate")
    assert report["verdict"] == "PASS"
    assert len(report["worker_records"]) == 4
    assert set(report["selected_nodeids"]) == set(
        prepare_activation.validate_envelope(documents["inventory"], documents["selection"])
    )
    assert all(result["process"]["observed_exit_code"] == 0 for result in results)
    assert all(result["terminal_state"] == "complete" for result in results)
    (review / "aggregate.json").unlink()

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

    for remove in (None, "record", "result", "lane-results.json"):
        mutable = tmp_path / f"negative-{remove or 'complete'}"
        shutil.copytree(review, mutable)
        if remove:
            target = mutable / "worker-3" / remove
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()
        aggregate = _run_aggregate(
            mutable,
            activation_repo,
        )
        if remove:
            assert aggregate["returncode"] != 0, aggregate["output"]
            assert "worker 3" in aggregate["output"]


def test_rollback_restores_serial_policy_without_publication_change(tmp_path: Path) -> None:
    owned_paths = [WORKFLOW, *map(REPO_ROOT.joinpath, prepare_activation.POLICY_OWNER_PATHS)]
    original = {path: path.read_bytes() for path in owned_paths}
    policy = POLICY.read_bytes()
    manifest = _prepare(tmp_path)
    disposable = tmp_path / "forward-rollback"
    disposable.mkdir()
    (disposable / ".github/workflows").mkdir(parents=True)
    target = disposable / ".github/workflows/test.yml"
    target.write_bytes(original[WORKFLOW])
    assert _apply_patch(disposable, manifest / "forward.patch").returncode == 0
    assert target.read_bytes() != original
    assert _apply_patch(disposable, manifest / "rollback.patch").returncode == 0
    assert target.read_bytes() == original[WORKFLOW]
    for path in prepare_activation.POLICY_OWNER_PATHS:
        destination = disposable / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(original[REPO_ROOT / path])
        assert _apply_patch(
            disposable,
            manifest / "policy-forward" / path,
        ).returncode == 0, path
        assert destination.read_bytes() != original[REPO_ROOT / path]
        assert _apply_patch(
            disposable,
            manifest / "policy-rollback" / path,
        ).returncode == 0, path
        assert destination.read_bytes() == original[REPO_ROOT / path]

    assert not (disposable / ".github/workflows/regression.yml").exists()
    assert not (disposable / ".github/workflows/release.yml").exists()


def test_policy_owners_accept_only_reviewed_active_stage(tmp_path: Path) -> None:
    review = _prepare(tmp_path)
    workflow = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))
    disposable = tmp_path / "policy-owner"
    disposable.mkdir()
    disposable.joinpath(".github/workflows").mkdir(parents=True)
    disposable.joinpath("docs/ci").mkdir(parents=True)
    shutil.copyfile(TEMPLATE, disposable / ".github/workflows/test.yml")
    shutil.copyfile(TEMPLATE, disposable / "docs/ci/activation-template.yml")
    for path in prepare_activation.POLICY_OWNER_PATHS:
        destination = disposable / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((REPO_ROOT / path).read_bytes())
        applied = _apply_patch(disposable, review / "policy-forward" / path)
        assert applied.returncode == 0, path
        namespace = runpy.run_path(str(destination))
        if path.name == "test_185_required_ci_headroom.py":
            namespace["_protected_workflow_surface"](workflow)
        elif path.name == "test_229_planning_only_ci.py":
            namespace["test_required_sources_one_always_existent_route_command"](tmp_path)
        elif path.name == "test_220_shadow_workflow.py":
            namespace["_required_job"](workflow)
        else:
            namespace["_required_surface"](workflow)
        with pytest.raises(AssertionError):
            namespace["_activation_policy"]({"jobs": {}})
