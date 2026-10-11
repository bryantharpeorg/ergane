"""Serial-run evidence recorder: identity, process exit, and the seal.

This wrapper owns three things the pytest hook must not own: the real
process exit (it launches pytest with ``-p pytest_record`` and passes the
child's exit status through unchanged), the declared identity (bound field
by field at start, refused on any conflicting re-bind), and the completion
seal (written only onto a packet whose run completed and left no phase
gaps, so an interrupted or failed packet can never read as green — even
when passing call reports exist).

Packet terminal states:

- ``complete`` — process exit observed, session summary observed, every
  collected node has a setup report and an accounted call or a documented
  skip/xfail, and no phase failed.  Only this state carries ``seal``.
- ``failed`` — the process ran to exit but a phase failed, the collection
  errored, or the exit status was nonzero.  Everything observed is kept.
- ``incomplete`` — the process was interrupted (timeout, cancellation or
  launch failure) or never reached a session summary.  Partial output
  lacks the seal; earlier outcomes are retained.

Fixture-only synchronization seams, inert in ordinary recorder use:
``--ready-file PATH`` asks the hook to touch that marker once at least one
passing call-phase report is fsynced; ``--arm-timeout-on PATH`` with
``--armed-timeout-seconds N`` starts a real timeout countdown when the
marker appears instead of at process launch; ``--cancel-file PATH``
terminates the child the moment the file exists.

Durations are monotonic per process; UTC appears only on the cross-system
boundaries the process record carries.  Declared secrets are redacted from
the packet and from the full child-output artifact, and bounded summaries
reference that artifact by sha256 rather than truncating required
outcomes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

MODULE_ROOT = Path(__file__).resolve().parents[2]
if str(MODULE_ROOT) not in sys.path:
    sys.path.insert(0, str(MODULE_ROOT))

from scripts.ci_evidence import parallel_gate as gate
from scripts.ci_evidence import partition

SCHEMA = "ergane.ci-evidence.serial/1"
IDENTITY_SCHEMA = "ergane.ci-evidence.identity/1"
IDENTITY_STORE_SCHEMA = "ergane.ci-evidence.identity-store/1"
PLUGIN_MODULE = "pytest_record"
PLUGIN_DIR = Path(__file__).resolve().parent
REFUSAL_EXIT = 2
TIMEOUT_EXIT = 124
CANCELLED_EXIT = 125
LAUNCH_ERROR_EXIT = 127
POLL_SECONDS = 0.02
TERMINATE_GRACE_SECONDS = 5.0
OWNED_INNER_TIMEOUT_SECONDS = 5400.0
OWNED_OUTER_TIMEOUT_SECONDS = 5760.0
LOCAL_INVENTORY_SCHEMA = "ergane.local-serial-inventory/1"
LOCAL_OBSERVED_SCHEMA = "ergane.local-serial-observed/1"
EXCERPT_BYTES = 2048
SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")
IDENTITY_FIELDS = (
    "schema",
    "repository",
    "checkout_sha",
    "source_head",
    "event_sha",
    "workflow",
    "run_id",
    "attempt",
    "job_id",
    "runner",
    "dependency_lock",
    "tool_versions",
    "run_inputs",
)


class Refusal(Exception):
    """A declaration the recorder cannot honor; nothing is written."""


class IdentityConflict(Exception):
    """One recording identity was bound twice with different values."""


def bind_identity(existing: dict | None, incoming: dict) -> None:
    """Refuse any second binding of one identity that differs on any field."""
    if existing is None:
        return
    differing = sorted(
        field
        for field in set(existing) | set(incoming)
        if existing.get(field) != incoming.get(field)
    )
    if differing:
        raise IdentityConflict(
            "conflicting identity for "
            f"{incoming['workflow']}/{incoming['run_id']}"
            f"/{incoming['attempt']}/{incoming['job_id']}: "
            f"{', '.join(differing)} differ"
        )


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="record_serial.py",
        description="Record one serial pytest run as schema-bound evidence.",
    )
    parser.add_argument("--record-dir", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--checkout-sha", required=True)
    parser.add_argument("--source-head", required=True)
    parser.add_argument("--event-sha", required=True)
    parser.add_argument("--workflow", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--attempt", required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--runner", required=True)
    parser.add_argument("--dependency-lock", required=True)
    parser.add_argument("--source-repo", type=Path)
    parser.add_argument("--owned-local-serial", action="store_true")
    parser.add_argument("--outer-timeout-seconds", type=float,
                        default=OWNED_OUTER_TIMEOUT_SECONDS)
    parser.add_argument("--run-input", action="append", default=[], metavar="KEY=VALUE")
    parser.add_argument("--identity-store")
    parser.add_argument("--redact", action="append", default=[])
    parser.add_argument("--timeout-seconds", type=float, default=1800.0)
    parser.add_argument("--armed-timeout-seconds", type=float)
    parser.add_argument("--arm-timeout-on")
    parser.add_argument("--cancel-file")
    parser.add_argument("--ready-file")
    args, pytest_args = parser.parse_known_args(argv)
    if pytest_args and pytest_args[0] == "--":
        pytest_args = pytest_args[1:]
    args.pytest_args = list(pytest_args)
    return args


def _require_non_empty(value: str, flag: str) -> None:
    if not value:
        raise Refusal(f"{flag} must be non-empty")


def _require_sha(value: str, flag: str) -> None:
    if not SHA_PATTERN.match(value):
        raise Refusal(
            f"{flag} must be a 40- or 64-character lowercase hex SHA, got {value!r}"
        )


def _validate_owned_local_serial(args) -> None:
    if not args.owned_local_serial:
        return
    if args.source_repo is None or not args.source_repo.is_dir():
        raise Refusal("--owned-local-serial requires an existing --source-repo")
    if args.timeout_seconds != OWNED_INNER_TIMEOUT_SECONDS:
        raise Refusal("owned local serial requires inner timeout 5400")
    if args.outer_timeout_seconds != OWNED_OUTER_TIMEOUT_SECONDS:
        raise Refusal("owned local serial requires outer timeout 5760")
    if args.pytest_args != ["-q"]:
        raise Refusal("owned local serial requires exactly the full -q inventory")


def _export_local_inventory(repo: Path, source: dict, record_dir: Path) -> None:
    inventory = partition.collect_inventory(repo, ("-q",))
    if inventory["deselected"] or not inventory["selected"]:
        raise Refusal("owned local serial inventory is incomplete")
    if gate.source_identity(repo) != source:
        raise Refusal("owned source changed during inventory export")
    document = {
        "schema": LOCAL_INVENTORY_SCHEMA,
        "source": source,
        "inventory": inventory,
        "captured_at": _utc_now(),
    }
    _write_atomic(
        record_dir / "inventory.json",
        (json.dumps(document, sort_keys=True, indent=2) + "\n").encode("utf-8"),
    )


def _parse_pairs(pairs: list[str], flag: str) -> dict:
    parsed = {}
    for pair in pairs:
        key, separator, value = pair.partition("=")
        if not separator or not key or not value:
            raise Refusal(f"{flag} entry {pair!r} must be KEY=VALUE")
        parsed[key] = value
    return parsed


def _declared_identity(args) -> dict:
    _require_non_empty(args.repo, "--repo")
    for flag in ("--checkout-sha", "--source-head", "--event-sha"):
        _require_sha(getattr(args, flag.strip("-").replace("-", "_")), flag)
    for flag in (
        "--workflow",
        "--run-id",
        "--attempt",
        "--job-id",
        "--runner",
    ):
        _require_non_empty(getattr(args, flag.lstrip("-").replace("-", "_")), flag)
    lock_path = Path(args.dependency_lock)
    if not lock_path.is_file():
        raise Refusal(f"--dependency-lock {lock_path} does not exist")
    return {
        "schema": IDENTITY_SCHEMA,
        "repository": args.repo,
        "checkout_sha": args.checkout_sha,
        "source_head": args.source_head,
        "event_sha": args.event_sha,
        "workflow": args.workflow,
        "run_id": args.run_id,
        "attempt": args.attempt,
        "job_id": args.job_id,
        "runner": args.runner,
        "dependency_lock": {
            "path": str(lock_path.resolve()),
            "sha256": _sha256_file(lock_path),
        },
        "tool_versions": {
            "pytest": pytest.__version__,
            "python": platform.python_version(),
        },
        "run_inputs": {"pytest_args": list(args.pytest_args)}
        | _parse_pairs(args.run_input, "--run-input"),
    }


def _read_bindings(store_path: Path | None) -> dict:
    if store_path is None or not store_path.exists():
        return {}
    document = json.loads(store_path.read_text(encoding="utf-8"))
    return document.get("bindings", {})


def _write_bindings(store_path: Path | None, bindings: dict) -> None:
    if store_path is None:
        return
    _write_atomic(
        store_path,
        json.dumps(
            {"schema": IDENTITY_STORE_SCHEMA, "bindings": bindings},
            sort_keys=True,
            indent=2,
        ).encode("utf-8"),
    )


def _binding_key(identity: dict) -> str:
    return "/".join(
        (identity["workflow"], identity["run_id"], identity["attempt"], identity["job_id"])
    )


def _prepare_record_dir(record_dir: Path) -> Path:
    if record_dir.exists() and any(record_dir.iterdir()):
        raise Refusal(
            f"record dir {record_dir} is not empty; recorded evidence is never overwritten"
        )
    record_dir.mkdir(parents=True, exist_ok=True)
    return record_dir


def _child_environment(args) -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(PLUGIN_DIR) + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONUNBUFFERED"] = "1"
    if args.ready_file:
        env["ERGANE_RECORD_READY_FILE"] = args.ready_file
    return env


def _child_command(args, record_dir: Path) -> list[str]:
    return [
        sys.executable,
        "-m",
        "pytest",
        "-p",
        PLUGIN_MODULE,
        f"--record-dir={record_dir}",
        *args.pytest_args,
    ]


def _owned_group_present(process_group_id: int) -> bool | None:
    try:
        os.killpg(process_group_id, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return None
    return True


def _process_identity(proc: subprocess.Popen) -> dict:
    stat = Path(f"/proc/{proc.pid}/stat").read_text(encoding="utf-8")
    fields = stat[stat.rfind(")") + 2 :].split()
    return {
        "pid": proc.pid,
        "process_group_id": os.getpgid(proc.pid),
        "session_id": os.getsid(proc.pid),
        "start_ticks": int(fields[19]),
    }


def _owned_cleanup(process_identity: dict, before_group: bool, termination: str) -> dict:
    return {"before_process_group_present": before_group,
            "after_process_group_present": False,
            "owned_process_group_id": process_identity["process_group_id"],
            "termination": termination}


def _terminate_owned_group(proc: subprocess.Popen, reason: str) -> str:
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        proc.wait(timeout=TERMINATE_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
    if _owned_group_present(proc.pid):
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if _owned_group_present(proc.pid) is not False:
        raise Refusal("owned serial process-group cleanup is uncertain")
    return reason


def _run_child(args, record_dir: Path, outer_deadline_ns: int | None = None):
    artifacts_dir = record_dir / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    output_path = artifacts_dir / "child-output.txt"
    with open(output_path, "wb") as output_handle:
        try:
            proc = subprocess.Popen(
                _child_command(args, record_dir),
                env=_child_environment(args),
                stdout=output_handle,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        except OSError:
            return "error", None, {"pid": None, "process_group_id": None,
                                   "session_id": None, "start_ticks": None}, "launch-error"
        process_identity = _process_identity(proc)
        before_group = _owned_group_present(proc.pid)
        if args.owned_local_serial and before_group is not True:
            raise Refusal("owned serial process group was not observable")
        termination = "exited"
        deadline_ns = time.monotonic_ns() + int(args.timeout_seconds * 1e9)
        armed_deadline = None
        while True:
            returncode = proc.poll()
            if returncode is not None:
                if _owned_group_present(proc.pid):
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                if _owned_group_present(proc.pid) is not False:
                    raise Refusal("owned serial process-group cleanup is uncertain")
                return "completed", returncode, process_identity, _owned_cleanup(
                    process_identity, before_group is True, termination)
            now = time.monotonic_ns()
            if args.cancel_file and Path(args.cancel_file).exists():
                output_handle.flush()
                os.fsync(output_handle.fileno())
                termination = _terminate_owned_group(proc, "cancelled")
                return "cancelled", None, process_identity, _owned_cleanup(
                    process_identity, before_group is True, termination)
            if (
                armed_deadline is None
                and args.arm_timeout_on
                and Path(args.arm_timeout_on).exists()
            ):
                armed_deadline = now + int(args.armed_timeout_seconds * 1e9)
            if outer_deadline_ns is not None and now >= outer_deadline_ns:
                output_handle.flush()
                os.fsync(output_handle.fileno())
                termination = _terminate_owned_group(proc, "outer-timeout")
                return "outer-timeout", None, process_identity, _owned_cleanup(
                    process_identity, before_group is True, termination)
            if (armed_deadline is not None and now >= armed_deadline) or now >= deadline_ns:
                output_handle.flush()
                os.fsync(output_handle.fileno())
                termination = _terminate_owned_group(proc, "timeout")
                return "timeout", None, process_identity, _owned_cleanup(
                    process_identity, before_group is True, termination)
            time.sleep(POLL_SECONDS)


def _write_local_observed(record_dir, args, source_before, source_after, exit_code,
                          process_identity, cleanup):
    document = {
        "schema": LOCAL_OBSERVED_SCHEMA,
        "exit_code": exit_code,
        "source_before": source_before,
        "source_after": source_after,
        "bounds": {"inner_seconds": args.timeout_seconds,
                   "outer_seconds": args.outer_timeout_seconds},
        "process": process_identity,
        "cleanup": cleanup,
    }
    _write_atomic(
        record_dir / "observed.json",
        (json.dumps(document, sort_keys=True, indent=2) + "\n").encode("utf-8"),
    )


def _read_events(events_path: Path) -> tuple[list[dict], int]:
    events = []
    truncated = 0
    if not events_path.exists():
        return events, truncated
    for line in events_path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            truncated += 1
    return events, truncated


def _phase_entry(event: dict) -> dict:
    entry = {"outcome": event["outcome"], "duration_ms": event["duration_ms"]}
    if event.get("wasxfail"):
        entry["wasxfail"] = event["wasxfail"]
        entry["xfail_strict"] = event.get("xfail_strict", False)
    return entry


def _call_absent_reason(setup: dict | None, status: str) -> str:
    if setup is None:
        return "process-terminated" if status != "completed" else "setup-unobserved"
    if setup.get("wasxfail"):
        return "xfail-in-setup"
    if setup["outcome"] == "skipped":
        return "skipped-in-setup"
    if setup["outcome"] != "passed":
        return "setup-failed"
    return "process-terminated" if status != "completed" else "unaccounted"


def _inventory_entry(nodeid: str, node: dict, status: str) -> dict:
    entry = {"nodeid": nodeid}
    setup = node.get("setup")
    if setup is None:
        entry["setup_absent"] = (
            "process-terminated" if status != "completed" else "unobserved"
        )
    else:
        entry["setup"] = _phase_entry(setup)
    call = node.get("call")
    if call is not None:
        entry["call"] = _phase_entry(call)
    else:
        entry["call_absent_reason"] = _call_absent_reason(setup, status)
    teardown = node.get("teardown")
    if teardown is not None:
        entry["teardown"] = _phase_entry(teardown)
    return entry


def _summary(inventory: list[dict], collection: dict | None, collect_errors: list[dict]) -> dict:
    summary = {
        "collected": len(collection["nodeids"]) if collection else None,
        "passed": 0,
        "failed": 0,
        "skipped": 0,
        "xfailed": 0,
        "xpassed": 0,
        "setup_failed": 0,
        "teardown_failed": 0,
        "collection_errors": len(collect_errors),
        "call_absent": {},
    }
    for entry in inventory:
        setup = entry.get("setup")
        if setup is not None:
            if "wasxfail" in setup:
                summary["xfailed"] += 1
            elif setup["outcome"] == "failed":
                summary["setup_failed"] += 1
            elif setup["outcome"] == "skipped":
                summary["skipped"] += 1
        call = entry.get("call")
        if call is not None:
            if "wasxfail" in call:
                if call["outcome"] == "passed":
                    summary["xpassed"] += 1
                else:
                    summary["xfailed"] += 1
            elif call["outcome"] == "passed":
                summary["passed"] += 1
            elif call["outcome"] == "skipped":
                summary["skipped"] += 1
            else:
                summary["failed"] += 1
        else:
            reason = entry["call_absent_reason"]
            summary["call_absent"][reason] = summary["call_absent"].get(reason, 0) + 1
        teardown = entry.get("teardown")
        if teardown is not None and teardown["outcome"] == "failed":
            summary["teardown_failed"] += 1
    return summary


def _terminal_state(
    status: str,
    returncode: int | None,
    collection: dict | None,
    sessionfinish: dict | None,
    collect_errors: list[dict],
    inventory: list[dict],
) -> tuple[str, list[str]]:
    incomplete = []
    failed = []
    if status != "completed":
        incomplete.append(f"process-{status}")
    elif returncode != 0:
        failed.append(f"exit-{returncode}")
    if sessionfinish is None:
        incomplete.append("session-absent")
    if collection is None:
        incomplete.append("collection-absent")
    for error in collect_errors:
        failed.append(f"collection-error:{error['nodeid']}")
    for entry in inventory:
        nodeid = entry["nodeid"]
        setup = entry.get("setup")
        if setup is None:
            if status == "completed":
                failed.append(f"setup-unobserved:{nodeid}")
        elif "wasxfail" not in setup and setup["outcome"] == "failed":
            failed.append(f"setup-failed:{nodeid}")
        call = entry.get("call")
        if call is not None:
            if call["outcome"] == "failed" and "wasxfail" not in call:
                failed.append(f"call-failed:{nodeid}")
        else:
            reason = entry["call_absent_reason"]
            if reason in ("setup-failed", "setup-unobserved", "unaccounted"):
                failed.append(f"call-absent-{reason}:{nodeid}")
        teardown = entry.get("teardown")
        if teardown is not None and teardown["outcome"] == "failed":
            failed.append(f"teardown-failed:{nodeid}")
    if incomplete:
        return "incomplete", incomplete + failed
    if failed:
        return "failed", failed
    return "complete", []


def _artifact_block(record_dir: Path, redactions: list[str], truncated_lines: int) -> dict:
    artifacts_dir = record_dir / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    output_path = artifacts_dir / "child-output.txt"
    raw = output_path.read_bytes() if output_path.exists() else b""
    redacted = raw
    secrets = sorted((value for value in redactions if value), key=len, reverse=True)
    for secret in secrets:
        redacted = redacted.replace(secret.encode("utf-8"), b"[REDACTED]")
    _write_atomic(output_path, redacted)
    events_path = record_dir / "events.jsonl"
    if events_path.exists():
        events_bytes = events_path.read_bytes()
        events_block = {
            "path": "events.jsonl",
            "sha256": hashlib.sha256(events_bytes).hexdigest(),
            "bytes": len(events_bytes),
            "truncated_lines": truncated_lines,
        }
    else:
        events_block = {
            "path": "events.jsonl",
            "sha256": None,
            "bytes": 0,
            "truncated_lines": truncated_lines,
        }
    return {
        "child_output": {
            "path": "artifacts/child-output.txt",
            "sha256": hashlib.sha256(redacted).hexdigest(),
            "bytes": len(redacted),
            "excerpt_bytes": len(redacted[:EXCERPT_BYTES]),
            "excerpt": redacted[:EXCERPT_BYTES].decode("utf-8", "replace"),
            "redacted": redacted != raw,
        },
        "events": events_block,
    }


def _redact_value(value, secrets: list[str]):
    if isinstance(value, str):
        for secret in sorted(secrets, key=len, reverse=True):
            if secret:
                value = value.replace(secret, "[REDACTED]")
        return value
    if isinstance(value, dict):
        return {key: _redact_value(item, secrets) for key, item in value.items()}
    if isinstance(value, list):
        return [_redact_value(item, secrets) for item in value]
    return value


def _finalize(
    record_dir: Path,
    identity: dict,
    args,
    status: str,
    returncode: int | None,
    utc_started: str,
    utc_finished: str,
    duration_ms: float,
) -> Path:
    events, truncated = _read_events(record_dir / "events.jsonl")
    collection = next(
        (event for event in events if event["event"] == "collection"), None
    )
    collect_errors = [event for event in events if event["event"] == "collecterror"]
    sessionfinish = next(
        (event for event in events if event["event"] == "sessionfinish"), None
    )
    phases = [event for event in events if event["event"] == "phase"]

    per_node = {}
    for event in phases:
        per_node.setdefault(event["nodeid"], {})[event["phase"]] = event
    order = collection["nodeids"] if collection else list(per_node)
    inventory = [
        _inventory_entry(nodeid, per_node.get(nodeid, {}), status) for nodeid in order
    ]

    terminal_state, reasons = _terminal_state(
        status, returncode, collection, sessionfinish, collect_errors, inventory
    )
    packet = {
        "schema": SCHEMA,
        "identity": identity,
        "process": {
            "status": status,
            "exit_code": returncode,
            "utc_started": utc_started,
            "utc_finished": utc_finished,
            "duration_ms": duration_ms,
        },
        "phases": {
            "collection": {
                "observed": collection is not None,
                "duration_ms": collection["duration_ms"] if collection else None,
                "nodeids": collection["nodeids"] if collection else [],
            },
            "session": {
                "observed": sessionfinish is not None,
                "exitstatus": sessionfinish["exitstatus"] if sessionfinish else None,
            },
        },
        "inventory": inventory,
        "summary": _summary(inventory, collection, collect_errors),
        "terminal": {"state": terminal_state, "reasons": _redact_value(reasons, args.redact)},
        "artifacts": _artifact_block(record_dir, args.redact, truncated),
    }
    packet = _redact_value(packet, args.redact)
    body_text = json.dumps(packet, sort_keys=True, indent=2) + "\n"
    if terminal_state == "complete":
        packet["seal"] = {
            "kind": "complete",
            "packet_sha256": hashlib.sha256(body_text.encode("utf-8")).hexdigest(),
        }
        body_text = json.dumps(packet, sort_keys=True, indent=2) + "\n"
    packet_path = record_dir / "packet.json"
    _write_atomic(packet_path, body_text.encode("utf-8"))
    return packet_path


def _write_atomic(path: Path, payload: bytes) -> None:
    temporary = path.with_name(path.name + ".tmp")
    with open(temporary, "wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _exit_code(status: str, returncode: int | None) -> int:
    if status == "completed":
        assert returncode is not None
        return returncode
    if status == "timeout":
        return TIMEOUT_EXIT
    if status == "outer-timeout":
        return TIMEOUT_EXIT
    if status == "cancelled":
        return CANCELLED_EXIT
    return LAUNCH_ERROR_EXIT


def main(argv=None) -> int:
    try:
        args = _parse_args(argv)
        _validate_owned_local_serial(args)
        if bool(args.arm_timeout_on) != bool(args.armed_timeout_seconds):
            raise Refusal(
                "--arm-timeout-on and --armed-timeout-seconds must be declared together"
            )
        record_dir = _prepare_record_dir(Path(args.record_dir))
        owned_source_before = None
        outer_deadline_ns = None
        if args.owned_local_serial:
            outer_deadline_ns = time.monotonic_ns() + int(args.outer_timeout_seconds * 1e9)
            owned_source_before = gate.source_identity(args.source_repo)
            _export_local_inventory(args.source_repo, owned_source_before, record_dir)
            args.run_input += [
                "local_inventory_sha256=" + _sha256_file(record_dir / "inventory.json"),
                "source_sha256=" + owned_source_before["sha256"],
            ]
        identity = _declared_identity(args)
        store_path = Path(args.identity_store) if args.identity_store else None
        bindings = _read_bindings(store_path)
        key = _binding_key(identity)
        bind_identity(bindings.get(key), identity)
        utc_started = _utc_now()
        _write_atomic(
            record_dir / "identity-start.json",
            json.dumps(
                {"schema": IDENTITY_SCHEMA, "identity": identity, "utc": utc_started},
                sort_keys=True,
                indent=2,
            ).encode("utf-8"),
        )
        bindings[key] = identity
        _write_bindings(store_path, bindings)
    except (Refusal, IdentityConflict) as error:
        print(f"refusal: {error}", file=sys.stderr)
        return REFUSAL_EXIT
    started_mono = time.monotonic_ns()
    status, returncode, process_identity, cleanup = _run_child(
        args, record_dir, outer_deadline_ns
    )
    duration_ms = (time.monotonic_ns() - started_mono) / 1e6
    utc_finished = _utc_now()
    try:
        packet_path = _finalize(
            record_dir,
            identity,
            args,
            status,
            returncode,
            utc_started,
            utc_finished,
            duration_ms,
        )
    except (OSError, ValueError, KeyError) as error:
        print(f"refusal: finalize failed: {error}", file=sys.stderr)
        return REFUSAL_EXIT
    print(packet_path)
    if args.owned_local_serial:
        _write_local_observed(
            record_dir,
            args,
            owned_source_before,
            gate.source_identity(args.source_repo),
            _exit_code(status, returncode),
            process_identity,
            cleanup,
        )
    return _exit_code(status, returncode)


if __name__ == "__main__":
    raise SystemExit(main())
