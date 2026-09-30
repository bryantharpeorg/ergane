"""Executable controls for the bounded planning-only required CI route."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "ci_evidence" / "planning_only.py"
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "test.yml"
RELEASE_DIR = "docs/operator-release-2026-09-19"


def _git(
    repo: Path,
    *arguments: str,
    allow_failure: bool = False,
) -> str:
    process = subprocess.run(
        ["git", "-C", str(repo), *arguments],
        check=False,
        capture_output=True,
        text=True,
    )
    if process.returncode and not allow_failure:
        raise AssertionError(process.stderr or "git failed")
    return process.stdout


def _commit(
    repo: Path,
    paths: dict[str, str],
    message: str,
    *,
    allow_empty: bool = False,
) -> str:
    for name, content in paths.items():
        destination = repo / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding="utf-8")
    _git(repo, "add", "--all")
    arguments = [
        "commit",
        "--all",
        "--allow-empty" if allow_empty else "--no-allow-empty",
        "--message",
        message,
    ]
    _git(repo, *arguments)
    return _git(repo, "rev-parse", "HEAD").strip()


def _author(repo: Path) -> None:
    _git(repo, "config", "user.email", "test@invalid")
    _git(repo, "config", "user.name", "CI Control")


def _commit_staged(repo: Path, message: str) -> str:
    _git(repo, "add", "--all")
    _git(repo, "commit", "--all", "--message", message)
    return _git(repo, "rev-parse", "HEAD").strip()


def _initial_spec(feature: str = "900-planning-fixture") -> str:
    return f"""---
state: draft
---

# Feature Specification: Planning fixture

## Requirements *(mandatory)*

- **FR-001**: The fixture MUST store one bounded observation.

### User Story 1 - The fixture stores a value (Priority: P1)

As the route control, I want one fixture, so that planning validation stays
small.

**Acceptance Scenarios**:

1. **Given** one fixture, **When** it observes a value, **Then** it stores the value.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001]
```
"""


def _tasks() -> str:
    return "# Tasks\n\n## Phase 1: User Story 1 - The fixture stores a value\n\n- [ ] T001 [US1-S1] Store one observation.\n"
def _plan() -> str:
    return """# Fixture Plan

The planning fixture stores one observation.
"""


def _write_release(
    repo: Path,
    *,
    trio_sha: dict[str, str],
    stories: str,
    capacity: str,
) -> None:
    package = {
        "release": "fixture",
        "selection_status": "approved",
        "feature_areas": 1,
        "stories": 2,
        "accepted_stories": 0,
        "remaining_stories": 2,
        "packages": [{"id": "fixture", "directory": f"fixture-feature", "label": "Fixture"}],
    }
    dag = {
        "release": "fixture",
        "feature_areas": 1,
        "stories": 2,
        "scenarios": 2,
        "tasks": 2,
        "default_capacity": {"active_epics": 1, "stories_per_epic": 2},
        "packages": [{"id": "fixture", "directory": f"fixture-feature"}],
        "epics": [
            {
                "id": "fixture",
                "directory": "fixture-feature",
                "state": "ready",
                "spec_url": "../../specs/fixture-feature/spec.md",
                "nodes": [
                    {"id": "us1", "depends_on": [], "depends_on_merged": []},
                    {"id": "us2", "depends_on": [], "depends_on_merged": []},
                ],
                "scenarios": 2,
                "tasks": 2,
                "trio_sha256": trio_sha,
            }
        ],
        "schedules": {
            "1": [{"round": 1, "groups": [{"epic": "fixture", "stories": stories}]}]
        },
    }
    (repo / RELEASE_DIR).mkdir(parents=True, exist_ok=True)
    (repo / RELEASE_DIR / "release-packages.json").write_text(
        json.dumps(package, indent=2) + "\n", encoding="utf-8"
    )
    (repo / RELEASE_DIR / "release-dag.json").write_text(
        json.dumps(dag, indent=2) + "\n", encoding="utf-8"
    )


def _planning_repo(tmp_path: Path) -> tuple[Path, str, str]:
    repo = tmp_path / "target"
    repo.mkdir()
    _git(repo, "init", "--initial-branch", "main", "--quiet")
    _git(repo, "commit", "--quiet", "--allow-empty", "--message", "git root")
    _author(repo)
    base = _commit(
        repo,
        {
            "ergane.yaml": "version: 2\nruntime: bwrap\ngates:\n  smoke: \"bash gates/smoke.sh\"\n",
            "pyproject.toml": "[project]\nname = \"planning-fixture\"\nversion = \"0\"\n",
            "specs/fixture-feature/spec.md": _initial_spec(),
            "specs/fixture-feature/plan.md": _plan(),
            "specs/fixture-feature/tasks.md": _tasks(),
        },
        "base planning content",
    )
    changed = _commit(
        repo,
        {
            "specs/fixture-feature/plan.md": (
                _plan()
                + "\n## Refinement Record\n\n```yaml\n"
                + f"""version: 1
reviewed_revision: {base}
stories:
  US1:
    tests:
    - path: specs/fixture-feature/tasks.md
      status: new
      disposition: add
      assertion: the fixture plan is validated by the bounded route
      decision: the fixture plan is the declared validation scope
    preserved_behavior:
    - the fixture remains planning-only
    checks:
      development:
      - uv run pytest -q tests/test_229_planning_only_ci.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - "release owner: specs/fixture-feature"
    writes:
    - specs/fixture-feature/tasks.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
"""
            )
        },
        "plan only",
    )
    return repo, base, changed


