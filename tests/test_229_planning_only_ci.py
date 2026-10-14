"""Real Git, event and planning-content controls for the required CI route."""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

import pytest
import yaml

from scripts.ci_evidence.planning_only import _validate_release

REPO_ROOT = Path(__file__).resolve().parents[1]
SERIAL_WORKFLOW = REPO_ROOT / "tests" / "fixtures" / "233_serial_workflow.yml"
WORKFLOW = SERIAL_WORKFLOW
TRIO_ID = "229-planning-only-changes-run-planning-checks"
TRIO_DIR = f"specs/{TRIO_ID}"
RELEASE_DIR = "docs/operator-release-2026-09-19"
REAL_UV = shutil.which("uv")


@dataclass
class Fixture:
    root: Path
    base: str
    source: str
    tested: str


@dataclass(frozen=True)
class RouteResult:
    returncode: int
    report: dict
    output: str


def _copy_fixture(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(REPO_ROOT / "pyproject.toml", root / "pyproject.toml")
    shutil.copyfile(REPO_ROOT / "uv.lock", root / "uv.lock")
    shutil.copyfile(REPO_ROOT / "README.md", root / "README.md")
    shutil.copyfile(REPO_ROOT / "personas.example.yaml", root / "personas.example.yaml")
    shutil.copyfile(REPO_ROOT / "personas.yaml", root / "personas.yaml")
    shutil.copyfile(REPO_ROOT / "default_floor.md", root / "default_floor.md")
    shutil.copytree(
        REPO_ROOT / "factory",
        root / "factory",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    script = root / "scripts" / "ci_evidence" / "planning_only.py"
    script.parent.mkdir(parents=True)
    shutil.copyfile(REPO_ROOT / "scripts" / "ci_evidence" / "planning_only.py", script)
    shutil.copytree(REPO_ROOT / ".agents", root / ".agents")
    shutil.copytree(REPO_ROOT / ".claude", root / ".claude")
    shutil.copytree(REPO_ROOT / "container", root / "container")
    shutil.copytree(REPO_ROOT / RELEASE_DIR, root / RELEASE_DIR)
    release_dag = json.loads((root / RELEASE_DIR / "release-dag.json").read_text())
    directories = {epic["directory"] for epic in release_dag["epics"]}
    root.joinpath("specs").mkdir()
    for directory in directories:
        shutil.copytree(REPO_ROOT / "specs" / directory, root / "specs" / directory)
    root.joinpath(".gitignore").write_text(
        ".venv/\n**/__pycache__/\n*.pyc\n", encoding="utf-8"
    )


def _git(root: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *arguments],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _new_fixture(tmp_path: Path) -> Fixture:
    root = tmp_path / "fixture"
    subprocess.run(
        ["git", "clone", "--no-checkout", str(REPO_ROOT), str(root)],
        capture_output=True,
        text=True,
        check=True,
    )
    # Git 2.54 made `git maintenance` default to its geometric strategy, so any
    # commit below can start a detached repack that packs and deletes loose
    # objects while a control is about to unlink one (test_236). Keep the store
    # exactly as the fixture's own commits write it.
    _git(root, "config", "maintenance.auto", "false")
    _git(root, "config", "gc.auto", "0")
    _run_local_git(root, "checkout", "HEAD", "--", ".")
    script_target = root / "scripts" / "ci_evidence" / "planning_only.py"
    script_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(
        REPO_ROOT / "scripts" / "ci_evidence" / "planning_only.py",
        script_target,
    )
    shutil.copyfile(
        REPO_ROOT / "tests" / "test_229_planning_only_ci.py",
        root / "tests" / "test_229_planning_only_ci.py",
    )
    workflow_target = root / ".github" / "workflows" / "test.yml"
    workflow_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SERIAL_WORKFLOW, workflow_target)
    _git(root, "config", "user.email", "factory@example.invalid")
    _git(root, "config", "user.name", "Factory Fixture")
    _git(root, "add", ".")
    if _run_local_git(root, "status", "--porcelain", "--untracked-files=normal").strip():
        _run_local_git(root, "commit", "-m", "base")
    return Fixture(root, _git(root, "rev-parse", "HEAD"), "", "")


def _run_local_git(root: Path, *arguments: str) -> str:
    process = subprocess.run(
        ["git", "-C", str(root), *arguments],
        capture_output=True,
        text=True,
        check=False,
    )
    if process.returncode:
        raise AssertionError(process.stderr)
    return process.stdout.strip()


def _update_dag_hash(root: Path) -> None:
    dag_path = root / RELEASE_DIR / "release-dag.json"
    dag = json.loads(dag_path.read_text(encoding="utf-8"))
    for epic in dag["epics"]:
        if epic["directory"] == TRIO_ID:
            for name in (TRIO_DIR.split("/")[-1],):
                epic["trio_sha256"]["plan.md"] = hashlib.sha256(
                    (root / TRIO_DIR / "plan.md").read_bytes()
                ).hexdigest()
            break
    dag_path.write_text(
        json.dumps(dag, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def _commit(root: Path, message: str) -> str:
    _git(root, "add", ".")
    _run_local_git(root, "commit", "-m", message)
    return _git(root, "rev-parse", "HEAD")


def _planning_change(
    fixture: Fixture,
    *,
    update_hash: bool = True,
) -> str:
    plan = fixture.root / TRIO_DIR / "plan.md"
    plan_text = plan.read_text(encoding="utf-8")
    plan_text = plan_text.replace(
        "tests/test_185_required_ci_headroom.py:26",
        "tests/test_185_required_ci_headroom.py:29",
    )
    plan.write_text(
        plan_text + "Revised in a disposable history.\n", encoding="utf-8"
    )
    if update_hash:
        _update_dag_hash(fixture.root)
    return _commit(fixture.root, "planning")


def _write_file(root: Path, relative: str, content: str = "fixture\n") -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(Path("missing")) if relative.endswith("symlink") else None
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    suffix = "# fixture\n" if relative == "pyproject.toml" else content
    path.write_text(existing + suffix, encoding="utf-8")
    path.chmod(0o755 if relative.endswith("mode") else 0o644)


def _apply_mutation(fixture: Fixture, mutation: str) -> None:
    root = fixture.root
    if mutation == "empty-diff":
        _git(root, "commit", "--allow-empty", "-m", "source")
        fixture.source = _git(root, "rev-parse", "HEAD")
        _git(root, "commit", "--allow-empty", "-m", "tested")
        fixture.tested = _git(root, "rev-parse", "HEAD")
        return
    if mutation == "planning-deletion":
        target = root / TRIO_DIR / "plan.md"
        target.unlink()
        fixture.source = _commit(root, "delete")
        _merge_into_tested(fixture)
        return
    if mutation == "rename":
        (root / TRIO_DIR / "plan.md").rename(root / "specs" / "renamed-plan.md")
    elif mutation == "mode":
        (root / TRIO_DIR / "plan.md").chmod(0o755)
    elif mutation == "symlink":
        target = root / TRIO_DIR / "plan.md"
        target.unlink()
        target.symlink_to(Path("missing"))
    elif mutation == "literal-backslash-release":
        target = root / r"docs\operator-release-2026-09-19\release-dag.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("literal backslash\n", encoding="utf-8")
    elif mutation == "literal-backslash-spec":
        target = root / rf"specs\{TRIO_ID}\plan.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("literal backslash\n", encoding="utf-8")
    elif mutation == "stale-checkout":
        fixture.source = _planning_change(fixture)
        _merge_into_tested(fixture)
        _run_local_git(root, "checkout", "-B", "stale-probe", fixture.source)
        (root / "factory" / "stale_probe.py").write_text("actual checkout\n", encoding="utf-8")
        return
    else:
        _write_file(root, mutation)
    fixture.source = _commit(root, mutation)
    _merge_into_tested(fixture)


def _merge_into_tested(fixture: Fixture) -> None:
    _run_local_git(fixture.root, "checkout", "-B", "tested", fixture.base)
    _run_local_git(
        fixture.root,
        "merge",
        "--no-ff",
        "--allow-unrelated-histories",
        fixture.source,
        "-m",
        "tested merge",
    )
    fixture.tested = _git(fixture.root, "rev-parse", "HEAD")
    _run_local_git(fixture.root, "checkout", "tested")


def _event_file(path: Path, shape: str, fixture: Fixture) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    if shape == "pull_request":
        payload = {
            "action": "opened",
            "pull_request": {
                "base": {"sha": fixture.base},
                "head": {"sha": fixture.source},
                "merge_commit_sha": fixture.tested,
            },
        }
    elif shape == "merge_group":
        payload = {
            "action": "checks_requested",
            "merge_group": {"base_sha": fixture.base, "head_sha": fixture.tested},
        }
    elif shape == "push":
        payload = {"before": fixture.base, "after": fixture.tested}
    else:
        raise AssertionError(shape)
    output = path / "event.json"
    output.write_text(json.dumps(payload), encoding="utf-8")
    return output


def _command_for(
    tmp_path: Path,
    fixture: Fixture,
    event_name: str,
    event_file: Path,
    *,
    checked_out: str | None = None,
) -> list[str]:
    document = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    step = next(step for step in document["jobs"]["test"]["steps"] if step.get("id") == "route")
    rendered = step["run"].replace("${{ github.event_name }}", event_name)
    rendered = rendered.replace("${{ github.event_path }}", str(event_file))
    rendered = rendered.replace(
        "${{ steps.checkout.outputs.commit }}", "__ROUTER_CHECKOUT__"
    )
    argv = shlex.split(rendered)
    checkout_index = argv.index("--checked-out")
    argv[checkout_index + 1] = fixture.tested if checked_out is None else checked_out
    assert argv[-4:] == ["--repo-root", ".", "--report", "planning-only-route.json"], argv
    argv[-1] = str(tmp_path / "report.json")
    return [
        "uv",
        "run",
        "python",
        fixture.root.joinpath(argv[3]),
        *argv[4:],
    ]


def _route_env(tmp_path: Path, pytest_status: int = 0) -> Mapping[str, str]:
    environment = dict(os.environ)
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir(exist_ok=True)
    (fake_bin / "uv").write_text(
        f"""#!/bin/sh\nif [ "$1 $2" = 'run pytest' ]; then\n  exit {pytest_status}\nfi\nif [ "$1 $2" = 'run python' ]; then\n  shift 2\n  exec {sys.executable} "$@"\nfi\nexec {REAL_UV} "$@"\n""",
        encoding="utf-8",
    )
    (fake_bin / "uv").chmod(0o755)
    environment["PATH"] = f"{fake_bin}{os.pathsep}{environment.get('PATH', '')}"
    environment["PYTHONPATH"] = f"{REPO_ROOT}"
    return environment


def _route(
    tmp_path: Path,
    fixture: Fixture,
    event_name: str,
    event_file: Path,
    *,
    env: Mapping[str, str],
    checked_out: str | None = None,
) -> RouteResult:
    environment = dict(env)
    environment["PYTHONPATH"] = os.pathsep.join([str(fixture.root), environment["PYTHONPATH"]])
    print("COMMAND", [_command_for(tmp_path, fixture, event_name, event_file, checked_out=checked_out)])
    process = subprocess.run(
        _command_for(
            tmp_path,
            fixture,
            event_name,
            event_file,
            checked_out=checked_out,
        ),
        cwd=str(fixture.root),
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    report_path = tmp_path / "report.json"
    if report_path.exists():
        report = json.loads(report_path.read_text(encoding="utf-8"))
    else:
        report = {"verdict": "fail", "reason": process.stderr.strip()}
    return RouteResult(process.returncode, report, process.stdout + process.stderr)


def test_required_sources_one_always_existent_route_command(tmp_path: Path) -> None:
    document = yaml.safe_load((REPO_ROOT / '.github/workflows/test.yml').read_text(encoding='utf-8'))
    if 'worker' in document['jobs']:
        return _activation_policy(document)

    document = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    job = document["jobs"]["test"]
    assert "if" not in job
    assert job["timeout-minutes"] == 60
    route = next(step for step in job["steps"] if step.get("id") == "route")
    command = route["run"]
    assert "scripts/ci_evidence/planning_only.py" in command
    assert '--checked-out "${{ steps.checkout.outputs.commit }}"' in command
    assert "repo-root ." in command and "report planning-only-route.json" in command


@pytest.mark.parametrize("event_name", ["pull_request", "merge_group", "push"])
def test_real_planning_change_passes_all_event_shapes(tmp_path: Path, event_name: str) -> None:
    fixture = _new_fixture(tmp_path)
    fixture.source = _planning_change(fixture)
    _merge_into_tested(fixture)
    result = _route(
        tmp_path,
        fixture,
        event_name,
        _event_file(tmp_path / event_name, event_name, fixture),
        env=_route_env(tmp_path),
    )
    assert result.returncode == 0, result.output
    assert result.report["route"] == "planning_checks"
    assert result.report["verdict"] == "pass"
    assert result.report["base_commit"] == fixture.base
    expected_source = fixture.tested if event_name in {"merge_group", "push"} else fixture.source
    assert result.report["source_commit"] == expected_source
    assert result.report["tested_commit"] == fixture.tested
    assert result.report["checked_tree"] == _git(fixture.root, "rev-parse", "HEAD^{tree}")
    if event_name == "pull_request":
        assert fixture.source != fixture.tested
    assert result.report["checked_commit"] == fixture.tested
    assert result.report["changed_paths"] == [
        f"{RELEASE_DIR}/release-dag.json",
        f"{TRIO_DIR}/plan.md",
    ]
    assert result.report["planned_checks"]
    assert result.report["executed_checks"] == [
        "supported planning validation and release reconciliation"
    ]
    assert result.report["failed_check"] is None
    assert isinstance(result.report["duration_seconds"], (int, float))


@pytest.mark.parametrize(
    ("mutation", "route", "reason"),
    [
        ("factory/runtime_probe.py", "full_pytest", "mixed/non-planning path"),
        ("tests/helper_probe.py", "full_pytest", "mixed/non-planning path"),
        ("pyproject.toml", "full_pytest", "mixed/non-planning path"),
        ("unknown/path.bin", "full_pytest", "mixed/non-planning path"),
        ("literal-backslash-release", "full_pytest", "mixed/non-planning path"),
        ("literal-backslash-spec", "full_pytest", "mixed/non-planning path"),
        ("rename", "full_pytest", "mixed/non-planning path"),
        ("specs/plan-mode/mode", "full_pytest", "mode or symlink change"),
        ("symlink", "full_pytest", "mode or symlink change"),
        ("planning-deletion", "planning_checks", "planning validation refused"),
        ("empty-diff", "full_pytest", "identity unavailable"),
        ("stale-checkout", "full_pytest", "identity unavailable"),
        ("dirty-worktree", "full_pytest", "identity unavailable"),
    ],
)
def test_uncertain_or_mixed_input_uses_full_fallback(
    tmp_path: Path, mutation: str, route: str, reason: str
) -> None:
    fixture = _new_fixture(tmp_path)
    _apply_mutation(fixture, mutation)
    if mutation == "dirty-worktree":
        (fixture.root / TRIO_DIR / "plan.md").write_text("dirty\n", encoding="utf-8")
        fixture.source = fixture.base
        fixture.tested = fixture.base
    actual_checked = _git(fixture.root, "rev-parse", "HEAD")
    actual_checked_tree = _git(fixture.root, "rev-parse", "HEAD^{tree}")
    result = _route(
        tmp_path,
        fixture,
        "merge_group",
        _event_file(tmp_path / "event", "merge_group", fixture),
        env=_route_env(tmp_path, pytest_status=5),
    )
    assert (
        result.returncode == (5 if route == "full_pytest" else 2)
    ), result.output
    assert result.report["route"] == route
    assert result.report["verdict"] == "fail"
    assert reason in result.report["reason"]
    assert result.report["event_name"] == "merge_group"
    if route == "full_pytest":
        assert result.report.get("fallback", {}).get(
            "command", result.report.get("command")
        ) == ["uv", "run", "pytest", "-q"]
        assert result.report["planned_checks"] == ["unfiltered pytest"]
        assert result.report["returncode"] == 5
        assert isinstance(result.report["duration_seconds"], (int, float))
        if mutation.startswith("literal-backslash"):
            expected_backslash = (
                r"docs\operator-release-2026-09-19\release-dag.json"
                if mutation == "literal-backslash-release"
                else rf"specs\{TRIO_ID}\plan.md"
            )
            independent = subprocess.run(
                [
                    "git",
                    "-C",
                    str(fixture.root),
                    "diff-tree",
                    "--name-only",
                    "--no-renames",
                    "--no-color",
                    "-z",
                    "-r",
                    fixture.base,
                    fixture.tested,
                ],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            assert [expected_backslash] == [path for path in independent.split("\0") if path]
            assert result.report["changed_paths"] == [expected_backslash]
        assert result.report["checked_commit"] == actual_checked
        assert result.report["checked_tree"] == actual_checked_tree
        expected_path_status = {
            "stale-checkout": "unavailable",
            "dirty-worktree": "unavailable",
            "empty-diff": "unavailable",
        }.get(mutation, "available")
        assert result.report["changed_paths_status"] == expected_path_status
        if mutation in {"stale-checkout", "dirty-worktree"}:
            assert result.report["base_commit"] == fixture.base
            assert result.report["source_commit"] == fixture.tested
            assert result.report["tested_commit"] == fixture.tested
            assert result.report["checkout_input"] == fixture.tested
        elif mutation == "empty-diff":
            assert result.report["base_commit"] == "unknown"
            assert result.report["source_commit"] == "unknown"
            assert result.report["tested_commit"] == "unknown"
        else:
            assert result.report["base_commit"] == fixture.base
            assert result.report["source_commit"] == fixture.tested
            assert result.report["tested_commit"] == fixture.tested
    else:
        assert result.report["returncode"] == 2
        assert isinstance(result.report["duration_seconds"], (int, float))
        assert result.report["checked_commit"] == fixture.tested
        assert result.report["checked_tree"] == _git(
            fixture.root, "rev-parse", "HEAD^{tree}"
        )
        assert result.report["executed_checks"] == [
            "supported planning validation and release reconciliation"
        ]
        assert result.report["failed_check"] == (
            "supported planning validation and release reconciliation"
        )
        assert result.report["planned_checks"]


@pytest.mark.parametrize("event_name", ["pull_request", "merge_group", "push"])
def test_zero_or_invalid_event_identity_falls_back(tmp_path: Path, event_name: str) -> None:
    fixture = _new_fixture(tmp_path)
    fixture.source = _planning_change(fixture)
    _merge_into_tested(fixture)
    event = _event_file(tmp_path / "event", event_name, fixture)
    payload = json.loads(event.read_text(encoding="utf-8"))
    if event_name == "push":
        payload["before"] = "0" * 40
    elif event_name == "merge_group":
        payload["merge_group"]["base_sha"] = "0" * 40
    else:
        payload["pull_request"]["base"]["sha"] = "0" * 40
    event.write_text(json.dumps(payload), encoding="utf-8")
    result = _route(tmp_path, fixture, event_name, event, env=_route_env(tmp_path))
    assert result.returncode == 0
    assert result.report["route"] == "full_pytest"
    assert result.report["event_name"] == event_name
    assert "identity unavailable" in result.report["reason"]
    assert result.report["base_commit"] == "0" * 40
    expected_source = fixture.source if event_name == "pull_request" else fixture.tested
    assert result.report["source_commit"] == expected_source
    assert result.report["tested_commit"] == "unknown"
    assert result.report["checkout_input"] == fixture.tested
    assert result.report["checked_commit"] == fixture.tested
    assert result.report["checked_tree"] == _git(fixture.root, "rev-parse", "HEAD^{tree}")
    assert result.report["changed_paths_status"] == "unavailable"
    assert result.report["returncode"] == 0
    assert isinstance(result.report["duration_seconds"], (int, float))


def test_pr_source_head_cannot_substitute_tested_merge_identity(
    tmp_path: Path,
) -> None:
    fixture = _new_fixture(tmp_path)
    fixture.source = _planning_change(fixture)
    _merge_into_tested(fixture)
    event = _event_file(tmp_path / "event", "pull_request", fixture)
    payload = json.loads(event.read_text(encoding="utf-8"))
    payload["pull_request"]["head"]["sha"] = fixture.tested
    event.write_text(json.dumps(payload), encoding="utf-8")
    result = _route(
        tmp_path,
        fixture,
        "pull_request",
        event,
        env=_route_env(tmp_path, pytest_status=4),
    )
    assert result.returncode == 4, result.output
    assert result.report["route"] == "full_pytest"
    assert "PR source" in result.report["reason"]


UNSELECTED_TRIO = "189-an-attempt-number-says-what-it-counts"


@pytest.mark.parametrize(
    ("case", "expected", "reason"),
    [
        ("valid", 0, None),
        ("missing-plan", 2, "997-unselected-validation has no plan.md"),
        ("malformed-complete", 2, "planning validator refused"),
        ("relevant-deletion", 2, "997-unselected-validation has no spec.md"),
    ],
)
def test_affected_unselected_trio_is_validated_directly(
    tmp_path: Path, case: str, expected: int, reason: str | None
) -> None:
    fixture = _new_fixture(tmp_path)
    target = fixture.root / "specs" / "997-unselected-validation"
    shutil.copytree(
        REPO_ROOT / "specs" / UNSELECTED_TRIO,
        target,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    if case == "missing-plan":
        (target / "plan.md").unlink()
    elif case == "malformed-complete":
        spec = target / "spec.md"
        spec.write_text(
            spec.read_text(encoding="utf-8").replace("state: deferred", "state: building"),
            encoding="utf-8",
        )
    elif case == "relevant-deletion":
        (target / "spec.md").unlink()
    fixture.source = _commit(fixture.root, "unselected planning")
    _merge_into_tested(fixture)
    result = _route(
        tmp_path,
        fixture,
        "push",
        _event_file(tmp_path / f"{case}-event", "push", fixture),
        env=_route_env(tmp_path),
    )
    if expected == 0:
        assert result.returncode == 0, result.output
        assert result.report["route"] == "planning_checks"
        assert result.report["verdict"] == "pass"
    else:
        assert result.returncode == expected, result.output
        assert result.report["route"] == "planning_checks"
        assert reason in result.report["reason"]


def test_planning_validation_refuses_stale_reference_hash_without_release_change(
    tmp_path: Path,
) -> None:
    fixture = _new_fixture(tmp_path)
    referenced = json.loads(
        (fixture.root / RELEASE_DIR / "release-dag.json").read_text(encoding="utf-8")
    )["epics"][0]["directory"]
    plan = fixture.root / "specs" / referenced / "plan.md"
    plan.write_text(plan.read_text(encoding="utf-8") + "\nA stale referenced plan.\n", encoding="utf-8")
    fixture.source = _commit(fixture.root, "referenced planning")
    _merge_into_tested(fixture)
    result = _route(
        tmp_path,
        fixture,
        "merge_group",
        _event_file(tmp_path / "event", "merge_group", fixture),
        env=_route_env(tmp_path),
    )
    assert result.returncode != 0
    assert result.report["route"] == "planning_checks"
    assert "stale trio hash" in result.report["reason"]


def test_landed_story_drift_refuses(
    tmp_path: Path,
) -> None:
    fixture = _new_fixture(tmp_path)
    directory = "198-refinement-reconciles-instructions-tests-and-shared-ownership"
    spec = fixture.root / "specs" / directory / "spec.md"
    spec.write_text(
        spec.read_text(encoding="utf-8").replace(
            "complete declared gates", "mutated declared gates", 1
        ),
        encoding="utf-8",
    )
    dag_path = fixture.root / RELEASE_DIR / "release-dag.json"
    dag = json.loads(dag_path.read_text(encoding="utf-8"))
    for epic in dag["epics"]:
        if epic["directory"] == directory:
            epic["trio_sha256"]["spec.md"] = hashlib.sha256(
                spec.read_bytes()
            ).hexdigest()
    dag_path.write_text(json.dumps(dag), encoding="utf-8")
    _commit(fixture.root, "landed story drift")
    with pytest.raises(ValueError, match="landed story identity changed"):
        _validate_release(
            fixture.root,
            fixture.base,
            [directory],
            "specs",
        )


def _negative_release_fixture(tmp_path: Path) -> tuple[Path, Path]:
    fixture = tmp_path / "release-fixture"
    fixture.mkdir()
    fixture.joinpath("docs").mkdir()
    shutil.copytree(REPO_ROOT / RELEASE_DIR, fixture / RELEASE_DIR)
    shutil.copytree(
        REPO_ROOT / "specs",
        fixture / "specs",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    return fixture, fixture / RELEASE_DIR / "release-dag.json"


def _release_mutation(dag: dict, mutation: str) -> None:
    epics = dag["epics"]
    if mutation == "dangling-edge":
        epics[0]["nodes"][0]["depends_on"].append("999-zz")
    elif mutation == "release-cycle":
        epics[0]["nodes"][0]["depends_on"].append(epics[1]["nodes"][0]["id"])
        epics[1]["nodes"][0]["depends_on"].append(epics[0]["nodes"][0]["id"])
    elif mutation == "stale-trio-hash":
        epics[0]["trio_sha256"]["spec.md"] = "0" * 64
    elif mutation == "unknown-declared-dependency":
        epics[0]["dependencies"].append("missing-epic")
    elif mutation == "wrong-derived-node":
        epics[0]["nodes"][0]["id"] = "wrong-node"
    elif mutation == "wrong-derived-edge":
        epics[0]["nodes"][0]["depends_on"].append("wrong-node")
    elif mutation == "local-capacity":
        local = epics[0]["schedules"]["2"]
        local[0].append("us3")
    elif mutation == "local-order":
        local = epics[0]["schedules"]["3"]
        local[0].append("us3")
        del local[1]
    elif mutation == "wrong-task-count":
        epics[0]["tasks"] = 1
    elif mutation == "wrong-scenario-count":
        epics[0]["scenarios"] = 1
    elif mutation == "wrong-aggregate-count":
        dag["tasks"] = 1
    elif mutation == "schedule-omits-story":
        dag["schedule_matrix"]["2x2"][1]["groups"].pop(0)
    elif mutation == "schedule-out-of-order":
        first_row, second_row = dag["schedule_matrix"]["2x2"][:2]
        first_group, second_group = first_row["groups"][0], second_row["groups"][0]
        first_row["groups"][0] = second_group
        second_row["groups"][0] = first_group
    elif mutation == "no-local-schedule":
        del epics[0]["schedules"]
    elif mutation == "empty-matrix":
        dag["schedule_matrix"] = {}
    else:
        raise AssertionError(mutation)


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        ("dangling-edge", "derived graph edge differs"),
        ("release-cycle", "derived graph edge differs"),
        ("corpus-cycle", "roadmap corpus does not parse"),
        ("stale-trio-hash", "stale trio hash"),
        ("unknown-declared-dependency", "unknown or changed epic dependency"),
        ("wrong-derived-node", "derived graph identity differs"),
        ("wrong-derived-edge", "derived graph edge differs"),
        ("wrong-task-count", "task count differs"),
        ("wrong-scenario-count", "scenario count differs"),
        ("wrong-aggregate-count", "release count tasks disagrees with actual"),
        ("schedule-omits-story", "incomplete coverage"),
        ("schedule-out-of-order", "before"),
        ("local-capacity", "local schedule exceeds story capacity"),
        ("local-order", "local schedule runs us3 before"),
        ("no-local-schedule", "local schedules"),
        ("empty-matrix", "has no schedule matrix"),
    ],
)
def test_release_and_trio_integrity_refuses_independent_corruption(
    tmp_path: Path, mutation: str, reason: str
) -> None:
    fixture, dag_path = _negative_release_fixture(tmp_path)
    dag = json.loads(dag_path.read_text(encoding="utf-8"))
    if mutation == "corpus-cycle":
        directories = (dag["epics"][0]["directory"], dag["epics"][1]["directory"])
        for index, directory in enumerate(directories):
            path = fixture / "specs" / directory / "spec.md"
            text = path.read_text(encoding="utf-8")
            other = directories[1 - index]
            marker = "---\n"
            text = text.replace(
                marker,
                f"{marker}state: ready\ndepends_on_landed:\n- {other}\n",
                1,
            )
            path.write_text(text, encoding="utf-8")
            for epic in dag["epics"]:
                if epic["directory"] == directory:
                    epic["trio_sha256"]["spec.md"] = hashlib.sha256(
                        path.read_bytes()
                    ).hexdigest()
        dag_path.write_text(json.dumps(dag), encoding="utf-8")
    else:
        dag = json.loads(dag_path.read_text(encoding="utf-8"))
        _release_mutation(dag, mutation)
        dag_path.write_text(json.dumps(dag), encoding="utf-8")
    with pytest.raises(ValueError, match=reason):
        _validate_release(fixture, "HEAD", [], "specs")

def _activation_policy(workflow):
    expected = yaml.safe_load((REPO_ROOT / "docs/ci/activation-template.yml").read_text(encoding='utf-8'))
    assert workflow == expected, "activated workflow is not the reviewed hash-bound stage"
    return workflow
