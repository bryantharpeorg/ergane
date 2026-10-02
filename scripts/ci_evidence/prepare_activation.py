"""Prepare inert, reversible protected-CI activation changes."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import types
from pathlib import Path
from typing import Any, Sequence

from scripts.ci_evidence import partition
from scripts.ci_evidence import record_serial
from scripts.ci_evidence import run_partition
from scripts.ci_evidence import test_lanes
from scripts.ci_evidence.test_lanes import (
    SELECTION_SCHEMA,
    inventory as lane_inventory,
    repository_root,
    load_policy,
    select,
)

PROPOSAL_SCHEMA = "ergane.ci-evidence.activation-proposal/1"
EVENT_SCHEMA = "ergane.ci-evidence.selection-event/1"
WORKER_SCHEMA = "ergane.ci-evidence.active-worker/1"
MIXER_SCHEMA = "ergane.ci-evidence.active-aggregate/1"
BINDING_SCHEMA = "ergane.ci-evidence.activation-binding/1"
WORKFLOW_PATH = Path(".github/workflows/test.yml")
TEMPLATE_PATH = Path("docs/ci/activation-template.yml")
POLICY_DOCUMENT_PATH = Path("docs/ci/activation-policy.md")


class ActivationError(Exception):
    """Activation preparation refuses ambiguous or unauthorized input."""


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ActivationError(f"cannot read {label} {path}: {error}") from error
    if not isinstance(value, dict):
        raise ActivationError(f"{label} is not a JSON object")
    return value


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _accepted_policy_identity(repo_root: Path) -> tuple[dict[str, Any], str]:
    try:
        return load_policy(repo_root)
    except Exception as error:
        raise ActivationError(f"accepted test-lane policy refused: {error}") from error


def _validate_proposal(value: Any, workflow_hash: str, policy_hash: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ActivationError("approval/correctness packet is not an object")
    if value.get("schema") != PROPOSAL_SCHEMA:
        raise ActivationError("approval/correctness packet has an unsupported schema")
    if not isinstance(value.get("workflow_sha256"), str) or not value.get("policy_sha256"):
        raise ActivationError("pinned workflow or policy hashes are absent")

    for field, status in (
        ("approval", "approved"),
        ("correctness", "proved"),
        ("plausibility", "demonstrated"),
    ):
        block = value.get(field)
        if not isinstance(block, dict) or block.get("status") != status:
            raise ActivationError(f"{field} is missing or not authorized")
        if field != "approval" and not isinstance(block.get("evidence_sha256"), str):
            raise ActivationError(f"{field} evidence identity is incomplete")
    approval = value["approval"]
    if not isinstance(approval.get("approved_by"), str) or not approval["approved_by"].strip():
        raise ActivationError("approval has no approver identity")

    if value["workflow_sha256"] != workflow_hash:
        raise ActivationError("workflow hash drift; this proposal is not authorized")
    if value["policy_sha256"] != policy_hash:
        raise ActivationError("policy hash drift; this proposal is not authorized")
    return value


def _patch(source: bytes, target: bytes, filename: str) -> bytes:
    source_text = source.decode("utf-8")
    target_text = target.decode("utf-8")
    lines = list(
        difflib.unified_diff(
            source_text.splitlines(keepends=True),
            target_text.splitlines(keepends=True),
            fromfile=filename,
            tofile=filename,
        )
    )
    return "".join(lines).encode("utf-8")


def prepare(repo_root: Path, correctness_path: Path, output_dir: Path) -> Path:
    """Create the forward patch and its exact inverse without touching inputs."""
    repo_root = repo_root.resolve()
    output_dir = output_dir.resolve()
    workflow_path = repo_root / WORKFLOW_PATH
    workflow_hash = _sha256_file(workflow_path)
    _, policy_hash = _accepted_policy_identity(repo_root)
    proposal = _validate_proposal(
        _read_json(correctness_path, "approval/correctness packet"),
        workflow_hash,
        policy_hash,
    )

    try:
        template_path = repo_root / TEMPLATE_PATH
        policy_document_path = repo_root / POLICY_DOCUMENT_PATH
        template_bytes = template_path.read_bytes()
        policy_document_bytes = policy_document_path.read_bytes()
        workflow_bytes = workflow_path.read_bytes()
    except OSError as error:
        raise ActivationError(f"declared activation artifact is unavailable: {error}") from error

    forward = _patch(workflow_bytes, template_bytes, str(WORKFLOW_PATH))
    rollback = _patch(template_bytes, workflow_bytes, str(WORKFLOW_PATH))
    if not forward or not rollback:
        raise ActivationError("a nonempty hash-bound activation patch is required")

    manifest = {
        "schema": PROPOSAL_SCHEMA,
        "activation_patch": {
            "path": "forward.patch",
            "sha256": _sha256_bytes(forward),
        },
        "rollback_patch": {
            "path": "rollback.patch",
            "sha256": _sha256_bytes(rollback),
        },
        "candidate": {
            "workflow": {
                "path": "docs/ci/activation-template.yml",
                "sha256": _sha256_bytes(template_bytes),
            },
            "policy": {
                "path": "docs/ci/activation-policy.md",
                "sha256": _sha256_bytes(policy_document_bytes),
            },
            "selector": {
                "path": "scripts/ci_evidence/test-lanes.json",
                "sha256": policy_hash,
            },
        },
        "baseline": {"workflow_sha256": workflow_hash, "policy_sha256": policy_hash},
        "approval": proposal["approval"],
        "correctness": proposal["correctness"],
        "plausibility": proposal["plausibility"],
        "authority": {
            "automatic_application": False,
            "execution_authorized": False,
            "live_file_edited": False,
            "live_rule_edited": False,
        },
    }
    if output_dir.exists():
        prior = _read_json(output_dir / "review-packet.json", "prior review packet")
        if prior != manifest:
            raise ActivationError("prior activation output disagrees with pinned input")
        return output_dir
    output_dir.mkdir(parents=True)
    (output_dir / "forward.patch").write_bytes(forward)
    (output_dir / "rollback.patch").write_bytes(rollback)
    _write_json(output_dir / "review-packet.json", manifest)
    return output_dir


def validate_envelope(
    inventory_document: dict[str, Any], selection: dict[str, Any]
) -> list[str]:
    """Prove the accepted selector's complete selected and retained identities."""
    if selection.get("schema") != SELECTION_SCHEMA:
        raise ActivationError("policy-bound selection packet is foreign")
    selection_candidate = selection.get("candidate", {})
    inventory_candidate = inventory_document.get("candidate", {})
    if any(
        not isinstance(value.get(key), str)
        or not value[key]
        for value in (selection_candidate, inventory_candidate)
        for key in ("commit", "tree")
    ):
        raise ActivationError("policy source or tested candidate identity is malformed")
    if selection_candidate["commit"] == inventory_candidate["commit"]:
        raise ActivationError("PR source and tested checkout are not separately bound")
    if selection.get("policy_digest") != inventory_document.get("policy_digest"):
        raise ActivationError("policy-bound inventory policy digest is foreign")
    nodes = inventory_document.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        raise ActivationError("policy-bound inventory is empty")
    nodeids: list[str] = []
    for node in nodes:
        if not isinstance(node, dict) or not isinstance(node.get("nodeid"), str):
            raise ActivationError("policy-bound inventory has a missing node identity")
        nodeids.append(node["nodeid"])
    if len(nodeids) != len(set(nodeids)):
        raise ActivationError("policy-bound inventory repeats a node identity")
    if selection.get("run_routine") is not True:
        raise ActivationError("routine tests are not unconditionally admitted")

    run_all_extended = selection.get("run_all_extended") is True
    if not run_all_extended and not selection.get("identity_verified") is True:
        raise ActivationError("ambiguous identity or routing must select all extended work")
    selected_families = set(selection.get("selected_families", []))
    selected: set[str] = set()
    for node in nodes:
        if node.get("role", "routine") in {"routine", "live"}:
            selected.add(node["nodeid"])
        elif run_all_extended or node.get("family") in selected_families:
            selected.add(node["nodeid"])
    retained = set(nodeids) - selected
    retained_document = inventory_document.get("roles", {}).get("deselected", [])
    if selection.get("deselected_ids") is not None and set(selection["deselected_ids"]) != retained:
        raise ActivationError("policy-bound retained inventory is incomplete")
    return sorted(selected)


