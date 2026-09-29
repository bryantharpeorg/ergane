"""Assemble a fail-closed aggregate manifest from frozen provider job metadata."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

MANIFEST_SCHEMA = "ergane.ci-evidence.aggregate-manifest/2"
EXPECTED_JOBS = ("serial-control", "collect")


class ShadowManifestError(Exception):
    """Provider metadata is not a usable, complete current-attempt source."""


def _bounded_text(value: object, description: str) -> str:
    if not isinstance(value, str) or not value:
        raise ShadowManifestError(f"{description} is absent or empty")
    return value


def _exact_object(value: object, required: tuple, description: str) -> dict:
    if not isinstance(value, dict) or set(value) != set(required):
        unexpected = sorted(set(value) - set(required)) if isinstance(value, dict) else []
        raise ShadowManifestError(
            f"{description} has incomplete or unexpected fields: "
            f"unexpected={unexpected}"
        )
    return value


def _read_json(path: Path, description: str) -> object:
    try:
        content = path.read_bytes()
        if len(content) > 4_194_304:
            raise ShadowManifestError(f"{description} exceeds the 4 MiB bound")
        return json.loads(content)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ShadowManifestError(f"{description} is unreadable: {error}") from error


def build(
    *,
    metadata_path: Path,
    identity: dict,
    workspace_root: Path,
    plan: dict,
) -> dict:
    """Build one aggregate manifest from independent, successful job metadata."""
    required_identity = {
        "repository",
        "checkout_sha",
        "source_head",
        "event_sha",
        "workflow",
        "run_id",
        "attempt",
        "runner",
        "dependency_lock_sha256",
        "pytest_args",
    }
    if set(identity) != required_identity:
        raise ShadowManifestError("aggregate identity has unexpected fields")
    repository = _bounded_text(identity.get("repository"), "metadata repository")
    checkout_sha = _bounded_text(identity.get("checkout_sha"), "metadata checkout SHA")
    run_id = _bounded_text(identity.get("run_id"), "metadata run id")
    attempt = _bounded_text(identity.get("attempt"), "metadata attempt")
    workspace_root = workspace_root.resolve()
    plan_partitions = plan.get("partitions") if isinstance(plan, dict) else None
    expected_count = len(plan_partitions) if isinstance(plan_partitions, list) else 0
    if not 1 <= expected_count <= 4:
        raise ShadowManifestError("partition plan does not declare one four-worker envelope")

    metadata = _read_json(metadata_path, "provider job metadata")
    metadata_object = _exact_object(metadata, ("headSha", "runAttempt", "jobs"), "provider job metadata")
    if metadata_object["headSha"] != checkout_sha:
        raise ShadowManifestError("provider metadata head SHA is stale or wrong")
    if metadata_object["runAttempt"] != int(attempt):
        raise ShadowManifestError("provider metadata is not the current run attempt")
    jobs = metadata_object["jobs"]
    if not isinstance(jobs, list):
        raise ShadowManifestError("provider jobs are not a list")
    expected_names = {
        *(f"test / {name}" for name in EXPECTED_JOBS),
        *(f"test / partition-{index}" for index in range(expected_count)),
    }
    found: dict[str, tuple[str, str, str]] = {}
    for job in jobs:
        job_object = _exact_object(job, ("name", "conclusion", "runnerName"), "provider job")
        name = _bounded_text(job_object.get("name"), "provider job name")
        conclusion = _bounded_text(job_object.get("conclusion"), f"provider job {name} conclusion")
        runner = _bounded_text(job_object.get("runnerName"), f"provider job {name} runner")
        if name in found:
            raise ShadowManifestError(f"provider job name is duplicated: {name}")
        found[name] = (conclusion, runner, repository)
    missing = sorted(expected_names - set(found))
    if missing:
        raise ShadowManifestError(f"provider job metadata is missing: {missing}")
    for name in tuple(expected_names):
        conclusion, runner, job_repository = found[name]
        if conclusion != "success":
            raise ShadowManifestError(f"provider job is not success: {name}={conclusion}")
        if not runner:
            raise ShadowManifestError(f"provider job has no usable runner: {name}")
        if job_repository != repository:
            raise ShadowManifestError(f"provider job identity is foreign: {name}")

    partitions = []
    for entry in plan_partitions:
        index = entry.get("index")
        if type(index) is not int or not 0 <= index < expected_count:
            raise ShadowManifestError("partition plan contains an invalid index")
        expected_job_id = f"partition-{index}"
        conclusion, runner, _ = found[f"test / {expected_job_id}"]
        record_root = workspace_root / "shadow" / expected_job_id
        partitions.append(
            {
                "partition_index": index,
                "job_id": expected_job_id,
                "conclusion": conclusion,
                "expected_job_id": expected_job_id,
                "expected_runner": runner,
                "record_dir": str(record_root),
                "result_path": str(record_root / "result.json"),
            }
        )
    serial_record = workspace_root / "shadow" / "serial-control"
    return {
        "schema": MANIFEST_SCHEMA,
        "identity": dict(identity),
        "collection_job": {"job_id": "collect", "conclusion": found["test / collect"][0]},
        "serial_job": {
            "job_id": "serial-control",
            "conclusion": found["test / serial-control"][0],
            "record_dir": str(serial_record),
        },
        "partitions": partitions,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--workspace-root", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--checkout-sha", required=True)
    parser.add_argument("--source-head", required=True)
    parser.add_argument("--event-sha", required=True)
    parser.add_argument("--workflow", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--attempt", required=True)
    parser.add_argument("--runner", required=True)
    parser.add_argument("--dependency-lock-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pytest-arg", action="append", default=[], metavar="ARG")
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        plan = _read_json(arguments.plan, "partition plan")
        if not isinstance(plan, dict):
            raise ShadowManifestError("partition plan is not a JSON object")
        manifest_value = build(
            metadata_path=arguments.metadata,
            identity={
                "repository": arguments.repository,
                "checkout_sha": arguments.checkout_sha,
                "source_head": arguments.source_head,
                "event_sha": arguments.event_sha,
                "workflow": arguments.workflow,
                "run_id": arguments.run_id,
                "attempt": arguments.attempt,
                "runner": arguments.runner,
                "dependency_lock_sha256": arguments.dependency_lock_sha256,
                "pytest_args": arguments.pytest_arg,
            },
            workspace_root=arguments.workspace_root,
            plan=plan,
        )
    except ShadowManifestError as error:
        print(f"refusal: {error}", file=sys.stderr)
        return 2
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(
        json.dumps(manifest_value, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    print(manifest_value["schema"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
