"""Independent Git, event, and process-stream controls for required CI evidence."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

import tests.test_229_planning_only_ci as controls
from scripts.ci_evidence import planning_only


def _workflow_step(document: dict, step_id: str) -> dict:
    return next(
        step for step in document["jobs"]["test"]["steps"] if step.get("id") == step_id
    )


def _command_for(
    fixture: controls.Fixture,
    event_name: str,
    event_file: Path,
    report_path: Path,
    *,
    tested_checkout: str | None,
) -> list[str]:
    import yaml

    document = yaml.safe_load(controls.WORKFLOW.read_text(encoding="utf-8"))
    rendered = _workflow_step(document, "route")["run"].replace(
        "${{ github.event_name }}", event_name
    ).replace(
        "${{ github.event_path }}", str(event_file)
    )
    if tested_checkout is None:
        rendered = rendered.replace(
            " --tested-commit ${{ steps.checkout.outputs.commit }}", ""
        )
    else:
        rendered = rendered.replace(
            "${{ steps.checkout.outputs.commit }}", tested_checkout
        )
    return ["uv", "run", "python", str(
        fixture.root / "scripts" / "ci_evidence" / "planning_only.py"
    ), *rendered.split()[4:-1], str(report_path)]


def _route(
    tmp_path: Path,
    fixture: controls.Fixture,
    event_name: str,
    event_file: Path,
    *,
    tested_checkout: str | None,
    pytest_status: int = 5,
):
    report_path = tmp_path / "report.json"
    environment = controls._route_env(tmp_path, pytest_status=pytest_status)
    environment["PYTHONPATH"] = str(fixture.root)
    process = subprocess.run(
        _command_for(
            fixture,
            event_name,
            event_file,
            report_path,
            tested_checkout=tested_checkout,
        ),
        cwd=fixture.root,
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    report = (
        json.loads(report_path.read_text(encoding="utf-8"))
        if report_path.exists()
        else {"verdict": "fail", "reason": process.stderr}
    )
    return controls.RouteResult(process.returncode, report, process.stdout + process.stderr)


def _opened_event(
    path: Path,
    fixture: controls.Fixture,
    *,
    metadata: str = "present",
) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    pr = {
        "base": {"sha": fixture.base},
        "head": {"sha": fixture.source},
    }
    if metadata == "present":
        pr["merge_commit_sha"] = fixture.tested
    elif metadata == "null":
        pr["merge_commit_sha"] = None
    elif metadata != "missing":
        pr["merge_commit_sha"] = metadata
    output = path / "event.json"
    output.write_text(
        json.dumps({"action": "opened", "pull_request": pr}), encoding="utf-8"
    )
    return output


def _positive_fixture(tmp_path: Path) -> controls.Fixture:
    fixture = controls._new_fixture(tmp_path)
    fixture.source = controls._planning_change(fixture)
    controls._merge_into_tested(fixture)
    return fixture


@pytest.mark.parametrize("metadata", ["missing", "null", "present"])
def test_opened_metadata_and_exact_checkout_prove_identity(
    tmp_path: Path, metadata: str
) -> None:
    fixture = _positive_fixture(tmp_path)
    result = _route(
        tmp_path,
        fixture,
        "pull_request",
        _opened_event(tmp_path / "event", fixture, metadata=metadata),
        tested_checkout=fixture.tested,
    )
    assert result.returncode == 0, result.output
    assert result.report["route"] == "planning_checks"
    assert result.report["base_commit"] == fixture.base
    assert result.report["source_commit"] == fixture.source
    assert result.report["tested_commit"] == fixture.tested
    assert result.report["checked_commit"] == fixture.tested
    assert result.report["source_commit"] != result.report["tested_commit"]
    assert result.report["changed_paths"] == [
        "docs/operator-release-2026-09-19/release-dag.json",
        controls.TRIO_DIR + "/plan.md",
    ]


@pytest.mark.parametrize("checkout_domain", ["missing", "source"])
def test_missing_or_source_checkout_retains_full_fallback(
    tmp_path: Path, checkout_domain: str
) -> None:
    fixture = _positive_fixture(tmp_path)
    tested_checkout = fixture.source if checkout_domain == "source" else None
    result = _route(
        tmp_path,
        fixture,
        "pull_request",
        _opened_event(tmp_path / "event", fixture, metadata="missing"),
        tested_checkout=tested_checkout,
    )
    assert result.returncode == 5, result.output
    assert result.report["route"] == "full_pytest"
    assert "identity unavailable" in result.report["reason"]
    assert result.report["base_commit"] == "unknown"
    assert result.report["checked_commit"] == fixture.tested
    assert result.report["command"] == ["uv", "run", "pytest", "-q"]


def test_event_merge_contradiction_retains_full_fallback(tmp_path: Path) -> None:
    fixture = _positive_fixture(tmp_path)
    result = _route(
        tmp_path,
        fixture,
        "pull_request",
        _opened_event(tmp_path / "event", fixture, metadata="0" * 40),
        tested_checkout=fixture.tested,
    )
    assert result.returncode == 5, result.output
    assert result.report["route"] == "full_pytest"
    assert "merge metadata" in result.report["reason"]


@pytest.mark.parametrize("reversed_parents", [False, True])
def test_wrong_and_reversed_parents_refuse_identity(
    tmp_path: Path, reversed_parents: bool
) -> None:
    fixture = _positive_fixture(tmp_path)
    if reversed_parents:
        first_parent, second_parent = fixture.source, fixture.base
    else:
        controls._run_local_git(fixture.root, "checkout", fixture.base)
        (fixture.root / "wrong-parent.txt").write_text("wrong\n", encoding="utf-8")
        controls._run_local_git(fixture.root, "add", ".")
        controls._run_local_git(fixture.root, "commit", "-m", "wrong parent")
        wrong_parent = controls._git(fixture.root, "rev-parse", "HEAD")
        first_parent, second_parent = fixture.base, wrong_parent
    tree = controls._git(fixture.root, "rev-parse", f"{fixture.source}^{{tree}}")
    fixture.tested = controls._git(
        fixture.root,
        "commit-tree",
        tree,
        "-p",
        first_parent,
        "-p",
        second_parent,
        "-m",
        "independently built tested commit",
    )
    controls._run_local_git(fixture.root, "checkout", fixture.tested)
    result = _route(
        tmp_path,
        fixture,
        "pull_request",
        _opened_event(tmp_path / "event", fixture),
        tested_checkout=fixture.tested,
    )
    assert result.returncode == 5, result.output
    assert result.report["route"] == "full_pytest"
    assert "parent" in result.report["reason"]


def test_wrong_parent_refuses_identity(tmp_path: Path) -> None:
    fixture = _positive_fixture(tmp_path)
    controls._write_file(fixture.root, "specs/unrelated-probe.md")
    fixture.source = controls._commit(fixture.root, "wrong parent")
    controls._merge_into_tested(fixture)
    result = _route(
        tmp_path,
        fixture,
        "pull_request",
        _opened_event(tmp_path / "event", fixture),
        tested_checkout=fixture.source,
    )
    assert result.returncode == 5
    assert result.report["route"] == "full_pytest"
    assert "identity unavailable" in result.report["reason"]


@pytest.mark.parametrize("residue", ["dirty-worktree", "untracked-input"])
def test_dirty_and_untracked_inputs_refuse_identity(
    tmp_path: Path, residue: str
) -> None:
    fixture = _positive_fixture(tmp_path)
    if residue == "dirty-worktree":
        (fixture.root / controls.TRIO_DIR / "plan.md").write_text(
            "dirty\n", encoding="utf-8"
        )
    else:
        (fixture.root / "untracked.txt").write_text("untracked\n", encoding="utf-8")
    result = _route(
        tmp_path,
        fixture,
        "pull_request",
        _opened_event(tmp_path / "event", fixture),
        tested_checkout=fixture.tested,
    )
    assert result.returncode == 5, result.output
    assert result.report["route"] == "full_pytest"
    assert "dirty or has untracked input" in result.report["reason"]


@pytest.mark.parametrize("tested_checkout", ["0" * 40, "short-sha"])
def test_unavailable_checkout_commits_refuse_identity(
    tmp_path: Path, tested_checkout: str
) -> None:
    fixture = _positive_fixture(tmp_path)
    result = _route(
        tmp_path,
        fixture,
        "pull_request",
        _opened_event(tmp_path / "event", fixture, metadata="missing"),
        tested_checkout=tested_checkout,
    )
    assert result.returncode == 5, result.output
    assert result.report["route"] == "full_pytest"
    assert "tested checkout input" in result.report["reason"]


@pytest.mark.parametrize("event_name", ["pull_request", "merge_group", "push"])
def test_all_event_domains_accept_their_own_tested_identity(
    tmp_path: Path, event_name: str
) -> None:
    fixture = _positive_fixture(tmp_path)
    event_file = controls._event_file(tmp_path / event_name, event_name, fixture)
    result = _route(
        tmp_path,
        fixture,
        event_name,
        event_file,
        tested_checkout=fixture.tested,
    )
    assert result.returncode == 0, result.output
    assert result.report["route"] == "planning_checks"
    assert result.report["tested_commit"] == fixture.tested
    assert result.report["checked_commit"] == fixture.tested


def test_planning_refusion_returns_two(tmp_path: Path) -> None:
    fixture = controls._new_fixture(tmp_path)
    controls._apply_mutation(fixture, "planning-deletion")
    result = _route(
        tmp_path,
        fixture,
        "pull_request",
        _opened_event(tmp_path / "event", fixture),
        tested_checkout=fixture.tested,
    )
    assert result.returncode == 2, result.output
    assert result.report["route"] == "planning_checks"
    assert result.report["verdict"] == "fail"
    assert "planning validation refused" in result.report["reason"]


def test_bounded_real_failing_child_streams_and_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    fixture = controls._new_fixture(tmp_path)
    controls._write_file(fixture.root, "tests/helper_probe.py")
    failing = fixture.root / "tests" / "test_failing_child.py"
    failing.write_text(
        "def test_failure():\n    assert 1 == 2\n", encoding="utf-8"
    )
    fixture.source = controls._commit(fixture.root, "bounded failure seed")
    controls._merge_into_tested(fixture)

    def run(arguments, cwd):
        if arguments == planning_only._fallback_command():
            return subprocess.run(
                [*arguments, str(failing)],
                cwd=cwd,
                text=True,
                check=False,
            )
        return planning_only._run(arguments, cwd=cwd)

    monkeypatch.setattr(planning_only, "_fallback_run", run)
    returncode = planning_only._route_with_identity(
        event_name="pull_request",
        event_file=_opened_event(tmp_path / "event", fixture),
        repo_root=fixture.root,
        report_path=tmp_path / "report.json",
    )
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    captured = capfd.readouterr()
    assert returncode == 1
    assert report["route"] == "full_pytest"
    assert report["returncode"] == returncode
    assert report["command"] == ["uv", "run", "pytest", "-q"]
    assert "test_failing_child.py::test_failure" in captured.out
    assert "assert 1 == 2" in captured.out
    serialized_report = json.dumps(report)
    assert "LITELLM" not in serialized_report
    assert "merge_commit_sha" not in serialized_report


@pytest.mark.parametrize(
    ("kind", "edit", "message"),
    [
        (
            "wrong-checkout-binding",
            lambda document: _workflow_step(document, "route").update(
                {
                    "run": _workflow_step(document, "route")["run"].replace(
                        "${{ steps.checkout.outputs.commit }}", "${{ github.sha }}"
                    )
                }
            ),
            "exact two-route command",
        ),
        (
            "checkout-binding-missing",
            lambda document: _workflow_step(document, "route").update(
                {
                    "run": _workflow_step(document, "route")["run"].replace(
                        " --tested-commit ${{ steps.checkout.outputs.commit }}", ""
                    )
                }
            ),
            "exact two-route command",
        ),
        (
            "upload-skipped",
            lambda document: next(
                step
                for step in document["jobs"]["test"]["steps"]
                if "upload-artifact" in step.get("uses", "")
            ).update({"if": "success()"}),
            "route report upload must always run",
        ),
        (
            "upload-missing",
            lambda document: document["jobs"]["test"]["steps"].pop(),
            "locked setup and route command",
        ),
        (
            "upload-evidence-missing",
            lambda document: next(
                step
                for step in document["jobs"]["test"]["steps"]
                if "upload-artifact" in step.get("uses", "")
            ).update({"with": {"name": "wrong"}}),
            "route report upload must always run and attach the route report alone",
        ),
    ],
)
def test_report_and_identity_bindings_refuse_mutations(
    tmp_path: Path, kind: str, edit, message: str
) -> None:
    import yaml

    from tests.test_185_required_ci_headroom import _protected_workflow_surface

    document = yaml.safe_load(controls.WORKFLOW.read_text(encoding="utf-8"))
    edit(document)
    path = tmp_path / f"{kind}.yml"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    with pytest.raises(AssertionError, match=__import__("re").escape(message)):
        _protected_workflow_surface(yaml.safe_load(path.read_text(encoding="utf-8")))