def _event_identity(event: dict[str, Any], event_name: str) -> tuple[str, str]:
    try:
        payload = event[event_name]
    except KeyError as error:
        raise ActivationError(f"event payload is missing {event_name}") from error
    if event_name == "pull_request":
        base = payload.get("base", {}).get("sha")
        head = payload.get("head", {}).get("sha")
    elif event_name == "merge_group":
        base = payload.get("base_sha")
        head = payload.get("head_sha")
    else:
        raise ActivationError("selection is available only for PR and merge-group events")
    if not isinstance(base, str) or not base:
        raise ActivationError("event base revision is missing or ambiguous")
    if not isinstance(head, str) or not head:
        raise ActivationError("event source-head revision is missing or ambiguous")
    return base, head


def _event(args: argparse.Namespace) -> None:
    raw_event = _read_json(args.event_file, "GitHub event")
    base, head = _event_identity(raw_event, args.event_name)
    _, policy_digest = _accepted_policy_identity(args.repo)
    payload = {
        "schema": EVENT_SCHEMA,
        "event_name": args.event_name,
        "base": base,
        "head": head,
        "policy_digest": policy_digest,
    }
    _write_json(args.output, payload)


def _plan(args: argparse.Namespace) -> None:
    selection_repository = Path(args.source_repo).resolve()
    selection = _read_json(args.selection, "accepted selection")
    inventory_path = args.repo.resolve() / ".activation-inventory.json"
    policy_document = lane_inventory(args.repo, inventory_path)
    selected_ids = set(validate_envelope(policy_document, selection))
    checkout_repository = repository_root(args.repo)
    complete_partition = partition.collect_inventory(checkout_repository, ("-q",))
    complete_ids = {
        entry["nodeid"]
        for entry in complete_partition["selected"] + complete_partition["deselected"]
    }
    if complete_ids != {node["nodeid"] for node in policy_document["nodes"]}:
        raise ActivationError("partition collection is a foreign inventory")
    if Path(selection["repository"]).resolve() != selection_repository:
        raise ActivationError("selection repository is not the declared source repository")
    try:
        actual_source = test_lanes._git(selection_repository, "rev-parse", "HEAD").strip()
        actual_source_tree = test_lanes._git(selection_repository, "rev-parse", "HEAD^{tree}").strip()
    except Exception as error:
        raise ActivationError(f"source identity is unavailable: {error}") from error
    if actual_source != selection["candidate"]["commit"] or actual_source_tree != selection["candidate"]["tree"]:
        raise ActivationError("selection source revision or tree drifted")
    event = _read_json(args.event_file, "GitHub event")
    if _sha256_file(args.event_file) != selection.get("event_sha256"):
        raise ActivationError("selection event digest is stale")
    if test_lanes._event_pairs(event) != {(selection["base"], selection["head"])}:
        raise ActivationError("selection event pair is ambiguous")
    _, actual_policy_digest = _accepted_policy_identity(checkout_repository)
    if selection.get("policy_digest") != actual_policy_digest:
        raise ActivationError("selection policy digest differs from the tested checkout")

    selected_entries = [
        entry for entry in complete_partition["selected"] if entry["nodeid"] in selected_ids
    ]
    deselected_entries = [
        entry
        for entry in complete_partition["deselected"]
        if entry["nodeid"] not in selected_ids
    ]
    filtered = {
        **complete_partition,
        "selected": selected_entries,
        "deselected": deselected_entries,
        "binding": {
            **complete_partition["binding"],
            "inventory_sha256": partition._sha256(
                {"selected": selected_entries, "deselected": deselected_entries}
            ),
        },
    }
    timing_records = {
        "schema_version": 1,
        "binding": {
                "checkout_sha": args.checkout_sha,
            **filtered["binding"],
            "dependency_lock_sha256": _sha256_file(args.repo / "uv.lock"),
        },
        "durations": {},
    }
    timing_path = args.repo.resolve() / ".activation-timings.json"
    _write_json(timing_path, timing_records)
    plan = partition.build_plan(
        inventory=filtered,
        timings_path=timing_path,
        groups_path=args.repo / "scripts/ci_evidence/groups.json",
        workers=4,
        checkout_sha=args.checkout_sha,
        dependency_lock_path=args.repo / "uv.lock",
    )
    errors = partition.validate_plan(
        plan=plan,
        inventory=filtered,
        groups_path=args.repo / "scripts/ci_evidence/groups.json",
        checkout_sha=args.checkout_sha,
        dependency_lock_path=args.repo / "uv.lock",
    )
    if errors:
        raise ActivationError("active plan refused: " + "; ".join(errors))
    output_dir = args.output.resolve()
    if output_dir.exists():
        raise ActivationError("plan output already exists")
    output_dir.mkdir(parents=True)
    _write_json(output_dir / "inventory.json", policy_document)
    _write_json(output_dir / "plan.json", plan)
    _write_json(output_dir / "selection.json", selection)
    _write_json(
        output_dir / "activation-binding.json",
        {
            "schema": BINDING_SCHEMA,
            "checkout_sha": args.checkout_sha,
                "source_head": args.source_head,
                "event_sha": args.event_sha,
                "run_id": args.run_id,
            "run_attempt": args.run_attempt,
            "policy_sha256": selection["policy_digest"],
        },
    )


