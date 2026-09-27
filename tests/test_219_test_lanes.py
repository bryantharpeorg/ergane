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


def test_selector_uses_all_extended_when_identity_is_ambiguous(tmp_path: Path) -> None:
    repo, base, head = _fixture_repo(tmp_path, "factory/roadmap/models.py")
    event = _events(tmp_path, base, "f" * 40, _sha(POLICY))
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
    assert "event identity" in " ".join(selection["reasons"])


def _qualification_fixture(tmp_path: Path, inventory: dict) -> dict[str, Path | str]:
    from scripts.ci_evidence import test_lanes

    revision = _git(REPO, "rev-parse", "HEAD")
    tree = _git(REPO, "rev-parse", "HEAD^{tree}")
    digest = _sha(POLICY)
    selected = inventory["nodes"][:2]
    assert selected
    mini_inventory = {
        "schema": test_lanes.INVENTORY_SCHEMA,
        "candidate": {"commit": revision, "tree": tree},
        "policy_digest": digest,
        "nodes": selected,
        "roles": {
            role: [node["nodeid"] for node in selected if node["role"] == role]
            for role in ("routine", "extended_regression", "live")
        },
        "collection_sha256": test_lanes.nodeid_digest(
            [node["nodeid"] for node in selected]
        ),
    }
    inventory_path = tmp_path / "inventory.json"
    _write(inventory_path, mini_inventory)
    phases = []
    for node in selected:
        for phase in ("setup", "call", "teardown"):
            phases.append(
                {
                    "nodeid": node["nodeid"],
                    "phase": phase,
                    "outcome": "passed",
                    "duration_seconds": 0.001,
                    "skip_reason": None,
                    "wasxfail": None,
                }
            )
    results = {
        "schema": test_lanes.RESULTS_SCHEMA,
        "candidate": {"commit": revision, "tree": tree},
        "policy_digest": digest,
        "workflow": {"run_id": "44", "run_attempt": 2},
        "collected_nodeids": [node["nodeid"] for node in selected],
        "collection_sha256": mini_inventory["collection_sha256"],
        "phases": phases,
        "pytest_exit_status": 0,
        "closed": True,
    }
    results_path = tmp_path / "results.json"
    _write(results_path, results)
    junit_path = tmp_path / "junit.xml"
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", tests=str(len(selected)), failures="0", errors="0")
    for node in selected:
        case = ET.SubElement(suite, "testcase", name=node["nodeid"].split("::")[-1])
        properties = ET.SubElement(case, "properties")
        ET.SubElement(properties, "property", name="test_lanes_nodeid", value=node["nodeid"])
    ET.ElementTree(root).write(junit_path, encoding="utf-8", xml_declaration=True)
    summary_path = tmp_path / "summary.txt"
    summary_path.write_text(
        "TEST_LANES_TERMINAL "
        + json.dumps(
            {
                "collection_sha256": mini_inventory["collection_sha256"],
                "results_sha256": _sha(results_path),
                "exitstatus": 0,
            },
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    status_path = tmp_path / "status"
    status_path.write_text("0\n", encoding="utf-8")
    return {
        "revision": revision,
        "digest": digest,
        "inventory": inventory_path,
        "results": results_path,
        "junit": junit_path,
        "summary": summary_path,
        "status": status_path,
    }


def test_real_pytest_recorder_writes_exact_phases_junit_and_terminal(
    tmp_path: Path,
) -> None:
    sample = tmp_path / "test_sample.py"
    sample.write_text("def test_recorded():\n    assert True\n", encoding="utf-8")
    results, junit, summary = (
        tmp_path / "results.json",
        tmp_path / "junit.xml",
        tmp_path / "summary.txt",
    )
    environment = dict(os.environ)
    environment.update(GITHUB_RUN_ID="44", GITHUB_RUN_ATTEMPT="2")
    with summary.open("w", encoding="utf-8") as stream:
        run = subprocess.run(
            [
                sys.executable, "-m", "pytest", "-o", "addopts=", "-q",
                "--rootdir", str(REPO),
                "-p", "scripts.ci_evidence.test_lanes",
                "--test-lanes-results", str(results), "--junitxml", str(junit),
                str(sample),
            ],
            cwd=REPO,
            env=environment,
            stdout=stream,
            stderr=subprocess.STDOUT,
            text=True,
        )
    assert run.returncode == 0
    packet = _json(results)
    assert packet["workflow"] == {"run_id": "44", "run_attempt": 2}
    assert [event["phase"] for event in packet["phases"]] == [
        "setup", "call", "teardown"
    ]
    assert all(event["outcome"] == "passed" for event in packet["phases"])
    properties = {
        item.get("name"): item.get("value")
        for item in ET.parse(junit).getroot().findall(".//property")
    }
    assert properties["test_lanes_nodeid"] == packet["collected_nodeids"][0]
    terminal = summary.read_text(encoding="utf-8")
    assert packet["collection_sha256"] in terminal
    assert _sha(results) in terminal


@pytest.mark.parametrize(
    "corruption",
    ["none", "missing", "foreign", "failed", "skip", "stale", "attempt"],
)
def test_closed_packet_verifier_reconciles_every_identity(
    tmp_path: Path, inventory: dict, corruption: str
) -> None:
    fixture = _qualification_fixture(tmp_path, inventory)
    results = _json(fixture["results"])
    if corruption == "missing":
        results["phases"] = results["phases"][:-3]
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
    if corruption != "none":
        _write(fixture["results"], results)
    output = tmp_path / "qualification.json"
    result = _run(
        "verify", "--repo", REPO,
        "--inventory", fixture["inventory"], "--results", fixture["results"],
        "--junit", fixture["junit"], "--summary", fixture["summary"],
        "--status", fixture["status"], "--revision", fixture["revision"],
        "--policy-digest", fixture["digest"], "--run-id", "44",
        "--run-attempt", "2", "--output", output,
    )
    packet = _json(output)
    assert packet["release_authority"] is False
    if corruption == "none":
        assert result.returncode == 0, result.stdout + result.stderr
        assert packet["verdict"] == "PASS" and packet["reasons"] == []
    else:
        assert result.returncode == 1
        assert packet["verdict"] == "HOLD" and packet["reasons"]


def test_complete_regression_workflow_is_read_only_and_release_is_gated() -> None:
    text = REGRESSION.read_text(encoding="utf-8")
    assert re.search(r"\bpublish\b", text, re.IGNORECASE) is None
    workflow = yaml.safe_load(text)
    events = workflow.get("on", workflow.get(True))
    assert set(events) == {"workflow_call", "workflow_dispatch", "schedule"}
    assert workflow["permissions"] == {"contents": "read"}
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
    assert jobs["regression"]["uses"] == "./.github/workflows/regression.yml"
    assert jobs["regression"]["with"]["revision"] == "${{ github.sha }}"
    assert jobs["build-and-publish"]["needs"] == ["regression"]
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
