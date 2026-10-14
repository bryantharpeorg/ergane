"""Real pinned-base controls for planning landed-story protection."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

import pytest

import factory.workgraph.landed as landed_reader
from factory.workgraph.delta import fingerprint_for
from factory.workgraph.landed import LandedFact, LandedKind, landed_facts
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
    _new_fixture as _clone_fixture,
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


def _new_fixture(tmp_path: Path) -> Fixture:
    """Give these controls explicit pre-landing history and state."""
    fixture = _clone_fixture(tmp_path)
    # Retain current source bytes and historical objects for shallow controls,
    # but do not inherit real story landings as ancestors of the test baseline.
    _run_local_git(fixture.root, "checkout", "--orphan", "planning-fixture-base")
    for directory in (NEW_TRIO, ATTESTED_TRIO, MIXED_TRIO):
        path = fixture.root / "specs" / directory / "spec.md"
        text = path.read_text(encoding="utf-8")
        frontmatter, separator, body = text[4:].partition("\n---\n")
        assert text.startswith("---\n") and separator
        frontmatter, count = re.subn(
            r"(?m)^state: (?:ready|landed|deferred)$", "state: ready", frontmatter
        )
        assert count == 1
        path.write_text("---\n" + frontmatter + separator + body, encoding="utf-8")
        _update_spec_hash(fixture.root, directory)
    _base_commit(fixture, "explicit pre-landing planning fixture")
    return fixture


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
    declaration = "US2:\n  depends_on: []\n  implements:\n  - FR-003"
    assert declaration in text
    text = text.replace(
        declaration,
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
    for reference in ("refs/heads/ergane-buildout", "refs/remotes/origin/ergane-buildout"):
        _run_local_git(fixture.root, "update-ref", reference, fixture.tested)
    assert landed_facts(fixture.root, NEW_TRIO,
                        default_branch=fixture.base, fetch=False) == {}
    assert set(landed_facts(fixture.root, NEW_TRIO,
                            default_branch=fixture.tested, fetch=False)) == {"US1"}
    result = _route(
        tmp_path,
        fixture,
        event_name,
        _event_file(tmp_path / event_name, event_name, fixture),
        env=_route_env(tmp_path, pytest_status=97),
    )
    assert result.returncode == 0, result.output
    assert result.report["route"] == "planning_checks"
    assert result.report["verdict"] == "pass"
    assert result.report["base_commit"] == fixture.base
    base_text = _git(fixture.root, "show", f"{fixture.base}:specs/{NEW_TRIO}/spec.md")
    tested_text = _git(fixture.root, "show", f"{fixture.tested}:specs/{NEW_TRIO}/spec.md")
    assert fingerprint_for(base_text, "US1") != fingerprint_for(tested_text, "US1")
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
    _commit_candidate(fixture)
    base_text = _git(fixture.root, "show", f"{fixture.base}:specs/{MIXED_TRIO}/spec.md")
    tested_text = _git(fixture.root, "show", f"HEAD:specs/{MIXED_TRIO}/spec.md")
    assert fingerprint_for(base_text, "US1") == fingerprint_for(tested_text, "US1")
    assert fingerprint_for(base_text, "US2") != fingerprint_for(tested_text, "US2")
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
    shared_text = _git(fixture.root, "show", f"HEAD:specs/{MIXED_TRIO}/spec.md")
    for story in ("US1", "US2"):
        assert fingerprint_for(tested_text, story).components["fr_bodies"] != fingerprint_for(shared_text, story).components["fr_bodies"]
    with pytest.raises(ValueError, match="landed story identity changed"):
        _validate_landed_fingerprints(
            fixture.root,
            fixture.base,
            [MIXED_TRIO],
            "specs",
        )


@pytest.mark.parametrize("namespace", ["refs/heads/origin", "refs/tags/origin"])
def test_actual_reader_resolution_cannot_redirect_to_unlanded_ancestor(
    tmp_path: Path, namespace: str
) -> None:
    fixture = _new_fixture(tmp_path)
    unlanded = fixture.base
    _make_mixed_base(fixture)
    assert set(landed_facts(fixture.root, MIXED_TRIO,
                            default_branch=fixture.base, fetch=False)) == {"US1"}
    _replace_spec_text(fixture.root, MIXED_TRIO,
                       "distinguish physical ancestry from acceptance",
                       "distinguish exact physical ancestry from acceptance")
    _candidate(fixture)
    reference = f"{namespace}/{fixture.base}"
    _run_local_git(fixture.root, "update-ref", reference, unlanded)
    assert landed_reader._resolve_default_head(
        fixture.root, fixture.base, fetch=False
    ) == unlanded
    refs_before = _git(fixture.root, "show-ref")
    with pytest.raises(ValueError, match="ambiguous landing reference"):
        _validate_landed_fingerprints(fixture.root, fixture.base, [MIXED_TRIO], "specs")
    assert _git(fixture.root, "show-ref") == refs_before


def test_existing_unreadable_base_blob_is_not_a_new_spec(tmp_path: Path) -> None:
    fixture = _new_fixture(tmp_path)
    _make_mixed_base(fixture)
    _replace_spec_text(fixture.root, MIXED_TRIO,
                       "distinguish physical ancestry from acceptance",
                       "distinguish exact physical ancestry from acceptance")
    _candidate(fixture)
    blob = _git(fixture.root, "rev-parse", f"{fixture.base}:specs/{MIXED_TRIO}/spec.md")
    blob_path = fixture.root / ".git" / "objects" / blob[:2] / blob[2:]
    assert blob_path.is_file(), "control must remove the base blob, not mock a read"
    blob_path.unlink()
    assert int(_git(fixture.root, "rev-list", "--count", fixture.base)) > 0
    assert _git(fixture.root, "ls-tree", fixture.base, f"specs/{MIXED_TRIO}/spec.md")
    with pytest.raises(ValueError, match="base spec unavailable"):
        _validate_landed_fingerprints(fixture.root, fixture.base, [MIXED_TRIO], "specs")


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
        _run_local_git(fixture.root, "switch", "--detach", fixture.base)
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
    refs_before = _git(fixture.root, "show-ref")
    real_run = subprocess.run
    boundary_commands: list[str] = []

    def recording_run(arguments, *args, **kwargs):
        if arguments[:2] == ["git", "-C"]:
            boundary_commands.append(arguments[3])
        return real_run(arguments, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", recording_run)
    with pytest.raises(ValueError, match="landed story identity changed"):
        _validate_landed_fingerprints(
            fixture.root,
            fixture.base,
            [MIXED_TRIO],
            "specs",
        )
    monkeypatch.undo()
    assert _git(fixture.root, "show-ref") == refs_before
    assert boundary_commands
    assert set(boundary_commands) <= {"rev-parse", "rev-list", "show", "ls-tree", "remote", "log", "merge-base"}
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
    _git(shallow, "config", "user.email", "factory@example.invalid")
    _git(shallow, "config", "user.name", "Factory Fixture")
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


@pytest.mark.parametrize("event_name", ["pull_request", "merge_group", "push"])
def test_rendered_mixed_candidate_refines_only_committed_unlanded_story(
    tmp_path: Path, event_name: str
) -> None:
    fixture = _new_fixture(tmp_path)
    _make_mixed_base(fixture)
    _replace_spec_text(fixture.root, MIXED_TRIO,
                       "**Given** the fixed smaller-release catalogue and exact candidate manifest",
                       "**Given** the fixed smaller-release catalogue and an exact candidate manifest")
    _candidate(fixture)
    base_text = _git(fixture.root, "show", f"{fixture.base}:specs/{MIXED_TRIO}/spec.md")
    tested_text = _git(fixture.root, "show", f"HEAD:specs/{MIXED_TRIO}/spec.md")
    assert fingerprint_for(base_text, "US1") == fingerprint_for(tested_text, "US1")
    assert fingerprint_for(base_text, "US2") != fingerprint_for(tested_text, "US2")
    result = _route(tmp_path, fixture, event_name,
                    _event_file(tmp_path / event_name, event_name, fixture),
                    env=_route_env(tmp_path, pytest_status=97))
    assert result.returncode == 0, result.output
    assert result.report["route"] == "planning_checks"
    assert result.report["verdict"] == "pass"
    assert result.report["base_commit"] == fixture.base


def test_candidate_only_attestation_does_not_create_a_base_landing(tmp_path: Path) -> None:
    fixture = _new_fixture(tmp_path)
    _replace_spec_text(fixture.root, NEW_TRIO, "state: ready", "state: landed")
    _refine_new_unlanded_story(fixture)
    _commit_candidate(fixture)
    assert landed_facts(fixture.root, NEW_TRIO,
                        default_branch=fixture.base, fetch=False) == {}
    assert set(landed_facts(fixture.root, NEW_TRIO,
                            default_branch=_git(fixture.root, "rev-parse", "HEAD"),
                            fetch=False)) == {"US1"}
    _validate_landed_fingerprints(fixture.root, fixture.base, [NEW_TRIO], "specs")


def test_fixture_objects_stay_loose_when_git_repacks_after_every_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The unreadable-object controls unlink a loose object file, so it must exist.

    Git 2.54 made auto maintenance geometric, and on hosted runners its detached
    repack raced those controls. Forcing a foreground repack after every commit
    is the deterministic worst case of that race.
    """
    version = subprocess.run(["git", "--version"], capture_output=True, text=True, check=True)
    if tuple(int(part) for part in re.findall(r"\d+", version.stdout)[:2]) < (2, 52):
        pytest.skip("the geometric maintenance strategy arrived in Git 2.52")
    forced = {
        "maintenance.strategy": "geometric",
        "maintenance.autoDetach": "false",
        "maintenance.geometric-repack.auto": "-1",
    }
    monkeypatch.setenv("GIT_CONFIG_COUNT", str(len(forced)))
    for index, (key, value) in enumerate(forced.items()):
        monkeypatch.setenv(f"GIT_CONFIG_KEY_{index}", key)
        monkeypatch.setenv(f"GIT_CONFIG_VALUE_{index}", value)
    fixture = _new_fixture(tmp_path)
    _make_mixed_base(fixture)
    blob = _git(fixture.root, "rev-parse", f"{fixture.base}:specs/{MIXED_TRIO}/spec.md")
    for name in (blob, fixture.base):
        assert (fixture.root / ".git" / "objects" / name[:2] / name[2:]).is_file(), name


