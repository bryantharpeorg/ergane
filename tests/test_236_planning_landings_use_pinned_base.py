"""Real pinned-base controls for planning landed-story protection."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

import pytest

import factory.workgraph.landed as landed_reader
from factory.workgraph.landed import LandedKind, landed_facts
from scripts.ci_evidence.planning_only import (
    _validate_landed_fingerprints,
    _validate_release,
)
from tests.test_229_planning_only_ci import (
    Fixture,
    _commit,
    _event_file,
    _git,
    _merge_into_tested,
    _new_fixture,
    _route,
    _route_env,
    _run_local_git,
)


RELEASE_DIR = "docs/operator-release-2026-09-19"
NEW_TRIO = "236-planning-protects-landings-at-pinned-base"
MIXED_TRIO = "222-smaller-0-7-candidate-has-bounded-qualification"
ATTESTED_TRIO = "233-generated-activation-preserves-policy-regression"
REVIEWED_REVISION = "3f0bc0583864ae4c8b969a17586a82bb02de2baf"


def _update_spec_hash(root: Path, directory: str) -> None:
    dag_path = root / RELEASE_DIR / "release-dag.json"
    dag = json.loads(dag_path.read_text(encoding="utf-8"))
    for epic in dag["epics"]:
        if epic["directory"] == directory:
            epic["trio_sha256"]["spec.md"] = hashlib.sha256(
                (root / "specs" / directory / "spec.md").read_bytes()
            ).hexdigest()
            break
    else:
        raise AssertionError(directory)
    dag_path.write_text(
        json.dumps(dag, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def _replace_spec_text(root: Path, directory: str, old: str, new: str) -> None:
    path = root / "specs" / directory / "spec.md"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    _update_spec_hash(root, directory)


def _refine_new_unlanded_story(fixture: Fixture) -> None:
    _replace_spec_text(
        fixture.root,
        NEW_TRIO,
        "without a false landed-identity refusal or full-suite invocation",
        "without a false landed-identity refusal or full-suite invocation at the frozen base",
    )


def _base_commit(fixture: Fixture, message: str) -> None:
    _git(fixture.root, "add", ".")
    _run_local_git(
        fixture.root,
        "commit",
        "--allow-empty",
        "-m",
        message,
    )
    fixture.base = _git(fixture.root, "rev-parse", "HEAD")


def _candidate(fixture: Fixture, message: str = "planning candidate") -> None:
    fixture.source = _commit(fixture.root, message)
    _merge_into_tested(fixture)


def _commit_candidate(fixture: Fixture) -> None:
    _commit(fixture.root, "planning mutation")


def _empty_landing(fixture: Fixture, message: str) -> None:
    _run_local_git(
        fixture.root,
        "commit",
        "--allow-empty",
        "-m",
        message,
    )


def _make_mixed_base(fixture: Fixture) -> None:
    spec_path = fixture.root / "specs" / MIXED_TRIO / "spec.md"
    text = spec_path.read_text(encoding="utf-8")
    text = text.replace(
        "US2:\n  depends_on: []\n  implements:\n  - FR-003",
        "US2:\n  depends_on: []\n  implements:\n  - FR-002\n  - FR-003",
        1,
    )
    spec_path.write_text(text, encoding="utf-8")
    _update_spec_hash(fixture.root, MIXED_TRIO)
    _base_commit(fixture, "share a requirement at base")
    _empty_landing(fixture, f"{MIXED_TRIO}/us1: US1")
    _base_commit(fixture, "observed landing before frozen base")


@pytest.mark.parametrize("event_name", ["pull_request", "merge_group", "push"])
def test_rendered_router_allows_unlanded_refinement_at_pinned_base(
    tmp_path: Path, event_name: str
) -> None:
    fixture = _new_fixture(tmp_path)
    _empty_landing(fixture, f"{NEW_TRIO}/us1: US1")
    _refine_new_unlanded_story(fixture)
    _candidate(fixture)
    _run_local_git(
        fixture.root,
        "update-ref",
        "refs/remotes/origin/main",
        fixture.tested,
    )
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
    assert result.report["changed_paths"] == [
        f"{RELEASE_DIR}/release-dag.json",
        f"specs/{NEW_TRIO}/spec.md",
    ]


def test_mixed_base_expected_facts_allow_unlanded_only(
    tmp_path: Path,
) -> None:
    fixture = _new_fixture(tmp_path)
    _make_mixed_base(fixture)
    expected = landed_facts(
        fixture.root,
        MIXED_TRIO,
        default_branch=fixture.base,
        fetch=False,
    )
    assert set(expected) == {"US1"}
    assert expected["US1"].kind is LandedKind.OBSERVED

    _replace_spec_text(
        fixture.root,
        MIXED_TRIO,
        "**Given** the fixed smaller-release catalogue and exact candidate manifest",
        "**Given** the fixed smaller-release catalogue and an exact candidate manifest",
    )
    _validate_landed_fingerprints(
        fixture.root,
        fixture.base,
        [MIXED_TRIO],
        "specs",
    )

    _replace_spec_text(
        fixture.root,
        MIXED_TRIO,
        "distinguish physical ancestry from acceptance",
        "distinguish exact physical ancestry from acceptance",
    )
    _commit_candidate(fixture)
    with pytest.raises(ValueError, match="landed story identity changed"):
        _validate_landed_fingerprints(
            fixture.root,
            fixture.base,
            [MIXED_TRIO],
            "specs",
        )


@pytest.mark.parametrize(
    ("landing", "mutation"),
    [
        (
            "historical",
            (
                "1. **Given** the fixed smaller-release catalogue and exact candidate manifest",
                "1. **Given** the fixed smaller-release catalogue and an exact candidate manifest",
            ),
        ),
        (
            "rescued",
            (
                "2. **Given** a missing persona or skill reference",
                "2. **Given** one missing persona or skill reference",
            ),
        ),
    ],
)
def test_historical_and_rescued_landed_fingerprints_refuse_drift(
    tmp_path: Path, landing: str, mutation: tuple[str, str]
) -> None:
    fixture = _new_fixture(tmp_path)
    if landing == "historical":
        _run_local_git(fixture.root, "switch", "-c", "factory/mixed/us2")
        _empty_landing(fixture, "empty node branch")
        _run_local_git(fixture.root, "switch", "-")
        _run_local_git(
            fixture.root,
            "merge",
            "--no-ff",
            "--allow-unrelated-histories",
            "factory/mixed/us2",
            "-m",
            f"Merge branch 'factory/{MIXED_TRIO}/us2' into main",
        )
    else:
        _empty_landing(
            fixture,
            f"Rescue a landing\n\nRescue: {MIXED_TRIO}/us3: US3",
        )
    _base_commit(fixture, f"{landing} landing before frozen base")
    expected = landed_facts(
        fixture.root,
        MIXED_TRIO,
        default_branch=fixture.base,
        fetch=False,
    )
    assert set(expected) == {"US2" if landing == "historical" else "US3"}

    old, new = mutation
    _replace_spec_text(fixture.root, MIXED_TRIO, old, new)
    _commit_candidate(fixture)
    with pytest.raises(ValueError, match="landed story identity changed"):
        _validate_landed_fingerprints(
            fixture.root,
            fixture.base,
            [MIXED_TRIO],
            "specs",
        )


def test_attested_base_fact_survives_candidate_removal(tmp_path: Path) -> None:
    fixture = _new_fixture(tmp_path)
    _replace_spec_text(
        fixture.root,
        ATTESTED_TRIO,
        "state: ready",
        "state: landed",
    )
    _base_commit(fixture, "attest story before frozen base")
    expected = landed_facts(
        fixture.root,
        ATTESTED_TRIO,
        default_branch=fixture.base,
        fetch=False,
    )
    assert set(expected) == {"US1"}
    assert expected["US1"].kind is LandedKind.ATTESTED

    _replace_spec_text(
        fixture.root,
        ATTESTED_TRIO,
        "state: landed",
        "state: ready",
    )
    _replace_spec_text(
        fixture.root,
        ATTESTED_TRIO,
        "all original IDs execute successfully in each stage",
        "all original IDs execute successfully and exactly in each stage",
    )
    _commit_candidate(fixture)
    with pytest.raises(ValueError, match="landed story identity changed"):
        _validate_landed_fingerprints(
            fixture.root,
            fixture.base,
            [ATTESTED_TRIO],
            "specs",
        )


def test_work_graph_and_story_disappearance_refuse(tmp_path: Path) -> None:
    fixture = _new_fixture(tmp_path)
    _make_mixed_base(fixture)
    _replace_spec_text(
        fixture.root,
        MIXED_TRIO,
        "US1:\n  depends_on: []",
        "US1:\n  depends_on: [US2]",
    )
    _commit_candidate(fixture)
    with pytest.raises(ValueError, match="landed story identity changed"):
        _validate_landed_fingerprints(
            fixture.root,
            fixture.base,
            [MIXED_TRIO],
            "specs",
        )

    _run_local_git(fixture.root, "reset", "--hard", fixture.base)
    _replace_spec_text(
        fixture.root,
        MIXED_TRIO,
        "### User Story 4 - A final evidence packet",
        "### Removed User Story 4 - A final evidence packet",
    )
    _commit_candidate(fixture)
    with pytest.raises(ValueError, match="landed story identity disappeared"):
        _validate_landed_fingerprints(
            fixture.root,
            fixture.base,
            [MIXED_TRIO],
            "specs",
        )


def test_sha_shaped_origin_ref_and_incomplete_history_refuse(
    tmp_path: Path,
) -> None:
    fixture = _new_fixture(tmp_path)
    _make_mixed_base(fixture)
    _refine_new_unlanded_story(fixture)
    _candidate(fixture)
    _run_local_git(
        fixture.root,
        "update-ref",
        f"refs/remotes/origin/{fixture.base}",
        fixture.tested,
    )
    with pytest.raises(ValueError, match="ambiguous landing reference"):
        _validate_landed_fingerprints(
            fixture.root,
            fixture.base,
            [MIXED_TRIO],
            "specs",
        )

    shallow = tmp_path / "shallow"
    subprocess.run(
        [
            "git",
            "clone",
            "--depth",
            "1",
            f"file://{fixture.root}",
            str(shallow),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    base = _git(shallow, "rev-parse", "HEAD")
    with pytest.raises(ValueError, match="incomplete landing history"):
        _validate_landed_fingerprints(
            shallow,
            base,
            [MIXED_TRIO],
            "specs",
        )


def test_reader_failure_malformed_fact_and_missing_key_fail_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = _new_fixture(tmp_path)
    _make_mixed_base(fixture)

    def unavailable(*args, **kwargs):
        raise RuntimeError("lookup refused")

    monkeypatch.setattr(
        "scripts.ci_evidence.planning_only.landed_facts", unavailable
    )
    with pytest.raises(ValueError, match="landing facts unavailable"):
        _validate_landed_fingerprints(
            fixture.root,
            fixture.base,
            [MIXED_TRIO],
            "specs",
        )
    monkeypatch.undo()

    monkeypatch.setattr(
        "scripts.ci_evidence.planning_only.landed_facts",
        lambda *args, **kwargs: {"US1": object()},
    )
    with pytest.raises(ValueError, match="malformed landing identity"):
        _validate_landed_fingerprints(
            fixture.root,
            fixture.base,
            [MIXED_TRIO],
            "specs",
        )
    monkeypatch.undo()

    real_git = landed_reader._git
    commands: list[tuple[str, ...]] = []

    def recording_git(cwd: Path, *arguments: str) -> str:
        commands.append(arguments)
        return real_git(cwd, *arguments)

    monkeypatch.setattr(landed_reader, "_git", recording_git)
    _replace_spec_text(
        fixture.root,
        MIXED_TRIO,
        "distinguish physical ancestry from acceptance",
        "distinguish exact physical ancestry from acceptance",
    )
    _commit_candidate(fixture)
    with pytest.raises(ValueError, match="landed story identity changed"):
        _validate_landed_fingerprints(
            fixture.root,
            fixture.base,
            [MIXED_TRIO],
            "specs",
        )
    assert commands
    assert not any(
        arguments and arguments[0] in {"fetch", "update-ref", "push"}
        for arguments in commands
    )


def test_route_names_failed_landing_history_and_does_not_fallback(
    tmp_path: Path,
) -> None:
    fixture = _new_fixture(tmp_path)
    _make_mixed_base(fixture)
    _refine_new_unlanded_story(fixture)
    _candidate(fixture)
    shallow = tmp_path / "shallow-route"
    subprocess.run(
        [
            "git",
            "clone",
            "--depth",
            "1",
            f"file://{fixture.root}",
            str(shallow),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        [
            "git",
            "-C",
            str(shallow),
            "fetch",
            "--depth",
            "1",
            "origin",
            REVIEWED_REVISION,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    shallow_fixture = Fixture(
        shallow,
        _git(shallow, "rev-parse", "HEAD"),
        "",
        "",
    )
    _refine_new_unlanded_story(shallow_fixture)
    shallow_fixture.source = _commit(shallow, "shallow planning candidate")
    shallow_fixture.tested = shallow_fixture.source
    event = _event_file(
        tmp_path / "shallow-event",
        "push",
        shallow_fixture,
    )
    result = _route(
        tmp_path,
        shallow_fixture,
        "push",
        event,
        env=_route_env(tmp_path),
    )
    assert result.returncode == 2, result.output
    assert result.report["route"] == "planning_checks"
    assert result.report["verdict"] == "fail"
    assert result.report["failed_check"] == (
        "supported planning validation and release reconciliation"
    )
    assert "incomplete landing history" in result.report["reason"]
    assert "fallback" not in result.report


def test_release_landing_guard_still_rejects_invalid_release(
    tmp_path: Path,
) -> None:
    fixture = _new_fixture(tmp_path)
    dag_path = fixture.root / RELEASE_DIR / "release-dag.json"
    dag = json.loads(dag_path.read_text(encoding="utf-8"))
    dag["epics"][0]["trio_sha256"]["spec.md"] = "0" * 64
    dag_path.write_text(json.dumps(dag), encoding="utf-8")
    directory = dag["epics"][0]["directory"]
    pattern = re.compile(r"stale trio hash")
    with pytest.raises(ValueError, match=pattern):
        _validate_release(
            fixture.root,
            fixture.base,
            [directory],
            "specs",
        )
