"""US1: bounded reviewed paths route to targeted admission."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.ci_evidence.test_lanes import _family_for, classify_records

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts/ci_evidence/test_lanes.py"
POLICY = REPO / "scripts/ci_evidence/test-lanes.json"


def _write(path: Path, document: object) -> None:
    path.write_text(json.dumps(document, sort_keys=True, indent=2) + "\n")


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(repo), *args], text=True, cwd=repo
    ).strip()


def _event(path: Path, event_type: str, base: str, head: str, digest: str) -> Path:
    if event_type == "ambiguous-event":
        base = "f" * 40
    elif event_type == "stale-policy":
        digest = "stale"
    if event_type in {"ambiguous-event", "stale-policy"}:
        event_type = "pull_request"
    if event_type == "pull_request":
        payload = {
            "pull_request": {"base": {"sha": base}, "head": {"sha": head}},
            "policy_digest": digest,
        }
    elif event_type == "merge_group":
        payload = {"merge_group": {"base_sha": base, "head_sha": head}, "policy_digest": digest}
    else:
        raise ValueError(event_type)
    event = path / "event.json"
    _write(event, payload)
    return event


def _select(
    repo: Path, work: Path, base: str, head: str = "", event_type: str = "pull_request"
) -> tuple[subprocess.CompletedProcess[str], dict, Path]:
    head = head or _git(repo, "rev-parse", "HEAD")
    digest = hashlib.sha256((repo / "scripts/ci_evidence/test-lanes.json").read_bytes()).hexdigest()
    if event_type == "malformed":
        event = work / "event.json"
        event.write_text("{", encoding="utf-8")
    else:
        event = _event(work, event_type, base, head, digest)
    output = work / "selection.json"
    process = subprocess.run(
        [sys.executable, str(SCRIPT), "select", "--repo", str(repo),
         "--event-json", str(event), "--base", base, "--head", head,
         "--output", str(output)],
        capture_output=True,
        text=True,
        cwd=REPO,
    )
    document = json.loads(output.read_text(encoding="utf-8")) if output.exists() else {}
    return process, document, output


def _fixture(tmp_path: Path, initial: dict[str, str] | None = None,
             changes: dict[str, str] | None = None) -> tuple[Path, str, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "fixture"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "fixture@example.test"], cwd=repo, check=True)
    policy = repo / "scripts/ci_evidence/test-lanes.json"
    policy.parent.mkdir(parents=True)
    policy.write_bytes(POLICY.read_bytes())
    for relative, content in (initial or {}).items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "base"], cwd=repo, check=True)
    base = _git(repo, "rev-parse", "HEAD")
    for relative, content in (changes or {}).items():
        target = repo / relative
        if content:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        else:
            target.unlink(missing_ok=True)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "head"], cwd=repo, check=True)
    return repo, base, _git(repo, "rev-parse", "HEAD")


CASES = {
    "source-test-doc": (None, {
        "factory/mergequeue/classify.py": "x = 1\n",
        "factory/notify/service.py": "y = 2\n",
        "factory/usage/aggregate.py": "z = 3\n",
        "tests/test_228_new_direct.py": "def test_added():\n    assert True\n",
        "docs/ci/test-strategy.md": "updated",
    }, {"validator": False, "container": False, "all_extended": False}),
    "shared-models": (None, {
        "factory/mergequeue/models.py": "value = 1\n",
        "factory/usage/models.py": "value = 2\n",
        "factory/usage/litellm_client.py": "value = 3\n",
        "factory/usage/__init__.py": "\n",
    }, {"validator": True, "container": False, "all_extended": False}),
    "specs-and-image": (None, {
        "specs/example/evidence.md": "evidence\n",
        "container/Dockerfile": "FROM scratch\n",
    }, {"validator": True, "container": True, "all_extended": False}),
    "governing-and-unknown": (None, {
        "pyproject.toml": "[tool.fixtures]\n",
        "factory/other/service.py": "value = 1\n",
    }, {"validator": True, "container": True, "all_extended": True}),
    "direct-versus-nested": (None, {
        "tests/test_ordinary.py": "def test_direct():\n    assert True\n",
        "tests/helpers/test_lookalike.py": "def test_nested():\n    assert True\n",
        "tests/helpers/conftest.py": "shared = 1\n",
        "factory/mergequeue/nested/conftest.py": "shared = 1\n",
    }, {"validator": True, "container": True, "all_extended": True}),
    "sensitive-deletion": ({
        "factory/usage/models.py": "old\n",
    }, {
        "factory/usage/models.py": "",
        "factory/usage/replacement.py": "new\n",
    }, {"validator": True, "container": False, "all_extended": False}),
    "unknown-to-routine-rename": ({"pyproject.toml": "governing\n"}, {
        "pyproject.toml": "",
        "factory/mergequeue/renamed.py": "governing\n",
    }, {"validator": True, "container": True, "all_extended": True}),
    "unknown-to-nested-routine-name": ({"pyproject.toml": "governing\n"}, {
        "pyproject.toml": "",
        "factory/mergequeue/renamed/test.py": "governing\n",
    }, {"validator": True, "container": True, "all_extended": True}),
}


@pytest.mark.parametrize("event_type", ["pull_request", "merge_group"])
@pytest.mark.parametrize("case", list(CASES))
def test_bound_patch_matrix_selects_independent_families(
    tmp_path: Path, case: str, event_type: str
) -> None:
    initial, changes, expected = CASES[case]
    repo, base, head = _fixture(tmp_path, initial, changes)
    result, selection, output = _select(repo, tmp_path, base, head, event_type)
    assert result.returncode == 0, result.stdout + result.stderr
    assert hashlib.sha256(output.read_bytes()).hexdigest()
    assert selection["run_routine"] is True
    assert selection["run_validator_corpus"] is expected["validator"]
    assert selection["run_container_image"] is expected["container"]
    assert selection["run_all_extended"] is expected["all_extended"]
    assert selection["identity_verified"] is not expected["all_extended"]
    policy = json.loads((repo / "scripts/ci_evidence/test-lanes.json").read_text(encoding="utf-8"))
    if expected["all_extended"]:
        assert set(selection["selected_families"]) == {
            family["id"] for family in policy["families"]
        }
    elif expected["validator"] or expected["container"]:
        assert selection["selected_families"]
    else:
        assert selection["selected_families"] == []
    assert set(selection["changed_paths"]) == set(changes)
    assert all(isinstance(selection[key], bool) for key in (
        "run_routine", "run_all_extended", "run_validator_corpus", "run_container_image"
    ))


def test_selector_union_does_not_erase_stricter_route(tmp_path: Path) -> None:
    repo, base, head = _fixture(tmp_path, None, {
        "factory/mergequeue/models.py": "shared\n",
        "factory/mergequeue/routine.py": "routine\n",
        "specs/evidence.md": "evidence\n",
    })
    _, selection, output = _select(repo, tmp_path, base, head)
    assert output.read_text(encoding="utf-8")
    assert selection["run_validator_corpus"] is True
    assert selection["run_container_image"] is False
    assert selection["run_all_extended"] is False


@pytest.mark.parametrize("failure", [
    "missing-commit", "ambiguous-event", "stale-policy", "malformed",
    "wrong-checkout", "dirty", "untracked",
])
def test_identity_failures_keep_all_extended_for_routine_path(
    tmp_path: Path, failure: str
) -> None:
    repo, base, head = _fixture(tmp_path, None, {"factory/usage/ordinary.py": "new\n"})
    if failure == "dirty":
        (repo / "factory/usage/dirty.py").write_text("dirty\n", encoding="utf-8")
        subprocess.run(["git", "add", "factory/usage/dirty.py"], cwd=repo, check=True)
    elif failure == "untracked":
        (repo / "factory/usage/untracked.py").write_text("untracked\n", encoding="utf-8")
    passed_base = "0" * 40 if failure == "missing-commit" else base
    passed_head = "1" * 40 if failure == "missing-commit" else head
    if failure == "wrong-checkout":
        passed_base, passed_head = head, base
    event_type = failure if failure in {"ambiguous-event", "stale-policy", "malformed"} else "pull_request"
    result, selection, output = _select(
        repo, tmp_path, passed_base, passed_head, event_type,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert selection["run_all_extended"] is True
    assert selection["run_validator_corpus"] is True
    assert selection["run_container_image"] is True
    assert selection["identity_verified"] is False
    reasons = " ".join(selection["reasons"])
    expected_reason = {
        "missing-commit": "not both locally available",
        "ambiguous-event": "event identity",
        "stale-policy": "policy digest",
        "malformed": "event JSON",
        "wrong-checkout": "checked-out commit",
        "dirty": "candidate source differs",
        "untracked": "candidate source differs",
    }[failure]
    assert expected_reason in reasons


def test_inventory_rejects_bad_identity_and_envelopes_complement(tmp_path: Path) -> None:
    original = json.loads(POLICY.read_text(encoding="utf-8"))
    assert len(original["families"]) == 6
    module = tmp_path / "scripts/ci_evidence/test_lanes.py"
    module.parent.mkdir(parents=True)
    module.write_bytes(SCRIPT.read_bytes())
    _write(module.with_name("test-lanes.json"), original)
    marker_names = [
        "extended_regression",
        "validator_corpus",
        "container_image",
        *original["live_markers"],
    ]
    marker_lines = "".join(f"  '{name}: fixture marker',\n" for name in marker_names)
    (tmp_path / "pyproject.toml").write_text(
        "[tool.pytest.ini_options]\nmarkers = [\n" + marker_lines + "]\n"
    )
    (tmp_path / ".gitignore").write_text("__pycache__/\n.pytest_cache/\n")
    for family in original["families"]:
        if family["id"] == "219-full-corpus-members":
            relative = "tests/test_219_validator_parity.py"
            code = (
                "import pytest\n\n"
                + "".join(f"@pytest.mark.{marker}\n" for marker in family["markers"])
                + '@pytest.mark.parametrize("case", ["specs"])\n'
                + "def test_full_corpus_member(case):\n    assert True\n\n"
            )
        else:
            relative, function_name = family["members"][0].split("::")
            code = (
                "import pytest\n\n"
                + "".join(f"@pytest.mark.{marker}\n" for marker in family["markers"])
                + f"def {function_name}():\n    assert True\n\n"
            )
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(code, encoding="utf-8")
    direct = tmp_path / "tests/test_new_direct.py"
    direct.parent.mkdir(parents=True, exist_ok=True)
    direct.write_text("def test_new_direct():\n    assert True\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "fixture"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "fixture@example.test"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "inventory"], cwd=tmp_path, check=True)
    inventory_path = tmp_path / "inventory.json"
    process = subprocess.run(
        [sys.executable, str(module), "inventory", "--repo", str(tmp_path),
         "--output", str(inventory_path)], capture_output=True, text=True, cwd=REPO,
    )
    assert process.returncode == 0, process.stdout + process.stderr
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    identities = [node["nodeid"] for node in inventory["nodes"]]
    assert identities and len(identities) == len(set(identities))
    assert len(inventory["roles"]["extended_regression"]) == 6
    assert any("test_new_direct" in node for node in inventory["roles"]["routine"])
    for envelope in inventory["envelopes"].values():
        selected = envelope["nodeids"]
        deselected = envelope["deselected"]
        assert not set(selected) & set(deselected)
        assert set(selected) | set(deselected) == set(identities)
    with pytest.raises((Exception,), match="duplicate node identities"):
        classify_records([{"nodeid": "tests/test_new_direct.py::test_selected"}] * 2, original)
    with pytest.raises((Exception,), match="undeclared extended test"):
        classify_records([{"nodeid": "foreign.py::test", "markers": original["families"][0]["markers"]}], original)


def test_new_direct_routine_test_executes(tmp_path: Path) -> None:
    target = tmp_path / "tests/test_228_new_direct.py"
    target.parent.mkdir(parents=True)
    target.write_text("def test_added():\n    assert True\n")
    process = subprocess.run(
        [sys.executable, "-m", "pytest", "-o", "addopts=", "-m", "not extended_regression", str(target)],
        capture_output=True, text=True, cwd=tmp_path,
    )
    assert process.returncode == 0, process.stdout + process.stderr
    assert "tests/test_228_new_direct.py ." in process.stdout
    assert "1 passed" in process.stdout


def test_family_definitions_are_unchanged() -> None:
    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    expected = [
        "219-full-corpus-members",
        "218-full-profiler",
        "089-real-corpus",
        "102-real-corpus",
        "133-real-corpus-parity",
        "container-real-images",
    ]
    assert [family["id"] for family in policy["families"]] == expected
    assert all("extended_regression" in family["markers"] for family in policy["families"])