@pytest.mark.parametrize("missing", ["base", "ancestor"])
def test_unreadable_commit_history_is_not_an_empty_landing_set(tmp_path: Path, missing: str) -> None:
    fixture = _new_fixture(tmp_path)
    _make_mixed_base(fixture)
    commit = fixture.base if missing == "base" else _git(fixture.root, "rev-parse", f"{fixture.base}^")
    path = fixture.root / ".git" / "objects" / commit[:2] / commit[2:]
    assert path.is_file()
    path.unlink()
    with pytest.raises(ValueError, match="landing history unavailable"):
        _validate_landed_fingerprints(fixture.root, fixture.base, [MIXED_TRIO], "specs")


def test_failed_real_reader_git_log_is_named_and_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = _new_fixture(tmp_path)
    real_git = landed_reader._git

    def failed_log(cwd: Path, *arguments: str) -> str:
        if arguments[0] == "log":
            raise landed_reader.WorktreeError("unreadable landing log")
        return real_git(cwd, *arguments)

    monkeypatch.setattr(landed_reader, "_git", failed_log)
    with pytest.raises(ValueError, match="landing facts unavailable.*unreadable landing log"):
        _validate_landed_fingerprints(fixture.root, fixture.base, [NEW_TRIO], "specs")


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


@pytest.mark.parametrize("landing", ["observed", "historical", "rescued", "attested"])
@pytest.mark.parametrize("mutation", ["criterion", "requirement", "graph", "remove"])
def test_every_landing_provenance_protects_every_fingerprint_component(
    tmp_path: Path, landing: str, mutation: str
) -> None:
    fixture = _new_fixture(tmp_path)
    if landing == "attested":
        _replace_spec_text(fixture.root, NEW_TRIO, "state: ready", "state: landed")
        _base_commit(fixture, "existing attestation")
    else:
        subject = {
            "observed": f"{NEW_TRIO}/us1: US1 (#236)",
            "historical": f"Merge branch 'factory/{NEW_TRIO}/us1' into main",
            "rescued": f"Recovered work\n\nRescue: {NEW_TRIO}/us1: US1",
        }[landing]
        if landing == "historical":
            _run_local_git(fixture.root, "switch", "-c", "factory/history/us1")
            _empty_landing(fixture, "node output")
            _run_local_git(fixture.root, "switch", "--detach", fixture.base)
            _run_local_git(fixture.root, "merge", "--no-ff", "factory/history/us1", "-m", subject)
            fixture.base = _git(fixture.root, "rev-parse", "HEAD")
        else:
            _empty_landing(fixture, subject)
            fixture.base = _git(fixture.root, "rev-parse", "HEAD")
    expected = {"US1": LandedFact("US1", fixture.base, LandedKind(landing))}
    assert landed_facts(fixture.root, NEW_TRIO,
                        default_branch=fixture.base, fetch=False) == expected
    if mutation == "criterion":
        _refine_new_unlanded_story(fixture)
    elif mutation == "requirement":
        _replace_spec_text(fixture.root, NEW_TRIO,
                           "MUST use the supported landing reader",
                           "MUST always use the supported landing reader")
    elif mutation == "graph":
        _replace_spec_text(fixture.root, NEW_TRIO,
                           "US1:\n", "US1:\n  timeout: 601\n")
    else:
        _replace_spec_text(fixture.root, NEW_TRIO,
                           "### User Story 1 -", "### Removed User Story 1 -")
    _commit_candidate(fixture)
    reason = "disappeared" if mutation == "remove" else "changed"
    with pytest.raises(ValueError, match=f"landed story identity {reason}.*{NEW_TRIO}:US1"):
        _validate_landed_fingerprints(fixture.root, fixture.base, [NEW_TRIO], "specs")