def _worker(args: argparse.Namespace) -> None:
    plan = _read_json(args.plan, "partition plan")
    binding_path = args.plan.resolve().parent / "activation-binding.json"
    activation_binding = _read_json(binding_path, "activation binding")
    if (
        activation_binding.get("checkout_sha") != args.checkout_sha
        or activation_binding.get("source_head") != args.source_head
        or activation_binding.get("event_sha") != args.event_sha
        or activation_binding.get("run_id") != args.run_id
    ):
        raise ActivationError("worker identity is not the plan's activated event identity")
    entry = next(
        (entry for entry in plan["partitions"] if entry["index"] == args.partition_index),
        None,
    )
    if entry is None:
        raise ActivationError(f"partition {args.partition_index} is missing from the plan")
    assignment = [str(nodeid) for nodeid in entry["nodeids"]]
    if not assignment:
        raise ActivationError(f"partition {args.partition_index} has no assigned tests")

    output_path = args.output.resolve()
    if output_path.exists():
        raise ActivationError(f"worker output already exists at {output_path}")
    output_path.mkdir(parents=True)
    (output_path / "assignment.json").write_text(
        json.dumps(assignment, sort_keys=True) + "\n", encoding="utf-8"
    )
    repository = args.repo.resolve()
    prior_run_id = os.environ.get("GITHUB_RUN_ID")
    prior_attempt = os.environ.get("GITHUB_RUN_ATTEMPT")
    os.environ["GITHUB_RUN_ID"] = str(args.run_id)
    os.environ["GITHUB_RUN_ATTEMPT"] = str(args.run_attempt)
    module_root = Path(__file__).resolve().parents[2]
    python_paths = [str(module_root), str(repository), os.environ.get("PYTHONPATH", "")]
    os.environ["PYTHONPATH"] = os.pathsep.join(dict.fromkeys(value for value in python_paths if value))
    old_cwd = Path.cwd()
    os.chdir(repository)
    try:
        returncode = record_serial.main(
            [
                "--record-dir",
                str(output_path / "record"),
                "--repo",
                str(repository),
                "--checkout-sha",
                args.checkout_sha,
                "--source-head",
                args.source_head,
                "--event-sha",
                args.event_sha,
                "--workflow",
                args.workflow,
                "--run-id",
                args.run_id,
                "--attempt",
                str(args.run_attempt),
                "--job-id",
                args.job_id,
                "--runner",
                args.runner,
                "--dependency-lock",
                "uv.lock",
                "--run-input",
                f"partition={args.partition_index}",
                "--run-input",
                f"assignment_sha256={run_partition._canonical_sha256(assignment)}",
                "--timeout-seconds",
                str(args.timeout_seconds),
                "--",
                "-p",
                "scripts.ci_evidence.test_lanes",
                "--test-lanes-results",
                str(output_path / "lane-results.json"),
                *assignment,
            ]
        )
    finally:
        os.chdir(old_cwd)
        if prior_run_id is None:
            os.environ.pop("GITHUB_RUN_ID", None)
        else:
            os.environ["GITHUB_RUN_ID"] = prior_run_id
        if prior_attempt is None:
            os.environ.pop("GITHUB_RUN_ATTEMPT", None)
        else:
            os.environ["GITHUB_RUN_ATTEMPT"] = prior_attempt
    packet_path = output_path / "record" / "packet.json"
    if not packet_path.is_file():
        raise ActivationError("worker did not produce a record packet")
    packet = _read_json(packet_path, "worker record packet")
    _write_json(
        output_path / "result.json",
        {
            "schema": WORKER_SCHEMA,
            "assignment": assignment,
            "partition_index": args.partition_index,
            "identity": {
                "repository": str(repository),
            "checkout_sha": args.checkout_sha,
            "source_head": args.source_head,
            "event_sha": args.event_sha,
                "run_id": args.run_id,
                "run_attempt": args.run_attempt,
                "runner": args.runner,
                "job_id": args.job_id,
            },
            "record_sha256": _sha256_file(packet_path),
            "record_dir_sha256": _sha256_file(output_path / "record" / "events.jsonl"),
            "lane_results_sha256": _sha256_file(output_path / "lane-results.json"),
            "process": {"observed_exit_code": returncode},
            "terminal_state": packet.get("terminal", {}).get("state"),
        },
    )


