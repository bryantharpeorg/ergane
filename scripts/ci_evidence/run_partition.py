"""US2 worker: run one validated partition assignment through the 218 recorder.

The worker owns exactly one partition of a partition plan.  Before anything
executes it checks three declarations against the tree: the repository's actual
``git rev-parse HEAD``, the plan's binding (checkout, lock, inventory,
configuration, group policy and timings, revalidated against a *fresh*
collection of the declared pytest arguments) and the partition's assignment,
which must be a duplicate-free, disjoint, ordered subset of that collection.

It then drives the landed 218 recorder -- ``scripts/ci_evidence/record_serial.py``
with its real CLI, never a rewritten schema -- over the assigned node ids in the
assigned collection order, binding the partition and the ordered assignment
digest into the recorder's own identity with ``--run-input`` so the packet's
seal covers them.

The evidence the worker accepts is the *raw phase stream* and the recorder's
real process status, re-derived here independently of the packet's summary:

- exactly one execution per node and phase (``duplicate-phase-execution``),
  because the recorder's finalizer maps both three and six phase rows into one
  sealed one-pass summary;
- a recorded collection equal to the assignment (``unexpected-test-id``,
  ``missing-test-id``, ``collection-order-drift``);
- a recorder identity and run inputs equal to the declaration, including the
  run attempt, so another attempt's evidence cannot be substituted;
- a seal present exactly on a complete packet, recomputed over the packet body;
- an independently derived terminal state that equals the packet's terminal and
  process claims, so a summary cannot replace a killed or failed run;
- the declared skip/xfail policy honoured where a node executed;
- for a complete partition, every assigned node's outcome signature equal to
  the *serial control* run of the same checkout (``outcome-drift``).

The result document this module publishes is transport, never a seal: it carries
no ``seal`` field, and it references the raw events and packet by sha256.  A
refused partition publishes no result at all, so an absent result fails closed.

Invoke it from the repository root as
``python -m scripts.ci_evidence.run_partition run|verify ...``.  ``run`` launches
the recorder into an empty ``--record-dir``; ``verify`` re-performs every check
over a record directory that already exists, which is how a delivered artifact
is re-read.  Only an exact validated assignment with complete, attributable
evidence exits zero; a failing or interrupted partition mirrors the recorder's
own exit status and publishes the failure with no seal.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from scripts.ci_evidence import partition

SCHEMA = "ergane.ci-evidence.partition-result/1"
RECORDER_SCHEMA = "ergane.ci-evidence.serial/1"
RECORDER = Path(__file__).resolve().parent / "record_serial.py"
REFUSAL_EXIT = 2
MAX_JSON_BYTES = 64 * 1024 * 1024
MAX_PACKET_BYTES = 256 * 1024 * 1024
MAX_PHASE_ROWS = 1_000_000
MAX_RESULT_BYTES = 8 * 1024 * 1024
# A duration is milliseconds.  This bound is far above any real phase and keeps
# an arbitrarily large JSON integer from being converted to a float at all.
MAX_DURATION_MS = 10 ** 15
GIT_TIMEOUT_S = 120.0
PHASES = ("setup", "call", "teardown")
STATES = ("complete", "failed", "incomplete")
PROCESS_STATUSES = ("completed", "timeout", "cancelled", "error")
OBSERVED_EXIT_CODES = {"timeout": 124, "cancelled": 125, "error": 127}
IDENTITY_FIELDS = (
    "repository",
    "checkout_sha",
    "source_head",
    "event_sha",
    "workflow",
    "run_id",
    "attempt",
    "job_id",
    "runner",
)
SERIAL_SHARED_FIELDS = (
    "repository",
    "checkout_sha",
    "source_head",
    "event_sha",
    "workflow",
    "run_id",
    "attempt",
)
SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")
# The landed recorder emits exactly these keys per event; anything else is a
# fabricated control field rather than recorded evidence.
EVENT_KEYS = {
    "collection": {"event", "nodeids", "duration_ms", "mono_ns"},
    "collecterror": {"event", "nodeid", "outcome", "mono_ns"},
    "sessionfinish": {"event", "exitstatus", "mono_ns"},
    "phase": {
        "event",
        "phase",
        "nodeid",
        "outcome",
        "duration_ms",
        "mono_ns",
        "wasxfail",
        "xfail_strict",
    },
}
EVENTS_ARTIFACT = "events.jsonl"
CHILD_OUTPUT_KEYS = ("path", "sha256", "bytes")
EVENTS_BLOCK_KEYS = ("path", "sha256", "bytes", "truncated_lines")


class Refusal(RuntimeError):
    """A declared input or recorded fact the worker cannot attribute to a run."""


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _canonical_sha256(value: object) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _render(value: object, width: int = 200) -> str:
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True)
    return text if len(text) <= width else text[:width] + "..."


def _join_bounded(values: list, limit: int = 4) -> str:
    head = ",".join(_render(value, 120) for value in values[:limit])
    return head + (f",+{len(values) - limit} more" if len(values) > limit else "")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _digest_if_present(path: Path) -> str | None:
    return _sha256_file(path) if path.is_file() else None


def _read_bounded(path: Path, limit: int, description: str) -> bytes:
    path = Path(path)
    # Reuse the planner's bounded reader: it refuses a symlink, a traversal or
    # a non-regular file before opening, so a delivered artifact cannot point
    # outside the record directory it claims to be evidence for.
    try:
        return partition._read_bytes(path, description, limit)
    except partition.PartitionError as error:
        raise Refusal(str(error)) from error


def _contained_path(base: Path, relative: object, description: str) -> Path:
    """A declared artifact path that must stay a bounded relative path."""
    if not isinstance(relative, str) or not relative:
        raise Refusal(f"{description} declares no path")
    candidate = Path(relative)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise Refusal(f"{description} is not a bounded relative path: {relative!r}")
    path = Path(base) / candidate
    if path.is_symlink():
        raise Refusal(f"{description} is a symlink, not recorded evidence: {path}")
    resolved_base = Path(base).resolve()
    resolved = path.resolve()
    if resolved_base not in resolved.parents:
        raise Refusal(f"{description} escapes its record directory: {path}")
    return path


def _regular_file(
    base: Path, relative: object, description: str, *, allow_absent: bool = False
) -> Path | None:
    path = _contained_path(base, relative, description)
    if not path.exists():
        if allow_absent:
            return None
        raise Refusal(f"{description} is absent: {path}")
    if not path.is_file():
        raise Refusal(f"{description} is not a regular file: {path}")
    return path


def _check_duration(value: object, description: str) -> None:
    if type(value) is int:
        if value < 0 or value > MAX_DURATION_MS:
            raise Refusal(f"{description} has an implausible duration: {_render(value)}")
        return
    if type(value) is float:
        if not math.isfinite(value) or value < 0 or value > MAX_DURATION_MS:
            raise Refusal(f"{description} has an implausible duration: {_render(value)}")
        return
    raise Refusal(f"{description} has no numeric duration")


def _git_head(repo_root: Path) -> str:
    if not repo_root.is_dir():
        raise Refusal(f"repo root is not a directory: {repo_root}")
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise Refusal(f"checkout identity unavailable: {error}") from error
    head = proc.stdout.strip()
    if proc.returncode != 0 or not SHA_PATTERN.match(head):
        raise Refusal(f"checkout identity unavailable in {repo_root}: git rev-parse HEAD failed")
    return head


def _load_plan(path: Path) -> dict:
    # Reuse the planner's bounded decoder: consumers share its schema instead of
    # growing a parallel one (contracts.md, identity and completeness schema).
    plan = partition._decode_json(
        _read_bounded(path, MAX_PACKET_BYTES, "partition plan"), "partition plan"
    )
    if not isinstance(plan, dict):
        raise Refusal("partition plan is not a JSON object")
    return plan


def _load_packet(record_dir: Path) -> dict:
    packet = partition._decode_json(
        _read_bounded(record_dir / "packet.json", MAX_JSON_BYTES, "recorder packet"),
        "recorder packet",
    )
    if not isinstance(packet, dict) or packet.get("schema") != RECORDER_SCHEMA:
        raise Refusal("recorder packet does not carry the serial evidence schema")
    for key in ("identity", "process", "phases", "summary", "terminal", "artifacts"):
        if not isinstance(packet.get(key), dict):
            raise Refusal(f"recorder packet has no {key} block")
    for name in ("collection", "session"):
        block = packet["phases"].get(name)
        if not isinstance(block, dict) or type(block.get("observed")) is not bool:
            raise Refusal(f"recorder packet has no usable {name} phase summary")
    artifacts = packet["artifacts"]
    events_block = artifacts.get("events")
    if not isinstance(events_block, dict) or any(key not in events_block for key in EVENTS_BLOCK_KEYS):
        raise Refusal("recorder packet has no complete events artifact block")
    if events_block.get("path") != EVENTS_ARTIFACT:
        raise Refusal(
            f"recorder packet events artifact names a foreign path: {_render(events_block.get('path'))}"
        )
    if events_block.get("sha256") is not None and not SHA_PATTERN.match(str(events_block.get("sha256"))):
        raise Refusal("recorder packet records an unusable raw phase stream digest")
    if type(events_block.get("bytes")) is not int or events_block["bytes"] < 0:
        raise Refusal("recorder packet records an unusable raw phase stream byte count")
    if type(events_block.get("truncated_lines")) is not int or events_block["truncated_lines"] < 0:
        raise Refusal("recorder packet records an unusable truncated-line count")
    child = artifacts.get("child_output")
    if not isinstance(child, dict) or any(key not in child for key in CHILD_OUTPUT_KEYS):
        raise Refusal("recorder packet has no complete child output artifact block")
    terminal = packet["terminal"]
    if terminal.get("state") not in STATES:
        raise Refusal(f"recorder packet has an unknown terminal state: {terminal.get('state')!r}")
    return packet


def _read_events(path: Path, description: str = "raw phase stream") -> tuple:
    """Stream the raw phase rows: bounded, strictly decoded, and counted honestly.

    The row decoder is the planner's strict one -- duplicate keys, non-finite
    numbers and lone surrogates are refused rather than silently resolved by
    ``json.loads``, so a fabricated row cannot hide behind lenient parsing.
    A row the strict decoder refuses raises here instead of being counted, so
    the returned parse-error count is always zero: a packet that claims
    unparseable rows contradicts a file that decoded strictly.
    """
    rows: list = []
    parse_errors = 0
    total = 0
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for number, line in enumerate(handle, start=1):
            total += len(line)
            if total > MAX_JSON_BYTES:
                raise Refusal(f"{description} exceeds {MAX_JSON_BYTES} bytes")
            digest.update(line)
            if not line.strip():
                continue
            if len(rows) + 1 > MAX_PHASE_ROWS:
                raise Refusal(f"{description} exceeds {MAX_PHASE_ROWS} rows")
            try:
                decoded = partition._decode_json(line, f"{description} row {number}")
            except partition.PartitionError as error:
                raise Refusal(f"{description} row {number} is not strict JSON: {error}") from error
            if not isinstance(decoded, dict):
                raise Refusal(f"{description} row {number} is not a JSON object")
            rows.append(decoded)
    return rows, total, digest.hexdigest(), parse_errors


def _check_rows(rows: list) -> None:
    """Structural validity, monotone time and one execution per node phase."""
    previous = None
    counts: dict = {}
    collections = 0
    sessions = 0
    for row in rows:
        kind = row.get("event")
        if not isinstance(kind, str) or not kind:
            raise Refusal("raw phase stream has an event row without an event name")
        allowed = EVENT_KEYS.get(kind)
        if allowed is None:
            raise Refusal(f"raw phase stream has an unknown event name: {kind!r}")
        unexpected = sorted(set(row) - allowed)
        if unexpected:
            raise Refusal(f"raw {kind} event carries unexpected fields: {_join_bounded(unexpected)}")
        mono = row.get("mono_ns")
        if type(mono) is not int:
            raise Refusal("raw phase stream has an event row without an integer mono_ns")
        if previous is not None and mono < previous:
            raise Refusal("raw phase stream is not in recorded order")
        previous = mono
        if kind == "collection":
            collections += 1
            nodeids = row.get("nodeids")
            if not isinstance(nodeids, list):
                raise Refusal("raw collection event has no node id list")
            _check_duration(row.get("duration_ms"), "raw collection event")
            for nodeid in nodeids:
                partition._nodeid(nodeid)
            if len(set(nodeids)) != len(nodeids):
                raise Refusal("raw collection event repeats a node id")
        elif kind == "sessionfinish":
            sessions += 1
            if type(row.get("exitstatus")) is not int:
                raise Refusal("raw session event has no integer exit status")
        elif kind == "collecterror":
            if not isinstance(row.get("nodeid"), str):
                raise Refusal("raw collect error has no node id")
            if row.get("outcome") not in ("failed", "error"):
                raise Refusal(f"raw collect error has an unknown outcome: {row.get('outcome')!r}")
        elif kind == "phase":
            if row.get("phase") not in PHASES:
                raise Refusal(f"raw phase row has an unknown phase: {row.get('phase')!r}")
            nodeid = partition._nodeid(row.get("nodeid"))
            if row.get("outcome") not in ("passed", "failed", "skipped"):
                raise Refusal(f"raw phase row has an unknown outcome: {row.get('outcome')!r}")
            _check_duration(row.get("duration_ms"), f"raw phase row {row['phase']}")
            if "wasxfail" in row and not isinstance(row["wasxfail"], str):
                raise Refusal("raw phase row has a non-textual xfail reason")
            if "xfail_strict" in row and type(row["xfail_strict"]) is not bool:
                raise Refusal("raw phase row has a non-boolean xfail strictness")
            key = (nodeid, row["phase"])
            counts[key] = counts.get(key, 0) + 1
    if collections > 1:
        raise Refusal("raw phase stream has more than one collection event")
    if sessions > 1:
        raise Refusal("raw phase stream has more than one session event")
    duplicates = {}
    for (nodeid, phase), count in counts.items():
        if count > 1:
            duplicates.setdefault(nodeid, {})[phase] = count
    if duplicates:
        nodeid = next(iter(duplicates))
        rendered = ",".join(f"{phase}={duplicates[nodeid][phase]}" for phase in sorted(duplicates[nodeid]))
        raise Refusal(f"duplicate-phase-execution:{nodeid}:{rendered}")


def _collection_facts(rows: list) -> tuple:
    collection = next((row for row in rows if row["event"] == "collection"), None)
    session = any(row["event"] == "sessionfinish" for row in rows)
    return (list(collection["nodeids"]) if collection is not None else None), session


def _check_session_rows(packet: dict, rows: list, session_observed: bool, description: str) -> None:
    """The raw session exit and the declared process exit must be the same fact."""
    session = next((row for row in rows if row["event"] == "sessionfinish"), None)
    recorded = packet["phases"]["session"]
    if session is None:
        if recorded.get("observed"):
            raise Refusal(f"{description} session summary disagrees with the raw phase stream")
        return
    if not session_observed or not recorded.get("observed"):
        raise Refusal(f"{description} session summary disagrees with the raw phase stream")
    if recorded.get("exitstatus") != session["exitstatus"]:
        raise Refusal(f"{description} raw session exit status disagrees with the packet summary")
    process = packet["process"]
    if process["status"] == "completed" and process.get("exit_code") != session["exitstatus"]:
        raise Refusal(f"{description} raw session exit status disagrees with the recorded process exit")


def _events_binding(record_dir: Path, packet: dict, description: str) -> tuple:
    """Bind the declared events artifact to the file actually on disk."""
    block = packet["artifacts"]["events"]
    path = _regular_file(record_dir, EVENTS_ARTIFACT, f"{description} raw phase stream", allow_absent=True)
    if path is None:
        if block.get("sha256") is not None:
            raise Refusal(f"{description} raw phase stream is absent but the packet records its digest")
        return None, [], 0, None, 0
    rows, total, digest, parse_errors = _read_events(path, f"{description} raw phase stream")
    if block.get("sha256") != digest:
        raise Refusal(f"{description} raw phase stream does not match the packet's recorded event artifact")
    if block.get("bytes") != total:
        raise Refusal(f"{description} raw phase stream byte count does not match the packet")
    if block.get("truncated_lines") != parse_errors:
        raise Refusal(f"{description} raw phase stream parse count does not match the packet")
    return path, rows, total, digest, parse_errors


def _check_assignment_rows(rows: list, collection_ids, assignment: list) -> None:
    assigned = set(assignment)
    foreign = sorted({row["nodeid"] for row in rows if row["event"] == "phase" and row["nodeid"] not in assigned})
    if foreign:
        raise Refusal("unexpected-test-id:" + _join_bounded(foreign))
    if collection_ids is None:
        return
    unexpected = [nodeid for nodeid in collection_ids if nodeid not in assigned]
    if unexpected:
        raise Refusal("unexpected-test-id:" + _join_bounded(unexpected))
    recorded = set(collection_ids)
    missing = [nodeid for nodeid in assignment if nodeid not in recorded]
    if missing:
        raise Refusal("missing-test-id:" + _join_bounded(missing))
    if collection_ids != list(assignment):
        raise Refusal("collection-order-drift: recorded collection does not equal the assignment order")


def _check_identity(packet: dict, args, index: int, assignment: list) -> None:
    identity = packet["identity"]
    declared = {
        "repository": args.repository,
        "checkout_sha": args.checkout_sha,
        "source_head": args.source_head,
        "event_sha": args.event_sha,
        "workflow": args.workflow,
        "run_id": args.run_id,
        "attempt": args.attempt,
        "job_id": args.job_id,
        "runner": args.runner,
    }
    for field in IDENTITY_FIELDS:
        if identity.get(field) != declared[field]:
            raise Refusal(
                f"recorded identity mismatch: {field} is {_render(identity.get(field))}, "
                f"declared {_render(declared[field])}"
            )
    lock = identity.get("dependency_lock")
    if not isinstance(lock, dict) or lock.get("sha256") != _sha256_file(args.dependency_lock):
        raise Refusal("recorded identity mismatch: dependency lock digest")
    run_inputs = identity.get("run_inputs")
    if not isinstance(run_inputs, dict):
        raise Refusal("recorder packet records no run inputs")
    if run_inputs.get("partition") != str(index):
        raise Refusal(
            f"recorded run input mismatch: partition is {_render(run_inputs.get('partition'))}, declared {index}"
        )
    digest = _canonical_sha256(assignment)
    if run_inputs.get("assignment_sha256") != digest:
        raise Refusal("recorded run input mismatch: assignment digest")
    if run_inputs.get("pytest_args") != [*args.pytest_arg, *assignment]:
        raise Refusal("recorded pytest arguments do not equal the declared assignment order")


def _check_process(packet: dict, observed_exit) -> None:
    process = packet["process"]
    status = process.get("status")
    if status not in PROCESS_STATUSES:
        raise Refusal(f"recorder process status is unknown: {status!r}")
    recorded_exit = process.get("exit_code")
    if status == "completed":
        if type(recorded_exit) is not int:
            raise Refusal("a completed recorder process carries no integer exit code")
        expected = recorded_exit
    else:
        if recorded_exit is not None:
            raise Refusal(
                f"recorder process exit code {_render(recorded_exit)} does not match status {status!r}"
            )
        expected = OBSERVED_EXIT_CODES[status]
    if observed_exit is not None and observed_exit != expected:
        raise Refusal(
            f"observed process exit {observed_exit} does not match the recorded {status}/{_render(recorded_exit)}"
        )


def _derive_terminal(rows: list, collection_ids, session_observed: bool, assignment: list, packet: dict) -> tuple:
    """Re-derive the terminal state from raw rows and the real process status."""
    status = packet["process"]["status"]
    exit_code = packet["process"]["exit_code"]
    by_node: dict = {}
    for row in rows:
        if row["event"] == "phase":
            by_node.setdefault(row["nodeid"], {})[row["phase"]] = row
    incomplete: list = []
    failed: list = []
    if status != "completed":
        incomplete.append(f"process-{status}")
    elif exit_code != 0:
        failed.append(f"exit-{exit_code}")
    if collection_ids is None:
        incomplete.append("collection-absent")
    if not session_observed:
        incomplete.append("session-absent")
    for row in rows:
        if row["event"] == "collecterror":
            failed.append(f"collection-error:{row['nodeid']}")
    for nodeid in assignment:
        node = by_node.get(nodeid, {})
        setup = node.get("setup")
        call = node.get("call")
        teardown = node.get("teardown")
        if setup is None:
            if status == "completed":
                failed.append(f"setup-unobserved:{nodeid}")
            continue
        if "wasxfail" not in setup and setup["outcome"] == "failed":
            failed.append(f"setup-failed:{nodeid}")
        if call is None:
            if "wasxfail" in setup or setup["outcome"] in ("skipped", "failed"):
                pass
            elif status == "completed":
                failed.append(f"call-absent-unaccounted:{nodeid}")
        elif call["outcome"] == "failed" and "wasxfail" not in call:
            failed.append(f"call-failed:{nodeid}")
        if teardown is None:
            if status == "completed":
                failed.append(f"teardown-unobserved:{nodeid}")
        elif teardown["outcome"] == "failed":
            failed.append(f"teardown-failed:{nodeid}")
    if incomplete:
        return "incomplete", incomplete + failed
    if failed:
        return "failed", failed
    return "complete", []


def _derive_summary(by_node: dict, collection_ids, collect_errors: int) -> dict:
    summary = {
        "collected": len(collection_ids) if collection_ids is not None else None,
        "passed": 0,
        "failed": 0,
        "skipped": 0,
        "xfailed": 0,
        "xpassed": 0,
        "setup_failed": 0,
        "teardown_failed": 0,
        "collection_errors": collect_errors,
    }
    for node in by_node.values():
        setup = node.get("setup")
        if setup is not None:
            if "wasxfail" in setup:
                summary["xfailed"] += 1
            elif setup["outcome"] == "failed":
                summary["setup_failed"] += 1
            elif setup["outcome"] == "skipped":
                summary["skipped"] += 1
        call = node.get("call")
        if call is not None:
            if "wasxfail" in call:
                summary["xpassed" if call["outcome"] == "passed" else "xfailed"] += 1
            elif call["outcome"] == "passed":
                summary["passed"] += 1
            elif call["outcome"] == "skipped":
                summary["skipped"] += 1
            else:
                summary["failed"] += 1
        teardown = node.get("teardown")
        if teardown is not None and teardown["outcome"] == "failed":
            summary["teardown_failed"] += 1
    return summary


def _check_summary(packet: dict, state: str, rows: list, collection_ids, session_observed: bool) -> dict:
    terminal = packet["terminal"]
    if terminal.get("state") != state:
        raise Refusal(
            f"recorded terminal state {terminal.get('state')!r} differs from the raw phase stream {state!r}"
        )
    phases = packet["phases"]
    if not isinstance(phases.get("collection"), dict) or not isinstance(phases.get("session"), dict):
        raise Refusal("recorder packet has no collection/session summary")
    if bool(phases["collection"].get("observed")) != (collection_ids is not None):
        raise Refusal("packet collection summary disagrees with the raw phase stream")
    if collection_ids is not None and list(phases["collection"].get("nodeids") or []) != list(collection_ids):
        raise Refusal("packet collection summary disagrees with the raw phase stream")
    if bool(phases["session"].get("observed")) != session_observed:
        raise Refusal("packet session summary disagrees with the raw phase stream")
    if session_observed and packet["process"]["status"] == "completed":
        if phases["session"].get("exitstatus") != packet["process"]["exit_code"]:
            raise Refusal("packet session exit status disagrees with the process exit code")
    by_node: dict = {}
    for row in rows:
        if row["event"] == "phase":
            by_node.setdefault(row["nodeid"], {})[row["phase"]] = row
    errors = sum(1 for row in rows if row["event"] == "collecterror")
    derived = _derive_summary(by_node, collection_ids, errors)
    recorded = packet["summary"]
    for key, value in derived.items():
        if recorded.get(key) != value:
            raise Refusal(f"packet summary disagrees with the raw phase stream: {key}")
    return derived


def _check_seal(packet: dict) -> None:
    state = packet["terminal"]["state"]
    seal = packet.get("seal")
    if state == "complete":
        if not isinstance(seal, dict):
            raise Refusal("a complete packet carries no recorder seal")
        if seal.get("kind") != "complete":
            raise Refusal(f"recorder seal kind {seal.get('kind')!r} is not complete")
        body = {key: value for key, value in packet.items() if key != "seal"}
        digest = hashlib.sha256((json.dumps(body, sort_keys=True, indent=2) + "\n").encode("utf-8")).hexdigest()
        if seal.get("packet_sha256") != digest:
            raise Refusal("recorder seal does not match the packet body")
    elif seal is not None:
        raise Refusal(f"recorder seal is present on a {state} packet")


def _check_policy(entries: dict, by_node: dict, assignment: list) -> None:
    for nodeid in assignment:
        setup = by_node.get(nodeid, {}).get("setup")
        if setup is None:
            continue
        policy = entries[nodeid]["outcome_policy"]
        if policy["skip"] is not None and setup["outcome"] != "skipped":
            raise Refusal(f"declared-skip-not-honored:{nodeid}")
        observed_xfail = any("wasxfail" in row for row in by_node.get(nodeid, {}).values())
        if policy["xfail"] is not None and not observed_xfail:
            raise Refusal(f"declared-xfail-not-honored:{nodeid}")


def _by_node(rows: list) -> dict:
    grouped: dict = {}
    for row in rows:
        if row["event"] == "phase":
            grouped.setdefault(row["nodeid"], {})[row["phase"]] = row
    return grouped


def _signature(node: dict) -> list:
    return [
        [phase, node[phase]["outcome"], node[phase].get("wasxfail")] if phase in node else [phase, None, None]
        for phase in PHASES
    ]


def _check_serial(args, assignment: list, entries: dict, full_order: list, by_node: dict) -> None:
    serial_dir = Path(args.serial_record_dir)
    packet = _load_packet(serial_dir)
    _, rows, _, _, _ = _events_binding(serial_dir, packet, "serial control")
    _check_rows(rows)
    if packet["terminal"]["state"] != "complete":
        raise Refusal(f"serial control is not a complete baseline: {packet['terminal']['state']}")
    _check_seal(packet)
    identity = packet["identity"]
    for field in SERIAL_SHARED_FIELDS:
        if identity.get(field) != getattr(args, field):
            raise Refusal(f"serial control identity mismatch: {field}")
    collection_ids, session_observed = _collection_facts(rows)
    _check_session_rows(packet, rows, session_observed, "serial control")
    state, reasons = _derive_terminal(rows, collection_ids, session_observed, full_order, packet)
    if state != "complete":
        raise Refusal("serial control is not a complete baseline: " + _join_bounded(reasons))
    collection = packet["phases"]["collection"]
    if not collection.get("observed") or list(collection.get("nodeids") or []) != list(full_order):
        raise Refusal("serial control did not collect the complete inventory in order")
    if collection_ids != list(full_order):
        raise Refusal("serial control raw collection does not equal the complete inventory order")
    run_inputs = identity.get("run_inputs")
    if not isinstance(run_inputs, dict):
        raise Refusal("serial control records no run inputs")
    if run_inputs.get("pytest_args") != list(args.pytest_arg):
        raise Refusal("serial control ran different pytest arguments")
    serial_nodes = _by_node(rows)
    for nodeid in assignment:
        if nodeid not in serial_nodes:
            raise Refusal(f"serial-control-missing-test:{nodeid}")
        if _signature(serial_nodes[nodeid]) != _signature(by_node[nodeid]):
            raise Refusal(
                f"outcome-drift:{nodeid}:serial={_render(_signature(serial_nodes[nodeid]), 160)}"
                f":partition={_render(_signature(by_node[nodeid]), 160)}"
            )


def _check_record(args, index: int, assignment: list) -> dict:
    record_dir = Path(args.record_dir)
    if not record_dir.is_dir():
        raise Refusal(f"record directory is absent: {record_dir}")
    packet = _load_packet(record_dir)
    events_block = packet["artifacts"]["events"]
    _, rows, _, _, _ = _events_binding(record_dir, packet, "partition")
    child = packet["artifacts"]["child_output"]
    if child.get("sha256") is not None:
        child_path = _regular_file(record_dir, child.get("path"), "recorded child output")
        if _sha256_file(child_path) != child["sha256"]:
            raise Refusal("recorded child output does not match the packet")
    _check_rows(rows)
    collection_ids, session_observed = _collection_facts(rows)
    _check_session_rows(packet, rows, session_observed, "partition")
    _check_assignment_rows(rows, collection_ids, assignment)
    _check_identity(packet, args, index, assignment)
    _check_process(packet, args.observed_exit)
    state, reasons = _derive_terminal(rows, collection_ids, session_observed, assignment, packet)
    summary = _check_summary(packet, state, rows, collection_ids, session_observed)
    _check_seal(packet)
    by_node = _by_node(rows)
    if state == "complete":
        _check_policy(args.entries, by_node, assignment)
        _check_serial(args, assignment, args.entries, args.full_order, by_node)
    return {
        "packet": packet,
        "rows": rows,
        "state": state,
        "reasons": reasons,
        "summary": summary,
        "collection": collection_ids,
        "by_node": by_node,
        "events": {
            "path": "events.jsonl",
            "sha256": events_block.get("sha256"),
            "bytes": events_block.get("bytes"),
            "rows": len(rows),
            "phase_rows": len([row for row in rows if row["event"] == "phase"]),
        },
    }


def _build_result(args, index: int, assignment: list, plan: dict, evidence: dict, observed_exit, record_dir: Path) -> dict:
    outcomes = {
        nodeid: {
            phase: {
                "outcome": node[phase]["outcome"],
                "duration_ms": node[phase]["duration_ms"],
                **({"wasxfail": node[phase]["wasxfail"]} if "wasxfail" in node[phase] else {}),
            }
            for phase in PHASES
            if phase in node
        }
        for nodeid, node in evidence["by_node"].items()
        if nodeid in set(assignment)
    }
    packet = evidence["packet"]
    return {
        "schema": SCHEMA,
        "identity": {
            "repository": args.repository,
            "checkout_sha": args.checkout_sha,
            "source_head": args.source_head,
            "event_sha": args.event_sha,
            "workflow": args.workflow,
            "run_id": args.run_id,
            "attempt": args.attempt,
            "job_id": args.job_id,
            "runner": args.runner,
            "partition_index": index,
            "assignment_sha256": _canonical_sha256(assignment),
            "assignment": list(assignment),
            "plan": {"path": str(args.plan), "sha256": _sha256_file(Path(args.plan))},
            "binding": dict(plan["binding"]),
        },
        "evidence": {
            "record_dir": str(record_dir),
            "events": dict(evidence["events"]),
            "packet": {
                "path": "packet.json",
                "sha256": _sha256_file(record_dir / "packet.json"),
                "seal_kind": packet["seal"]["kind"] if isinstance(packet.get("seal"), dict) else None,
            },
            "serial": {
                "record_dir": str(args.serial_record_dir),
                "events_sha256": _digest_if_present(Path(args.serial_record_dir) / "events.jsonl"),
                "packet_sha256": _digest_if_present(Path(args.serial_record_dir) / "packet.json"),
            },
        },
        "process": {
            "status": packet["process"]["status"],
            "exit_code": packet["process"]["exit_code"],
            "observed_exit_code": observed_exit,
            "observed": observed_exit is not None,
        },
        "terminal": {"state": evidence["state"], "reasons": evidence["reasons"]},
        "collection": {"nodeids": list(evidence["collection"] or []), "complete": evidence["collection"] is not None},
        "outcomes": outcomes,
        "summary": dict(evidence["summary"]),
        # Evidence never reads a forge conclusion; aggregation joins job state.
        "job_conclusion": {
            "source": "unavailable",
            "reason": "worker evidence does not read the GitHub job conclusion",
        },
    }


def _publish(path: Path, payload: bytes) -> None:
    if len(payload) > MAX_RESULT_BYTES:
        raise Refusal(f"partition result exceeds {MAX_RESULT_BYTES} bytes")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".partition-result-", delete=False) as stream:
        staged = Path(stream.name)
        try:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
            try:
                os.link(staged, path)
            except FileExistsError:
                if path.read_bytes() != payload:
                    raise Refusal(f"different partition result already exists at {path}")
        finally:
            staged.unlink()


def _recorder_command(args, assignment: list) -> list:
    command = [
        sys.executable,
        str(RECORDER),
        "--record-dir",
        str(args.record_dir),
        "--repo",
        args.repository,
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
        args.attempt,
        "--job-id",
        args.job_id,
        "--runner",
        args.runner,
        "--dependency-lock",
        str(args.dependency_lock),
        "--run-input",
        f"partition={args.partition_index}",
        "--run-input",
        f"assignment_sha256={_canonical_sha256(assignment)}",
    ]
    if args.identity_store:
        command += ["--identity-store", str(args.identity_store)]
    for secret in args.redact:
        command += ["--redact", secret]
    if args.timeout_seconds is not None:
        command += ["--timeout-seconds", str(args.timeout_seconds)]
    for flag, value in (
        ("--ready-file", args.ready_file),
        ("--arm-timeout-on", args.arm_timeout_on),
        ("--cancel-file", args.cancel_file),
    ):
        if value:
            command += [flag, str(value)]
    if args.armed_timeout_seconds is not None:
        command += ["--armed-timeout-seconds", str(args.armed_timeout_seconds)]
    return command + ["--", *args.pytest_arg, *assignment]


def _require_empty_record_dir(record_dir: Path) -> None:
    if record_dir.exists() and any(record_dir.iterdir()):
        raise Refusal(f"record dir {record_dir} is not empty; recorded evidence is never overwritten")


def _require_non_empty(args) -> None:
    if not SHA_PATTERN.match(args.checkout_sha):
        raise Refusal("--checkout-sha must be a 40- or 64-character lowercase hex SHA")
    for flag in ("--source-head", "--event-sha"):
        if not SHA_PATTERN.match(getattr(args, flag.lstrip("-").replace("-", "_"))):
            raise Refusal(f"{flag} must be a 40- or 64-character lowercase hex SHA")
    for flag in ("--repository", "--workflow", "--run-id", "--attempt", "--job-id", "--runner"):
        if not getattr(args, flag.lstrip("-").replace("-", "_")):
            raise Refusal(f"{flag} must be non-empty")


def _run(args) -> int:
    _require_non_empty(args)
    if args.command == "run":
        _require_empty_record_dir(Path(args.record_dir))
    if not (Path(args.serial_record_dir) / "packet.json").is_file():
        raise Refusal(f"the serial control packet is absent: {args.serial_record_dir}")
    actual = _git_head(Path(args.repo_root))
    if actual != args.checkout_sha:
        raise Refusal(f"checkout identity mismatch: declared {args.checkout_sha}, actual {actual}")
    plan = _load_plan(args.plan)
    if plan.get("schema_version") != partition.SCHEMA_VERSION:
        raise Refusal("partition plan carries an unsupported schema version")
    fresh = partition.collect_inventory(args.repo_root, tuple(args.pytest_arg))
    errors = partition.validate_plan(
        plan=plan,
        inventory=fresh,
        groups_path=args.groups,
        checkout_sha=args.checkout_sha,
        dependency_lock_path=args.dependency_lock,
        timings_path=args.timings,
    )
    if errors:
        raise Refusal("stale or invalid assignment: " + _join_bounded(errors))
    index = args.partition_index
    part = next((entry for entry in plan["partitions"] if entry["index"] == index), None)
    if part is None:
        raise Refusal(f"no partition with index {index} in the validated plan")
    assignment = [str(nodeid) for nodeid in part["nodeids"]]
    if not assignment:
        raise Refusal("the assigned partition is empty")
    if len(set(assignment)) != len(assignment):
        raise Refusal("the assignment repeats a node id")
    entries = {entry["nodeid"]: entry for entry in fresh["selected"]}
    missing = [nodeid for nodeid in assignment if nodeid not in entries]
    if missing:
        raise Refusal("assigned inventory is not in the fresh collection: " + _join_bounded(missing))
    foreign = [
        nodeid
        for other in plan["partitions"]
        if other["index"] != index
        for nodeid in other["nodeids"]
        if nodeid in set(assignment)
    ]
    if foreign:
        raise Refusal("assignment overlaps another partition: " + _join_bounded(foreign))
    args.entries = entries
    args.full_order = [entry["nodeid"] for entry in fresh["selected"]]

    observed_exit = None
    if args.command == "run":
        budget = (args.timeout_seconds if args.timeout_seconds is not None else 1800.0) + 300.0
        try:
            proc = subprocess.run(
                _recorder_command(args, assignment),
                cwd=str(args.repo_root),
                capture_output=True,
                text=True,
                timeout=budget,
            )
        except subprocess.TimeoutExpired as error:
            raise Refusal("the recorder did not terminate inside the worker's own budget") from error
        observed_exit = proc.returncode
    args.observed_exit = observed_exit

    evidence = _check_record(args, index, assignment)
    result = _build_result(args, index, assignment, plan, evidence, observed_exit, Path(args.record_dir))
    payload = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode("utf-8")
    result_path = args.result
    if result_path is None and args.command == "run":
        result_path = Path(args.record_dir) / "partition-result.json"
    if result_path is not None:
        _publish(Path(result_path), payload)

    state = evidence["state"]
    status = {"complete": "PASS", "failed": "FAIL", "incomplete": "INCOMPLETE"}[state]
    print(
        json.dumps(
            {
                "schema": SCHEMA,
                "status": status,
                "partition_index": index,
                "terminal_state": state,
                "result": str(result_path) if result_path is not None else None,
                "reasons": [_render(reason) for reason in evidence["reasons"][:16]],
            },
            sort_keys=True,
        )
    )
    if state == "complete":
        return 0
    if observed_exit:
        return observed_exit
    return 1


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--partition-index", type=int, required=True)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--checkout-sha", required=True)
    parser.add_argument("--dependency-lock", type=Path, required=True)
    parser.add_argument("--groups", type=Path, required=True)
    parser.add_argument("--timings", type=Path, required=True)
    parser.add_argument("--serial-record-dir", type=Path, required=True)
    parser.add_argument("--record-dir", type=Path, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--source-head", required=True)
    parser.add_argument("--event-sha", required=True)
    parser.add_argument("--workflow", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--attempt", required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--runner", required=True)
    parser.add_argument("--pytest-arg", action="append", default=[], metavar="ARG")
    parser.add_argument("--result", type=Path)
    parser.add_argument("--identity-store", type=Path)
    parser.add_argument("--redact", action="append", default=[])
    parser.add_argument("--timeout-seconds", type=float)
    parser.add_argument("--armed-timeout-seconds", type=float)
    parser.add_argument("--arm-timeout-on", type=Path)
    parser.add_argument("--cancel-file", type=Path)
    parser.add_argument("--ready-file", type=Path)


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="run_partition.py",
        description="Run or verify one validated partition assignment as 218 evidence.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "verify"):
        _add_arguments(commands.add_parser(name, help=f"{name} one partition"))
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = _parse_args(argv)
    try:
        return _run(args)
    except Refusal as error:
        message = str(error)[:1024]
    except Exception as error:  # noqa: BLE001 - a malformed record refuses, never crashes
        message = f"invalid input: {str(error)[:1024]}"
    print(f"refusal: {message}", file=sys.stderr)
    print(json.dumps({"schema": SCHEMA, "status": "REFUSED", "errors": [message]}, sort_keys=True))
    return REFUSAL_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