@pytest.mark.parametrize("removal", ["unlanded-story", "whole-spec"])
def test_existing_unlanded_keys_cannot_disappear(tmp_path: Path, removal: str) -> None:
    fixture = _new_fixture(tmp_path)
    assert landed_facts(fixture.root, NEW_TRIO,
                        default_branch=fixture.base, fetch=False) == {}
    if removal == "unlanded-story":
        _replace_spec_text(fixture.root, NEW_TRIO,
                           "### User Story 1 -", "### Removed User Story 1 -")
    else:
        (fixture.root / "specs" / NEW_TRIO / "spec.md").unlink()
    _commit_candidate(fixture)
    with pytest.raises(ValueError, match="landed story identity disappeared"):
        _validate_landed_fingerprints(fixture.root, fixture.base, [NEW_TRIO], "specs")


def test_genuinely_absent_base_spec_allows_new_trio(tmp_path: Path) -> None:
    fixture = _new_fixture(tmp_path)
    spec = fixture.root / "specs" / NEW_TRIO / "spec.md"
    content = spec.read_text(encoding="utf-8")
    spec.unlink()
    _base_commit(fixture, "before new trio admission")
    assert not _git(fixture.root, "ls-tree", fixture.base, f"specs/{NEW_TRIO}/spec.md")
    spec.write_text(content, encoding="utf-8")
    _commit_candidate(fixture)
    _validate_landed_fingerprints(fixture.root, fixture.base, [NEW_TRIO], "specs")