def _raw_event(name: str, *, base: str, source: str, candidate: str) -> dict[str, Any]:
    if name == "pull_request":
        return {
            "pull_request": {
                "base": {"sha": base},
                "head": {"sha": source},
                "merge_commit_sha": candidate,
            }
        }
    if name == "merge_group":
        return {"merge_group": {"base_sha": base, "head_sha": source}}
    return {"before": base, "after": source}


def _planning_event(
    name: str,
    *,
    base: str,
    source: str,
    candidate: str,
) -> str:
    _ = candidate
    if name == "merge_group":
        return json.dumps({"merge_group": {"base_sha": base, "head_sha": source}})
    if name == "push":
        return json.dumps({"before": base, "after": source})
    return json.dumps(_raw_event(name, base=base, source=source, candidate=candidate))


def _route_command(
    *, target: Path, base: str, source: str, candidate: str, event_name: str, event: str
) -> tuple[list[str], Path]:
    event_path = target.parent / "event.json"
    event_path.write_text(event, encoding="utf-8")
    report = target.parent / "planning-only.json"
    command = [
        "uv",
        "run",
        "--directory",
        str(REPO_ROOT),
        "python",
        str(SCRIPT_PATH),
        "--repo",
        str(target),
        "--event-name",
        event_name,
        "--event-file",
        str(event_path),
        "--base",
        base,
        "--candidate",
        candidate,
        "--checkout",
        candidate,
        "--source-head",
        source,
        "--report",
        str(report),
    ]
    return command, report


def _run(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    if env:
        environment.update(env)
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, env=environment)


def _checkout(
    repo: Path,
    base: str,
    source: str,
) -> str:
    _git(repo, "checkout", "--quiet", "--detach", base)
    _git(repo, "checkout", "--quiet", "--detach", source)
    return source


@pytest.fixture()
def planning_repo(tmp_path: Path) -> tuple[Path, str, str]:
    return _planning_repo(tmp_path)


def _assert_planning(report_path: Path) -> dict[str, Any]:
    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert document["schema"] == "ergane.ci-evidence.planning-only/1"
    assert document["route"] == "planning"
    assert [change["path"] for change in document["changed"]] == [
        "specs/fixture-feature/plan.md"
    ]
    assert document["changed"][0]["status"] == "M"
    assert [
        {"name": check["name"], "status": check["status"]}
        for check in document["checks"]
    ] == [
        {"name": "validate_spec", "status": "pass"},
        {"name": "derive_workgraph", "status": "pass"},
        {"name": "landed_story_identity", "status": "pass"},
        {"name": "corpus_reference_reconciliation", "status": "pass"},
    ]
    assert all(
        isinstance(check.get("duration_ms"), (int, float))
        and check["duration_ms"] >= 0
        for check in document["checks"]
    )
    assert document["validation"]["skipped"] == [
        {
            "layer": "refinement_record",
            "reason": (
                "semantic correctness not reviewed; record completeness is "
                "not semantic approval"
            ),
        }
    ]
    return document


