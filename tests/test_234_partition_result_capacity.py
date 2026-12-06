"""US1 controls: complete partition results fit the current suite scale."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from scripts.ci_evidence import aggregate, partition, run_partition
from tests.test_220_aggregate_evidence import (
    AggregateLab,
    _aggregate,
    _manifest,
    _sync_result_digest,
    _write_json,
)
from tests.test_220_partition_execution import _lab, _worker
from tests.test_220_partition_execution import (
    ATTEMPT,
    EVENT_SHA,
    PARTITION_JOB,
    PHASES,
    PYTEST_ARGS,
    REPOSITORY,
    RUNNER,
    RUN_ID,
    SOURCE_HEAD,
    WORKFLOW,
    _canonical_digest,
    _copy_build,
    _drop_node,
    _packet,
    _reseal,
    _sha256_file,
)


OLD_RESULT_LIMIT = 1024 * 1024
OBSERVED_REPORT_BYTES = 2_354_293
#: The interrupted runs' overall deadline. It only stops a hang. The control's
#: entry arms the timeout that interrupts the run. At 120 seconds this raced a
#: 6,000-test prefix on a busy host (276, 2026-12-06). It stays under the
#: 900-second limit _worker puts on the whole subprocess.
INTERRUPTED_BACKSTOP_SECONDS = 600


def _scalable_suite() -> dict[str, str]:
    return _generated_suite(6_000)


def _generated_suite(count: int) -> dict[str, str]:
    lines = ["def test_generated_capacity_result_scale_000000():\n    pass\n"]
    for index in range(1, count):
        lines.append(f"def test_generated_capacity_result_scale_{index:06d}():\n    pass\n")
    return {
        "pytest.ini": "[pytest]\n",
        "test_generated_capacity.py": "".join(lines),
    }


def _failure_suite() -> dict[str, str]:
    suite = _generated_suite(6_000)
    suite["test_generated_capacity.py"] += "\ndef test_failure_control():\n    assert False\n"
    return suite


def _interrupted_suite(*, count: int = 6_000, slow_prefix_seconds: int = 0) -> dict[str, str]:
    suite = _generated_suite(count)
    if slow_prefix_seconds:
        suite["test_generated_capacity.py"] = suite["test_generated_capacity.py"].replace(
            "def test_generated_capacity_result_scale_000001():\n    pass\n",
            "def test_generated_capacity_result_scale_000001():\n"
            f"    time.sleep({slow_prefix_seconds})\n",
        )
    # The hook's ready file proves only the first passing call. Arm the
    # existing recorder timeout from this control's entry instead, after
    # pytest has returned from the hook's fsynced setup report.
    suite["test_generated_capacity.py"] += '''
import json
import os
import time
from pathlib import Path


def test_interrupted_control(request):
    events = Path(request.config.getoption("record_dir")) / "events.jsonl"
    rows = [json.loads(line) for line in events.read_text().splitlines()]
    setup = rows[-1]
    assert setup["event"] == "phase" and setup["phase"] == "setup"
    assert setup["nodeid"] == "test_generated_capacity.py::test_interrupted_control"
    assert setup["outcome"] == "passed"
    ready = Path(os.environ["ERGANE_RECORD_READY_FILE"])
    assert ready.is_file()
    ready.with_name("interrupted-entered").write_text(json.dumps({
        "setup": setup,
        "phase_rows": sum(row["event"] == "phase" for row in rows),
    }))
    time.sleep(300)
'''
    return suite


@dataclasses.dataclass
class CapacityRun:
    lab: object
    record_dir: Path
    result_path: Path
    #: The overall deadline given to the run. The failed run is given none and keeps the default.
    backstop_seconds: float = INTERRUPTED_BACKSTOP_SECONDS

    def aggregate_lab(self, *, output: Path) -> AggregateLab:
        return AggregateLab(
            lab=self.lab,
            serial_dir=self.lab.serial_dir,
            records={0: self.record_dir},
            results={0: self.result_path},
            output=output,
        )


@pytest.fixture(scope="module")
def scalable(tmp_path_factory) -> CapacityRun:
    root = tmp_path_factory.mktemp("scalable")
    lab = _lab(root, _scalable_suite(), workers=1)
    run = CapacityRun(
        lab=lab,
        record_dir=root / "record",
        result_path=root / "result.json",
    )
    process = _worker(
        lab,
        "run",
        0,
        run.record_dir,
        result=run.result_path,
        job_id=f"{PARTITION_JOB}-0",
    )
    assert process.returncode == 0, process.stderr
    return run


def test_scalable_passing_result_publishes_complete_evidence(scalable: CapacityRun):
    lab = scalable.lab
    record_dir = scalable.record_dir
    result_path = scalable.result_path

    result_bytes = result_path.read_bytes()
    assert OBSERVED_REPORT_BYTES < len(result_bytes) <= run_partition.MAX_RESULT_BYTES
    run_partition._publish(result_path, result_bytes)
    with pytest.raises(run_partition.Refusal, match="different partition result already exists"):
        run_partition._publish(result_path, result_bytes + b" ")
    assert result_path.read_bytes() == result_bytes
    result = json.loads(result_bytes)
    assignment = lab.plan["partitions"][0]["nodeids"]

    assert result["schema"] == run_partition.SCHEMA
    assert result["identity"]["repository"] == REPOSITORY
    assert result["identity"]["checkout_sha"] == lab.checkout_sha
    assert result["identity"]["source_head"] == SOURCE_HEAD
    assert result["identity"]["event_sha"] == EVENT_SHA
    assert result["identity"]["workflow"] == WORKFLOW
    assert result["identity"]["run_id"] == RUN_ID
    assert result["identity"]["attempt"] == ATTEMPT
    assert result["identity"]["runner"] == RUNNER
    assert result["identity"]["assignment"] == assignment
    assert result["identity"]["assignment_sha256"] == _canonical_digest(assignment)
    assert result["identity"]["plan"] == {
        "path": str(lab.plan_path),
        "sha256": _sha256_file(lab.plan_path),
    }
    assert result["identity"]["binding"] == lab.plan["binding"]
    assert result["collection"] == {"nodeids": assignment, "complete": True}
    assert result["terminal"] == {"state": "complete", "reasons": []}
    assert result["process"] == {
        "status": "completed",
        "exit_code": 0,
        "observed_exit_code": 0,
        "observed": True,
    }

    packet = _packet(record_dir)
    assert packet["identity"]["source_head"] == SOURCE_HEAD
    assert packet["seal"]["kind"] == "complete"
    assert result["evidence"]["record_dir"] == str(record_dir)
    assert result["evidence"]["events"] == {
        "path": "events.jsonl",
        "sha256": _sha256_file(record_dir / "events.jsonl"),
        "bytes": (record_dir / "events.jsonl").stat().st_size,
        "rows": len(assignment) * len(PHASES) + 2,
        "phase_rows": len(assignment) * len(PHASES),
    }
    assert result["evidence"]["packet"] == {
        "path": "packet.json",
        "sha256": _sha256_file(record_dir / "packet.json"),
        "seal_kind": "complete",
    }
    assert result["evidence"]["serial"] == {
        "record_dir": str(lab.serial_dir),
        "events_sha256": _sha256_file(lab.serial_dir / "events.jsonl"),
        "packet_sha256": _sha256_file(lab.serial_dir / "packet.json"),
    }

    rows = [
        json.loads(line)
        for line in (record_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    raw_outcomes: dict[str, dict] = {}
    for row in rows:
        if row["event"] != "phase":
            continue
        duration = row["duration_ms"]
        assert isinstance(duration, (int, float)) and duration >= 0
        raw_outcomes.setdefault(row["nodeid"], {})[row["phase"]] = {
            "outcome": row["outcome"],
            "duration_ms": duration,
        }
    assert set(raw_outcomes) == set(assignment)
    assert result["outcomes"] == raw_outcomes
    assert result["summary"] == {
        "collected": len(assignment),
        "passed": len(assignment),
        "failed": 0,
        "skipped": 0,
        "xfailed": 0,
        "xpassed": 0,
        "setup_failed": 0,
        "teardown_failed": 0,
        "collection_errors": 0,
    }


def test_actual_consumer_accepts_and_refuses_scalable_evidence(tmp_path: Path, scalable: CapacityRun):
    assignment = scalable.lab.plan["partitions"][0]["nodeids"]
    consumer_lab = scalable.aggregate_lab(output=tmp_path / "aggregate.json")
    accepted = _aggregate(consumer_lab, _manifest(consumer_lab))
    assert accepted["status"] == "PASS", accepted["errors"]
    assert accepted["partitions"][0]["assignment"] == scalable.lab.plan["partitions"][0]["nodeids"]

    wrong_source_record = tmp_path / "wrong-source-record"
    wrong_source_result = tmp_path / "wrong-source-result.json"
    _copy_build(scalable.record_dir, wrong_source_record)
    wrong_source_result.write_bytes(scalable.result_path.read_bytes())
    wrong_source_value = json.loads(wrong_source_result.read_text(encoding="utf-8"))
    wrong_source_value["evidence"]["record_dir"] = str(wrong_source_record)
    _write_json(wrong_source_result, wrong_source_value)
    packet = _packet(wrong_source_record)
    packet["identity"]["source_head"] = "d" * 40
    _write_json(wrong_source_record / "packet.json", packet)
    _reseal(wrong_source_record)
    _sync_result_digest(wrong_source_record, wrong_source_result)
    wrong_source_lab = AggregateLab(
        lab=scalable.lab,
        serial_dir=scalable.lab.serial_dir,
        records={0: wrong_source_record},
        results={0: wrong_source_result},
        output=tmp_path / "wrong-source-aggregate.json",
    )
    wrong_source = _aggregate(wrong_source_lab, _manifest(wrong_source_lab))
    assert wrong_source["status"] == "FAIL"
    assert "source_head" in " ".join(wrong_source["errors"])

    missing_record = tmp_path / "missing-test-record"
    missing_result = tmp_path / "missing-test-result.json"
    _copy_build(scalable.record_dir, missing_record)
    missing_result.write_bytes(scalable.result_path.read_bytes())
    missing_value = json.loads(missing_result.read_text(encoding="utf-8"))
    missing_value["evidence"]["record_dir"] = str(missing_record)
    _write_json(missing_result, missing_value)
    missing_nodeid = scalable.lab.plan["partitions"][0]["nodeids"][-1]
    _drop_node(missing_record, missing_nodeid)
    _sync_result_digest(missing_record, missing_result)
    missing_lab = AggregateLab(
        lab=scalable.lab,
        serial_dir=scalable.lab.serial_dir,
        records={0: missing_record},
        results={0: missing_result},
        output=tmp_path / "missing-test-aggregate.json",
    )
    missing = _aggregate(missing_lab, _manifest(missing_lab))
    assert missing["status"] == "FAIL"
    assert "missing-test-id" in " ".join(missing["errors"])

    foreign_record = tmp_path / "foreign-assignment-record"
    foreign_result = tmp_path / "foreign-assignment-result.json"
    _copy_build(scalable.record_dir, foreign_record)
    foreign_result.write_bytes(scalable.result_path.read_bytes())
    foreign_value = json.loads(foreign_result.read_text(encoding="utf-8"))
    foreign_value["evidence"]["record_dir"] = str(foreign_record)
    foreign_assignment = [*assignment[:-1], "test_foreign.py::test_foreign"]
    foreign_value["identity"]["assignment"] = foreign_assignment
    foreign_value["identity"]["assignment_sha256"] = _canonical_digest(foreign_assignment)
    _write_json(foreign_result, foreign_value)
    foreign_lab = AggregateLab(
        lab=scalable.lab,
        serial_dir=scalable.lab.serial_dir,
        records={0: foreign_record},
        results={0: foreign_result},
        output=tmp_path / "foreign-assignment-aggregate.json",
    )
    foreign = _aggregate(foreign_lab, _manifest(foreign_lab))
    assert foreign["status"] == "FAIL"
    assert "assignment does not equal the trusted plan" in " ".join(foreign["errors"])


def test_result_bound_is_exact_and_consumer_input_bounds_remain(tmp_path: Path, monkeypatch, scalable: CapacityRun):
    publish_dir = tmp_path / "publish"
    publish_dir.mkdir()
    allowed_path = publish_dir / "allowed.json"
    payload = b"A" * run_partition.MAX_RESULT_BYTES
    run_partition._publish(allowed_path, payload)
    assert allowed_path.read_bytes() == payload

    parent_before = {path.name for path in publish_dir.iterdir()}
    refused_path = publish_dir / "refused.json"
    with pytest.raises(run_partition.Refusal, match="partition result exceeds 8388608 bytes"):
        run_partition._publish(refused_path, payload + b"B")
    assert not refused_path.exists()
    assert {path.name for path in publish_dir.iterdir()} == parent_before

    assert run_partition.MAX_RESULT_BYTES == 8 * 1024 * 1024
    assert run_partition.MAX_JSON_BYTES == partition.MAX_JSON_BYTES == 64 * 1024 * 1024
    assert run_partition.MAX_PACKET_BYTES == partition.MAX_PACKET_BYTES == 256 * 1024 * 1024
    assert aggregate.MAX_JSON_BYTES == 64 * 1024 * 1024
    assert aggregate.MAX_TOTAL_BYTES == 256 * 1024 * 1024

    malformed = tmp_path / "malformed-manifest.json"
    malformed.write_text('{"schema":', encoding="utf-8")
    malformed_result = aggregate.aggregate(
        manifest=malformed,
        plan=scalable.lab.plan_path,
        repo_root=scalable.lab.repo_root,
        checkout_sha=scalable.lab.checkout_sha,
        dependency_lock=scalable.lab.lock,
        groups=scalable.lab.groups,
        timings=scalable.lab.timings,
        pytest_args=PYTEST_ARGS,
    )
    assert malformed_result["status"] == "FAIL"
    assert "invalid JSON in aggregate manifest" in " ".join(malformed_result["errors"])

    oversized_manifest = tmp_path / "oversized-manifest.json"
    prefix, suffix = b'{"schema":"', b'"}'
    with oversized_manifest.open("wb") as stream:
        stream.write(prefix + b"A" * (aggregate.MAX_JSON_BYTES + 1 - len(prefix + suffix)) + suffix)
    assert oversized_manifest.stat().st_size == aggregate.MAX_JSON_BYTES + 1
    oversized_result = aggregate.aggregate(
        manifest=oversized_manifest,
        plan=scalable.lab.plan_path,
        repo_root=scalable.lab.repo_root,
        checkout_sha=scalable.lab.checkout_sha,
        dependency_lock=scalable.lab.lock,
        groups=scalable.lab.groups,
        timings=scalable.lab.timings,
        pytest_args=PYTEST_ARGS,
    )
    assert oversized_result["status"] == "FAIL"
    assert "exceeds 67108864 bytes" in " ".join(oversized_result["errors"])

    with monkeypatch.context() as bounded:
        bounded.setattr(partition, "MAX_PACKET_BYTES", 32, raising=False)
        first = tmp_path / "first-input.json"
        second = tmp_path / "second-input.json"
        first.write_text("x" * 16, encoding="utf-8")
        second.write_text("x" * 17, encoding="utf-8")
        reader = partition._Inputs()
        reader.read(first, "first input")
        with pytest.raises(partition.PartitionError, match="total packet inputs exceed"):
            reader.read(second, "second input")


def test_publication_is_idempotent_atomic_and_content_locked(tmp_path: Path, monkeypatch):
    target = tmp_path / "result.json"
    payload = b'{"valid-evidence":false}\n'
    run_partition._publish(target, payload)
    run_partition._publish(target, payload)
    assert target.read_bytes() == payload

    with pytest.raises(run_partition.Refusal, match="different partition result already exists"):
        run_partition._publish(target, payload[:-1] + b"}\n")
    assert target.read_bytes() == payload

    absent = tmp_path / "absent.json"
    before = {path.name for path in tmp_path.iterdir()}
    with pytest.raises(run_partition.Refusal, match="partition result exceeds 8388608 bytes"):
        run_partition._publish(absent, b"X" * (run_partition.MAX_RESULT_BYTES + 1))
    assert not absent.exists()
    assert {path.name for path in tmp_path.iterdir()} == before

    def failed_link(*args):
        raise OSError("fixture publication failure")

    with monkeypatch.context() as broken:
        broken.setattr(run_partition.os, "link", failed_link)
        with pytest.raises(OSError, match="fixture publication failure"):
            run_partition._publish(absent, payload)
    assert not absent.exists()
    assert {path.name for path in tmp_path.iterdir()} == before
    with pytest.raises(aggregate.AggregateFailure, match="cannot read partition result"):
        aggregate._decode_result(absent)


def _run_non_success(
    tmp_path: Path, *, suite: dict[str, str], interrupted: bool,
    backstop_seconds: float = INTERRUPTED_BACKSTOP_SECONDS,
):
    ready = tmp_path / "ready"
    lab = _lab(
        tmp_path / "fixture",
        suite,
        workers=1,
        serial_nodeids=("test_generated_capacity.py::test_generated_capacity_result_scale_000000",),
    )
    run = CapacityRun(
        lab=lab,
        record_dir=tmp_path / "record",
        result_path=tmp_path / "result.json",
        backstop_seconds=backstop_seconds,
    )
    worker = {
        "job_id": f"{PARTITION_JOB}-0",
        "result": run.result_path,
    }
    if interrupted:
        process = _worker(
            lab,
            "run",
            0,
            run.record_dir,
            result=worker["result"],
            job_id=worker["job_id"],
            extra=[
                "--timeout-seconds",
                str(backstop_seconds),
                "--ready-file",
                str(ready),
                "--arm-timeout-on",
                str(tmp_path / "interrupted-entered"),
                "--armed-timeout-seconds",
                "5",
            ],
        )
    else:
        process = _worker(lab, "run", 0, run.record_dir, result=worker["result"], job_id=worker["job_id"])
    return run, process


def _require_control_entered(run: CapacityRun, backstop_seconds: float) -> dict:
    entered = run.record_dir.parent / "interrupted-entered"
    assert entered.is_file(), (
        f"the control never entered before the {backstop_seconds:g} second backstop "
        "ended the run; the prefix outlasted it")
    return json.loads(entered.read_bytes())


def _assert_interrupted_entry(run: CapacityRun):
    nodeid = "test_generated_capacity.py::test_interrupted_control"
    result = json.loads(run.result_path.read_bytes())
    assignment = run.lab.plan["partitions"][0]["nodeids"]
    assert assignment[-1] == nodeid
    assert result["collection"] == {"nodeids": assignment, "complete": True}
    rows = [json.loads(line) for line in (run.record_dir / "events.jsonl").read_text().splitlines()]
    assert rows[0]["event"] == "collection" and rows[0]["nodeids"] == assignment
    phases = [row for row in rows if row["event"] == "phase"]
    entered = _require_control_entered(run, run.backstop_seconds)
    # This snapshot was taken by the hanging control before arming. It must
    # match the retained durable setup event, with every prefix phase present.
    assert entered == {"setup": phases[-1], "phase_rows": 3 * (len(assignment) - 1) + 1}
    assert len(phases) == entered["phase_rows"]
    assert phases[-1]["nodeid"] == nodeid and phases[-1]["phase"] == "setup"
    assert result["outcomes"][nodeid] == {
        "setup": {"outcome": "passed", "duration_ms": phases[-1]["duration_ms"]}
    }


def test_interruption_waits_for_control_after_slow_prefix(tmp_path: Path):
    """A prefix longer than the armed timeout must finish before arming."""
    interrupted, process = _run_non_success(
        tmp_path,
        suite=_interrupted_suite(count=3, slow_prefix_seconds=6),
        interrupted=True,
    )
    assert process.returncode == 124, process.stderr
    result = json.loads(interrupted.result_path.read_bytes())
    nodeid = "test_generated_capacity.py::test_interrupted_control"
    assert nodeid in result["collection"]["nodeids"]
    assert result["outcomes"][nodeid]["setup"]["outcome"] == "passed"
    assert result["outcomes"]["test_generated_capacity.py::test_generated_capacity_result_scale_000001"][
        "call"
    ]["duration_ms"] >= 6_000
    _assert_interrupted_entry(interrupted)
    assert result["terminal"]["state"] == "incomplete"
    assert result["process"] == {
        "status": "timeout", "exit_code": None, "observed_exit_code": 124, "observed": True
    }
    assert "seal" not in _packet(interrupted.record_dir)
    assert result["evidence"]["packet"]["seal_kind"] is None
    assert result["evidence"]["events"]["sha256"] == _sha256_file(interrupted.record_dir / "events.jsonl")
    assert result["evidence"]["packet"]["sha256"] == _sha256_file(interrupted.record_dir / "packet.json")
    consumer_lab = interrupted.aggregate_lab(output=tmp_path / "aggregate.json")
    refused = _aggregate(consumer_lab, _manifest(consumer_lab))
    assert refused["status"] == "FAIL"
    assert "raw evidence is not complete" in " ".join(refused["errors"])


def test_large_failed_and_interrupted_results_stay_fail_closed(tmp_path: Path):
    failed, failed_process = _run_non_success(
        tmp_path / "failed", suite=_failure_suite(), interrupted=False
    )
    assert failed_process.returncode == 1, failed_process.stderr
    failed_result = json.loads(failed.result_path.read_text(encoding="utf-8"))
    assert failed.result_path.stat().st_size > OLD_RESULT_LIMIT
    assert failed_result["terminal"]["state"] == "failed"
    assert failed_result["process"]["status"] == "completed"
    assert failed_result["process"]["exit_code"] == 1
    assert failed_result["process"]["observed_exit_code"] == 1
    assert "seal" not in failed_result
    assert failed_result["evidence"]["packet"]["seal_kind"] is None
    assert failed_result["evidence"]["events"]["sha256"] == _sha256_file(
        failed.record_dir / "events.jsonl"
    )
    assert failed_result["evidence"]["packet"]["sha256"] == _sha256_file(
        failed.record_dir / "packet.json"
    )
    assert "seal" not in _packet(failed.record_dir)
    failed_call = failed_result["outcomes"]["test_generated_capacity.py::test_failure_control"]["call"]
    assert failed_call["outcome"] == "failed"
    assert isinstance(failed_call["duration_ms"], (int, float))
    failed_lab = failed.aggregate_lab(output=tmp_path / "failed" / "aggregate.json")
    failed_aggregate = _aggregate(failed_lab, _manifest(failed_lab))
    assert failed_aggregate["status"] == "FAIL", failed_aggregate["errors"]
    assert "raw evidence is not complete" in " ".join(failed_aggregate["errors"])

    interrupted, interrupted_process = _run_non_success(
        tmp_path / "interrupted",
        suite=_interrupted_suite(),
        interrupted=True,
    )
    assert interrupted_process.returncode == 124, interrupted_process.stderr
    interrupted_result = json.loads(interrupted.result_path.read_text(encoding="utf-8"))
    assert interrupted.result_path.stat().st_size > OLD_RESULT_LIMIT
    assert interrupted_result["terminal"]["state"] == "incomplete"
    assert interrupted_result["process"]["status"] == "timeout"
    assert interrupted_result["process"]["exit_code"] is None
    assert interrupted_result["process"]["observed_exit_code"] == 124
    assert "seal" not in interrupted_result
    assert interrupted_result["evidence"]["packet"]["seal_kind"] is None
    assert interrupted_result["evidence"]["events"]["sha256"] == _sha256_file(
        interrupted.record_dir / "events.jsonl"
    )
    assert interrupted_result["evidence"]["packet"]["sha256"] == _sha256_file(
        interrupted.record_dir / "packet.json"
    )
    assert "seal" not in _packet(interrupted.record_dir)
    _require_control_entered(interrupted, interrupted.backstop_seconds)
    interrupted_setup = interrupted_result["outcomes"][
        "test_generated_capacity.py::test_interrupted_control"
    ]["setup"]
    assert interrupted_setup["outcome"] == "passed"
    _assert_interrupted_entry(interrupted)
    interrupted_lab = interrupted.aggregate_lab(output=tmp_path / "interrupted" / "aggregate.json")
    interrupted_aggregate = _aggregate(interrupted_lab, _manifest(interrupted_lab))
    assert interrupted_aggregate["status"] == "FAIL", interrupted_aggregate["errors"]
    assert "raw evidence is not complete" in " ".join(interrupted_aggregate["errors"])


def test_a_backstop_that_ends_the_run_before_the_control_says_so(tmp_path: Path):
    """A run the backstop ends fails naming the backstop, not with a KeyError."""
    interrupted, process = _run_non_success(
        tmp_path,
        suite=_interrupted_suite(count=3, slow_prefix_seconds=3),
        interrupted=True,
        backstop_seconds=1,
    )
    assert process.returncode == 124, process.stderr
    with pytest.raises(AssertionError, match="never entered before the 1 second backstop"):
        _require_control_entered(interrupted, interrupted.backstop_seconds)
