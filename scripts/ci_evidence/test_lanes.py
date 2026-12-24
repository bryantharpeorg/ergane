"""Measured pytest lanes and closed exact-candidate regression evidence.

The three public commands are ``inventory``, ``select`` and ``verify``.  The
module is also a pytest plugin when explicitly loaded with ``-p``; ordinary
pytest sessions are unchanged unless one of its options is supplied.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Iterable

import pytest
from _pytest.skipping import evaluate_skip_marks

POLICY_SCHEMA = "ergane.ci-evidence.test-lanes-policy/1"
INVENTORY_SCHEMA = "ergane.ci-evidence.test-lanes-inventory/1"
SELECTION_SCHEMA = "ergane.ci-evidence.test-lanes-selection/1"
RESULTS_SCHEMA = "ergane.ci-evidence.test-lanes-results/1"
QUALIFICATION_SCHEMA = "ergane.ci-evidence.test-lanes-qualification/1"
REFUSAL_EXIT = 2
HOLD_EXIT = 1
PRINTED_REASONS = 20
POLICY_RELATIVE = Path("scripts/ci_evidence/test-lanes.json")
LANE_MARKERS = {"extended_regression", "validator_corpus", "container_image"}


class Refusal(Exception):
    """A declared identity or policy cannot be proved."""


def _canonical(document: object) -> bytes:
    return json.dumps(document, sort_keys=True, separators=(",", ":")).encode()


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _file_sha256(path: Path) -> str:
    return _sha256(path.read_bytes())


def nodeid_digest(nodeids: Iterable[str]) -> str:
    """Hash an exact identity set independent of collection display order."""
    return _sha256(_canonical(sorted(nodeids)))


def _write(path: Path, document: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(document, sort_keys=True, indent=2) + "\n")
    temporary.replace(path)


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise Refusal(f"cannot read {label} {path}: {error}") from error
    if not isinstance(document, dict):
        raise Refusal(f"{label} must be a JSON object: {path}")
    return document


def _git(repo: Path, *args: str) -> str:
    process = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True
    )
    if process.returncode:
        raise Refusal(
            f"git {' '.join(args)} refused for explicit repository {repo}: "
            f"{process.stderr.strip()}"
        )
    return process.stdout.strip()


def repository_root(repo: Path) -> Path:
    requested = repo.resolve()
    actual = Path(_git(requested, "rev-parse", "--show-toplevel")).resolve()
    if actual != requested:
        raise Refusal(
            f"--repo must name Git's exact top-level: requested {requested}, actual {actual}"
        )
    return actual


def candidate_identity(repo: Path) -> dict[str, str]:
    return {
        "commit": _git(repo, "rev-parse", "HEAD"),
        "tree": _git(repo, "rev-parse", "HEAD^{tree}"),
    }


def _source_matches_revision(repo: Path) -> bool:
    return not (
        _git(repo, "diff", "--no-ext-diff", "--name-only", "HEAD", "--")
        or _git(repo, "ls-files", "--others", "--exclude-standard")
    )


def _validate_policy(policy: dict[str, Any]) -> None:
    def strings(value: Any) -> bool:
        return isinstance(value, list) and all(isinstance(v, str) and v for v in value)

    if policy.get("schema") != POLICY_SCHEMA:
        raise Refusal(f"policy schema must be {POLICY_SCHEMA}")
    if not strings(policy.get("lane_markers")) or set(policy["lane_markers"]) != LANE_MARKERS:
        raise Refusal("policy lane_markers do not name the exact registered lane markers")
    live = policy.get("live_markers")
    if not strings(live) or not live or len(live) != len(set(live)):
        raise Refusal("policy live_markers must be a nonempty unique list")
    if any(not isinstance(name, str) or not name.startswith("live_") for name in live):
        raise Refusal("every policy live marker must start with live_")
    skips = policy.get("expected_deterministic_skips")
    if not isinstance(skips, list) or any(
        not isinstance(item, dict)
        or any(not isinstance(item.get(key), str) or not item[key]
               for key in ("nodeid_prefix", "reason_contains", "environment"))
        for item in skips
    ):
        raise Refusal("expected deterministic skips need node, reason and environment")
    live_skips = policy.get("expected_live_skips")
    if not isinstance(live_skips, dict) or any(
        not isinstance(prefix, str) or not prefix
        or not isinstance(item, dict) or not isinstance(item.get("environment"), str)
        or not item["environment"] or not strings(item.get("reasons")) or not item["reasons"]
        for prefix, item in live_skips.items()
    ):
        raise Refusal("expected live skips need node, reasons and environment")
    families = policy.get("families")
    if not isinstance(families, list) or not families:
        raise Refusal("policy must declare measured extended families")
    ids: set[str] = set()
    identities: set[str] = set()
    revision = policy.get("accepted_us3_revision")
    for family in families:
        if not isinstance(family, dict) or not isinstance(family.get("id"), str):
            raise Refusal("every extended family must have an id")
        family_id = family["id"]
        if family_id in ids:
            raise Refusal(f"duplicate extended family {family_id}")
        ids.add(family_id)
        match_keys = {key for key in ("members", "nodeid_prefix") if key in family}
        if len(match_keys) != 1:
            raise Refusal(f"family {family_id} must declare members or nodeid_prefix")
        members = family.get("members", [])
        if (not strings(members) or len(members) != len(set(members))
                or ("members" in family and not members)
                or ("nodeid_prefix" in family and
                    (not isinstance(family["nodeid_prefix"], str) or not family["nodeid_prefix"]))):
            raise Refusal(f"family {family_id} members must be a unique list")
        for member in members:
            if member in identities:
                raise Refusal(f"node family identity declared twice: {member}")
            identities.add(member)
        if not strings(family.get("markers")):
            raise Refusal(f"family {family_id} has malformed lane markers")
        markers = set(family["markers"])
        if "extended_regression" not in markers or not markers <= LANE_MARKERS:
            raise Refusal(f"family {family_id} has invalid lane markers")
        evidence = family.get("post_us3_evidence", {})
        seconds = evidence.get("seconds") if isinstance(evidence, dict) else None
        if (
            not isinstance(evidence, dict)
            or any(not isinstance(family.get(key), str) or not family[key]
                   for key in ("owner", "rationale", "complete_regression_route"))
            or evidence.get("revision") != revision
            or not evidence.get("source_sha256")
            or not isinstance(seconds, list)
            or len(seconds) < 2
            or any(type(value) not in (int, float) or value <= 0
                   or (type(value) is float and not math.isfinite(value)) for value in seconds)
        ):
            raise Refusal(f"family {family_id} lacks measured post-US3 ownership metadata")
    routing = policy.get("path_routing")
    required_routes = {"all_extended", "validator_corpus", "container_image", "routine_only"}
    if not isinstance(routing, dict) or set(routing) != required_routes:
        raise Refusal("policy path_routing must declare every fixed path class")
    if any(not strings(patterns) for patterns in routing.values()):
        raise Refusal("every path routing class must be a list")


def load_policy(repo: Path) -> tuple[dict[str, Any], str]:
    path = repo.resolve() / POLICY_RELATIVE
    policy = _read_json(path, "test-lane policy")
    _validate_policy(policy)
    return policy, _file_sha256(path)


def _base_nodeid(nodeid: str) -> str:
    return nodeid.split("[", 1)[0]


def _family_for(nodeid: str, policy: dict[str, Any]) -> dict[str, Any] | None:
    base = _base_nodeid(nodeid)
    matches = []
    for family in policy["families"]:
        if "nodeid_prefix" in family:
            matched = nodeid.startswith(family["nodeid_prefix"])
        else:
            matched = base in family["members"]
        if matched:
            matches.append(family)
    if len(matches) > 1:
        raise Refusal(f"node belongs to multiple extended families: {nodeid}")
    return matches[0] if matches else None


def classify_records(
    records: list[dict[str, Any]], policy: dict[str, Any]
) -> list[dict[str, Any]]:
    """Validate marker policy and assign one disjoint role to every exact node."""
    if not records:
        raise Refusal("zero-test collection")
    nodeids = [record.get("nodeid") for record in records]
    if any(not isinstance(nodeid, str) or not nodeid for nodeid in nodeids):
        raise Refusal("collection contains a missing node identity")
    if len(nodeids) != len(set(nodeids)):
        raise Refusal("collection contains duplicate node identities")
    live_names = set(policy["live_markers"])
    seen_families: set[str] = set()
    classified = []
    for original in records:
        record = {
            "nodeid": original["nodeid"],
            "markers": sorted(set(original.get("markers", ()))),
            "static_skip_reasons": sorted(set(original.get("static_skip_reasons", ()))),
        }
        record["static_skip_reasons"] = sorted(set(record["static_skip_reasons"]) | {
            item["reason_contains"]
            for item in policy["expected_deterministic_skips"]
            if record["nodeid"].startswith(item["nodeid_prefix"])
        })
        markers = set(record["markers"])
        live = markers & live_names
        unknown_live = {marker for marker in markers if marker.startswith("live_")} - live_names
        if unknown_live:
            raise Refusal(f"unregistered live marker on {record['nodeid']}: {sorted(unknown_live)}")
        family = _family_for(record["nodeid"], policy)
        lane = markers & LANE_MARKERS
        if live and (lane or len(live) != 1):
            raise Refusal(f"live/extended role overlap on {record['nodeid']}")
        if live:
            record.update(role="live", family=None, live_marker=next(iter(live)))
            record["static_skip_reasons"] = sorted(set(record["static_skip_reasons"]) | {
                reason for prefix, item in policy["expected_live_skips"].items()
                if record["nodeid"].startswith(prefix) for reason in item["reasons"]
            })
        elif family is not None:
            expected = set(family["markers"])
            if lane != expected:
                raise Refusal(
                    f"changed-marker policy drift on {record['nodeid']}: "
                    f"expected {sorted(expected)}, got {sorted(lane)}"
                )
            seen_families.add(family["id"])
            record.update(role="extended_regression", family=family["id"], live_marker=None)
        elif "extended_regression" in lane:
            raise Refusal(f"undeclared extended test: {record['nodeid']}")
        elif lane:
            raise Refusal(f"category marker without extended family: {record['nodeid']}")
        else:
            record.update(role="routine", family=None, live_marker=None)
        classified.append(record)
    missing = {family["id"] for family in policy["families"]} - seen_families
    if missing:
        raise Refusal(f"declared extended families selected zero tests: {sorted(missing)}")
    return classified


def _registered_markers(repo: Path) -> dict[str, str]:
    import tomllib

    try:
        pyproject = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))
        entries = pyproject["tool"]["pytest"]["ini_options"]["markers"]
    except (OSError, UnicodeError, KeyError, TypeError, tomllib.TOMLDecodeError) as error:
        raise Refusal(f"cannot read pytest marker registrations: {error}") from error
    result: dict[str, str] = {}
    for entry in entries:
        name, separator, description = str(entry).partition(":")
        if separator:
            result[name.strip()] = description.strip()
    return result


def _collect(repo: Path, selector: str | None, destination: Path) -> list[dict[str, Any]]:
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-o",
        "addopts=",
        "--collect-only",
        "-q",
        "-p",
        "scripts.ci_evidence.test_lanes",
        "--test-lanes-collection-output",
        str(destination),
    ]
    if selector is not None:
        command.extend(["-m", selector])
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(repo) + os.pathsep + environment.get("PYTHONPATH", "")
    process = subprocess.run(
        command, cwd=repo, env=environment, capture_output=True, text=True
    )
    if process.returncode:
        raise Refusal(
            f"pytest collection failed for selector {selector!r}: "
            f"{process.stdout[-2000:]}{process.stderr[-2000:]}"
        )
    document = _read_json(destination, "pytest collection")
    records = document.get("nodes")
    if not isinstance(records, list):
        raise Refusal("pytest collection packet has no node list")
    return records


def inventory(repo: Path, output: Path) -> dict[str, Any]:
    repo = repository_root(repo)
    policy, digest = load_policy(repo)
    registrations = _registered_markers(repo)
    registered_live = {name for name in registrations if name.startswith("live_")}
    if registered_live != set(policy["live_markers"]):
        raise Refusal(
            "live marker registration/policy drift: "
            f"registered={sorted(registered_live)}, policy={sorted(policy['live_markers'])}"
        )
    missing_lane = LANE_MARKERS - set(registrations)
    if missing_lane:
        raise Refusal(f"lane markers are not registered: {sorted(missing_lane)}")
    selectors = {
        "complete": None,
        "routine": "not extended_regression",
        "extended": "extended_regression",
        "validator": "extended_regression and validator_corpus",
        "container": "extended_regression and container_image",
    }
    with tempfile.TemporaryDirectory(prefix="ergane-test-lanes-") as temporary:
        root = Path(temporary)
        collected = {
            name: _collect(repo, selector, root / f"{name}.json")
            for name, selector in selectors.items()
        }
    nodes = classify_records(collected["complete"], policy)
    all_ids = [node["nodeid"] for node in nodes]
    roles = {
        role: [node["nodeid"] for node in nodes if node["role"] == role]
        for role in ("routine", "extended_regression", "live")
    }
    expected_selected = {
        "complete": set(all_ids),
        "routine": set(roles["routine"]) | set(roles["live"]),
        "extended": set(roles["extended_regression"]),
        "validator": {
            node["nodeid"] for node in nodes if "validator_corpus" in node["markers"]
        },
        "container": {
            node["nodeid"] for node in nodes if "container_image" in node["markers"]
        },
    }
    for name, records in collected.items():
        observed = [record.get("nodeid") for record in records]
        if len(observed) != len(set(observed)) or set(observed) != expected_selected[name]:
            raise Refusal(
                f"real marker selector {name} disagrees with policy identities"
            )
    envelopes: dict[str, dict[str, list[str]]] = {}
    for name, extra in (
        ("routine", set()),
        ("validator", expected_selected["validator"]),
        ("container", expected_selected["container"]),
        ("complete", set(roles["extended_regression"])),
    ):
        selected = set(roles["routine"]) | set(roles["live"]) | extra
        envelopes[name] = {
            "nodeids": sorted(selected),
            "deselected": sorted(set(all_ids) - selected),
        }
    document = {
        "schema": INVENTORY_SCHEMA,
        "candidate": candidate_identity(repo),
        "policy_digest": digest,
        "marker_registrations_sha256": _sha256(_canonical(registrations)),
        "live_expectations": {
            name: registrations[name] for name in sorted(registered_live)
        },
        "collection_sha256": nodeid_digest(all_ids),
        "nodes": nodes,
        "roles": roles,
        "selector_collections": {
            name: sorted(expected) for name, expected in expected_selected.items()
        },
        "envelopes": envelopes,
    }
    _write(output, document)
    return document


def _event_pairs(event: dict[str, Any]) -> set[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    pull = event.get("pull_request")
    if isinstance(pull, dict):
        base, head = pull.get("base"), pull.get("head")
        if isinstance(base, dict) and isinstance(head, dict):
            if isinstance(base.get("sha"), str) and isinstance(head.get("sha"), str):
                pairs.add((base["sha"], head["sha"]))
    group = event.get("merge_group")
    if isinstance(group, dict):
        if isinstance(group.get("base_sha"), str) and isinstance(group.get("head_sha"), str):
            pairs.add((group["base_sha"], group["head_sha"]))
    if isinstance(event.get("base"), str) and isinstance(event.get("head"), str):
        pairs.add((event["base"], event["head"]))
    return pairs


def _commit_available(repo: Path, revision: str) -> bool:
    process = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", f"{revision}^{{commit}}"],
        capture_output=True,
    )
    return process.returncode == 0


def _matches(path: str, patterns: list[str]) -> bool:
    """Match routing patterns; one basename star never crosses directories."""
    for pattern in patterns:
        star = pattern.find("*")
        if star >= 0:
            template = Path(pattern)
            name = template.name
            if "*" in name and "/" not in name and not pattern.endswith("/**"):
                parent = template.parent.as_posix()
                actual = Path(path)
                if actual.parent.as_posix() == parent and "/" not in actual.name:
                    if fnmatch.fnmatchcase(actual.name, name):
                        return True
                continue
        if fnmatch.fnmatchcase(path, pattern):
            return True
    return False


def select(
    repo: Path, event_path: Path, base: str, head: str, output: Path
) -> dict[str, Any]:
    repo = repository_root(repo)
    policy, digest = load_policy(repo)
    candidate = candidate_identity(repo)
    reasons: list[str] = []
    event_hash = None
    try:
        event = _read_json(event_path, "event JSON")
        event_hash = _file_sha256(event_path)
    except (Refusal, OSError) as error:
        event = {}
        reasons.append(str(error))
    fail_closed = False
    if _event_pairs(event) != {(base, head)}:
        reasons.append("event identity is absent, ambiguous or disagrees with --base/--head")
        fail_closed = True
    if event.get("policy_digest") != digest:
        reasons.append("event policy digest is absent or stale")
        fail_closed = True
    if not _commit_available(repo, base) or not _commit_available(repo, head):
        reasons.append("base/head commits are not both locally available")
        fail_closed = True
    if candidate["commit"] != head:
        reasons.append("checked-out commit is not the declared head")
        fail_closed = True
    if not _source_matches_revision(repo):
        reasons.append("candidate source differs from its pinned revision")
        fail_closed = True
    changed: list[str] = []
    if not fail_closed:
        try:
            changed = [
                line
                for line in _git(
                    repo, "diff", "--name-only", "--no-renames", base, head
                ).splitlines()
                if line
            ]
        except Refusal:
            reasons.append("changed paths could not be derived from exact revisions")
            fail_closed = True
    selected_classes: set[str] = set()
    routing = policy["path_routing"]
    if not fail_closed:
        for path in changed:
            matches = {
                route for route, patterns in routing.items() if _matches(path, patterns)
            }
            if not matches:
                reasons.append(f"unknown path class: {path}")
                fail_closed = True
                break
            if "all_extended" in matches:
                fail_closed = True
                reasons.append(f"all-extended governing path changed: {path}")
                break
            selected_classes.update(matches - {"routine_only"})
    if fail_closed:
        selected_classes = {"validator_corpus", "container_image"}
    selected_families = {
        family["id"]
        for family in policy["families"]
        if fail_closed
        or (set(family["markers"]) - {"extended_regression"}) & selected_classes
    }
    document = {
        "schema": SELECTION_SCHEMA,
        "repository": str(repo),
        "candidate": candidate,
        "base": base,
        "head": head,
        "event_sha256": event_hash,
        "policy_digest": digest,
        "changed_paths": changed,
        "run_routine": True,
        "run_all_extended": fail_closed,
        "run_validator_corpus": fail_closed or "validator_corpus" in selected_classes,
        "run_container_image": fail_closed or "container_image" in selected_classes,
        "selected_families": [family["id"] for family in policy["families"] if family["id"] in selected_families],
        "identity_verified": not fail_closed,
        "reasons": reasons,
    }
    _write(output, document)
    return document


def _junit_outcomes(path: Path) -> dict[str, str]:
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as error:
        raise Refusal(f"cannot read supplemental JUnit {path}: {error}") from error
    outcomes: dict[str, str] = {}
    for case in root.iter("testcase"):
        properties = {
            item.get("name"): item.get("value")
            for item in case.findall("./properties/property")
        }
        nodeid = properties.get("test_lanes_nodeid")
        if not nodeid or nodeid in outcomes:
            raise Refusal("JUnit has missing or duplicate exact node identity")
        if case.find("failure") is not None or case.find("error") is not None:
            outcome = "failed"
        elif case.find("skipped") is not None:
            outcome = "skipped"
        else:
            outcome = "passed"
        outcomes[nodeid] = outcome
    if not outcomes:
        raise Refusal("JUnit contains zero test cases")
    return outcomes


def _terminal_packet(path: Path) -> dict[str, Any]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as error:
        raise Refusal(f"cannot read terminal summary {path}: {error}") from error
    prefix = "TEST_LANES_TERMINAL "
    packets = [line.split(prefix, 1)[1] for line in lines if prefix in line]
    if len(packets) != 1:
        raise Refusal("terminal summary has no unique test-lane completion packet")
    try:
        packet = json.loads(packets[0])
    except json.JSONDecodeError as error:
        raise Refusal(f"terminal completion packet is malformed: {error}") from error
    if not isinstance(packet, dict):
        raise Refusal("terminal completion packet is not an object")
    return packet


def _result_outcomes(
    nodes: list[dict[str, Any]], phases: list[dict[str, Any]], reasons: list[str]
) -> dict[str, str]:
    expected = {node["nodeid"]: node for node in nodes}
    grouped: dict[str, dict[str, dict[str, Any]]] = {}
    for event in phases:
        nodeid, phase = event.get("nodeid"), event.get("phase")
        if nodeid not in expected:
            reasons.append(f"foreign result node identity: {nodeid}")
            continue
        if phase not in {"setup", "call", "teardown"}:
            reasons.append(f"foreign pytest phase for {nodeid}: {phase}")
            continue
        if phase in grouped.setdefault(nodeid, {}):
            reasons.append(f"duplicate {phase} result for {nodeid}")
        grouped[nodeid][phase] = event
    outcomes: dict[str, str] = {}
    for nodeid, node in expected.items():
        events = grouped.get(nodeid, {})
        if not events:
            reasons.append(f"missing result for {nodeid}")
            continue
        values = [event.get("outcome") for event in events.values()]
        if any(event.get("wasxfail") for event in events.values()):
            reasons.append(f"xfail evidence is not permitted for {nodeid}")
        if "failed" in values:
            outcomes[nodeid] = "failed"
            reasons.append(f"failed result for {nodeid}")
        elif "skipped" in values:
            outcomes[nodeid] = "skipped"
            skipped = next(event for event in events.values() if event.get("outcome") == "skipped")
            expected_phases = ({"setup", "teardown"} if skipped["phase"] == "setup"
                               else {"setup", "call", "teardown"})
            if set(events) != expected_phases or any(
                event is not skipped and event.get("outcome") != "passed"
                for event in events.values()
            ):
                reasons.append(f"incomplete phase results for {nodeid}")
            reason = str(skipped.get("skip_reason") or "")
            allowed = any(
                declared and declared in reason for declared in node.get("static_skip_reasons", ())
            )
            if not allowed:
                reasons.append(f"unexpectedly skipped result for {nodeid}: {reason}")
        elif set(events) != {"setup", "call", "teardown"} or any(
            value != "passed" for value in values
        ):
            outcomes[nodeid] = "incomplete"
            reasons.append(f"incomplete phase results for {nodeid}")
        else:
            outcomes[nodeid] = "passed"
    return outcomes


def _evidence(path: Path, label: str) -> dict[str, Any]:
    """Reject malformed evidence before reconciliation traverses its fields."""
    document = _read_json(path, label)
    candidate = document.get("candidate")
    if not isinstance(candidate, dict) or any(
        not isinstance(candidate.get(key), str) or not candidate[key]
        for key in ("commit", "tree")
    ):
        raise Refusal(f"{label} has malformed candidate identity")
    if label == "inventory":
        records = document.get("nodes")
        if not isinstance(records, list) or any(
            not isinstance(node, dict)
            or not isinstance(node.get("nodeid"), str) or not node["nodeid"]
            or any(not isinstance(node.get(key), list)
                   or any(not isinstance(value, str) for value in node[key])
                   for key in ("markers", "static_skip_reasons"))
            for node in records
        ):
            raise Refusal("inventory has malformed node records")
    else:
        workflow = document.get("workflow")
        if (not isinstance(workflow, dict)
                or not isinstance(workflow.get("run_id"), str)
                or not workflow["run_id"].strip()
                or type(workflow.get("run_attempt")) is not int
                or workflow["run_attempt"] < 1):
            raise Refusal("result packet has malformed workflow identity")
        if type(document.get("pytest_exit_status")) is not int:
            raise Refusal("result packet has malformed pytest exit status")
        phases = document.get("phases")
        if not isinstance(phases, list):
            raise Refusal("result packet has no raw phase list")
        for event in phases:
            if not isinstance(event, dict) or any(
                not isinstance(event.get(key), str) or not event[key]
                for key in ("nodeid", "phase", "outcome")
            ):
                raise Refusal("result packet has malformed phase record")
            duration = event.get("duration_seconds")
            if (type(duration) not in (int, float) or duration < 0
                    or (type(duration) is float and not math.isfinite(duration))):
                raise Refusal("result packet has missing or invalid phase duration")
    return document


def verify(
    repo: Path,
    inventory_path: Path,
    results_path: Path,
    junit_path: Path,
    summary_path: Path,
    status_path: Path,
    revision: str,
    policy_digest: str,
    run_id: str,
    run_attempt: int,
    output: Path,
) -> dict[str, Any]:
    reasons: list[str] = []
    input_paths = {
        "inventory": inventory_path,
        "results": results_path,
        "junit": junit_path,
        "summary": summary_path,
        "status": status_path,
    }
    hashes: dict[str, str | None] = {}
    for name, path in input_paths.items():
        try:
            hashes[name] = _file_sha256(path)
        except OSError as error:
            hashes[name] = None
            reasons.append(f"missing {name} evidence: {error}")
    try:
        repo = repository_root(repo)
        policy, actual_digest = load_policy(repo)
        actual_candidate = candidate_identity(repo)
        if not _source_matches_revision(repo):
            reasons.append("candidate source differs from its pinned revision")
    except Refusal as error:
        reasons.append(str(error))
        policy, actual_digest, actual_candidate = {}, "unavailable", {}
    try:
        inventory_document = _evidence(inventory_path, "inventory")
    except Refusal as error:
        reasons.append(str(error))
        inventory_document = {}
    try:
        results = _evidence(results_path, "result packet")
    except Refusal as error:
        reasons.append(str(error))
        results = {}
    nodes = inventory_document.get("nodes", [])
    if inventory_document.get("schema") != INVENTORY_SCHEMA or not isinstance(nodes, list):
        reasons.append("inventory schema or node list is invalid")
        nodes = []
    elif policy:
        try:
            classified = classify_records(nodes, policy)
            for old, new in zip(nodes, classified):
                if old.get("role") != new["role"] or old.get("family") != new["family"]:
                    reasons.append(f"inventory role drift for {old.get('nodeid')}")
        except Refusal as error:
            reasons.append(str(error))
    expected_ids = [node.get("nodeid") for node in nodes]
    if not expected_ids or len(expected_ids) != len(set(expected_ids)):
        reasons.append("inventory has zero, missing or duplicate node identities")
    expected_hash = nodeid_digest(expected_ids) if expected_ids else None
    if inventory_document.get("collection_sha256") != expected_hash:
        reasons.append("inventory collection hash disagrees with exact node identities")
    identities = [
        ("requested revision", revision),
        ("checked-out commit", actual_candidate.get("commit")),
        ("inventory commit", inventory_document.get("candidate", {}).get("commit")),
        ("result commit", results.get("candidate", {}).get("commit")),
    ]
    if any(value != revision for _, value in identities):
        reasons.append("candidate revision disagreement: " + ", ".join(f"{name}={value}" for name, value in identities))
    tree = actual_candidate.get("tree")
    if inventory_document.get("candidate", {}).get("tree") != tree or results.get("candidate", {}).get("tree") != tree:
        reasons.append("candidate tree disagreement")
    if not (
        policy_digest == actual_digest
        and inventory_document.get("policy_digest") == actual_digest
        and results.get("policy_digest") == actual_digest
    ):
        reasons.append("policy digest is absent, stale or inconsistent")
    if results.get("schema") != RESULTS_SCHEMA or results.get("closed") is not True:
        reasons.append("result packet is absent, foreign or not closed")
    if results.get("workflow") != {"run_id": run_id, "run_attempt": run_attempt}:
        reasons.append("workflow run identity or attempt disagreement")
    if results.get("collected_nodeids") != expected_ids:
        reasons.append("result collection identities/order disagree with inventory")
    if results.get("collection_sha256") != expected_hash:
        reasons.append("result collection hash disagrees with inventory")
    if not reasons:
        try:
            with tempfile.TemporaryDirectory(prefix="ergane-regression-check-") as temporary:
                independently_collected = inventory(repo, Path(temporary) / "inventory.json")
            if inventory_document != independently_collected:
                reasons.append("supplied inventory differs from independent complete candidate collection")
            if candidate_identity(repo) != actual_candidate or not _source_matches_revision(repo):
                reasons.append("candidate source differs after independent collection")
        except Refusal as error:
            reasons.append(f"independent complete collection refused: {error}")
    phases = results.get("phases")
    if not isinstance(phases, list):
        reasons.append("result packet has no raw phase list")
        phases = []
    outcomes = _result_outcomes(nodes, phases, reasons)
    try:
        junit = _junit_outcomes(junit_path)
        if set(junit) != set(expected_ids):
            reasons.append("JUnit exact node identities disagree with inventory")
        for nodeid in set(junit) & set(outcomes):
            if junit[nodeid] != outcomes[nodeid]:
                reasons.append(f"JUnit/result outcome disagreement for {nodeid}")
    except Refusal as error:
        reasons.append(str(error))
    try:
        status = int(status_path.read_text(encoding="utf-8").strip())
    except (OSError, UnicodeError, ValueError) as error:
        status = None
        reasons.append(f"raw pytest status is missing or malformed: {error}")
    if status != 0 or results.get("pytest_exit_status") != status:
        reasons.append("pytest status is nonzero or disagrees with result packet")
    try:
        terminal = _terminal_packet(summary_path)
        if terminal.get("collection_sha256") != expected_hash:
            reasons.append("terminal summary collection identity is incomplete")
        if terminal.get("results_sha256") != hashes.get("results"):
            reasons.append("terminal summary is stale for the result packet")
        if type(terminal.get("exitstatus")) is not int or terminal["exitstatus"] != status:
            reasons.append("terminal summary exit status disagrees")
    except Refusal as error:
        reasons.append(str(error))
    # Preserve first occurrence order without repeating a cascade reason.
    reasons = list(dict.fromkeys(reasons))
    document = {
        "schema": QUALIFICATION_SCHEMA,
        "verdict": "HOLD" if reasons else "PASS",
        "reasons": reasons,
        "candidate": actual_candidate,
        "policy_digest": actual_digest,
        "workflow": {"run_id": run_id, "run_attempt": run_attempt},
        "nodeids_sha256": expected_hash,
        "evidence_sha256": hashes,
        "expected_live_non_execution": {
            "markers": inventory_document.get("live_expectations", {}),
            "nodeids": sorted(
                node["nodeid"] for node in nodes if node.get("role") == "live"
            ),
        },
        "release_authority": False,
    }
    _write(output, document)
    return document


# -- Explicit pytest recorder -------------------------------------------------


def pytest_addoption(parser: Any) -> None:
    group = parser.getgroup("test-lanes")
    group.addoption("--test-lanes-results", action="store", default=None)
    group.addoption("--test-lanes-collection-output", action="store", default=None)


def _skip_reasons(item: Any) -> list[str]:
    # Use pytest's own condition evaluation, including string expressions and
    # marker namespaces; an inactive skipif cannot authorize non-execution.
    skipped = evaluate_skip_marks(item)
    return [skipped.reason] if skipped is not None else []


def _item_record(item: Any) -> dict[str, Any]:
    return {
        "nodeid": item.nodeid,
        "markers": sorted({marker.name for marker in item.iter_markers()}),
        "static_skip_reasons": _skip_reasons(item),
    }


def pytest_collection_finish(session: Any) -> None:
    records = [_item_record(item) for item in session.items]
    session.config._test_lanes_records = records
    destination = session.config.getoption("test_lanes_collection_output")
    if destination:
        _write(Path(destination), {"schema": "ergane.ci-evidence.pytest-collection/1", "nodes": records})


def pytest_itemcollected(item: Any) -> None:
    if item.config.getoption("test_lanes_results"):
        pair = ("test_lanes_nodeid", item.nodeid)
        if pair not in item.user_properties:
            item.user_properties.append(pair)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: Any, call: Any):
    outcome = yield
    report = outcome.get_result()
    if not item.config.getoption("test_lanes_results"):
        return
    state = getattr(item.config, "_test_lanes_phases", None)
    if state is None:
        state = []
        item.config._test_lanes_phases = state
    skip_reason = None
    if report.outcome == "skipped":
        longrepr = report.longrepr
        skip_reason = (
            longrepr[2]
            if isinstance(longrepr, tuple) and len(longrepr) > 2
            else str(longrepr)
        )
    state.append(
        {
            "nodeid": report.nodeid,
            "phase": report.when,
            "outcome": report.outcome,
            "duration_seconds": report.duration,
            "skip_reason": skip_reason,
            "wasxfail": str(report.wasxfail) if hasattr(report, "wasxfail") else None,
        }
    )


def pytest_sessionfinish(session: Any, exitstatus: int) -> None:
    destination = session.config.getoption("test_lanes_results")
    if not destination:
        return
    repo = repository_root(Path(str(session.config.rootpath)))
    _, digest = load_policy(repo)
    identity = candidate_identity(repo)
    records = getattr(session.config, "_test_lanes_records", [])
    nodeids = [record["nodeid"] for record in records]
    document = {
        "schema": RESULTS_SCHEMA,
        "candidate": identity,
        "policy_digest": digest,
        "workflow": {
            "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
            "run_attempt": int(os.environ.get("GITHUB_RUN_ATTEMPT", "1")),
        },
        "collected_nodeids": nodeids,
        "collection_sha256": nodeid_digest(nodeids),
        "phases": getattr(session.config, "_test_lanes_phases", []),
        "pytest_exit_status": int(exitstatus),
        "closed": True,
    }
    _write(Path(destination), document)
    session.config._test_lanes_results_sha256 = _file_sha256(Path(destination))


def pytest_terminal_summary(terminalreporter: Any, exitstatus: int, config: Any) -> None:
    destination = config.getoption("test_lanes_results")
    if not destination:
        return
    records = getattr(config, "_test_lanes_records", [])
    packet = {
        "collection_sha256": nodeid_digest(record["nodeid"] for record in records),
        "results_sha256": getattr(config, "_test_lanes_results_sha256", None),
        "exitstatus": int(exitstatus),
    }
    terminalreporter.write_line("TEST_LANES_TERMINAL " + json.dumps(packet, sort_keys=True))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    inventory_parser = subparsers.add_parser("inventory")
    inventory_parser.add_argument("--repo", type=Path, required=True)
    inventory_parser.add_argument("--output", type=Path, required=True)
    select_parser = subparsers.add_parser("select")
    select_parser.add_argument("--repo", type=Path, required=True)
    select_parser.add_argument("--event-json", type=Path, required=True)
    select_parser.add_argument("--base", required=True)
    select_parser.add_argument("--head", required=True)
    select_parser.add_argument("--output", type=Path, required=True)
    verify_parser = subparsers.add_parser("verify")
    verify_parser.add_argument("--repo", type=Path, required=True)
    for name in ("inventory", "results", "junit", "summary", "status"):
        verify_parser.add_argument(f"--{name}", type=Path, required=True)
    verify_parser.add_argument("--revision", required=True)
    verify_parser.add_argument("--policy-digest", required=True)
    verify_parser.add_argument("--run-id", required=True)
    verify_parser.add_argument("--run-attempt", type=int, required=True)
    verify_parser.add_argument("--output", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "inventory":
            inventory(args.repo, args.output)
        elif args.command == "select":
            select(args.repo, args.event_json, args.base, args.head, args.output)
        else:
            packet = verify(
                args.repo, args.inventory, args.results, args.junit, args.summary,
                args.status, args.revision, args.policy_digest, args.run_id,
                args.run_attempt, args.output,
            )
            if packet["verdict"] == "PASS":
                return 0
            reasons = packet["reasons"]
            print(f"test-lanes HOLD: {len(reasons)} reasons", file=sys.stderr)
            for reason in reasons[:PRINTED_REASONS]:
                print(f"- {reason}", file=sys.stderr)
            if len(reasons) > PRINTED_REASONS:
                print(f"- {len(reasons) - PRINTED_REASONS} more in {args.output}", file=sys.stderr)
            return HOLD_EXIT
    except Refusal as error:
        print(f"test-lanes refusal: {error}", file=sys.stderr)
        return REFUSAL_EXIT
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