@pytest.mark.parametrize("event_name", ["pull_request", "merge_group", "push"])
def test_real_route_executes_planning_checks_for_all_raw_event_shapes(
    tmp_path: Path, planning_repo: tuple[Path, str, str], event_name: str
) -> None:
    target, base, source = planning_repo
    candidate = source if event_name == "push" else source
    if event_name == "pull_request":
        candidate = _merge_head(target, base, source)
    event = _planning_event(
        event_name,
        base=base,
        source=source,
        candidate=candidate,
    )
    command, report = _route_command(
        target=target,
        base=base,
        source=source,
        candidate=candidate,
        event_name=event_name,
        event=event,
    )
    result = _run(command, cwd=REPO_ROOT)
    assert result.returncode == 0, result.stderr
    document = _assert_planning(report)
    assert document["identity"]["tree"] == _git(
        target, "rev-parse", f"{candidate}^{{tree}}"
    ).strip()
    assert {
        "event": document["identity"]["event"],
        "base": document["identity"]["base"],
        "candidate": document["identity"]["candidate"],
        "checkout": document["identity"]["checkout"],
        "source": document["identity"]["source"],
    } == {
        "event": event_name,
        "base": base,
        "candidate": candidate,
        "checkout": candidate,
        "source": source,
    }


def _merge_head(repo: Path, base: str, head: str) -> str:
    _git(repo, "checkout", "--quiet", "--detach", base)
    _git(repo, "merge", "--quiet", "--no-ff", "--allow-unrelated-histories", head)
    return _git(repo, "rev-parse", "HEAD").strip()


def _run_route(
    target: Path,
    *,
    base: str,
    source: str,
    candidate: str,
    event_name: str,
    event: str,
) -> tuple[subprocess.CompletedProcess[str], Path]:
    command, report = _route_command(
        target=target,
        base=base,
        source=source,
        candidate=candidate,
        event_name=event_name,
        event=event,
    )
    return _run(command, cwd=REPO_ROOT), report


def _push_route(
    target: Path, *, base: str, source: str, event: str = "changed"
) -> tuple[subprocess.CompletedProcess[str], Path]:
    event_text = json.dumps(
        {"before": base, "after": source, "changed": event}
    )
    return _run_route(
        target,
        base=base,
        source=source,
        candidate=source,
        event_name="push",
        event=event_text,
    )


@pytest.mark.parametrize(
    ("kind", "paths"),
    [
        ("unknown", {"unclassified/input": "x"}),
        ("code", {"factory/implementation.py": "value = 1"}),
        ("test", {"tests/test_failure.py": "def test_failure(): assert False\n"}),
        ("configuration", {"pyproject.toml": "[project]\nname = \"changed\"\n"}),
        ("helper", {"scripts/ci_evidence/helper.py": "value = 1"}),
        ("governance", {"ergane.yaml": "version: 2\n"}),
    ],
)
def test_uncertain_paths_run_the_unchanged_full_suite(
    planning_repo: tuple[Path, str, str],
    kind: str,
    paths: dict[str, str],
) -> None:
    target, base, _ = planning_repo
    source = _commit(target, paths, kind)
    result, report_path = _push_route(target, base=base, source=source)
    assert result.returncode != 0, result.stdout
    assert report_path.exists(), result.stderr
    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert document["route"] == "full"
    assert set(change["path"] for change in document["changed"]) - {
        "specs/fixture-feature/plan.md"
    } == set(paths)
    assert any("not a declared planning input" in reason for reason in document["reasons"])


def test_mixed_full_fallback_has_both_old_and_new_paths(
    planning_repo: tuple[Path, str, str],
) -> None:
    target, base, _ = planning_repo
    source = _commit(
        target,
        {
            "factory/implementation.py": "value = 1",
            "specs/fixture-feature/plan.md": _plan() + "\nMixed with code.\n",
        },
        "mixed change",
    )
    result, report_path = _push_route(target, base=base, source=source)
    assert result.returncode != 0, result.stderr
    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert document["route"] == "full"
    assert set(change["path"] for change in document["changed"]) == {
        "factory/implementation.py",
        "specs/fixture-feature/plan.md",
    }


