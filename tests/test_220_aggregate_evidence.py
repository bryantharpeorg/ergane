"""US3 public controls: aggregation succeeds only from complete current evidence.

The disposable labs reuse the landed US2 worker and record all evidence under
this test's ``tmp_path``. Aggregation receives job conclusions separately from
worker results, so a passing record, packet or uploader can never stand in for
the independent fact that the hosted job succeeded.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import subprocess
import sys
import time
import shutil
from pathlib import Path

import pytest

from scripts.ci_evidence import aggregate

from tests.test_220_partition_execution import (
    EVENT_SHA,
    PARTITION_JOB,
    PYTEST_ARGS,
    REPOSITORY,
    RUNNER,
    RUN_ID,
    SERIAL_JOB,
    SOURCE_HEAD,
    TWO_MODULE_SUITE,
    WORKFLOW,
    HANG_SUITE,
    SETUP_FAILURE_SUITE,
    TEARDOWN_FAILURE_SUITE,
    _lab,
    _copy_build,
    _duplicate_phase_rows,
    _reseal,
    _packet,
    _worker_command,
    _worker,
    PHASES,
)

AGGREGATE_SCHEMA = "ergane.ci-evidence.aggregate/1"
MANIFEST_SCHEMA = "ergane.ci-evidence.aggregate-manifest/1"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclasses.dataclass
class AggregateLab:
    lab: object
    serial_dir: Path
    records: dict[int, Path]
    results: dict[int, Path]
    output: Path


def _run_partitions(tmp_path: Path) -> AggregateLab:
    lab = _lab(tmp_path / "fixture", TWO_MODULE_SUITE, workers=2)
    serial_dir = tmp_path / "serial-delivered"
    subprocess.run(
        ["cp", "-a", str(lab.serial_dir), str(serial_dir)],
        check=True,
    )
    records: dict[int, Path] = {}
    results: dict[int, Path] = {}
    for index, member in enumerate(lab.plan["partitions"]):
        record_dir = tmp_path / f"record-{index}"
        result_path = tmp_path / f"result-{index}.json"
        proc = _worker(
            lab,
            "run",
            index,
            record_dir,
            result=result_path,
            job_id=f"{PARTITION_JOB}-{index}",
        )
        assert proc.returncode == 0, proc.stderr
        records[index] = record_dir
        results[index] = result_path
    output = tmp_path / "aggregate.json"
    return AggregateLab(lab=lab, serial_dir=serial_dir, records=records, results=results, output=output)


def _manifest(lab: AggregateLab, *, conclusion: str = "success") -> dict:
    plan = lab.lab.plan
    return {
        "schema": MANIFEST_SCHEMA,
        "identity": {
            "repository": REPOSITORY,
            "checkout_sha": lab.lab.checkout_sha,
            "source_head": SOURCE_HEAD,
            "event_sha": EVENT_SHA,
            "workflow": WORKFLOW,
            "run_id": RUN_ID,
            "attempt": "1",
            "runner": RUNNER,
            "dependency_lock_sha256": _sha256_file(lab.lab.lock),
            "pytest_args": list(PYTEST_ARGS),
        },
        "collection_job": {"job_id": "collect", "conclusion": "success"},
        "serial_job": {
            "job_id": SERIAL_JOB,
            "conclusion": "success",
            "record_dir": str(lab.serial_dir),
        },
        "partitions": [
            {
                "partition_index": index,
                "job_id": f"{PARTITION_JOB}-{index}",
                "conclusion": conclusion,
                "record_dir": str(lab.records[index]),
                "result_path": str(lab.results[index]),
            }
            for index in range(len(plan["partitions"]))
        ],
    }


def _write_json(path: Path, value: object) -> Path:
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return path


def _sync_result_digest(record_dir: Path, result_path: Path) -> None:
    result = json.loads(result_path.read_text(encoding="utf-8"))
    packet_path = record_dir / "packet.json"
    events_path = record_dir / "events.jsonl"
    packet = json.loads(packet_path.read_text(encoding="utf-8"))
    result["evidence"]["packet"]["sha256"] = _sha256_file(packet_path)
    result["evidence"]["packet"]["seal_kind"] = (
        packet.get("seal", {}).get("kind") if isinstance(packet.get("seal"), dict) else None
    )
    events = events_path.read_text(encoding="utf-8")
    rows = [json.loads(line) for line in events.splitlines() if line.strip()]
    result["evidence"]["events"]["sha256"] = _sha256_file(events_path)
    result["evidence"]["events"]["bytes"] = events_path.stat().st_size
    result["evidence"]["events"]["rows"] = len(rows)
    result["evidence"]["events"]["phase_rows"] = sum(row.get("event") == "phase" for row in rows)
    _write_json(result_path, result)


def _aggregate(lab: AggregateLab, manifest_value: dict) -> dict:
    manifest_path = lab.output.parent / "manifest.json"
    _write_json(manifest_path, manifest_value)
    return aggregate.aggregate(
        manifest=manifest_path,
        plan=lab.lab.plan_path,
        repo_root=lab.lab.repo_root,
        checkout_sha=lab.lab.checkout_sha,
        dependency_lock=lab.lab.lock,
        groups=lab.lab.groups,
        timings=lab.lab.timings,
        pytest_args=PYTEST_ARGS,
    )


def _record_with_result(record_dir: Path, result_path: Path) -> tuple[Path, Path]:
    result = json.loads(result_path.read_text(encoding="utf-8"))
    return record_dir, result_path


def test_scenario_1_current_complete_success_produces_one_attributable_pass(tmp_path):
    """T013 [US3-S1]: independently re-derive one complete, attributable pass."""
    lab = _run_partitions(tmp_path)
    manifest_value = _manifest(lab)
    result = _aggregate(lab, manifest_value)

    assert result["schema"] == AGGREGATE_SCHEMA
    assert result["status"] == "PASS"
    assert result["identity"] == manifest_value["identity"]
    assert result["collection_job"] == manifest_value["collection_job"]
    assert result["serial_job"] == manifest_value["serial_job"]
    assert result["inventory_sha256"] == lab.lab.inventory["binding"]["inventory_sha256"]
    assert (
        result["configuration_sha256"]
        == lab.lab.inventory["binding"]["configuration_sha256"]
    )

    union = [nodeid for partition in result["partitions"] for nodeid in partition["assignment"]]
    expected_inventory = [entry["nodeid"] for entry in lab.lab.inventory["selected"]]
    assert union == expected_inventory
    assert len(union) == len(set(union))
    assert [partition["partition_index"] for partition in result["partitions"]] == list(
        range(len(lab.lab.plan["partitions"]))
    )
    assert len({partition["job_id"] for partition in result["partitions"]}) == len(
        result["partitions"]
    )

    for partition in result["partitions"]:
        assert partition["conclusion"] == "success"
        assert partition["terminal_state"] == "complete"
        assert partition["assignment"] == lab.lab.plan["partitions"][partition["partition_index"]][
            "nodeids"
        ]
        assert partition["events"]["phase_rows"] == len(partition["assignment"]) * len(PHASES)
        assert partition["process"] == {
            "status": "completed",
            "exit_code": 0,
            "observed_exit_code": 0,
            "observed": True,
        }
        for nodeid in partition["assignment"]:
            outcomes = partition["outcomes"][nodeid]
            assert set(outcomes) == set(PHASES)
            assert all(outcomes[phase]["outcome"] == "passed" for phase in PHASES)

    assert result["summary"] == {"nodeids": len(union), "partitions": len(result["partitions"])}


def test_scenario_2_missing_duplicate_stale_and_foreign_results_fail(tmp_path):
    """T014 [US3-S2]: independently re-derive every result; looks do not pass."""
    lab = _run_partitions(tmp_path)
    baseline = _aggregate(lab, _manifest(lab))
    assert baseline["status"] == "PASS"

    mutations = {}
    missing_result = tmp_path / "missing.json"
    _copy_build(lab.records[0], tmp_path / "missing-record")
    _write_json(missing_result, json.loads(lab.results[0].read_text(encoding="utf-8")))
    mutations["missing_artifact"] = (tmp_path / "missing-record", missing_result)

    duplicate_phase = tmp_path / "duplicate-phase"
    _copy_build(lab.records[0], duplicate_phase)
    _duplicate_phase_rows(duplicate_phase, lab.lab.plan["partitions"][0]["nodeids"][0])
    mutations["duplicate_raw_phase"] = (duplicate_phase, lab.results[0])

    summary_counts = tmp_path / "summary-counts"
    _copy_build(lab.records[0], summary_counts)
    events = [json.loads(line) for line in (summary_counts / "events.jsonl").read_text().splitlines() if line.strip()]
    next(event for event in events if event.get("event") == "phase")["outcome"] = "failed"
    (summary_counts / "events.jsonl").write_text(
        "".join(json.dumps(event, sort_keys=True) + "\n" for event in events), encoding="utf-8"
    )
    _reseal(summary_counts)
    mutations["passing_counts_after_mutation"] = (summary_counts, lab.results[0])

    wrong_revision = tmp_path / "wrong-revision"
    _copy_build(lab.records[0], wrong_revision)
    packet = _packet(wrong_revision)
    packet["identity"]["checkout_sha"] = "d" * 40
    _write_json(wrong_revision / "packet.json", packet)
    _reseal(wrong_revision)
    mutations["wrong_revision_record"] = (wrong_revision, lab.results[0])

    wrong_attempt = tmp_path / "wrong-attempt"
    _copy_build(lab.records[0], wrong_attempt)
    packet = _packet(wrong_attempt)
    packet["identity"]["attempt"] = "2"
    _write_json(wrong_attempt / "packet.json", packet)
    _reseal(wrong_attempt)
    mutations["wrong_run_attempt_record"] = (wrong_attempt, lab.results[0])

    foreign_record = tmp_path / "foreign-record"
    _copy_build(lab.records[0], foreign_record)
    foreign_result = tmp_path / "foreign-result.json"
    result = json.loads(lab.results[1].read_text(encoding="utf-8"))
    result["identity"]["assignment"] = lab.lab.plan["partitions"][0]["nodeids"]
    _write_json(foreign_result, result)
    mutations["foreign_record"] = (foreign_record, foreign_result)

    stale_plan = tmp_path / "stale-plan.json"
    plan = json.loads(lab.lab.plan_path.read_text(encoding="utf-8"))
    plan["binding"]["checkout_sha"] = "d" * 40
    _write_json(stale_plan, plan)
    stale_aggregate = aggregate.aggregate(
        manifest=_write_json(tmp_path / "stale-manifest.json", _manifest(lab)),
        plan=stale_plan,
        repo_root=lab.lab.repo_root,
        checkout_sha=lab.lab.checkout_sha,
        dependency_lock=lab.lab.lock,
        groups=lab.lab.groups,
        timings=lab.lab.timings,
        pytest_args=PYTEST_ARGS,
    )
    assert stale_aggregate["status"] == "FAIL"
    assert "checkout_sha" in " ".join(stale_aggregate["errors"])

    for kind, (record_dir, result_path) in mutations.items():
        manifest_value = _manifest(lab)
        manifest_value["partitions"][0]["record_dir"] = str(record_dir)
        manifest_value["partitions"][0]["result_path"] = str(result_path)
        if kind == "missing_artifact":
            result_path.unlink()
        if kind == "duplicate_raw_phase":
            manifest_value["partitions"][0]["conclusion"] = "success"
        if kind == "summary_counts_after_mutation":
            manifest_value["partitions"][0]["conclusion"] = "success"
        if kind == "wrong_revision_record":
            manifest_value["partitions"][0]["conclusion"] = "success"
        if kind == "wrong_run_attempt_record":
            manifest_value["partitions"][0]["conclusion"] = "success"
        if kind == "foreign_record":
            manifest_value["partitions"][0]["conclusion"] = "success"
        result = _aggregate(lab, manifest_value)
        assert result["status"] == "FAIL", (kind, result)
        assert "Traceback" not in " ".join(result["errors"]), (kind, result["errors"])

    duplicate_manifest = _manifest(lab)
    duplicate_manifest["partitions"].append(dict(duplicate_manifest["partitions"][0]))
    assert _aggregate(lab, duplicate_manifest)["status"] == "FAIL"
    unexpected_manifest = _manifest(lab)
    unexpected_manifest["partitions"].append(
        {"partition_index": 9, "job_id": "partition-9", "conclusion": "success",
         "record_dir": str(lab.records[0]), "result_path": str(lab.results[0])}
    )
    assert _aggregate(lab, unexpected_manifest)["status"] == "FAIL"

    stale_identity = _manifest(lab)
    stale_identity["identity"]["checkout_sha"] = "d" * 40
    assert _aggregate(lab, stale_identity)["status"] == "FAIL"


@pytest.mark.parametrize(
    "kind,suite",
    [
        ("incomplete_collection", None),
        ("cancelled", HANG_SUITE),
        ("timeout", HANG_SUITE),
        ("setup_failure", SETUP_FAILURE_SUITE),
        ("teardown_failure", TEARDOWN_FAILURE_SUITE),
        ("missing_seal", None),
        ("skipped_collection_job", None),
        ("missing_partition_job", None),
    ],
)
def test_scenario_3_incomplete_and_nonterminal_evidence_names_partition_phase(tmp_path, kind, suite):
    """T015 [US3-S3]: absent or failed facts can never become aggregate success."""
    if kind in ("incomplete_collection", "missing_seal", "skipped_collection_job", "missing_partition_job"):
        lab = _run_partitions(tmp_path / kind)
        index = 0
    else:
        serial_nodeids = ("test_suite.py::test_ready",) if suite is HANG_SUITE else ()
        failure_lab = _lab(tmp_path / kind / "failure", suite, workers=1, serial_nodeids=serial_nodeids)
        record_dir = tmp_path / kind / "record"
        result_path = tmp_path / kind / "result.json"
        if kind == "cancelled":
            marker = tmp_path / kind / "ready.marker"
            cancel = tmp_path / kind / "cancel"
            proc = subprocess.Popen(
                _worker_command(
                    failure_lab,
                    "run",
                    0,
                    record_dir,
                    result=result_path,
                    extra=["--ready-file", str(marker), "--cancel-file", str(cancel)],
                ),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            deadline = time.monotonic() + 60
            while not marker.exists():
                assert time.monotonic() < deadline, "recorder never observed a passing call"
                assert proc.poll() is None, proc.communicate()
                time.sleep(0.02)
            cancel.write_text("stop")
            proc.communicate(timeout=300)
        elif kind == "timeout":
            ready = tmp_path / kind / "timeout.ready"
            proc = _worker(
                failure_lab,
                "run",
                0,
                record_dir,
                result=result_path,
                extra=[
                    "--timeout-seconds", "120",
                    "--ready-file", str(ready),
                    "--arm-timeout-on", str(ready),
                    "--armed-timeout-seconds", "1",
                ],
            )
        else:
            proc = _worker(
                failure_lab,
                "run",
                0,
                record_dir,
                result=result_path,
                job_id=f"{PARTITION_JOB}-0",
            )
        assert proc.returncode != 0, proc.stdout
        lab = AggregateLab(
            lab=failure_lab,
            serial_dir=failure_lab.serial_dir,
            records={0: record_dir},
            results={0: result_path},
            output=tmp_path / kind / "aggregate.json",
        )
        index = 0

    manifest_value = _manifest(lab)
    if kind == "incomplete_collection":
        record = lab.records[0]
        packet = _packet(record)
        events_path = record / "events.jsonl"
        events = [json.loads(line) for line in events_path.read_text().splitlines() if line.strip()]
        missing = lab.lab.plan["partitions"][0]["nodeids"][0]
        events = [event for event in events if event.get("nodeid") != missing]
        for event in events:
            if event.get("event") == "collection":
                event["nodeids"] = [node for node in event["nodeids"] if node != missing]
        events_path.write_text("".join(json.dumps(event, sort_keys=True) + "\n" for event in events))
        _reseal(record)
        _sync_result_digest(record, lab.results[0])
    elif kind == "missing_seal":
        packet = _packet(lab.records[0])
        packet.pop("seal")
        _write_json(lab.records[0] / "packet.json", packet)
        _sync_result_digest(lab.records[0], lab.results[0])
    elif kind == "skipped_collection_job":
        manifest_value["collection_job"]["conclusion"] = "skipped"
    elif kind == "missing_partition_job":
        manifest_value["partitions"] = manifest_value["partitions"][1:]

    result = _aggregate(lab, manifest_value)
    assert result["status"] == "FAIL", (kind, result)
    errors = " ".join(result["errors"])
    assert "Traceback" not in errors
    assert "partition 0" in errors, (kind, result["errors"])
    if kind in ("incomplete_collection", "setup_failure", "teardown_failure"):
        node = lab.lab.plan["partitions"][0]["nodeids"][0]
        assert node in errors


def test_scenario_4_bounded_inputs_and_failed_jobs_override_forgeries(tmp_path):
    """T016 [US3-S4]: strict bounds, paths and independent conclusions refuse."""
    lab = _run_partitions(tmp_path / "positive")

    malformed_manifest = tmp_path / "malformed-manifest.json"
    malformed_manifest.write_text('{"schema":', encoding="utf-8")
    result = aggregate.aggregate(
        manifest=malformed_manifest,
        plan=lab.lab.plan_path,
        repo_root=lab.lab.repo_root,
        checkout_sha=lab.lab.checkout_sha,
        dependency_lock=lab.lab.lock,
        groups=lab.lab.groups,
        timings=lab.lab.timings,
        pytest_args=PYTEST_ARGS,
    )
    assert result["status"] == "FAIL"
    assert "invalid JSON in aggregate manifest" in " ".join(result["errors"])

    oversized_manifest = tmp_path / "oversized-manifest.json"
    with oversized_manifest.open("wb") as stream:
        stream.write(b'{"schema":"' + b"\\u0041" * (64 * 1024 * 1024) + b'"}')
    result = aggregate.aggregate(
        manifest=oversized_manifest,
        plan=lab.lab.plan_path,
        repo_root=lab.lab.repo_root,
        checkout_sha=lab.lab.checkout_sha,
        dependency_lock=lab.lab.lock,
        groups=lab.lab.groups,
        timings=lab.lab.timings,
        pytest_args=PYTEST_ARGS,
    )
    assert result["status"] == "FAIL"
    assert "exceeds 67108864 bytes" in " ".join(result["errors"])

    altered_plan = tmp_path / "altered-plan.json"
    plan = json.loads(lab.lab.plan_path.read_text(encoding="utf-8"))
    plan["partitions"][0]["nodeids"].append("test_ghost.py::test_ghost")
    _write_json(altered_plan, plan)
    result = aggregate.aggregate(
        manifest=_write_json(tmp_path / "failed-manifest.json", _manifest(lab)),
        plan=altered_plan,
        repo_root=lab.lab.repo_root,
        checkout_sha=lab.lab.checkout_sha,
        dependency_lock=lab.lab.lock,
        groups=lab.lab.groups,
        timings=lab.lab.timings,
        pytest_args=PYTEST_ARGS,
    )
    assert result["status"] == "FAIL"
    assert "incomplete membership" in " ".join(result["errors"])

    failed_job = _manifest(lab)
    failed_job["partitions"][0]["conclusion"] = "failed"
    result = _aggregate(lab, failed_job)
    assert result["status"] == "FAIL"
    assert "partition 0" in " ".join(result["errors"])
    assert "conclusion" in " ".join(result["errors"])

    forged_record = tmp_path / "forged-record"
    _copy_build(lab.records[0], forged_record)
    forged_result_path = tmp_path / "forged-result.json"
    shutil.copyfile(lab.results[0], forged_result_path)
    failed_forge = _manifest(lab)
    failed_forge["partitions"][0]["record_dir"] = str(forged_record)
    failed_forge["partitions"][0]["result_path"] = str(forged_result_path)
    failed_forge["partitions"][0]["conclusion"] = "failed"
    assert _aggregate(lab, failed_forge)["status"] == "FAIL"

    unsafe_manifest = _manifest(lab)
    unsafe_manifest["partitions"][0]["record_dir"] = "../outside-record"
    result = _aggregate(lab, unsafe_manifest)
    assert result["status"] == "FAIL"
    assert "unsafe aggregate record path" in " ".join(result["errors"])

    absent_job = _manifest(lab)
    absent_job["partitions"][0]["job_id"] = ""
    result = _aggregate(lab, absent_job)
    assert result["status"] == "FAIL"
    assert "aggregate partition job has no usable job id" in " ".join(result["errors"])
