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
from pathlib import Path

from scripts.ci_evidence import aggregate, partition, run_partition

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
    _lab,
    _recorder,
    _worker,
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