def test_rename_delete_mode_symlink_and_mixed_classes_fall_back(
    planning_repo: tuple[Path, str, str],
) -> None:
    target, base, _ = planning_repo
    (target / "old").mkdir()
    (target / "old/input.txt").write_text("old\n", encoding="utf-8")
    _git(target, "add", "--all")
    _git(target, "commit", "--all", "--message", "seed unknown side")
    rename_source = _git(target, "rev-parse", "HEAD").strip()
    (target / "factory").mkdir()
    _git(target, "mv", "old/input.txt", "factory/implementation.py")
    _git(target, "commit", "--all", "--message", "rename to code path")
    source = _git(target, "rev-parse", "HEAD").strip()
    result, report_path = _push_route(
        target, base=rename_source, source=source
    )
    assert result.returncode != 0, result.stderr
    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert document["route"] == "full"
    assert set(change["path"] for change in document["changed"]) == {
        "old/input.txt",
        "factory/implementation.py",
    }


def test_execution_mode_and_symlink_planning_paths_fall_back(
    planning_repo: tuple[Path, str, str],
) -> None:
    target, base, _ = planning_repo
    tasks = target / "specs" / "fixture-feature" / "tasks.md"
    tasks.chmod(0o755)
    source = _commit_staged(target, "executable planning document")
    executable, executable_report = _push_route(
        target,
        base=base,
        source=source,
    )
    document = json.loads(executable_report.read_text(encoding="utf-8"))
    assert executable.returncode != 0, executable.stderr
    assert document["route"] == "full"
    executable_change = next(
        change for change in document["changed"]
        if change["path"] == "specs/fixture-feature/tasks.md"
    )
    assert executable_change == {
        "new_mode": "100755",
        "new_sha": _git(target, "rev-parse", f"{source}:specs/fixture-feature/tasks.md").strip(),
        "old_mode": "100644",
        "old_sha": _git(target, "rev-parse", f"{base}:specs/fixture-feature/tasks.md").strip(),
        "path": "specs/fixture-feature/tasks.md",
        "status": "M",
        "old_path": None,
    }
    assert any(
        "executable, symlink or type boundary" in reason
        for reason in document["reasons"]
    )

    uv_lock = target / "uv.lock"
    if uv_lock.is_file():
        uv_lock.unlink()
    os.symlink("spec.md", target / "specs" / "fixture-feature" / "linked.md")
    linked_source = _commit_staged(target, "symlinked planning document")
    _, linked_report = _push_route(
        target,
        base=source,
        source=linked_source,
    )
    document = json.loads(linked_report.read_text(encoding="utf-8"))
    assert document["changed"] == [
        {
            "new_mode": "120000",
            "new_sha": _git(target, "rev-parse", f"{linked_source}:specs/fixture-feature/linked.md").strip(),
            "old_mode": "000000",
            "old_sha": "0" * 40,
            "old_path": None,
            "path": "specs/fixture-feature/linked.md",
            "status": "A",
        }
    ]
    assert document["route"] == "full"
    assert document["changed"][-1]["status"] == "A"
    assert document["changed"][-1]["new_mode"] == "120000"


@pytest.mark.parametrize(
    ("mutation", "event_name"),
    [
        ("malformed", "pull_request"),
        ("stale", "merge_group"),
    ],
)
def test_missing_or_disagreeing_event_identity_falls_back(
    planning_repo: tuple[Path, str, str], mutation: str, event_name: str
) -> None:
    target, base, source = planning_repo
    if mutation == "malformed":
        event = "{not-json"
        command_base, command_source, command_candidate = base, source, source
    else:
        event = json.dumps(
            {
                "merge_group": {
                    "base_sha": base,
                    "head_sha": base,
                }
            }
        )
        command_base, command_source, command_candidate = base, source, source
    result, report_path = _run_route(
        target,
        base=command_base,
        source=command_source,
        candidate=command_candidate,
        event_name=event_name,
        event=event,
    )
    assert result.returncode != 0, result.stderr
    assert report_path.exists(), result.stderr
    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert document["route"] == "full"
    assert document["identity"] is None
    assert document["reasons"]


def test_dirty_untracked_inputs_fall_back(
    planning_repo: tuple[Path, str, str],
) -> None:
    target, base, source = planning_repo
    (target / "untracked-input").write_text("temporary\n", encoding="utf-8")
    result, report_path = _run_route(
        target,
        base=base,
        source=source,
        candidate=source,
        event_name="push",
        event=json.dumps({"before": base, "after": source}),
    )
    assert result.returncode != 0
    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert document["route"] == "full"
    assert "candidate worktree is dirty or has untracked inputs" in document["reasons"]