def _aggregate(args: argparse.Namespace) -> None:
    plan = _read_json(args.plan, "partition plan")
    if plan.get("schema_version") != partition.SCHEMA_VERSION:
        raise ActivationError("plan schema is unsupported")
    if plan.get("workers") != args.workers:
        raise ActivationError("plan worker count disagrees with declared worker count")
    repository = args.repo.resolve()
    activation_binding = _read_json(
        Path(args.plan).resolve().parent / "activation-binding.json", "activation binding"
    )
    selection = _read_json(args.work_root / "selection.json", "selection")
    inventory_document = _read_json(args.work_root / "inventory.json", "inventory")
    selected_envelope = set(validate_envelope(inventory_document, selection))
    fresh_inventory = partition.collect_inventory(repository, ("-q",))
    fresh_selected_ids = {entry["nodeid"] for entry in fresh_inventory["selected"]}
    fresh_deselected_ids = {entry["nodeid"] for entry in fresh_inventory["deselected"]}
    if set(fresh_selected_ids | fresh_deselected_ids) != {
        node["nodeid"] for node in inventory_document["nodes"]
    }:
        raise ActivationError("fresh partition collection is a foreign inventory")
    planned_ids = {
        nodeid for partition_entry in plan["partitions"] for nodeid in partition_entry["nodeids"]
    }
    if planned_ids != selected_envelope or planned_ids & fresh_deselected_ids:
        raise ActivationError("planned assignments are not the exact selected envelope")

    reasons: list[str] = []
    worker_records: list[dict[str, Any]] = []
    selected_nodeids: set[str] = set()
    for worker_index in range(args.workers):
        worker_root = args.work_root / f"worker-{worker_index}"
        result_path = worker_root / "result.json"
        assignment_path = worker_root / "assignment.json"
        record_dir = worker_root / "record"
        lane_path = worker_root / "lane-results.json"
        record_path = record_dir / "packet.json"
        if not record_path.is_file():
            reasons.append(f"missing worker {worker_index} record")
            continue
        if not result_path.is_file():
            reasons.append(f"missing worker {worker_index} result")
            continue
        result = _read_json(result_path, f"worker {worker_index} result")
        try:
            assignment = json.loads(assignment_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as error:
            reasons.append(f"worker {worker_index} assignment unreadable: {error}")
            continue
        partition_index = plan["partitions"][worker_index].get("index")
        if result.get("assignment") != assignment:
            reasons.append(f"worker {worker_index} assignment is not sealed")
        if result.get("partition_index") != partition_index:
            reasons.append(f"worker {worker_index} partition is mislabeled")
        identity = result.get("identity", {})
        if not isinstance(identity, dict) or (
            identity.get("checkout_sha") != activation_binding["checkout_sha"]
            or identity.get("source_head") != activation_binding["source_head"]
            or identity.get("event_sha") != activation_binding["event_sha"]
            or identity.get("run_id") != activation_binding["run_id"]
            or identity.get("run_attempt") != activation_binding["run_attempt"]
            or identity.get("job_id") != f"worker-{worker_index}"
        ):
            reasons.append(f"worker {worker_index} identity disagrees with activation binding")
        try:
            packet = run_partition._load_packet(record_dir)
            artifact_path, rows, _, _, _ = run_partition._events_binding(
                record_dir, packet, f"worker {worker_index}"
            )
            if artifact_path is None:
                raise run_partition.Refusal("raw phase stream is missing")
            run_partition._check_rows(rows)
            collection_ids, session_observed = run_partition._collection_facts(rows)
            run_partition._check_session_rows(packet, rows, session_observed, f"worker {worker_index}")
            run_partition._check_assignment_rows(rows, collection_ids, assignment)
            validation_args = types.SimpleNamespace(
                repository=identity.get("repository"),
                checkout_sha=identity.get("checkout_sha"),
                source_head=identity.get("source_head"),
                event_sha=identity.get("event_sha"),
                workflow="test",
                run_id=identity.get("run_id"),
                attempt=str(identity.get("run_attempt")),
                job_id=identity.get("job_id"),
                runner=identity.get("runner", "declared"),
                dependency_lock=repository / "uv.lock",
                index=partition_index,
                pytest_arg=[
                    "-p",
                    "scripts.ci_evidence.test_lanes",
                    "--test-lanes-results",
                    str(lane_path),
                ],
            )
            run_partition._check_identity(packet, validation_args, partition_index, assignment)
            run_partition._check_process(packet, result["process"].get("observed_exit_code"))
            state, _ = run_partition._derive_terminal(rows, collection_ids, session_observed, assignment, packet)
            run_partition._check_summary(packet, state, rows, collection_ids, session_observed)
            run_partition._check_seal(packet)
            entries = {entry["nodeid"]: entry for entry in plan["inventory"]["selected"]}
            run_partition._check_policy(entries, run_partition._by_node(rows), assignment)
            if state != "complete":
                reasons.append(f"worker {worker_index} terminal state is not complete")
        except (run_partition.Refusal, ActivationError, KeyError, OSError, ValueError) as error:
            reasons.append(f"worker {worker_index} record refused: {error}")
        try:
            lane_results = _read_json(lane_path, f"worker {worker_index} lane results")
            lane_nodes = [
                node
                for node in inventory_document["nodes"]
                if node.get("nodeid") in set(assignment)
            ]
            lane_reasons: list[str] = []
            outcomes = test_lanes._result_outcomes(lane_nodes, lane_results.get("phases", []), lane_reasons)
            reasons.extend(lane_reasons)
            if set(outcomes) != set(assignment) or any(
                outcome != "passed"
                for nodeid, outcome in outcomes.items()
            ):
                reasons.append(f"worker {worker_index} lane outcomes are not all executed and passing")
            if lane_results.get("candidate", {}).get("commit") != activation_binding["checkout_sha"]:
                reasons.append(f"worker {worker_index} lane candidate disagrees with checkout")
            if lane_results.get("policy_digest") != selection["policy_digest"]:
                reasons.append(f"worker {worker_index} lane policy digest is stale")
            if lane_results.get("workflow") != {
                "run_id": activation_binding["run_id"],
                "run_attempt": activation_binding["run_attempt"],
            }:
                reasons.append(f"worker {worker_index} lane workflow identity disagrees")
            for row in rows:
                if row["event"] != "phase":
                    continue
                matching = next(
                    (
                        phase
                        for phase in lane_results.get("phases", [])
                        if phase.get("nodeid") == row["nodeid"]
                        and phase.get("phase") == row["phase"]
                    ),
                    {},
                )
                if matching.get("outcome") != row["outcome"] or (
                    ("wasxfail" in row or "wasxfail" in matching)
                    and row.get("wasxfail") != matching.get("wasxfail")
                ):
                    reasons.append(
                        f"worker {worker_index} raw/lane disagreement for "
                        f"{row['nodeid']}/{row['phase']}"
                    )
        except (ActivationError, KeyError, OSError, ValueError, TypeError) as error:
            reasons.append(f"worker {worker_index} lane evidence refused: {error}")
        selected_nodeids.update(assignment)
        worker_records.append(
            {
                "index": worker_index,
                "assignment": assignment,
                "record_sha256": result.get("record_sha256"),
                "terminal_state": result.get("terminal_state"),
                "returncode": result.get("returncode"),
            }
        )

    report = {
        "schema": MIXER_SCHEMA,
        "verdict": "PASS" if not reasons else "FAIL",
        "reasons": reasons,
        "selected_nodeids": sorted(selected_nodeids),
        "selected_envelope": sorted(selected_envelope),
        "worker_records": worker_records,
    }
    output_path = args.output.resolve()
    if output_path.exists() and not output_path.is_dir():
        raise ActivationError("aggregate output already exists")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(output_path, report)
    if reasons:
        raise ActivationError("active aggregate refused: " + "; ".join(reasons))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--base", type=Path, required=True)
    prepare_parser.add_argument("--correctness", type=Path, required=True)
    prepare_parser.add_argument("--output", type=Path, required=True)

    event_parser = commands.add_parser("event")
    event_parser.add_argument("--event-file", type=Path, required=True)
    event_parser.add_argument("--event-name", required=True)
    event_parser.add_argument("--repo", type=Path, default=Path("."))
    event_parser.add_argument("--output", type=Path, required=True)

    select_parser = commands.add_parser("select")
    select_parser.add_argument("--repo", type=Path, required=True)
    select_parser.add_argument("--event-json", type=Path, required=True)
    select_parser.add_argument("--base", required=True)
    select_parser.add_argument("--head", required=True)
    select_parser.add_argument("--output", type=Path, required=True)

    plan_parser = commands.add_parser("plan")
    plan_parser.add_argument("--repo", type=Path, required=True)
    plan_parser.add_argument("--selection", type=Path, required=True)
    plan_parser.add_argument("--checkout-sha", required=True)
    plan_parser.add_argument("--source-repo", type=Path, required=True)
    plan_parser.add_argument("--source-head", required=True)
    plan_parser.add_argument("--event-sha", required=True)
    plan_parser.add_argument("--event-name", required=True)
    plan_parser.add_argument("--event-file", type=Path, required=True)
    plan_parser.add_argument("--workflow", default="test")
    plan_parser.add_argument("--run-id", required=True)
    plan_parser.add_argument("--run-attempt", type=int, required=True)
    plan_parser.add_argument("--output", type=Path, required=True)

    worker_parser = commands.add_parser("worker")
    worker_parser.add_argument("--plan", type=Path, required=True)
    worker_parser.add_argument("--partition-index", type=int, required=True)
    worker_parser.add_argument("--repo", type=Path, required=True)
    worker_parser.add_argument("--checkout-sha", required=True)
    worker_parser.add_argument("--source-head", required=True)
    worker_parser.add_argument("--event-sha", required=True)
    worker_parser.add_argument("--workflow", required=True)
    worker_parser.add_argument("--run-id", required=True)
    worker_parser.add_argument("--run-attempt", type=int, required=True)
    worker_parser.add_argument("--job-id", required=True)
    worker_parser.add_argument("--runner", required=True)
    worker_parser.add_argument("--timeout-seconds", type=float, default=1800.0)
    worker_parser.add_argument("--output", type=Path, required=True)

    aggregate_parser = commands.add_parser("aggregate")
    aggregate_parser.add_argument("--plan", type=Path, required=True)
    aggregate_parser.add_argument("--workers", type=int, default=4)
    aggregate_parser.add_argument("--repo", type=Path, required=True)
    aggregate_parser.add_argument("--work-root", type=Path, required=True)
    aggregate_parser.add_argument("--output", type=Path, required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "prepare":
        prepare(args.base, args.correctness, args.output)
        return 0
    if args.command == "event":
        _event(args)
        return 0
    if args.command == "select":
        _read_json(args.event_json, "selection event")
        select(args.repo, args.event_json, args.base, args.head, args.output)
        return 0
    if args.command == "plan":
        _plan(args)
        return 0
    if args.command == "worker":
        _worker(args)
        return 0
    if args.command == "aggregate":
        _aggregate(args)
        return 0
    raise ActivationError(f"unknown command {args.command!r}")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ActivationError as error:
        print(error)
        raise SystemExit(2) from error
