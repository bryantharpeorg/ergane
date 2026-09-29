"""Assemble a fail-closed aggregate manifest from exported provider pages."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

MANIFEST_SCHEMA = "ergane.ci-evidence.aggregate-manifest/2"
EXPECTED_JOBS = ("serial-control", "collect")
PAGE_FIELDS = ("repository", "run_id", "run_attempt", "page", "total_count", "jobs")
JOB_FIELDS = ("name", "conclusion", "runner_name", "run_attempt", "head_sha")
MAX_PAGE_BYTES = 4 * 1024 * 1024
SOURCE_SHA_LENGTH = 40
MAX_IDENTITY_BYTES = 8 * 1024


class ShadowManifestError(Exception):
    """Provider metadata is not a usable, complete current-attempt source."""


def _exact_object(value: object, required: tuple, description: str) -> dict:
    if not isinstance(value, dict) or set(value) != set(required):
        missing = sorted(set(required) - set(value)) if isinstance(value, dict) else []
        unexpected = sorted(set(value) - set(required)) if isinstance(value, dict) else []
        raise ShadowManifestError(
            f"{description} has incomplete or unexpected fields: "
            f"missing={missing}; unexpected={unexpected}"
        )
    return value


def _bounded_text(value: object, description: str) -> str:
    if not isinstance(value, str) or not value:
        raise ShadowManifestError(f"{description} is absent or empty")
    return value


def _bounded_sha256(value: object, description: str) -> str:
    text = _bounded_text(value, description)
    if len(text) != SOURCE_SHA_LENGTH or any(
        character not in "0123456789abcdef" for character in text
    ):
        raise ShadowManifestError(
            f"{description} is not a lowercase {SOURCE_SHA_LENGTH}-hex SHA"
        )
    return text


def _read_json(path: Path, description: str) -> object:
    try:
        content = path.read_bytes()
        if len(content) > MAX_PAGE_BYTES:
            raise ShadowManifestError(f"{description} exceeds the {MAX_PAGE_BYTES}-byte bound")
        return json.loads(content)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ShadowManifestError(f"{description} is unreadable: {error}") from error


def _current_provider_pages(metadata_path: Path, identity: dict) -> list:
    repository = _bounded_text(identity.get("repository"), "metadata repository")
    run_id = _bounded_text(identity.get("run_id"), "metadata run id")
    attempt_text = _bounded_text(identity.get("attempt"), "metadata attempt")
    try:
        attempt = int(attempt_text)
    except ValueError as error:
        raise ShadowManifestError("metadata attempt is not a valid integer") from error
    if metadata_path.is_file():
        paths = [metadata_path]
    elif metadata_path.is_dir():
        paths = [metadata_path / "page-1.json", metadata_path / "page-2.json"]
    else:
        raise ShadowManifestError(f"provider job metadata is absent: {metadata_path}")
    job_rows = []
    total_count = None
    for page_number, path in enumerate(paths, start=1):
        page = _exact_object(
            _read_json(path, f"provider job metadata page {page_number}"),
            PAGE_FIELDS,
            f"provider job metadata page {page_number}",
        )
        if page["repository"] != repository:
            raise ShadowManifestError(f"provider page {page_number} is from a foreign repository")
        if page["run_id"] != run_id:
            raise ShadowManifestError(f"provider page {page_number} is from a stale run")
        if page["run_attempt"] != attempt:
            raise ShadowManifestError(f"provider page {page_number} is not the current attempt")
        if not isinstance(page["page"], int) or isinstance(page["page"], bool) or page["page"] != page_number:
            raise ShadowManifestError(f"provider page {page_number} has a wrong page marker")
        if not isinstance(page["total_count"], int) or isinstance(page["total_count"], bool):
            raise ShadowManifestError(f"provider page {page_number} has no usable declared total")
        if not isinstance(page["jobs"], list):
            raise ShadowManifestError(f"provider page {page_number} does not contain a job list")
        if total_count is None:
            total_count = page["total_count"]
        elif page["total_count"] != total_count:
            raise ShadowManifestError("provider pages disagree about the declared job total")
        job_rows.extend(page["jobs"])
    if len(job_rows) != total_count:
        raise ShadowManifestError(
            f"provider pages are truncated: flattened {len(job_rows)} jobs, declared {total_count}"
        )
    return job_rows


def build(
    *,
    metadata_path: Path,
    identity: dict,
    workspace_root: Path,
    plan: dict,
) -> dict:
    """Build one aggregate manifest from independent, successful provider metadata."""
    if not isinstance(identity, dict) or set(identity) != {
        "repository", "checkout_sha", "source_head", "event_sha", "workflow",
        "run_id", "attempt", "runner", "dependency_lock_sha256", "pytest_args",
    }:
        raise ShadowManifestError("aggregate identity has incomplete or unexpected fields")
    checkout_sha = _bounded_sha256(identity.get("checkout_sha"), "metadata checkout SHA")
    source_head = _bounded_sha256(identity.get("source_head"), "metadata source head")
    event_sha = _bounded_text(identity.get("event_sha"), "metadata event SHA")
    run_id = _bounded_text(identity.get("run_id"), "metadata run id")
    workflow = _bounded_text(identity.get("workflow"), "metadata workflow")
    if source_head == checkout_sha:
        raise ShadowManifestError("metadata collapses checkout and source head identities")
    attempt_text = _bounded_text(identity.get("attempt"), "metadata attempt")
    if len(json.dumps(identity, ensure_ascii=False).encode("utf-8")) > MAX_IDENTITY_BYTES:
        raise ShadowManifestError("aggregate identity exceeds its declared byte bound")
    workspace_root = workspace_root.resolve()
    plan_partitions = plan.get("partitions") if isinstance(plan, dict) else None
    expected_count = len(plan_partitions) if isinstance(plan_partitions, list) else 0
    if not 1 <= expected_count <= 4:
        raise ShadowManifestError("partition plan does not declare one four-worker envelope")

    jobs = _current_provider_pages(
        metadata_path,
        {
            **identity,
            "checkout_sha": checkout_sha,
            "source_head": source_head,
            "event_sha": event_sha,
            "run_id": run_id,
            "workflow": workflow,
        },
    )
    expected_names = {
        *EXPECTED_JOBS,
        *(f"partition-{index}" for index in range(expected_count)),
    }
    found: dict[str, tuple[object, object]] = {}
    for row_object in jobs:
        row = _exact_object(row_object, JOB_FIELDS, "provider job")
        name = _bounded_text(row.get("name"), "provider job name")
        if name in found:
            raise ShadowManifestError(f"provider job name is duplicated: {name}")
        found[name] = (row.get("conclusion"), row.get("runner_name"))
    missing = sorted(expected_names - set(found))
    if missing:
        raise ShadowManifestError(f"provider job metadata is missing: {missing}")
    for name in sorted(expected_names):
        conclusion, runner = found[name]
        if conclusion != "success":
            raise ShadowManifestError(f"provider job is not success: {name}={conclusion!r}")
        if not isinstance(runner, str) or not runner:
            raise ShadowManifestError(f"provider job has no usable runner: {name}")

    for row_object in jobs:
        row = _exact_object(row_object, JOB_FIELDS, "provider job")
        if not isinstance(row["run_attempt"], int) or isinstance(row["run_attempt"], bool) or row["run_attempt"] != int(attempt_text):
            raise ShadowManifestError(f"provider job has a stale attempt: {row['name']!r}")
        if not isinstance(row["head_sha"], str) or not row["head_sha"]:
            raise ShadowManifestError(f"provider job has no source head: {row['name']!r}")
        if row["head_sha"] != source_head:
            raise ShadowManifestError(f"provider job has a stale source head: {row['name']!r}")

    partitions = []
    for entry in plan_partitions:
        index = entry.get("index")
        if type(index) is not int or not 0 <= index < expected_count:
            raise ShadowManifestError("partition plan contains an invalid index")
        expected_job_id = f"partition-{index}"
        conclusion, runner = found[expected_job_id]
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
        "collection_job": {"job_id": "collect", "conclusion": found["collect"][0]},
        "serial_job": {
            "job_id": "serial-control",
            "conclusion": found["serial-control"][0],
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