def test_a_pr_source_head_cannot_be_a_native_checkout(
    planning_repo: tuple[Path, str, str],
) -> None:
    target, base, source = planning_repo
    tested = _merge_head(target, base, source)
    event = json.dumps(
        {
            "pull_request": {
                "base": {"sha": base},
                "head": {"sha": source},
                "merge_commit_sha": tested,
            }
        }
    )
    result, report_path = _run_route(
        target,
        base=base,
        source=source,
        candidate=source,
        event_name="pull_request",
        event=event,
    )
    assert result.returncode != 0
    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert document["route"] == "full"
    assert document["reasons"]


def test_native_speculative_code_member_still_uses_full_suite(
    planning_repo: tuple[Path, str, str],
) -> None:
    target, base, planning_source = planning_repo
    combined = _commit(target, {"factory/implementation.py": "value = 2"}, "code")
    event = json.dumps(
        {"merge_group": {"base_sha": base, "head_sha": combined}}
    )
    result, report_path = _run_route(
        target,
        base=base,
        source=combined,
        candidate=combined,
        event_name="merge_group",
        event=event,
    )
    assert result.returncode != 0
    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert document["route"] == "full"
    assert {change["path"] for change in document["changed"]} == {
        "factory/implementation.py",
        "specs/fixture-feature/plan.md",
    }


def test_invalid_trio_refuses_the_planning_route(
    planning_repo: tuple[Path, str, str],
) -> None:
    target, base, _ = planning_repo
    source = _commit(
        target,
        {
            "specs/fixture-feature/spec.md": _initial_spec().replace(
                "depends_on: []\n  implements", "depends_on: [MISSING]\n  implements"
            )
        },
        "invalid graph",
    )
    result, report_path = _run_route(
        target,
        base=base,
        source=source,
        candidate=source,
        event_name="push",
        event=json.dumps({"before": base, "after": source}),
    )
    assert result.returncode != 0
    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert document["route"] == "planning"
    assert any(
        check["name"] == "derive_workgraph" and check["status"] == "fail"
        for check in document["checks"]
    )


def test_release_schedule_membership_and_count_refuse(
    planning_repo: tuple[Path, str, str],
) -> None:
    target, base, source = planning_repo
    spec_sha = _git(
        target,
        "rev-parse",
        f"{source}:specs/fixture-feature/spec.md",
    ).strip()
    _write_release(
        target,
        trio_sha={
            "spec.md": spec_sha,
            "plan.md": "0" * 64,
            "tasks.md": "0" * 64,
        },
        stories=["fixture-US1", "fixture-extra"],
        capacity="1",
    )
    _git(target, "add", "docs/operator-release-2026-09-19/release-packages.json")
    _git(
        target,
        "add",
        "docs/operator-release-2026-09-19/release-dag.json",
    )
    _git(target, "commit", "--all", "--message", "broken release")
    source = _git(target, "rev-parse", "HEAD").strip()
    result, report_path = _run_route(
        target,
        base=base,
        source=source,
        candidate=source,
        event_name="push",
        event=json.dumps(
            {"before": base, "after": source}
        ),
    )
    assert result.returncode != 0, result.stderr
    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert document["route"] == "planning"
    assert any(
        "capacity" in refusal["message"]
        for refusal in document["validation"]["refusals"]
    )


def test_changed_landed_story_identity_refuses(tmp_path: Path) -> None:
    repo = tmp_path / "landed"
    repo.mkdir()
    _git(repo, "init", "--initial-branch", "main", "--quiet")
    _author(repo)
    content = _commit(
        repo,
        {
            "ergane.yaml": "version: 2\nruntime: bwrap\ngates: {}\n",
            "specs/fixture-feature/spec.md": _initial_spec(),
            "specs/fixture-feature/plan.md": _plan(),
            "specs/fixture-feature/tasks.md": _tasks(),
        },
        "fixture-feature/us1: US1 (#0)",
    )
    source = _commit(
        repo,
        {
            "specs/fixture-feature/spec.md": _initial_spec().replace(
                "it stores the value", "it stores and checks the value"
            )
        },
        "planning edit",
    )
    result, report_path = _run_route(
        repo,
        base=content,
        source=source,
        candidate=source,
        event_name="push",
        event=json.dumps({"before": content, "after": source}),
    )
    assert result.returncode != 0
    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert document["route"] == "planning"
    assert any(
        check["name"] == "landed_story_identity" and check["status"] == "fail"
        for check in document["checks"]
    )


