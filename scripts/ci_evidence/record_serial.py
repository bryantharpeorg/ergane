"""Run one serial pytest invocation and finalize its evidence packet."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PACKET_SCHEMA = "ergane.ci_evidence.serial_record/1"
IDENTITY_SCHEMA = "ergane.ci_evidence.identity/1"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _decode_stream(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def _redact(value: Any, secrets: tuple[str, ...]) -> Any:
    if not secrets:
        return value
    if isinstance(value, str):
        redacted = value
        for secret in secrets:
            redacted = redacted.replace(secret, "[REDACTED]")
        return redacted
    if isinstance(value, dict):
        return {str(key): _redact(item, secrets) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact(item, secrets) for item in value]
    return value


def _identity(**values: str) -> dict[str, Any]:
    return {
        "repository": values["repository"],
        "checkout_sha": values["checkout_sha"],
        "source_head": values["source_head"],
        "event_sha": values["event_sha"],
        "workflow": {
            "name": values["workflow_name"],
            "id": values["workflow_id"],
        },
        "run": {"id": values["run_id"], "attempt": values["attempt_id"]},
        "job": {"name": values["job_name"], "id": values["job_id"]},
    }


def _compare_identity_file(path: Path, identity: dict[str, Any]) -> str | None:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return f"cannot read identity file {path}: {error}"
    if document.get("schema_version") != IDENTITY_SCHEMA:
        return f"identity file schema is not {IDENTITY_SCHEMA}: {path}"
    supplied = document.get("identity")
    if not isinstance(supplied, dict):
        return f"identity file has no identity object: {path}"
    for key, value in identity.items():
        if key not in supplied:
            return f"identity file omits {key}: {path}"
        if supplied[key] != value:
            return f"identity conflicts for {key}: {path}"
    return None


def _parse_events(path: Path) -> tuple[list[dict[str, Any]], bool]:
    events: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            return events, False
        if isinstance(event, dict):
            events.append(event)
    return events, True


def _packet(args: argparse.Namespace) -> tuple[dict[str, Any], int, Path]:
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    events_path = output.with_suffix(".events.jsonl")
    output_path = output.with_suffix(".output.txt")
    if output.exists() or events_path.exists() or output_path.exists():
        raise FileExistsError(
            "refusing to overwrite evidence: "
            f"{output}, {events_path}, or {output_path} already exists"
        )

    identity = _identity(
        repository=args.repository,
        checkout_sha=args.checkout_sha,
        source_head=args.source_head,
        event_sha=args.event_sha,
        workflow_name=args.workflow_name,
        workflow_id=args.workflow_id,
        run_id=args.run_id,
        attempt_id=args.attempt_id,
        job_name=args.job_name,
        job_id=args.job_id,
    )
    if args.identity_file:
        conflict = _compare_identity_file(Path(args.identity_file).resolve(), identity)
        if conflict:
            raise ValueError(conflict)

    dependency_lock = Path(args.dependency_lock).resolve()
    if not dependency_lock.is_file():
        raise FileNotFoundError(f"dependency lock is not a file: {dependency_lock}")
    working_directory = Path(args.working_directory).resolve()
    if not working_directory.is_dir():
        raise NotADirectoryError(f"working directory is not a directory: {working_directory}")

    events_path.touch(mode=0o600)
    output_path.touch(mode=0o600)
    pytest_args = [arg for arg in args.pytest_arg]
    argv = [
        args.runner,
        *args.runner_arg,
        "-p",
        "ci_evidence.pytest_record",
        *pytest_args,
    ]
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(Path(__file__).resolve().parents[1]), environment.get("PYTHONPATH", "")]
    ).rstrip(os.pathsep)
    environment["CI_EVIDENCE_SECRETS"] = json.dumps(args.secret)
    environment["CI_EVIDENCE_EVENTS"] = str(events_path)
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    interrupted = False
    termination_reason = "completed"
    try:
        process = subprocess.Popen(  # noqa: S603 - declared argv, no shell
            argv,
            cwd=working_directory,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            start_new_session=True,
        )
        try:
            stdout, stderr = process.communicate(
                timeout=args.timeout if args.timeout is not None else args.cancel_after
            )
        except subprocess.TimeoutExpired as error:
            interrupted = True
            termination_reason = "timeout" if args.timeout is not None else "cancel_requested"
            stdout, stderr = _decode_stream(error.stdout), _decode_stream(error.stderr)
            signal_value = signal.SIGKILL if args.timeout is not None else signal.SIGTERM
            os.killpg(process.pid, signal_value)
            try:
                process.wait(timeout=2)
                final_stdout, final_stderr = process.communicate()
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                final_stdout, final_stderr = process.communicate()
            stdout += _decode_stream(final_stdout)
            stderr += _decode_stream(final_stderr)
    except OSError as error:
        return _finalize(
            args=args,
            packet_path=output,
            identity=identity,
            argv=argv,
            dependency_lock=dependency_lock,
            working_directory=working_directory,
            events_path=events_path,
            output_path=output_path,
            stdout="",
            stderr=str(error),
            exit_code=None,
            interrupted=True,
            termination_reason="runner_start_failed",
            started_at=started_at,
            secrets=tuple(args.secret),
        ), 2, output

    exit_code = process.returncode
    return _finalize(
        args=args,
        packet_path=output,
        identity=identity,
        argv=argv,
        dependency_lock=dependency_lock,
        working_directory=working_directory,
        events_path=events_path,
        output_path=output_path,
        stdout=stdout,
        stderr=stderr,
        exit_code=exit_code,
        interrupted=interrupted,
        termination_reason=termination_reason,
        started_at=started_at,
        secrets=tuple(args.secret),
    ), 0, output


def _sanitize_events(events_path: Path, secrets: tuple[str, ...]) -> Path:
    raw = events_path.read_text(encoding="utf-8") if events_path.exists() else ""
    sanitized: list[str] = []
    for line in raw.splitlines():
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            value = line
        sanitized.append(
            json.dumps(_redact(value, secrets), sort_keys=True, separators=(",", ":"))
        )
    events_path.write_text("\n".join(sanitized) + ("\n" if sanitized else ""), encoding="utf-8")
    return events_path


def _finalize(
    *,
    args: argparse.Namespace,
    packet_path: Path,
    identity: dict[str, Any],
    argv: list[str],
    dependency_lock: Path,
    working_directory: Path,
    events_path: Path,
    output_path: Path,
    stdout: str,
    stderr: str,
    exit_code: int | None,
    interrupted: bool,
    termination_reason: str,
    started_at: str,
    secrets: tuple[str, ...],
) -> dict[str, Any]:
    events_path = _sanitize_events(events_path, secrets)
    events, event_stream_valid = _parse_events(events_path)
    tool_versions = next(
        (event.get("tool_versions") for event in events if event.get("kind") == "start"),
        {},
    )
    inventory = next(
        (event.get("items") for event in events if event.get("kind") == "inventory"),
        [],
    )
    inventory_present = any(event.get("kind") == "inventory" for event in events)
    collection_errors = [
        event.get("error")
        for event in events
        if event.get("kind") == "collection_error" and event.get("error")
    ]
    results = [
        event.get("report")
        for event in events
        if event.get("kind") == "phase_report" and event.get("report")
    ]
    session_finish = next(
        (event.get("result") for event in events if event.get("kind") == "session_finish"),
        None,
    )
    internal_error_count = sum(
        1 for event in events if event.get("kind") == "internal_error"
    )
    inventory_nodeids = {item.get("nodeid") for item in inventory}
    result_nodeids = {result.get("nodeid") for result in results}
    missing_inventory_reports = sorted(inventory_nodeids - result_nodeids)
    phase_durations: dict[str, float] = {"collection": 0.0, "setup": 0.0, "call": 0.0, "teardown": 0.0}
    if _state_collection_duration(events) is not None:
        phase_durations["collection"] = _state_collection_duration(events)
    for result in results:
        phase = result.get("phase")
        duration = result.get("duration_seconds", 0)
        if phase in phase_durations and isinstance(duration, (int, float)):
            phase_durations[phase] += max(0.0, duration)

    phase_outcomes: dict[str, dict[str, int]] = {
        phase: {outcome: 0 for outcome in ("passed", "failed", "error", "skipped")}
        for phase in ("setup", "call", "teardown")
    }
    for result in results:
        phase = result.get("phase")
        outcome = result.get("outcome")
        if phase in phase_outcomes and outcome in phase_outcomes[phase]:
            phase_outcomes[phase][outcome] += 1
    has_failure = bool(collection_errors) or any(
        count
        for outcomes in phase_outcomes.values()
        for count in (outcomes["failed"], outcomes["error"])
    )
    if (
        exit_code is None
        or interrupted
        or session_finish is None
        or not event_stream_valid
        or internal_error_count
        or not inventory_present
        or not tool_versions
        or missing_inventory_reports
    ):
        terminal_status = "incomplete"
    elif exit_code != 0 or has_failure:
        terminal_status = "failed"
    else:
        terminal_status = "passed"
    final_status = {
        "incomplete": "incomplete",
        "failed": "complete_failure",
        "passed": "complete_success",
    }[terminal_status]

    sanitized_events = events_path
    output_path.write_text(_redact(stdout + stderr, secrets), encoding="utf-8")
    artifacts = [
        {"path": str(sanitized_events), "sha256": _sha256(sanitized_events), "bytes": sanitized_events.stat().st_size},
        {"path": str(output_path), "sha256": _sha256(output_path), "bytes": output_path.stat().st_size},
    ]
    packet: dict[str, Any] = {
        "schema_version": PACKET_SCHEMA,
        "kind": "ci_evidence.serial_record",
        "recorded_at": started_at,
        "identity": identity,
        "runner": {"name": args.runner_name, "argv": argv},
        "dependency_lock": {"path": str(dependency_lock), "sha256": _sha256(dependency_lock)},
        "working_directory": str(working_directory),
        "tool_versions": tool_versions,
        "inventory": inventory,
        "collection_errors": collection_errors,
        "results": results,
        "phase_durations": phase_durations,
        "summary": {
            "status": terminal_status,
            "inventory_count": len(inventory),
            "collection_error_count": len(collection_errors),
            "internal_error_count": internal_error_count,
            "missing_inventory_reports": missing_inventory_reports,
            "phase_outcomes": phase_outcomes,
            "pytest_exitstatus": session_finish.get("exitstatus") if session_finish else None,
            "passed": terminal_status == "passed",
            "failed": terminal_status == "failed",
            "complete": terminal_status != "incomplete",
            "full_artifacts": artifacts,
        },
        "terminal": {
            "status": terminal_status,
            "interrupted": interrupted,
            "termination_reason": termination_reason,
            "exit_code": exit_code,
            "output_valid": event_stream_valid,
        },
        "final_status": final_status,
    }
    if terminal_status != "incomplete":
        sealed = json.loads(json.dumps(packet))
        sealed["terminal"].pop("completion_seal", None)
        packet["terminal"]["completion_seal"] = hashlib.sha256(
            json.dumps(sealed, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
    packet_path.write_text(json.dumps(packet, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return packet


def _state_collection_duration(events: list[dict[str, Any]]) -> float | None:
    start = next(
        (event.get("started_at_monotonic") for event in events if event.get("kind") == "start"),
        None,
    )
    finish = next(
        (event.get("finished_at_monotonic") for event in events if event.get("kind") == "collection_finish"),
        None,
    )
    if start is None or finish is None:
        return None
    return max(0.0, finish - start)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--checkout-sha", required=True)
    parser.add_argument("--source-head", required=True)
    parser.add_argument("--event-sha", required=True)
    parser.add_argument("--workflow-name", required=True)
    parser.add_argument("--workflow-id", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--attempt-id", required=True)
    parser.add_argument("--job-name", required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--runner", required=True)
    parser.add_argument("--runner-name", required=True)
    parser.add_argument("--runner-arg", action="append", default=[])
    parser.add_argument("--pytest-arg", action="append", default=[])
    parser.add_argument("--dependency-lock", required=True)
    parser.add_argument("--working-directory", required=True)
    parser.add_argument("--timeout", type=float)
    parser.add_argument("--cancel-after", type=float)
    parser.add_argument("--secret", action="append", default=[])
    parser.add_argument("--identity-file")
    return parser


def main() -> int:
    parser = _parser()
    args = parser.parse_args()
    if args.timeout is not None and args.cancel_after is not None:
        parser.error("--timeout and --cancel-after are mutually exclusive")
    try:
        _packet(args)
    except (FileExistsError, FileNotFoundError, NotADirectoryError, ValueError) as error:
        print(f"ci-evidence: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
