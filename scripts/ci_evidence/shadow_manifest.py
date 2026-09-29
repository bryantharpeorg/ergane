"""Bounded assembly of hosted-shadow provider job expectations.

The workflow exports current-attempt Actions job pages; this module validates
and projects only the jobs named by the fresh partition plan.  It does not
perform pagination or remote collection, and never accepts worker identity as
an expectation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from scripts.ci_evidence import partition

PROVIDER_SCHEMA = "ergane.ci-evidence.provider-jobs/1"
MANIFEST_SCHEMA = "ergane.ci-evidence.aggregate-manifest/2"
class ShadowManifestError(Exception):
    """Provider pages or plan names did not satisfy the bounded contract."""


def _closed(value: object, fields: set[str], description: str) -> dict:
    if not isinstance(value, dict) or set(value) != fields:
        actual = sorted(value) if isinstance(value, dict) else []
        missing = sorted(fields - set(actual))
        extra = sorted(set(actual) - fields)
        raise ShadowManifestError(
            f"{description} has closed fields: missing={missing}; unexpected={extra}"
        )
    return value


def _text(value: object, description: str) -> str:
    if not isinstance(value, str) or not value:
        raise ShadowManifestError(f"{description} is not a usable string")
    return value


def _decode_jobs(path: Path) -> list:
    try:
        pages = partition._read_json(path, "current-attempt job pages")
    except partition.PartitionError as error:
        raise ShadowManifestError(str(error)) from error
    if not isinstance(pages, list) or not pages or len(pages) > 100:
        raise ShadowManifestError("current-attempt job pages are not complete")
    jobs: list = []
    total_count: int | None = None
    for page_index, page in enumerate(pages):
        if not isinstance(page, dict) or not isinstance(page.get("jobs"), list):
            raise ShadowManifestError(f"current-attempt page {page_index} is not a job page")
        count = page.get("total_count")
        if type(count) is not int or count < 0:
            raise ShadowManifestError(f"current-attempt page {page_index} lacks total_count")
        if total_count is None:
            total_count = count
        if count != total_count:
            raise ShadowManifestError("current-attempt job pages use inconsistent total_count")
        if len(page["jobs"]) > 100 or sum(not isinstance(job, dict) for job in page["jobs"]):
            raise ShadowManifestError(f"current-attempt page {page_index} is truncated or malformed")
        jobs.extend(page["jobs"])
    if total_count != len(jobs):
        raise ShadowManifestError(
            f"current-attempt job pages are incomplete: total={total_count}; observed={len(jobs)}"
        )
    return jobs


def _validate_raw_job(job: dict, *, checkout_sha: str, workflow: str, run_id: str, attempt: str) -> tuple[str, str, str]:
    _closed(job, {"id", "name", "conclusion", "runner_name", "head_sha", "workflow_name", "run_id", "run_attempt"}, "current-attempt job")
    name = _text(job.get("name"), "current-attempt job name")
    runner = _text(job.get("runner_name"), f"job {name} runner")
    conclusion = _text(job.get("conclusion"), f"job {name} conclusion")
    raw_id = job.get("id")
    if not isinstance(raw_id, (int, str)) or isinstance(raw_id, bool) or not str(raw_id):
        raise ShadowManifestError(f"job {name} has no usable id")
    internal_id = str(raw_id)
    if not str(internal_id) or job.get("head_sha") != checkout_sha:
        raise ShadowManifestError(f"job {name} has stale checkout identity")
    if job.get("workflow_name") != workflow:
        raise ShadowManifestError(f"job {name} is not from the declared workflow")
    if str(job.get("run_id")) != run_id or str(job.get("run_attempt")) != attempt:
        raise ShadowManifestError(f"job {name} is not from the current run/attempt")
    if conclusion != "success":
        raise ShadowManifestError(f"job {name} conclusion is {conclusion}")
    return name, str(internal_id), runner


def _run(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser()
    parser.add_argument("--jobs-path", required=True)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--dependency-lock", default="uv.lock")
    parser.add_argument("--repository", required=True)
    parser.add_argument("--checkout-sha", required=True)
    parser.add_argument("--source-head", required=True)
    parser.add_argument("--event-sha", required=True)
    parser.add_argument("--workflow", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--attempt", required=True)
    parser.add_argument("--aggregate-runner", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)

    plan = partition._read_json(Path(args.plan), "partition plan")
    if not isinstance(plan, dict) or not isinstance(plan.get("partitions"), list) or not plan["partitions"]:
        raise ShadowManifestError("partition plan has no usable partitions")
    indexes = [member.get("index") if isinstance(member, dict) else None for member in plan["partitions"]]
    if len(indexes) > partition.MAX_WORKERS or any(type(index) is not int or index != offset for offset, index in enumerate(indexes)):
        raise ShadowManifestError("partition plan is not the bounded complete zero-based sequence")
    lock = Path(args.dependency_lock)
    provider_payloads: dict[str, tuple[str, str]] = {}
    raw_jobs = _decode_jobs(Path(args.jobs_path))
    seen_ids: set[str] = set()
    seen_names: set[str] = set()
    expected_names = ["shadow-collect", "shadow-serial-control"] + [f"partition-{index}" for index in range(len(indexes))]
    for job in raw_jobs:
        if not isinstance(job.get("name"), str) or job["name"] not in expected_names:
            continue
        name, internal_id, runner = _validate_raw_job(
            job,
            checkout_sha=args.checkout_sha,
            workflow=args.workflow,
            run_id=args.run_id,
            attempt=args.attempt,
        )
        if internal_id in seen_ids:
            raise ShadowManifestError(f"current-attempt job id is duplicated: {internal_id}")
        if name in seen_names:
            raise ShadowManifestError(f"current-attempt job name is duplicated: {name}")
        seen_ids.add(internal_id)
        seen_names.add(name)
        provider_payloads[name] = (internal_id, runner)

    missing = [name for name in expected_names if name not in provider_payloads]
    extra = [name for name in seen_names if name not in expected_names]
    if missing:
        raise ShadowManifestError(f"current-attempt job names are incomplete: missing={missing}")
    if len(seen_ids) != len(expected_names):
        raise ShadowManifestError("current-attempt job expectation set is incomplete")

    jobs = [
        {
            "job_id": provider_payloads[name][0],
            "name": name,
            "conclusion": "success",
            "runner": provider_payloads[name][1],
        }
        for name in sorted(provider_payloads)
    ]
    provider = {
        "schema": PROVIDER_SCHEMA,
        "repository": args.repository,
        "checkout_sha": args.checkout_sha,
        "workflow": args.workflow,
        "run_id": args.run_id,
        "attempt": args.attempt,
        "jobs": jobs,
    }
    identity = {
        "collection_job": {
            "job_id": "collect",
            "conclusion": provider_payloads["shadow-collect"],
        },
        "event_sha": args.event_sha,
        "provider_jobs": provider,
        "run_id": args.run_id,
    }
    del identity
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "identity": {
            "repository": args.repository,
            "checkout_sha": args.checkout_sha,
            "source_head": args.source_head,
            "event_sha": args.event_sha,
            "workflow": args.workflow,
            "run_id": args.run_id,
            "attempt": args.attempt,
            "runner": args.aggregate_runner,
            "dependency_lock_sha256": hashlib.sha256(lock.read_bytes()).hexdigest(),
            "pytest_args": ["-q"],
        },
        "provider_jobs": provider,
        "collection_job": {
            "job_id": "collect",
            "job_name": "shadow-collect",
            "conclusion": "success",
        },
        "serial_job": {
            "job_id": "serial-control",
            "job_name": "shadow-serial-control",
            "conclusion": "success",
            "record_dir": str(Path.cwd() / "shadow" / "serial-control"),
        },
        "partitions": [
            {
                "partition_index": index,
                "job_id": f"partition-{index}",
                "job_name": f"partition-{index}",
                "expected_runner": provider_payloads[f"partition-{index}"][1],
                "conclusion": "success",
                "record_dir": str(Path.cwd() / "shadow" / f"partition-{index}"),
                "result_path": str(Path.cwd() / "shadow" / f"partition-{index}" / "result.json"),
            }
            for index, member in enumerate(plan["partitions"])
        ],
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    try:
        _run(argv)
    except (ShadowManifestError, OSError, ValueError, TypeError, KeyError) as error:
        print(f"shadow manifest refused: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
