"""Prepare inert, reversible protected-CI activation changes."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
from pathlib import Path
from typing import Any, Sequence

from scripts.ci_evidence import partition
from scripts.ci_evidence.test_lanes import (
    SELECTION_SCHEMA,
    inventory as lane_inventory,
    load_policy,
    select,
)

PROPOSAL_SCHEMA = "ergane.ci-evidence.activation-proposal/1"
EVENT_SCHEMA = "ergane.ci-evidence.selection-event/1"
WORKER_SCHEMA = "ergane.ci-evidence.active-worker/1"
MIXER_SCHEMA = "ergane.ci-evidence.active-aggregate/1"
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
    if selection.get("candidate", {}).get("commit") != inventory_document.get("candidate", {}).get(
        "commit"
    ):
        raise ActivationError("policy-bound inventory is foreign")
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
    selection = _read_json(args.selection, "accepted selection")
    inventory_path = args.repo.resolve() / ".activation-inventory.json"
    policy_document = lane_inventory(args.repo, inventory_path)
    selected_ids = set(validate_envelope(policy_document, selection))
    complete_partition = partition.collect_inventory(args.repo, ("-q",))
    complete_ids = {
        entry["nodeid"]
        for entry in complete_partition["selected"] + complete_partition["deselected"]
    }
    if complete_ids != {node["nodeid"] for node in policy_document["nodes"]}:
        raise ActivationError("partition collection is a foreign inventory")

    selected_entries = [
        entry for entry in complete_partition["selected"] if entry["nodeid"] in selected_ids
    ]
    deselected_entries = [
        entry
        for entry in complete_partition["deselected"]
        if entry["nodeid"] not in selected_ids
    ]
    filtered = {
        "binding": {
            **complete_partition["binding"],
            "inventory_sha256": partition._sha256(
                {"selected": selected_entries, "deselected": deselected_entries}
            ),
        },
        "configuration": complete_partition["configuration"],
        "deselected": deselected_entries,
        "rootdir": complete_partition["rootdir"],
        "selected": selected_entries,
        "args": complete_partition["args"],
    }
    plan = partition.build_plan(
        inventory=filtered,
        timings_path=None,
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


def _worker(args: argparse.Namespace) -> None:
    plan = _read_json(args.plan, "partition plan")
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
    returncode = record_serial.main(
        [
            "--record-dir",
            str(output_path / "record"),
            "--repo",
            str(args.repo.resolve()),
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
            args.run_attempt,
            "--job-id",
            args.job_id,
            "--runner",
            args.runner,
            "--dependency-lock",
            "uv.lock",
            "--run-input",
            f"plan={args.plan.resolve()}",
            "--run-input",
            f"partition_index={args.partition_index}",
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
    packet_path = output_path / "record" / "packet.json"
    if not packet_path.is_file():
        raise ActivationError("worker did not produce a record packet")
    packet = _read_json(packet_path, "worker record packet")
    _write_json(
        output_path / "result.json",
        {
            "schema": WORKER_SCHEMA,
            "assignment": assignment,
            "record_path": str(packet_path.resolve()),
            "record_sha256": _sha256_file(packet_path),
            "returncode": returncode,
            "terminal_state": packet.get("terminal", {}).get("state"),
        },
    )


def _aggregate(args: argparse.Namespace) -> None:
    plan = _read_json(args.plan, "partition plan")
    if plan.get("schema_version") != partition.SCHEMA_VERSION:
        raise ActivationError("plan schema is unsupported")
    if plan.get("workers") != args.workers:
        raise ActivationError("plan worker count disagrees with declared worker count")

    reasons: list[str] = []
    worker_records: list[dict[str, Any]] = []
    selected_nodeids: set[str] = set()
    for worker_index in range(args.workers):
        result_path = args.repo / "worker" / str(worker_index) / "result.json"
        assignment_path = args.repo / "worker" / str(worker_index) / "assignment.json"
        record_path = args.repo / "worker" / str(worker_index) / "record" / "packet.json"
        if not record_path.is_file():
            reasons.append(f"missing worker {worker_index} record")
            continue
        if not result_path.is_file():
            reasons.append(f"missing worker {worker_index} result")
            continue
        result = _read_json(result_path, f"worker {worker_index} result")
        assignment = _read_json(assignment_path, f"worker {worker_index} assignment")
        partition_index = plan["partitions"][worker_index].get("index")
        if result.get("assignment") != assignment:
            reasons.append(f"worker {worker_index} assignment is not sealed")
        if result.get("partition_index") != partition_index:
            reasons.append(f"worker {worker_index} partition is mislabeled")
        packet = _read_json(record_path, f"worker {worker_index} record")
        if packet.get("terminal", {}).get("state") != "complete":
            reasons.append(f"worker {worker_index} terminal state is not complete")
        if "seal" not in packet:
            reasons.append(f"worker {worker_index} has no complete seal")
        if result.get("returncode") != 0:
            reasons.append(f"worker {worker_index} child exit was {result.get('returncode')}")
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
    plan_parser.add_argument("--source-head", required=True)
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