@pytest.mark.parametrize("bad_fact", ["not-mapping", "unknown-key", "wrong-key", "bad-sha", "bad-kind", "candidate-commit"])
def test_returned_landing_identities_must_be_valid_base_facts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad_fact: str
) -> None:
    fixture = _new_fixture(tmp_path)
    _make_mixed_base(fixture)
    _refine_new_unlanded_story(fixture)
    _candidate(fixture)
    facts = {
        "not-mapping": None,
        "unknown-key": {"US99": LandedFact("US99", fixture.base, LandedKind.OBSERVED)},
        "wrong-key": {"US1": LandedFact("US2", fixture.base, LandedKind.OBSERVED)},
        "bad-sha": {"US1": LandedFact("US1", "not-a-sha", LandedKind.OBSERVED)},
        "bad-kind": {"US1": LandedFact("US1", fixture.base, "invented")},
        "candidate-commit": {"US1": LandedFact("US1", fixture.tested, LandedKind.OBSERVED)},
    }[bad_fact]
    monkeypatch.setattr("scripts.ci_evidence.planning_only.landed_facts", lambda *a, **kw: facts)
    with pytest.raises(ValueError, match="malformed landing identity"):
        _validate_landed_fingerprints(fixture.root, fixture.base, [MIXED_TRIO], "specs")


@pytest.mark.parametrize("event_name", ["pull_request", "merge_group", "push"])
@pytest.mark.parametrize("failure", ["branch-alias", "tag-alias", "unreadable-blob", "landed-drift"])
def test_rendered_boundary_keeps_landing_refusals_failed(
    tmp_path: Path, event_name: str, failure: str
) -> None:
    fixture = _new_fixture(tmp_path)
    unlanded = fixture.base
    _make_mixed_base(fixture)
    _replace_spec_text(fixture.root, MIXED_TRIO,
                       "distinguish physical ancestry from acceptance",
                       "distinguish exact physical ancestry from acceptance")
    _candidate(fixture)
    if failure.endswith("alias"):
        namespace = "refs/heads" if failure == "branch-alias" else "refs/tags"
        _run_local_git(fixture.root, "update-ref", f"{namespace}/origin/{fixture.base}", unlanded)
        reason = "ambiguous landing reference"
    elif failure == "unreadable-blob":
        blob = _git(fixture.root, "rev-parse", f"{fixture.base}:specs/{MIXED_TRIO}/spec.md")
        path = fixture.root / ".git" / "objects" / blob[:2] / blob[2:]
        assert path.is_file()
        path.unlink()
        reason = "base spec unavailable"
    else:
        reason = "landed story identity changed"
    result = _route(tmp_path, fixture, event_name,
                    _event_file(tmp_path / event_name, event_name, fixture),
                    env=_route_env(tmp_path, pytest_status=97))
    assert result.returncode == 2, result.output
    assert result.report["route"] == "planning_checks"
    assert result.report["verdict"] == "fail"
    assert result.report["failed_check"] == "supported planning validation and release reconciliation"
    assert reason in result.report["reason"]
    assert "fallback" not in result.report
