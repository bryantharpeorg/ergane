"""Fail-closed aggregate for independently delivered partition evidence.

The collector owns the trusted plan/current inventory and GitHub owns the job
conclusions.  Worker packets, summaries, seals and uploader artifacts are only
inputs: every record is re-derived from its hash-bound raw phase stream and then
joined to independently declared conclusion and inventory facts.  A missing or
non-success fact is a bounded attributable refusal, never partial success.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from scripts.ci_evidence import partition, run_partition


SCHEMA = "ergane.ci-evidence.aggregate/1"
MANIFEST_SCHEMA = "ergane.ci-evidence.aggregate-manifest/1"
MANIFEST_SCHEMA_V2 = "ergane.ci-evidence.aggregate-manifest/2"
PROVIDER_SCHEMA = "ergane.ci-evidence.provider-jobs/1"
RESULT_SCHEMA = "ergane.ci-evidence.partition-result/1"
MAX_JSON_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024
MAX_PARTITIONS = partition.MAX_WORKERS
MAX_ERRORS = 64


class AggregateFailure(Exception):
    """Aggregate could not produce a successful attributable result."""


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _canonical_sha256(value: object) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _render(value: object, width: int = 160) -> str:
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True)
    return text if len(text) <= width else text[:width] + "..."


def _join_bounded(values: list, limit: int = 4) -> str:
    head = ",".join(_render(value, 100) for value in values[:limit])
    return head + (f",+{len(values) - limit} more" if len(values) > limit else "")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_record_path(value: object, description: str, *, directory: bool = False) -> Path:
    if not isinstance(value, str) or not value:
        raise AggregateFailure(f"{description} declares no path")
    candidate = Path(value)
    if not candidate.is_absolute() or ".." in candidate.parts:
        raise AggregateFailure(f"unsafe aggregate record path: {_render(value)}")
    if candidate.is_symlink():
        raise AggregateFailure(f"unsafe aggregate record path is a symlink: {candidate}")
    if directory and not candidate.is_dir():
        raise AggregateFailure(f"{description} directory is absent: {candidate}")
    if not directory and not candidate.is_file():
        raise AggregateFailure(f"{description} is absent or not a regular file: {candidate}")
    return candidate


def _exact_object(value: object, required: set, optional: set, description: str) -> dict:
    if not isinstance(value, dict) or set(required) - value.keys() or value.keys() - required - optional:
        missing = sorted(set(required) - value.keys()) if isinstance(value, dict) else []
        unexpected = sorted(value.keys() - required - optional) if isinstance(value, dict) else []
        raise AggregateFailure(
            f"{description} has incomplete or unexpected fields: "
            f"missing={_render(missing)}; unexpected={_render(unexpected)}"
        )
    return value


def _decode_manifest(path: Path) -> dict:
    try:
        value = partition._read_json(path, "aggregate manifest")
    except partition.PartitionError as error:
        raise AggregateFailure(str(error)) from error
    if not isinstance(value, dict) or value.get("schema") not in (MANIFEST_SCHEMA, MANIFEST_SCHEMA_V2):
        raise AggregateFailure(
            f"aggregate manifest schema {_render(value.get('schema') if isinstance(value, dict) else None)} "
            f"is not {MANIFEST_SCHEMA!r} or {MANIFEST_SCHEMA_V2!r}"
        )
    return value


def _decode_result(path: Path) -> dict:
    try:
        value = partition._read_json(path, "partition result")
    except partition.PartitionError as error:
        raise AggregateFailure(str(error)) from error
    if not isinstance(value, dict) or value.get("schema") != RESULT_SCHEMA:
        raise AggregateFailure("partition result is not a valid result document")
    return value


def _record_context(index: int, description: str) -> str:
    return f"partition {index} {description}"


def _manifest_job(value: object, description: str) -> dict:
    value = _exact_object(value, {"job_id", "conclusion"}, {"record_dir", "job_name"}, description)
    if not isinstance(value.get("job_id"), str) or not value["job_id"]:
        raise AggregateFailure(f"{description} has no usable job id")
    if not isinstance(value.get("conclusion"), str):
        raise AggregateFailure(f"{description} has no usable conclusion")
    if "record_dir" in value and value["record_dir"] is not None:
        _safe_record_path(value["record_dir"], description, directory=True)
    return value


def _validate_manifest(value: dict) -> None:
    schema = value.get("schema")
    required_top = {"schema", "identity", "collection_job", "serial_job", "partitions"}
    if schema == MANIFEST_SCHEMA_V2:
        required_top.add("provider_jobs")
    _exact_object(value, required_top, set(), "aggregate manifest")
    identity = _exact_object(
        value["identity"],
        {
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
        },
        set(),
        "aggregate manifest identity",
    )
    for field in ("repository", "checkout_sha", "source_head", "event_sha", "workflow", "run_id", "attempt", "runner"):
        if not isinstance(identity.get(field), str) or not identity[field]:
            raise AggregateFailure(f"aggregate manifest identity has no usable {field}")
    if not isinstance(identity.get("dependency_lock_sha256"), str) or len(identity["dependency_lock_sha256"]) != 64:
        raise AggregateFailure("aggregate manifest identity has no usable dependency lock digest")
    if not isinstance(identity.get("pytest_args"), list) or not all(
        isinstance(argument, str) for argument in identity["pytest_args"]
    ):
        raise AggregateFailure("aggregate manifest identity has no usable pytest arguments")
    _manifest_job(value["collection_job"], "collection job")
    _manifest_job(value["serial_job"], "serial control job")
    if not isinstance(value["partitions"], list) or len(value["partitions"]) > MAX_PARTITIONS:
        raise AggregateFailure("aggregate manifest has an unusable partition list")
    optional_entry: set = set()
    required_entry = {"partition_index", "job_id", "conclusion", "record_dir", "result_path"}
    if schema == MANIFEST_SCHEMA_V2:
        required_entry.update({"job_name", "expected_runner"})
    for entry in value["partitions"]:
        entry = _exact_object(
            entry,
            required_entry,
            optional_entry,
            "aggregate partition",
        )
        if type(entry.get("partition_index")) is not int or not 0 <= entry["partition_index"] < MAX_PARTITIONS:
            raise AggregateFailure("aggregate partition has an invalid index")
        _manifest_job({key: entry[key] for key in ("job_id", "conclusion")}, "aggregate partition job")
        if schema == MANIFEST_SCHEMA_V2:
            _text = entry.get("job_name")
            runner = entry.get("expected_runner")
            if not isinstance(_text, str) or not _text:
                raise AggregateFailure(f"aggregate partition {entry['partition_index']} has no usable job name")
            if not isinstance(runner, str) or not runner:
                raise AggregateFailure(f"aggregate partition {entry['partition_index']} has no usable expected runner")
    _safe_record_path(entry.get("record_dir"), "aggregate record directory", directory=True)
    _safe_record_path(entry.get("result_path"), "aggregate result path")


def _validate_provider_jobs(manifest: dict) -> dict:
    provider = manifest["provider_jobs"]
    _exact_object(
        provider,
        {"schema", "repository", "checkout_sha", "workflow", "run_id", "attempt", "jobs"},
        set(),
        "provider job metadata",
    )
    metadata_fields = {
        "repository": manifest["identity"]["repository"],
        "checkout_sha": manifest["identity"]["checkout_sha"],
        "workflow": manifest["identity"]["workflow"],
        "run_id": manifest["identity"]["run_id"],
        "attempt": manifest["identity"]["attempt"],
    }
    for field, expected in metadata_fields.items():
        if provider[field] != expected:
            raise AggregateFailure(f"provider job metadata mismatch: {field} is {_render(provider[field])}")
    if not isinstance(provider["jobs"], list):
        raise AggregateFailure("provider job metadata has no usable job list")
    job_ids: set[str] = set()
    job_names: set[str] = set()
    by_name: dict[str, dict] = {}
    for job in provider["jobs"]:
        job = _exact_object(job, {"job_id", "name", "conclusion", "runner"}, set(), "provider job")
        if not isinstance(job["job_id"], str) or not job["job_id"]:
            raise AggregateFailure("provider job has no usable internal id")
        if not isinstance(job["name"], str) or not job["name"]:
            raise AggregateFailure("provider job has no usable name")
        if not isinstance(job["runner"], str) or not job["runner"]:
            raise AggregateFailure(f"provider job {job['name']} has no usable runner")
        if job["conclusion"] != "success":
            raise AggregateFailure(f"provider job {job['name']} conclusion is {_render(job['conclusion'])}")
        if job["job_id"] in job_ids or job["name"] in job_names:
            raise AggregateFailure(f"provider job name or id is duplicated: {job['name']}")
        job_ids.add(job["job_id"])
        job_names.add(job["name"])
        by_name[job["name"]] = job
    expected = [
        (manifest["collection_job"].get("job_name"), manifest["collection_job"]["job_id"]),
        (manifest["serial_job"].get("job_name"), manifest["serial_job"]["job_id"]),
        *((entry["job_name"], entry["job_id"]) for entry in manifest["partitions"]),
    ]
    for name, _ in expected:
        if not isinstance(name, str) or not name:
            raise AggregateFailure("aggregate manifest has an unnamed provider expectation")
        if name not in by_name:
            raise AggregateFailure(f"provider job metadata lacks expected job {name}")
        if len(job_ids) < len(expected):
            raise AggregateFailure("provider job metadata does not have one distinct job for every expected worker")
    for entry in manifest["partitions"]:
        provider_job = by_name[entry["job_name"]]
        if provider_job["runner"] != entry["expected_runner"]:
            raise AggregateFailure(
                f"partition {entry['partition_index']} provider runner does not equal the declared expectation"
            )
    return provider


def _validate_plan(
    *,
    plan_path: Path,
    repo_root: Path,
    checkout_sha: str,
    dependency_lock: Path,
    groups: Path,
    timings: Path,
    pytest_args: tuple,
) -> tuple:
    try:
        plan = partition._read_json(plan_path, "partition plan")
        if not isinstance(plan, dict):
            raise AggregateFailure("partition plan is not a JSON object")
        fresh_inventory = partition.collect_inventory(repo_root, pytest_args)
        if partition._canonical_bytes(plan.get("inventory")) != partition._canonical_bytes(fresh_inventory):
            raise AggregateFailure("partition plan inventory does not equal the fresh collection")
        errors = partition.validate_plan(
            plan=plan,
            inventory=fresh_inventory,
            groups_path=groups,
            checkout_sha=checkout_sha,
            dependency_lock_path=dependency_lock,
            timings_path=timings,
        )
        if errors:
            raise AggregateFailure("partition plan is not valid: " + _join_bounded(errors))
        if not isinstance(plan.get("partitions"), list) or not plan["partitions"]:
            raise AggregateFailure("partition plan has no complete partitions")
        return plan, fresh_inventory
    except (AggregateFailure, partition.PartitionError, ValueError, TypeError) as error:
        if isinstance(error, AggregateFailure):
            raise
        raise AggregateFailure(str(error)) from error


def _validate_result(
    *,
    result_path: Path,
    manifest_entry: dict,
    manifest: dict,
    plan_path: Path,
    plan: dict,
    serial_path: Path,
) -> tuple:
    result = _decode_result(result_path)
    index = manifest_entry["partition_index"]
    identity = _exact_object(
        result.get("identity"),
        {
            "repository",
            "checkout_sha",
            "source_head",
            "event_sha",
            "workflow",
            "run_id",
            "attempt",
            "job_id",
            "runner",
            "partition_index",
            "assignment_sha256",
            "assignment",
            "plan",
            "binding",
        },
        set(),
        "partition result identity",
    )
    _exact_object(result, {"schema", "identity", "evidence", "process", "terminal", "collection", "outcomes", "summary", "job_conclusion"}, set(), "partition result")
    expected_identity = {
        "repository": manifest["identity"]["repository"],
        "checkout_sha": manifest["identity"]["checkout_sha"],
        "source_head": manifest["identity"]["source_head"],
        "event_sha": manifest["identity"]["event_sha"],
        "workflow": manifest["identity"]["workflow"],
        "run_id": manifest["identity"]["run_id"],
        "attempt": manifest["identity"]["attempt"],
        "job_id": manifest_entry["job_id"],
        "runner": manifest_entry.get("expected_runner", manifest["identity"]["runner"]),
        "partition_index": manifest_entry["partition_index"],
    }
    for field, expected in expected_identity.items():
        if identity.get(field) != expected:
            raise AggregateFailure(
                f"partition {index} result identity mismatch: {field} is {_render(identity.get(field))}"
            )
    assignment = plan["partitions"][manifest_entry["partition_index"]]["nodeids"]
    if list(identity.get("assignment") or []) != assignment:
        raise AggregateFailure(f"partition {index} result assignment does not equal the trusted plan")
    if identity.get("assignment_sha256") != _canonical_sha256(assignment):
        raise AggregateFailure(
            f"partition {index} result assignment digest does not equal the trusted plan"
        )
    if not isinstance(identity.get("plan"), dict) or identity["plan"].get("sha256") != _sha256_file(plan_path):
        raise AggregateFailure(
            f"partition {index} result plan digest does not equal the trusted plan"
        )
    if identity.get("binding") != plan.get("binding"):
        raise AggregateFailure(
            f"partition {index} result binding does not equal the trusted plan"
        )

    _exact_object(
        result["process"],
        {"status", "exit_code", "observed_exit_code", "observed"},
        set(),
        "partition result process",
    )
    _exact_object(result["terminal"], {"state", "reasons"}, set(), "partition result terminal")
    _exact_object(result["collection"], {"nodeids", "complete"}, set(), "partition result collection")
    if not isinstance(result.get("job_conclusion"), dict) or result["job_conclusion"].get("source") != "unavailable":
        raise AggregateFailure(
            f"partition {index} result claims an unavailable worker-owned job conclusion"
        )

    evidence = _exact_object(result.get("evidence"), {"record_dir", "events", "packet", "serial"}, set(), "partition result evidence")
    if Path(evidence.get("record_dir", "")).resolve() != Path(manifest_entry["record_dir"]).resolve():
        raise AggregateFailure(
            f"partition {index} result evidence path does not equal the delivered record"
        )
    if not isinstance(evidence.get("events"), dict) or not isinstance(evidence.get("packet"), dict):
        raise AggregateFailure(f"partition {index} result evidence has no digest blocks")
    if not isinstance(evidence.get("serial"), dict):
        raise AggregateFailure("partition result evidence names a different serial control")
    packet_path = Path(manifest_entry["record_dir"]) / "packet.json"
    events_path = Path(manifest_entry["record_dir"]) / run_partition.EVENTS_ARTIFACT
    if evidence["events"].get("sha256") != _sha256_file(events_path):
        raise AggregateFailure(
            f"partition {index} result raw event digest does not equal the delivered stream"
        )
    if evidence["packet"].get("sha256") != _sha256_file(packet_path):
        raise AggregateFailure(
            f"partition {index} result packet digest does not equal the delivered packet"
        )
    if evidence["serial"].get("events_sha256") != _sha256_file(serial_path / run_partition.EVENTS_ARTIFACT):
        raise AggregateFailure(
            f"partition {index} result serial event digest does not equal the delivered control"
        )
    if evidence["serial"].get("packet_sha256") != _sha256_file(serial_path / "packet.json"):
        raise AggregateFailure(
            f"partition {index} result serial packet digest does not equal the delivered control"
        )
    return result


def _outcome_projection(evidence: dict, assignment: list) -> dict:
    outcomes: dict = {}
    for nodeid in assignment:
        node = evidence["by_node"].get(nodeid, {})
        outcomes[nodeid] = {
            phase: {
                "outcome": node[phase]["outcome"],
                "duration_ms": node[phase]["duration_ms"],
                **({"wasxfail": node[phase]["wasxfail"]} if "wasxfail" in node[phase] else {}),
            }
            for phase in run_partition.PHASES
            if phase in node
        }
    return outcomes


def _validate_record(
    *,
    manifest: dict,
    manifest_entry: dict,
    result: dict,
        plan: dict,
        fresh_inventory: dict,
        serial_path: Path,
        dependency_lock: Path,
        groups: Path,
        timings: Path,
) -> dict:
    index = manifest_entry["partition_index"]
    assignment = plan["partitions"][index]["nodeids"]
    args = SimpleNamespace(
        partition_index=index,
        repo_root=None,
        checkout_sha=manifest["identity"]["checkout_sha"],
        dependency_lock=dependency_lock,
        groups=groups,
        timings=timings,
        serial_record_dir=serial_path,
        record_dir=manifest_entry["record_dir"],
        repository=manifest["identity"]["repository"],
        source_head=manifest["identity"]["source_head"],
        event_sha=manifest["identity"]["event_sha"],
        workflow=manifest["identity"]["workflow"],
        run_id=manifest["identity"]["run_id"],
        attempt=manifest["identity"]["attempt"],
        job_id=manifest_entry["job_id"],
        runner=manifest_entry.get("expected_runner", manifest["identity"]["runner"]),
        pytest_arg=list(manifest["identity"]["pytest_args"]),
        observed_exit=result["process"]["observed_exit_code"],
    )
    args.entries = {entry["nodeid"]: entry for entry in fresh_inventory["selected"]}
    args.full_order = [entry["nodeid"] for entry in fresh_inventory["selected"]]
    try:
        evidence = run_partition._check_record(args, index, assignment)
    except (run_partition.Refusal, OSError, ValueError, TypeError) as error:
        raise AggregateFailure(f"partition {index} {error}") from error
    if evidence["state"] != "complete":
        raise AggregateFailure(
            f"partition {index} raw evidence is not complete: "
            + _join_bounded(evidence["reasons"])
        )
    if result["summary"] != evidence["summary"] or result["terminal"]["reasons"] != evidence["reasons"]:
        raise AggregateFailure(
            f"partition {index} result summary disagrees with the raw evidence"
        )
    if result["outcomes"] != _outcome_projection(evidence, assignment):
        raise AggregateFailure(
            f"partition {index} result outcomes disagree with the raw evidence"
        )
    return evidence


def aggregate(
    *,
    manifest: Path,
    plan: Path,
    repo_root: Path,
    checkout_sha: str,
    dependency_lock: Path,
    groups: Path,
    timings: Path,
    pytest_args: tuple[str, ...],
    output: Path | None = None,
) -> dict:
    """Join trusted manifest identity and job conclusions to re-derived records."""
    errors: list[str] = []
    identity = None
    try:
        manifest_value = _decode_manifest(manifest)
        _validate_manifest(manifest_value)
        if manifest_value["schema"] == MANIFEST_SCHEMA_V2:
            _validate_provider_jobs(manifest_value)
        declared_job_ids = {
            manifest_value["collection_job"]["job_id"],
            manifest_value["serial_job"]["job_id"],
            *(entry.get("job_id") for entry in manifest_value["partitions"]),
        }
        if len(declared_job_ids) != len(manifest_value["partitions"]) + 2:
            raise AggregateFailure(
                "aggregate manifest does not declare a distinct job for every expected worker: "
                + _join_bounded(sorted(map(_render, declared_job_ids)))
            )
        identity = manifest_value["identity"]
        plan_value, fresh_inventory = _validate_plan(
            plan_path=plan,
            repo_root=repo_root,
            checkout_sha=checkout_sha,
            dependency_lock=dependency_lock,
            groups=groups,
            timings=timings,
            pytest_args=pytest_args,
        )
        if manifest_value["identity"]["checkout_sha"] != checkout_sha:
            errors.append("aggregate manifest checkout does not match the declared execution")
        if manifest_value["identity"]["dependency_lock_sha256"] != _sha256_file(dependency_lock):
            errors.append("aggregate manifest dependency lock does not match the declared execution")
        if manifest_value["identity"]["pytest_args"] != list(pytest_args):
            errors.append("aggregate manifest pytest arguments do not match the declared execution")
        if manifest_value["identity"]["pytest_args"] != list(fresh_inventory["args"]):
            errors.append("aggregate manifest pytest arguments do not match the trusted collection")
        if manifest_value["collection_job"]["conclusion"] != "success":
            errors.append("partition 0 collection job conclusion is not success")
        if manifest_value["serial_job"]["conclusion"] != "success":
            errors.append("serial control job conclusion is not success")
        if not errors:
            serial_entry = manifest_value["serial_job"]
            serial_path = _safe_record_path(serial_entry.get("record_dir"), "serial control record", directory=True)
            if not serial_path.is_dir():
                errors.append("serial control record directory is absent")
        partition_entries: list = manifest_value["partitions"]
        if len(partition_entries) != len(plan_value["partitions"]):
            errors.append("aggregate partition jobs do not equal every declared partition, beginning with partition 0")
        indices = [entry.get("partition_index") for entry in partition_entries]
        if len(indices) != len(set(indices)) or sorted(filter(lambda value: isinstance(value, int), indices)) != list(range(len(plan_value["partitions"]))):
            errors.append("aggregate partition indices are missing, duplicate or unexpected, beginning with partition 0")
        if len({entry.get("job_id") for entry in partition_entries}) != len(partition_entries):
            errors.append("aggregate partition job ids are duplicate, beginning with partition 0")
        if errors:
            raise AggregateFailure("aggregate manifest is not complete or current: " + _join_bounded(errors))

        partitions: list = []
        for entry in partition_entries:
            index = entry["partition_index"]
            if not isinstance(entry.get("job_id"), str) or not entry.get("job_id"):
                raise AggregateFailure(
                    f"partition {index} job id is absent or not usable: {_render(entry.get('job_id'))}"
                )
            if entry["conclusion"] != "success":
                raise AggregateFailure(
                    f"partition {index} job conclusion is not success: {_render(entry.get('conclusion'))}"
                )
            record_dir = _safe_record_path(entry.get("record_dir"), "aggregate record directory", directory=True)
            result_path = _safe_record_path(entry.get("result_path"), "aggregate result path")
            result = _validate_result(
                result_path=result_path,
                manifest_entry=entry,
                manifest=manifest_value,
                plan_path=plan,
                plan=plan_value,
                serial_path=serial_path,
            )
            evidence = _validate_record(
                manifest=manifest_value,
                manifest_entry=entry,
                result=result,
                plan=plan_value,
                fresh_inventory=fresh_inventory,
                serial_path=serial_path,
                dependency_lock=dependency_lock,
                groups=groups,
                timings=timings,
            )
            partitions.append(
                {
                    "partition_index": index,
                    "job_id": entry["job_id"],
                    "conclusion": entry["conclusion"],
                    "terminal_state": evidence["state"],
                    "assignment": list(plan_value["partitions"][index]["nodeids"]),
                    "process": dict(result["process"]),
                    "outcomes": _outcome_projection(evidence, plan_value["partitions"][index]["nodeids"]),
                    "events": dict(evidence["events"]),
                    "summary": dict(evidence["summary"]),
                }
            )
        union = [nodeid for partition in partitions for nodeid in partition["assignment"]]
        expected = [entry["nodeid"] for entry in fresh_inventory["selected"]]
        if union != expected or len(union) != len(set(union)):
            raise AggregateFailure("aggregate union is not the complete disjoint inventory")
        payload = {
            "schema": SCHEMA,
            "status": "PASS",
            "identity": dict(manifest_value["identity"]),
            "collection_job": dict(manifest_value["collection_job"]),
            "serial_job": dict(manifest_value["serial_job"]),
            "inventory_sha256": str(fresh_inventory["binding"]["inventory_sha256"]),
            "configuration_sha256": str(fresh_inventory["binding"]["configuration_sha256"]),
            "partitions": partitions,
            "summary": {"nodeids": len(union), "partitions": len(partitions)},
        }
        return payload
    except AggregateFailure as error:
        errors.append(str(error)[:1024])
        return {
            "schema": SCHEMA,
            "status": "FAIL",
            "identity": identity,
            "errors": errors[:MAX_ERRORS],
        }


def _publish(path: Path, payload: dict) -> None:
    payload = json.dumps(payload, sort_keys=True, indent=2) + "\n"
    path.write_text(payload, encoding="utf-8")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--checkout-sha", required=True)
    parser.add_argument("--dependency-lock", type=Path, required=True)
    parser.add_argument("--groups", type=Path, required=True)
    parser.add_argument("--timings", type=Path, required=True)
    parser.add_argument("--pytest-arg", action="append", default=[], metavar="ARG")
    parser.add_argument("--output", type=Path)
    return parser


def main(argv=None) -> int:
    arguments = _parser().parse_args(argv)
    result = aggregate(
        manifest=arguments.manifest,
        plan=arguments.plan,
        repo_root=arguments.repo_root,
        checkout_sha=arguments.checkout_sha,
        dependency_lock=arguments.dependency_lock,
        groups=arguments.groups,
        timings=arguments.timings,
        pytest_args=tuple(arguments.pytest_arg),
        output=arguments.output,
    )
    payload = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if arguments.output is not None:
        arguments.output.write_text(payload, encoding="utf-8")
    sys.stdout.write(payload)
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