PLANNING_ROUTE_COMMAND = (
    "uv run python scripts/ci_evidence/planning_only.py --repo . "
    '--event-name "${{ github.event_name }}" '
    '--event-file "${{ github.event_path }}" '
    '--base "${{\n  github.event.pull_request.base.sha\n  || '
    'github.event.merge_group.base_sha\n  || github.event.before\n  || '
    "'0000000000000000000000000000000000000000'\n}}\" "
    '--candidate "${{ steps.checkout.outputs.commit }}" '
    '--checkout "${{ steps.checkout.outputs.commit }}" '
    '--source-head "${{\n  github.event.pull_request.head.sha\n  || '
    'github.event.merge_group.head_sha\n  || github.event.after\n  || '
    "'0000000000000000000000000000000000000000'\n}}\" "
    '--report "${{ runner.temp }}/planning-only.json"'
)


def _hosted_required_surface() -> tuple[dict[str, Any], dict[str, Any]]:
    workflow = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))
    assert isinstance(workflow, dict)
    assert workflow["name"] == "test"
    assert workflow["permissions"] == {"contents": "read", "actions": "write"}
    assert workflow[True] == {
        "pull_request": None,
        "merge_group": None,
        "push": {"branches": ["ergane-buildout", "main"]},
    }
    job = workflow["jobs"]["test"]
    assert job["runs-on"] == "ubuntu-latest"
    assert job["timeout-minutes"] == 60
    assert job["steps"][0] == {
        "id": "checkout",
        "uses": "actions/checkout@v4",
        "with": {"fetch-depth": 0},
    }
    assert job["steps"][1:3] == [
        {"uses": "astral-sh/setup-uv@v5"},
        {"run": "uv sync --locked"},
    ]
    route = job["steps"][3]
    assert route == {
        "id": "planning-route",
        "run": PLANNING_ROUTE_COMMAND,
    }
    return workflow, route


def test_rendered_required_job_owns_the_complete_route_contract() -> None:
    workflow, _ = _hosted_required_surface()
    assert list(workflow["jobs"]) == [
        "test",
        "serial-control",
        "collect",
        "partition",
        "shadow-result",
    ]
    assert workflow["jobs"]["serial-control"]["if"] == (
        "vars.CI_SHADOW_QUALIFICATION == 'enabled'"
    )
    assert workflow["jobs"]["shadow-result"]["if"] == (
        "always() && vars.CI_SHADOW_QUALIFICATION == 'enabled'"
    )


@pytest.mark.parametrize(
    ("kind", "mutation"),
    [
        ("missing-route", "remove-route"),
        ("replaced-route", "replace-with-full-suite"),
        ("masked-route", "continue-on-error"),
        ("skipped-route", "skip-condition"),
        ("source-confusion", "pr-head-checkout"),
    ],
)
def test_hosted_route_mutations_fail_closed(
    kind: str, mutation: str, tmp_path: Path
) -> None:
    workflow, route = _hosted_required_surface()
    job = workflow["jobs"]["test"]
    if mutation == "remove-route":
        job["steps"].pop(3)
    elif mutation == "replace-with-full-suite":
        route["run"] = "uv run pytest -q"
    elif mutation == "continue-on-error":
        route["continue-on-error"] = True
    elif mutation == "skip-condition":
        route["if"] = "false"
    else:
        job["steps"][0]["with"] = {
            "ref": "${{ github.event.pull_request.head.sha }}"
        }
    path = tmp_path / f"{kind}.yml"
    path.write_text(yaml.safe_dump(workflow, sort_keys=True), encoding="utf-8")
    mutated_document = yaml.safe_load(path.read_text(encoding="utf-8"))
    with pytest.raises(AssertionError):
        assert mutated_document["jobs"]["test"]["steps"] == [
            {
                "id": "checkout",
                "uses": "actions/checkout@v4",
                "with": {"fetch-depth": 0},
            },
            {"uses": "astral-sh/setup-uv@v5"},
            {"run": "uv sync --locked"},
            {"id": "planning-route", "run": PLANNING_ROUTE_COMMAND},
        ]
