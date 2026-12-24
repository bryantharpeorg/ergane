"""US4: measured test lanes retain complete exact-candidate proof."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml

from scripts.ci_evidence import test_lanes as lanes

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts/ci_evidence/test_lanes.py"
POLICY = REPO / "scripts/ci_evidence/test-lanes.json"
REGRESSION = REPO / ".github/workflows/regression.yml"
RELEASE = REPO / ".github/workflows/release.yml"


def _run(*args: object, cwd: Path = REPO) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(repo), *args], text=True
    ).strip()


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write(path: Path, document: object) -> None:
    path.write_text(json.dumps(document, sort_keys=True, indent=2) + "\n")


def _events(work: Path, base: str, head: str, digest: str) -> Path:
    path = work / "event.json"
    _write(
        path,
        {
            "pull_request": {"base": {"sha": base}, "head": {"sha": head}},
            "policy_digest": digest,
        },
    )
    return path


def _fixture_repo(tmp_path: Path, changed: str) -> tuple[Path, str, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "fixture"], cwd=repo, check=True)
    subprocess.run(
        ["git", "config", "user.email", "fixture@example.test"], cwd=repo, check=True
    )
    destination = repo / "scripts/ci_evidence/test-lanes.json"
    destination.parent.mkdir(parents=True)
    destination.write_bytes(POLICY.read_bytes())
    (repo / "anchor.txt").write_text("base\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "base"], cwd=repo, check=True)
    base = _git(repo, "rev-parse", "HEAD")
    target = repo / changed
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("changed\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "head"], cwd=repo, check=True)
    return repo, base, _git(repo, "rev-parse", "HEAD")


def test_policy_names_only_measured_post_us3_families() -> None:
    policy = _json(POLICY)
    assert policy["accepted_us3_revision"] == (
        "339c9dcd93b01a2edbf11b3f41072ec964584786"
    )
    families = {family["id"]: family for family in policy["families"]}
    assert set(families) == {
        "219-full-corpus-members",
        "218-full-profiler",
        "089-real-corpus",
        "102-real-corpus",
        "133-real-corpus-parity",
        "container-real-images",
    }
    for family in families.values():
        assert family["owner"] and family["rationale"]
        evidence = family["post_us3_evidence"]
        assert evidence["revision"] == policy["accepted_us3_revision"]
        assert len(evidence["seconds"]) == 2
        assert all(value > 0 for value in evidence["seconds"])
        assert evidence["source_sha256"]
        assert family["complete_regression_route"]


@pytest.fixture(scope="module")
def inventory(tmp_path_factory: pytest.TempPathFactory) -> dict:
    output = tmp_path_factory.mktemp("test-lanes") / "inventory.json"
    result = _run("inventory", "--repo", REPO, "--output", output)
    assert result.returncode == 0, result.stdout + result.stderr
    return _json(output)


def test_inventory_partitions_exact_nodes_and_execution_envelopes(inventory: dict) -> None:
    nodes = inventory["nodes"]
    identities = [node["nodeid"] for node in nodes]
    assert identities and len(identities) == len(set(identities))
    roles = inventory["roles"]
    assert set(roles) == {"routine", "extended_regression", "live"}
    assert set().union(*map(set, roles.values())) == set(identities)
    assert not (set(roles["routine"]) & set(roles["extended_regression"]))
    assert not (set(roles["routine"]) & set(roles["live"]))
    assert not (set(roles["extended_regression"]) & set(roles["live"]))

    envelopes = inventory["envelopes"]
    assert set(envelopes["routine"]["nodeids"]) == (
        set(roles["routine"]) | set(roles["live"])
    )
    assert set(envelopes["complete"]["nodeids"]) == set(identities)
    for name, category in (
        ("validator", "validator_corpus"),
        ("container", "container_image"),
    ):
        selected = {
            node["nodeid"]
            for node in nodes
            if category in node["markers"]
        }
        assert set(envelopes[name]["nodeids"]) == (
            set(roles["routine"]) | set(roles["live"]) | selected
        )
        assert set(envelopes[name]["deselected"]) == set(identities) - set(
            envelopes[name]["nodeids"]
        )


def test_old_gh_expectation_is_bound_to_the_existing_poller(inventory: dict) -> None:
    from scripts.ci_evidence import test_lanes

    prefix = "tests/test_gh_argv_contract.py::"
    old = prefix + "test_poller_json_field_set_is_validated_as_a_set_from_the_value_it_sends"
    new = prefix + "test_new_control"
    records = inventory["nodes"] + [{"nodeid": new, "markers": [], "static_skip_reasons": []}]
    nodes = {n["nodeid"]: n for n in test_lanes.classify_records(records, _json(POLICY))}
    reason = "environment's gh is behind the tree"
    assert reason in nodes[old]["static_skip_reasons"]
    assert reason not in nodes[new]["static_skip_reasons"]


def test_demo_credential_skips_bind_only_to_the_existing_demo_node(
    inventory: dict,
) -> None:
    from scripts.ci_evidence import test_lanes

    nodeid = (
        "tests/test_109_us2_demo_compose.py::"
        "test_demo_project_comes_up_and_install_verify_passes_inside_it"
    )
    reasons = [
        "UPSTREAM_MODEL_API_KEY is not set; cannot run live integration",
        "GH_TOKEN is not set; cannot run live integration",
    ]
    policy, _ = test_lanes.load_policy(REPO)
    entry = policy["expected_live_skips"][nodeid]
    assert entry["reasons"] == reasons
    assert entry["environment"]

    records = copy.deepcopy(inventory["nodes"])
    records.append({
        "nodeid": "tests/test_109_us2_demo_compose.py::test_fixture_foreign_live_node",
        "markers": ["live_proxy"],
        "static_skip_reasons": [],
    })
    nodes = {node["nodeid"]: node for node in test_lanes.classify_records(records, policy)}
    assert set(reasons) <= set(nodes[nodeid]["static_skip_reasons"])
    assert nodes[nodeid]["role"] == "live"
    assert nodes[nodeid]["live_marker"] == "live_proxy"
    assert not any(
        reason in node["static_skip_reasons"]
        for reason in reasons
        for node in nodes.values() if node["nodeid"] != nodeid
    )


@pytest.mark.parametrize("reason", [
    "UPSTREAM_MODEL_API_KEY is not set; cannot run live integration",
    "GH_TOKEN is not set; cannot run live integration",
])
def test_demo_credential_skips_pass_outcome_validation_with_complete_phases(
    inventory: dict, reason: str
) -> None:
    from scripts.ci_evidence import test_lanes

    nodeid = (
        "tests/test_109_us2_demo_compose.py::"
        "test_demo_project_comes_up_and_install_verify_passes_inside_it"
    )
    policy, _ = test_lanes.load_policy(REPO)
    classified = test_lanes.classify_records(copy.deepcopy(inventory["nodes"]), policy)
    nodes = [node for node in classified if node["nodeid"] == nodeid]
    phases = _demo_phase_events(nodeid, reason)
    failures: list[str] = []
    assert test_lanes._result_outcomes(nodes, phases, failures) == {nodeid: "skipped"}
    assert failures == []


@pytest.mark.parametrize("case", [
    "unrelated-reason",
    "foreign-live-node",
    "incomplete-phases",
])
def test_demo_credential_policy_rejects_unexpected_or_incomplete_skips(
    inventory: dict, case: str
) -> None:
    from scripts.ci_evidence import test_lanes

    nodeid = (
        "tests/test_109_us2_demo_compose.py::"
        "test_demo_project_comes_up_and_install_verify_passes_inside_it"
    )
    reason = (
        "a new unrelated live prerequisite is unavailable"
        if case == "unrelated-reason" else
        "UPSTREAM_MODEL_API_KEY is not set; cannot run live integration"
    )
    policy, _ = test_lanes.load_policy(REPO)
    records = copy.deepcopy(inventory["nodes"])
    if case == "foreign-live-node":
        nodeid = "tests/test_109_us2_demo_compose.py::test_fixture_foreign_live_node"
        records.append({
            "nodeid": nodeid,
            "markers": ["live_proxy"],
            "static_skip_reasons": [],
        })
    classified = test_lanes.classify_records(records, policy)
    nodes = [node for node in classified if node["nodeid"] == nodeid]
    phases = _demo_phase_events(nodeid, reason, complete=case != "incomplete-phases")
    failures: list[str] = []
    test_lanes._result_outcomes(nodes, phases, failures)
    expected = (
        f"unexpectedly skipped result for {nodeid}: {reason}"
        if case != "incomplete-phases" else
        f"incomplete phase results for {nodeid}"
    )
    assert expected in failures


def _demo_phase_events(
    nodeid: str, reason: str, *, complete: bool = True
) -> list[dict]:
    events = [
        {"nodeid": nodeid, "phase": "setup", "outcome": "passed"},
        {"nodeid": nodeid, "phase": "call", "outcome": "skipped", "skip_reason": reason},
    ]
    if complete:
        events.append({"nodeid": nodeid, "phase": "teardown", "outcome": "passed"})
    return events


def test_unclassified_tests_default_to_routine_and_blanket_markers_refuse(
    inventory: dict,
) -> None:
    from scripts.ci_evidence import test_lanes

    policy, _ = test_lanes.load_policy(REPO)
    records = copy.deepcopy(inventory["nodes"])
    records.append(
        {
            "nodeid": "tests/test_container_image_builds.py::test_new_ordinary_control",
            "markers": [],
            "static_skip_reasons": [],
        }
    )
    classified = test_lanes.classify_records(records, policy)
    added = next(node for node in classified if node["nodeid"].endswith("ordinary_control"))
    assert added["role"] == "routine"

    blanket = copy.deepcopy(records)
    added_blanket = blanket[-1]
    added_blanket["markers"] = ["extended_regression", "container_image"]
    with pytest.raises(test_lanes.Refusal, match="undeclared extended"):
        test_lanes.classify_records(blanket, policy)


def test_member_family_is_dynamic_and_every_cheap_219_control_is_routine(
    inventory: dict,
) -> None:
    members = sorted(
        path.name
        for path in (REPO / "specs").iterdir()
        if (path / "spec.md").is_file()
    )
    prefix = "tests/test_219_validator_parity.py::test_full_corpus_member["
    observed = sorted(
        node["nodeid"][len(prefix) : -1]
        for node in inventory["nodes"]
        if node["nodeid"].startswith(prefix)
    )
    assert observed == members
    parity = [
        node
        for node in inventory["nodes"]
        if node["nodeid"].startswith("tests/test_219_validator_parity.py::")
    ]
    assert parity
    assert all(
        node["role"] == ("extended_regression" if node["nodeid"].startswith(prefix) else "routine")
        for node in parity
    )


@pytest.mark.parametrize(
    ("changed", "validator", "image", "all_extended"),
    [
        ("factory/roadmap/models.py", True, False, False),
        ("container/Dockerfile", False, True, False),
        ("unclassified/new.file", True, True, True),
    ],
)
def test_selector_binds_git_event_policy_and_fails_closed(
    tmp_path: Path,
    changed: str,
    validator: bool,
    image: bool,
    all_extended: bool,
) -> None:
    repo, base, head = _fixture_repo(tmp_path, changed)
    output = tmp_path / "selection.json"
    event = _events(tmp_path, base, head, _sha(POLICY))
    result = _run(
        "select", "--repo", repo, "--event-json", event,
        "--base", base, "--head", head, "--output", output,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    selected = _json(output)
    assert selected["run_routine"] is True
    assert selected["run_validator_corpus"] is validator
    assert selected["run_container_image"] is image
    assert selected["run_all_extended"] is all_extended
    assert selected["candidate"] == {
        "commit": head,
        "tree": _git(repo, "rev-parse", f"{head}^{{tree}}"),
    }
    assert selected["base"] == base and selected["head"] == head
    assert selected["event_sha256"] == _sha(event)
    assert selected["policy_digest"] == _sha(POLICY)
    assert all(isinstance(value, bool) for key, value in selected.items() if key.startswith("run_"))


@pytest.mark.parametrize("mismatch", ["event", "dirty", "untracked", "missing-event", "malformed-event"])
def test_selector_uses_all_extended_when_identity_is_ambiguous(
    tmp_path: Path, mismatch: str,
) -> None:
    repo, base, head = _fixture_repo(tmp_path, "factory/roadmap/models.py")
    event = _events(tmp_path, base, "f" * 40 if mismatch == "event" else head, _sha(POLICY))
    if mismatch == "missing-event":
        event.unlink()
    elif mismatch == "malformed-event":
        event.write_text("{")
    if mismatch == "dirty":
        (repo / "factory/roadmap/models.py").write_text("uncommitted source\n")
    if mismatch == "untracked":
        (repo / "conftest.py").write_text("def pytest_runtest_call(item):\n    assert False\n")
    output = tmp_path / "selection.json"
    result = _run(
        "select", "--repo", repo, "--event-json", event,
        "--base", base, "--head", head, "--output", output,
    )
    assert result.returncode == 0
    selection = _json(output)
    assert selection["run_routine"] is True
    assert selection["run_all_extended"] is True
    assert selection["run_validator_corpus"] is True
    assert selection["run_container_image"] is True
    reason = "event" if "event" in mismatch else "candidate source differs"
    assert reason in " ".join(selection["reasons"])


def _complete_qualification_fixture(
    tmp_path: Path, *, skip_phase: str | None = None, routine_marker: str = "",
    collection_hook: str = "",
) -> dict[str, Path | str]:
    """Execute every test in a small real repository, with no verifier exemption."""
    repo = tmp_path / "candidate"
    repo.mkdir()
    module = repo / "scripts/ci_evidence/test_lanes.py"
    module.parent.mkdir(parents=True)
    module.write_bytes(SCRIPT.read_bytes())
    policy = _json(POLICY)
    policy["families"] = [
        family for family in policy["families"]
        if family["id"] in {"container-real-images", "089-real-corpus"}
    ]
    if skip_phase is not None:
        policy["expected_deterministic_skips"].append({
            "nodeid_prefix": "tests/test_routine.py::test_routine_one",
            "reason_contains": "declared fixture skip",
            "environment": "This committed fixture deliberately exercises expected non-execution.",
        })
    _write(module.with_name("test-lanes.json"), policy)
    markers = policy["lane_markers"] + policy["live_markers"]
    (repo / "pyproject.toml").write_text(
        "[tool.pytest.ini_options]\nmarkers = "
        + json.dumps([name + ": fixture marker" for name in markers]) + "\n"
    )
    (repo / ".gitignore").write_text("__pycache__/\n.pytest_cache/\n")
    (repo / "tests").mkdir()
    for family in policy["families"]:
        for member in family["members"]:
            relative, name = member.split("::")
            test_file = repo / relative
            code = test_file.read_text() if test_file.exists() else "import pytest\n\n"
            code += "".join(f"@pytest.mark.{marker}\n" for marker in family["markers"])
            code += f"def {name}():\n    assert True\n\n"
            test_file.write_text(code)
    routine = "import pytest\n\n" + routine_marker
    if skip_phase == "setup":
        routine += "@pytest.mark.skip(reason='declared fixture skip')\n"
    routine += "def test_routine_one():\n"
    routine += ("    pytest.skip('declared fixture skip')\n" if skip_phase == "call"
                else "    assert True\n")
    routine += "\ndef test_routine_two():\n    assert True\n"
    (repo / "tests/test_routine.py").write_text(routine)
    if collection_hook:
        (repo / "conftest.py").write_text(collection_hook)
    _git(repo, "init", "-q", "--initial-branch=fixture")
    _git(repo, "config", "user.name", "fixture")
    _git(repo, "config", "user.email", "fixture@example.test")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "complete fixture candidate")
    paths = {name: tmp_path / filename for name, filename in (
        ("inventory", "inventory.json"), ("results", "results.json"),
        ("junit", "junit.xml"), ("summary", "summary.txt"), ("status", "status"),
    )}
    collected = _run("inventory", "--repo", repo, "--output", paths["inventory"], cwd=repo)
    assert collected.returncode == 0, collected.stdout + collected.stderr
    environment = dict(os.environ)
    environment.pop("PYTEST_ADDOPTS", None)
    environment.pop("CODEX_HOME", None)
    environment.update(GITHUB_RUN_ID="44", GITHUB_RUN_ATTEMPT="2", PYTHONPATH=str(repo))
    with paths["summary"].open("w") as stream:
        executed = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "scripts.ci_evidence.test_lanes",
             "--test-lanes-results", str(paths["results"]), "--junitxml", str(paths["junit"])],
            cwd=repo, env=environment, stdout=stream, stderr=subprocess.STDOUT,
        )
    paths["status"].write_text(str(executed.returncode) + "\n")
    assert executed.returncode == 0, paths["summary"].read_text()
    return {**paths, "repo": repo, "revision": _git(repo, "rev-parse", "HEAD"),
            "digest": _sha(module.with_name("test-lanes.json"))}


def _reseal_terminal(fixture: dict) -> None:
    """Keep independent corruptions from being rejected only by a stale hash."""
    results = _json(fixture["results"])
    text = fixture["summary"].read_text()
    prefix = "TEST_LANES_TERMINAL "
    lines = text.splitlines()
    packets = [index for index, line in enumerate(lines) if line.startswith(prefix)]
    assert len(packets) == 1
    packet = {"collection_sha256": results["collection_sha256"],
              "results_sha256": _sha(fixture["results"]), "exitstatus": results["pytest_exit_status"]}
    lines[packets[0]] = prefix + json.dumps(packet, sort_keys=True)
    fixture["summary"].write_text("\n".join(lines) + "\n")


def _verify_fixture(
    fixture: dict, output: Path, *, run_id: str = "44", attempt: int = 2,
) -> subprocess.CompletedProcess[str]:
    args = ["verify", "--repo", fixture["repo"]]
    for name in ("inventory", "results", "junit", "summary", "status"):
        args.extend(["--" + name, fixture[name]])
    return _run(*args, "--revision", fixture["revision"],
                "--policy-digest", fixture["digest"], "--run-id", run_id,
                "--run-attempt", attempt, "--output", output, cwd=fixture["repo"])


def test_collection_cannot_change_the_candidate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fixture = _complete_qualification_fixture(tmp_path, collection_hook=(
        "import os\nfrom pathlib import Path\n"
        "def pytest_collection_finish(session):\n"
        "    if os.environ.get('TEST_LANES_MUTATE_CANDIDATE') == '1':\n"
        "        p = Path(__file__).parent / 'tests/test_routine.py'\n"
        "        p.write_text(p.read_text().replace('assert True', 'assert False'))\n"
    ))
    passed = _verify_fixture(fixture, tmp_path / "positive.json")
    assert passed.returncode == 0 and "test-lanes" not in passed.stderr
    monkeypatch.setenv("TEST_LANES_MUTATE_CANDIDATE", "1")
    output = tmp_path / "changed.json"
    held = _verify_fixture(fixture, output)
    assert held.returncode == 1
    reason = "candidate source differs after independent collection"
    assert reason in _json(output)["reasons"]
    assert "test-lanes HOLD" in held.stderr and reason in held.stderr


def test_a_held_verdict_prints_a_bounded_list_of_its_reasons(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """The job log is what a reader opens first; the uploaded packet keeps every reason."""
    reasons = [f"reason-{index:03d}" for index in range(lanes.PRINTED_REASONS + 5)]
    monkeypatch.setattr(lanes, "verify", lambda *args: {"verdict": "HOLD", "reasons": reasons})
    names = ("repo", "inventory", "results", "junit", "summary", "status", "output")
    argv = [part for name in names for part in (f"--{name}", "x")]
    assert lanes.main(["verify", *argv, "--revision", "r", "--policy-digest", "d",
                       "--run-id", "1", "--run-attempt", "1"]) == lanes.HOLD_EXIT
    printed = capsys.readouterr().err
    assert f"{len(reasons)} reasons" in printed and "5 more" in printed
    assert [r for r in reasons if r in printed] == reasons[:lanes.PRINTED_REASONS]


@pytest.mark.parametrize("case", ["unexpected-live-reason", "inactive-skip-condition"])
def test_a_skip_requires_its_current_declared_expectation(tmp_path: Path, case: str) -> None:
    live = case == "unexpected-live-reason"
    fixture = _complete_qualification_fixture(
        tmp_path, skip_phase="setup" if live else None,
        routine_marker=("@pytest.mark.live_proxy\n" if live else
                        "@pytest.mark.skipif(False, reason='inactive environment')\n"),
    )
    assert _verify_fixture(fixture, tmp_path / "positive.json").returncode == 0
    results = _json(fixture["results"])
    nodeid = "tests/test_routine.py::test_routine_one"
    reason = "unrelated new skip" if live else "inactive environment"
    results["phases"] = [e for e in results["phases"]
                         if e["nodeid"] != nodeid or e["phase"] != "call"]
    event = next(e for e in results["phases"] if e["nodeid"] == nodeid and e["phase"] == "setup")
    event.update(outcome="skipped", skip_reason=reason)
    _write(fixture["results"], results)
    junit = ET.parse(fixture["junit"])
    for node in junit.getroot().iter("testcase"):
        if any(p.get("value") == nodeid for p in node.findall("./properties/property")):
            if node.find("skipped") is None:
                ET.SubElement(node, "skipped", message=reason)
    junit.write(fixture["junit"], encoding="utf-8", xml_declaration=True)
    _reseal_terminal(fixture)
    output = tmp_path / "unexpected-skip.json"
    assert _verify_fixture(fixture, output).returncode == 1
    assert "unexpectedly skipped result" in " ".join(_json(output)["reasons"])


def test_real_pytest_recorder_writes_exact_phases_junit_and_terminal(
    tmp_path: Path,
) -> None:
    fixture = _complete_qualification_fixture(tmp_path)
    packet = _json(fixture["results"])
    assert packet["workflow"] == {"run_id": "44", "run_attempt": 2}
    for nodeid in packet["collected_nodeids"]:
        assert [e["phase"] for e in packet["phases"] if e["nodeid"] == nodeid] == [
            "setup", "call", "teardown"
        ]
    assert all(event["outcome"] == "passed" for event in packet["phases"])
    properties = [item.get("value") for item in ET.parse(fixture["junit"]).getroot().findall(".//property")
                  if item.get("name") == "test_lanes_nodeid"]
    assert properties == packet["collected_nodeids"]
    terminal = fixture["summary"].read_text()
    assert packet["collection_sha256"] in terminal
    assert _sha(fixture["results"]) in terminal


@pytest.mark.parametrize("subset", ["one-routine", "all-families-minus-one-routine"])
def test_complete_verifier_refuses_consistently_sealed_subsets(tmp_path: Path, subset: str) -> None:
    """Even mutually consistent real artifacts must prove complete execution."""
    fixture = _complete_qualification_fixture(tmp_path)
    inventory = _json(fixture["inventory"])
    routine = inventory["roles"]["routine"][0]
    omitted = ({node["nodeid"] for node in inventory["nodes"]} - {routine}
               if subset == "one-routine" else {routine})
    inventory["nodes"] = [node for node in inventory["nodes"] if node["nodeid"] not in omitted]
    for field in ("roles", "selector_collections"):
        for ids in inventory[field].values():
            ids[:] = [nodeid for nodeid in ids if nodeid not in omitted]
    for envelope in inventory["envelopes"].values():
        for ids in envelope.values():
            ids[:] = [nodeid for nodeid in ids if nodeid not in omitted]
    remaining = [node["nodeid"] for node in inventory["nodes"]]
    digest = hashlib.sha256(json.dumps(sorted(remaining), separators=(",", ":")).encode()).hexdigest()
    inventory["collection_sha256"] = digest
    _write(fixture["inventory"], inventory)
    results = _json(fixture["results"])
    results["collected_nodeids"] = remaining
    results["collection_sha256"] = digest
    results["phases"] = [event for event in results["phases"] if event["nodeid"] not in omitted]
    _write(fixture["results"], results)
    junit = ET.parse(fixture["junit"])
    for suite in junit.getroot().iter("testsuite"):
        for case in list(suite.findall("testcase")):
            ids = [prop.get("value") for prop in case.findall("./properties/property")
                   if prop.get("name") == "test_lanes_nodeid"]
            if len(ids) == 1 and ids[0] in omitted:
                suite.remove(case)
        suite.set("tests", str(len(suite.findall("testcase"))))
    junit.write(fixture["junit"], encoding="utf-8", xml_declaration=True)
    _reseal_terminal(fixture)
    output = tmp_path / "qualification.json"
    result = _verify_fixture(fixture, output)
    packet = _json(output)
    assert result.returncode == 1 and packet["verdict"] == "HOLD"
    expected = "selected zero tests" if subset == "one-routine" else "independent complete candidate collection"
    assert expected in " ".join(packet["reasons"])


@pytest.mark.parametrize(
    "corruption",
    ["none", "missing", "duplicate", "foreign", "failed", "skip", "stale", "attempt", "dirty", "staged", "untracked"],
)
def test_closed_packet_verifier_reconciles_every_identity(
    tmp_path: Path, corruption: str
) -> None:
    fixture = _complete_qualification_fixture(tmp_path)
    results = _json(fixture["results"])
    if corruption == "missing":
        results["phases"] = results["phases"][:-3]
    elif corruption == "duplicate":
        results["phases"].append(results["phases"][0])
    elif corruption == "foreign":
        results["phases"][0]["nodeid"] = "tests/test_foreign.py::test_foreign"
    elif corruption == "failed":
        results["phases"][1]["outcome"] = "failed"
    elif corruption == "skip":
        results["phases"][0].update(outcome="skipped", skip_reason="new reason")
    elif corruption == "stale":
        results["candidate"]["commit"] = "0" * 40
    elif corruption == "attempt":
        results["workflow"]["run_attempt"] = 1
    elif corruption in {"dirty", "staged"}:
        source = fixture["repo"] / "tests/test_routine.py"
        source.write_text(source.read_text().replace("assert True", "assert False", 1))
        if corruption == "staged":
            _git(fixture["repo"], "add", "tests/test_routine.py")
    elif corruption == "untracked":
        (fixture["repo"] / "conftest.py").write_text("def pytest_runtest_call(item):\n    assert False\n")
    if corruption != "none":
        _write(fixture["results"], results)
        _reseal_terminal(fixture)
    output = tmp_path / "qualification.json"
    result = _verify_fixture(fixture, output)
    packet = _json(output)
    assert packet["release_authority"] is False
    if corruption == "none":
        assert result.returncode == 0, result.stdout + result.stderr
        assert packet["verdict"] == "PASS" and packet["reasons"] == []
    else:
        assert result.returncode == 1
        assert packet["verdict"] == "HOLD" and packet["reasons"]
        if corruption in {"dirty", "staged", "untracked"}:
            assert "candidate source differs" in " ".join(packet["reasons"])


@pytest.mark.parametrize("skip_phase", ["setup", "call"])
@pytest.mark.parametrize("missing_phase", ["setup", "teardown"])
def test_expected_skip_still_requires_complete_phase_evidence(
    tmp_path: Path, skip_phase: str, missing_phase: str,
) -> None:
    fixture = _complete_qualification_fixture(tmp_path, skip_phase=skip_phase)
    for incomplete in (False, True):
        if incomplete:
            results = _json(fixture["results"])
            results["phases"] = [event for event in results["phases"] if not (
                event["nodeid"] == "tests/test_routine.py::test_routine_one"
                and event["phase"] == missing_phase
            )]
            _write(fixture["results"], results)
            _reseal_terminal(fixture)
        output = tmp_path / ("incomplete.json" if incomplete else "complete.json")
        result = _verify_fixture(fixture, output)
        packet = _json(output)
        assert result.returncode == (1 if incomplete else 0), packet
        assert packet["verdict"] == ("HOLD" if incomplete else "PASS")
        if incomplete:
            assert "incomplete phase results" in " ".join(packet["reasons"])


@pytest.mark.parametrize("corruption", [
    "missing-duration", "string-duration", "negative-duration", "boolean-duration",
    "nan-duration", "phase-object", "candidate-object", "inventory-node-object",
    "empty-run-id", "zero-run-attempt", "boolean-run-attempt", "boolean-exit",
    "boolean-terminal-exit", "policy-object", "missing-results", "malformed-results",
])
def test_malformed_complete_evidence_produces_hold(tmp_path: Path, corruption: str) -> None:
    fixture = _complete_qualification_fixture(tmp_path)
    results = _json(fixture["results"])
    run_id, attempt = "44", 2
    if corruption.endswith("duration"):
        event = results["phases"][0]
        if corruption == "missing-duration":
            event.pop("duration_seconds")
        else:
            event["duration_seconds"] = {
                "string-duration": "invalid", "negative-duration": -1,
                "boolean-duration": False, "nan-duration": float("nan"),
            }[corruption]
    elif corruption == "phase-object":
        results["phases"][0] = None
    elif corruption == "candidate-object":
        results["candidate"] = []
    elif corruption == "inventory-node-object":
        inventory = _json(fixture["inventory"])
        inventory["nodes"][0] = None
        _write(fixture["inventory"], inventory)
    elif corruption == "empty-run-id":
        run_id = ""
        results["workflow"]["run_id"] = run_id
    elif corruption == "zero-run-attempt":
        attempt = 0
        results["workflow"]["run_attempt"] = attempt
    elif corruption == "boolean-run-attempt":
        attempt = 1
        results["workflow"]["run_attempt"] = True
    elif corruption == "boolean-exit":
        results["pytest_exit_status"] = False
    _write(fixture["results"], results)
    _reseal_terminal(fixture)
    if corruption == "boolean-terminal-exit":
        fixture["summary"].write_text(fixture["summary"].read_text().replace('"exitstatus": 0', '"exitstatus": false'))
    elif corruption == "policy-object":
        policy_path = fixture["repo"] / "scripts/ci_evidence/test-lanes.json"
        policy = _json(policy_path)
        policy["families"][0]["post_us3_evidence"] = None
        _write(policy_path, policy)
        _git(fixture["repo"], "commit", "-qam", "malformed policy candidate")
    elif corruption == "missing-results":
        fixture["results"].unlink()
    elif corruption == "malformed-results":
        fixture["results"].write_text("{")
    output = tmp_path / "malformed.json"
    checked = _verify_fixture(fixture, output, run_id=run_id, attempt=attempt)
    assert checked.returncode == 1, checked.stdout + checked.stderr
    assert output.exists(), checked.stderr
    assert _json(output)["verdict"] == "HOLD"


def test_complete_regression_workflow_is_read_only_and_release_is_gated() -> None:
    text = REGRESSION.read_text(encoding="utf-8")
    assert re.search(r"\bpublish\b", text, re.IGNORECASE) is None
    workflow = yaml.safe_load(text)
    events = workflow.get("on", workflow.get(True))
    assert set(events) == {"workflow_call", "workflow_dispatch", "schedule"}
    assert workflow["permissions"] == {"contents": "read"}
    # GitHub resolves job env before a runner exists.
    for value in workflow["jobs"]["regression"]["env"].values():
        assert not re.search(r"\$\{\{\s*runner\.", value)
    # The eight shards of one full run took 113 to 122 job-minutes in 2026-12; this is one job.
    assert workflow["jobs"]["regression"]["timeout-minutes"] >= 150
    evidence_dir = workflow["jobs"]["regression"]["env"]["EVIDENCE_DIR"]
    assert "/../" not in evidence_dir and not evidence_dir.startswith("${{ github.workspace }}/")
    assert "pull_request" not in events and "merge_group" not in events and "push" not in events
    rendered = yaml.safe_dump(workflow["jobs"], sort_keys=False)
    assert "uv run pytest -q -p scripts.ci_evidence.test_lanes" in rendered
    assert "--junitxml" in rendered and "--test-lanes-results" in rendered
    assert "if: always()" in rendered
    assert "sha256sum" in rendered and "retention-days" in rendered
    assert "contents: write" not in text and "id-token: write" not in text

    release = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))
    release_events = release.get("on", release.get(True))
    assert release_events == {"push": {"tags": ["v[0-9]+.[0-9]+.[0-9]+"]}}
    jobs = release["jobs"]
    # D-073: the release gates on the tagged commit's green `test` check, not on
    # this serial workflow, which keeps running on its weekly schedule.
    assert "regression" not in jobs
    assert jobs["required-check"]["permissions"] == {"checks": "read"}
    gate = "\n".join(step.get("run", "") for step in jobs["required-check"]["steps"])
    assert "check_name=test" in gate and '"${CONCLUSION}" != "success"' in gate
    assert jobs["build-and-publish"]["needs"] == ["required-check"]
    assert jobs["publish-github-release"]["needs"] == ["build-and-publish"]


def test_us3_execution_sources_and_public_signatures_are_untouched() -> None:
    changed = subprocess.check_output(
        [
            "git", "diff", "--name-only", "HEAD", "--",
            "scripts/ci_evidence/compare_validator.py",
            "tests/test_219_corpus_batches.py",
        ],
        cwd=REPO,
        text=True,
    ).splitlines()
    assert changed == []
    driver = (REPO / "scripts/ci_evidence/compare_validator.py").read_text()
    batches = (REPO / "tests/test_219_corpus_batches.py").read_text()
    parity = (REPO / "tests/test_219_validator_parity.py").read_text()
    assert "if type(args.workers) is not int or args.workers not in range(1, 5)" in driver
    assert "workers = 1 if args.hosted else args.workers" in driver
    assert 'raise Refusal("missing, duplicate or foreign corpus member results")' in driver
    assert "test_serial_and_parallel_batches_preserve_complete_channel_agreement" in batches
    assert "row = corpus_run.compare(member)" in parity
    decorators = parity.split("def test_full_corpus_member", 1)[0].rsplit("\n\n", 1)[-1]
    assert "pytest.mark.extended_regression" in decorators
    assert "pytest.mark.validator_corpus" in decorators
