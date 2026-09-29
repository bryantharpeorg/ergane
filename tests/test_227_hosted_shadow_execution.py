"""US1 controls: real rendered shadow commands preserve runner identity."""

from __future__ import annotations

import dataclasses
import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.test_220_shadow_workflow import _shadow_policy
from tests.test_220_aggregate_evidence import (
    _aggregate,
    _manifest,
    _run_partitions,
    _sync_result_digest,
)
from tests.test_220_partition_execution import (
    EVENT_SHA,
    HANG_SUITE,
    RUN_ID,
    RUNNER,
    SOURCE_HEAD,
    WORKFLOW,
    _lab,
    _reseal,
    _worker,
    REPOSITORY,
    _worker_command,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "test.yml"
ERGANE_PATH = REPO_ROOT / "ergane.yaml"
MANIFEST_SCHEMA_V2 = "ergane.ci-evidence.aggregate-manifest/2"
PROVIDER_SCHEMA = "ergane.ci-evidence.provider-jobs/1"
SUITE = {
    "test_one.py": "import time\n\n\ndef test_one():\n    time.sleep(0.003)\n",
    "test_two.py": "import time\n\n\ndef test_two():\n    time.sleep(0.001)\n",
    "test_three.py": "import time\n\n\ndef test_three():\n    time.sleep(0.002)\n",
    "test_four.py": "import time\n\n\ndef test_four():\n    time.sleep(0.004)\n",
}


def _workflow() -> dict[str, Any]:
    parsed = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))
    assert isinstance(parsed, dict), parsed
    return parsed


def _step_run(workflow: dict[str, Any], job: str, step_id: str) -> str:
    steps = workflow["jobs"][job]["steps"]
    selected = [step for step in steps if step.get("id") == step_id and "run" in step]
    assert len(selected) == 1, (job, step_id, selected)
    assert isinstance(selected[0]["run"], str)
    return selected[0]["run"]


def _render(command: str, values: dict[str, str]) -> str:
    rendered = command
    marker = "${{ "
    while marker in rendered:
        start = rendered.index(marker)
        end = rendered.index(" }}", start)
        expression = rendered[start + 4 : end]
        if expression in values:
            value = values[expression]
        elif "${{ " + expression + " }}" in values:
            value = values["${{ " + expression + " }}"]
        else:
            raise KeyError(expression)
        rendered = rendered[:start] + value + rendered[end + 3 :]
    return rendered


def _workflow_environment() -> dict[str, str]:
    values = {
        "repo": "ergane/space & metachars",
        "run_id": "808",
        "attempt": "1",
    }
    return values


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(root: Path, *arguments: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(root), *arguments], capture_output=True, text=True, timeout=120
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


def _uv_launcher(directory: Path) -> None:
    launcher = directory / "uv"
    launcher.write_text(
        "#!/usr/bin/env bash\n"
        "if [ \"$1\" = run ]; then\n"
        "  shift\n"
        "fi\n"
        "if [ \"$1\" = python ]; then\n"
        "  shift\n"
        "fi\n"
        "exec \"$US1_PYTHON\" \"$@\"\n"
    )
    launcher.chmod(0o755)
    gh = directory / "gh"
    gh.write_text(
        "#!/usr/bin/env bash\n"
        "if [[ \"$*\" != *--paginate* || \"$*\" != *--slurp* ]]; then\n"
        "  echo 'gh fixture requires complete pagination' >&2\n"
        "  exit 64\n"
        "fi\n"
        "cat \"$US1_JOB_PAGES\"\n"
    )
    gh.chmod(0o755)


def _provider(jobs: list[dict[str, Any]], checkout_sha: str) -> dict[str, Any]:
    values = {
        "repository": "ergane/space & metachars",
        "run_id": "808",
        "attempt": "1",
    }
    return {
        "schema": PROVIDER_SCHEMA,
        "repository": values["repository"],
        "checkout_sha": checkout_sha,
        "workflow": "test",
        "run_id": values["run_id"],
        "attempt": values["attempt"],
        "jobs": jobs,
    }


def _provider_job(name: str, internal_id: str, runner: str) -> dict[str, Any]:
    return {
        "job_id": internal_id,
        "name": name,
        "conclusion": "success",
        "runner": runner,
    }


def _provider_partition_jobs(count: int, runner: str) -> list[dict[str, Any]]:
    return [
        _provider_job(f"partition-{index}", str(1010 + index), runner)
        for index in range(count)
    ]


def _write_raw_page(path: Path, jobs: list[dict[str, Any]], checkout_sha: str) -> None:
    page = {
        "total_count": len(jobs),
        "jobs": [
            {
                "id": int(job["job_id"]),
                "name": job["name"],
                "conclusion": job["conclusion"],
                "runner_name": job["runner"],
                "head_sha": checkout_sha,
                "workflow_name": "test",
                "run_id": 808,
                "run_attempt": 1,
            }
            for job in jobs
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([page], sort_keys=True) + "\n", encoding="utf-8")


def _make_repo(root: Path) -> tuple[Path, str]:
    files = {key: value for key, value in SUITE.items()}
    root.mkdir(parents=True)
    for name, text in files.items():
        (root / name).write_text(text, encoding="utf-8")
    (root / "uv.lock").write_text("version: 1\n", encoding="utf-8")
    shutil.copytree(REPO_ROOT / "scripts", root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "-c", "user.email=us1@factory.invalid", "-c", "user.name=us1", "commit", "-q", "-m", "fixture")
    return root, _git(root, "rev-parse", "HEAD")


def _execute(command: str, *, workspace: Path, environment: dict[str, str], timeout: int = 60) -> subprocess.CompletedProcess[str]:
    rendered = _render(
        command,
        {
            "${{ steps.checkout.outputs.commit }}": environment["SHADOW_CHECKOUT_SHA"],
            "${{ github.repository }}": environment["SHADOW_REPOSITORY"],
            "${{ github.workspace }}": str(workspace),
            "${{ github.run_id }}": environment["SHADOW_RUN_ID"],
            "${{ github.run_attempt }}": environment["SHADOW_RUN_ATTEMPT"],
        },
    )
    rendered = _render(
        rendered,
        {
            "${{ github.event.pull_request.head.sha || github.event.merge_group.head_sha || github.event.after }}": environment["SHADOW_SOURCE_HEAD"],
        },
    )
    rendered = _render(
        rendered,
        {
            "${{ runner.name || runner.os }}": environment["SHADOW_RUNNER"],
        },
    )
    if "${{ matrix.partition }}" in rendered:
        rendered = _render(rendered, {"${{ matrix.partition }}": environment["SHADOW_PARTITION"]})
    launch = subprocess.run(
        ["bash", "-ec", rendered],
        cwd=workspace,
        env=environment,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return launch


def _runner(index: int) -> str:
    return f"Runner '{index}' & $(dangerous) ; dangerous"


def test_actual_rendered_commands_complete_serial_partition_flow(tmp_path: Path) -> None:
    """T001: the YAML-sourced boundaries are executable and identity-safe."""
    workflow = _workflow()
    workspace = tmp_path / "$'workspace & $(evil)'"
    repo, checkout_sha = _make_repo(workspace)
    _uv_launcher(tmp_path)
    values = {
        "SHADOW_REPOSITORY": "ergane/space & metachars",
        "SHADOW_SOURCE_HEAD": SOURCE_HEAD,
        "SHADOW_EVENT_SHA": EVENT_SHA,
        "SHADOW_RUN_ID": "808",
        "SHADOW_RUN_ATTEMPT": "1",
        "SHADOW_CHECKOUT_SHA": checkout_sha,
        "US1_PYTHON": sys.executable,
    }
    environment = dict(os.environ)
    environment.update(values)
    environment.update({"PATH": f"{tmp_path}:{os.environ['PATH']}", "PYTHONPATH": str(REPO_ROOT)})

    serial_environment = {
        **environment,
        "SHADOW_JOB_ID": "serial-control",
        "SHADOW_RUNNER": _runner("serial"),
        "SHADOW_SERIAL_TIMEOUT_SECONDS": "60",
    }
    serial = _execute(
        _step_run(workflow, "serial-control", "record"), workspace=repo, environment=serial_environment
    )
    assert serial.returncode == 0, (serial.stdout, serial.stderr)
    packet = json.loads((repo / "shadow/serial-control/packet.json").read_text(encoding="utf-8"))
    assert packet["identity"]["runner"] == _runner("serial")
    assert packet["terminal"]["state"] == "complete"
    assert packet["identity"]["run_inputs"] == {"mode": "serial-control", "pytest_args": ["-q"]}

    collection_environment = {
        **environment,
        "SHADOW_JOB_ID": "collect",
        "SHADOW_RUNNER": _runner("collect"),
    }
    collect = _execute(
        _step_run(workflow, "collect", "timings"), workspace=repo, environment=collection_environment
    )
    assert collect.returncode == 0, (collect.stdout, collect.stderr)
    plan_run = _execute(
        _step_run(workflow, "collect", "plan"), workspace=repo, environment=collection_environment
    )
    assert plan_run.returncode == 0, (plan_run.stdout, plan_run.stderr)
    assert (repo / "shadow/collect/plan.json").is_file()

    plan = json.loads((repo / "shadow/collect/plan.json").read_text(encoding="utf-8"))
    assert len(plan["partitions"]) == 4
    assert all(member["nodeids"] for member in plan["partitions"])
    runner_by_partition: dict[int, str] = {}
    provider_jobs = [
        _provider_job("shadow-serial-control", "94001", _runner("serial")),
        _provider_job("shadow-collect", "94002", _runner("collect")),
    ]
    for index in range(4):
        partition_environment = {
            **environment,
            "SHADOW_PARTITION": str(index),
            "SHADOW_JOB_ID": f"partition-{index}",
            "SHADOW_RUNNER": _runner(index),
            "SHADOW_PARTITION_TIMEOUT_SECONDS": "60",
        }
        runner_by_partition[index] = _runner(index)
        worker = _execute(
            _step_run(workflow, "partition", "worker"), workspace=repo, environment=partition_environment
        )
        assert worker.returncode == 0, worker.stderr
        provider_jobs.append(_provider_job(f"partition-{index}", str(94100 + index), _runner(index)))
    for index in range(4):
        staged = repo / "shadow" / "artifacts" / f"ergane-220-partition-808-1-{index}"
        shutil.copytree(repo / f"shadow/partition-{index}", staged, dirs_exist_ok=True)
    signatures = {}
    for index in range(4):
        events = [json.loads(line) for line in (repo / f"shadow/partition-{index}/events.jsonl").read_text().splitlines()]
        signatures[index] = {
            row["nodeid"]: [row["phase"], row["outcome"]] for row in events if row["event"] == "phase"
        }
    serial_events = [json.loads(line) for line in (repo / "shadow/serial-control/events.jsonl").read_text().splitlines()]
    serial_signature = {
        row["nodeid"]: [row["phase"], row["outcome"]] for row in serial_events if row["event"] == "phase"
    }
    projected = {}
    for signature in signatures.values():
        projected.update(signature)
    assert projected == serial_signature

    provider = _provider(provider_jobs, checkout_sha)
    _write_raw_page(repo / "shadow/provider/frozen-jobs.json", provider_jobs, checkout_sha)
    metadata_environment = {
        **environment,
        "SHADOW_JOB_ID": "shadow-result",
        "SHADOW_RUNNER": _runner("aggregate"),
    }
    metadata_env = dict(metadata_environment)
    metadata_env["US1_JOB_PAGES"] = str(repo / "shadow/provider/frozen-jobs.json")
    metadata_env["GH_TOKEN"] = "job-token"
    metadata = _execute(
        _step_run(workflow, "shadow-result", "metadata"), workspace=repo, environment=metadata_env
    )
    assert metadata.returncode == 0, (metadata.stdout, metadata.stderr)
    metadata = _execute(
        _step_run(workflow, "shadow-result", "aggregate"), workspace=repo, environment=metadata_environment
    )
    assert metadata.returncode == 0, (metadata.stdout, metadata.stderr)
    aggregate_value = json.loads((repo / "shadow/aggregate/aggregate.json").read_text(encoding="utf-8"))
    assert aggregate_value["status"] == "PASS"
    assert aggregate_value["identity"]["runner"] == _runner("aggregate")


def test_provider_expectations_refuse_mutually_forged_worker_evidence(tmp_path: Path) -> None:
    """T002: both claimant artifacts cannot replace provider job identity."""
    lab = _run_partitions(tmp_path)
    records = lab.records
    results = lab.results
    for index in range(2):
        record = tmp_path / "provider" / f"record-{index}"
        result_path = tmp_path / "provider" / f"result-{index}.json"
        proc = _worker(
            lab.lab,
            "run",
            index,
            record,
            result=result_path,
            job_id=f"partition-{index}",
            extra=["--runner", _runner(index)],
        )
        assert proc.returncode == 0, proc.stderr
        records = {**records, index: record}
        results = {**results, index: result_path}
    lab = dataclasses.replace(lab, records=records, results=results)
    manifest_value = _manifest(lab)
    jobs = [
        _provider_job("shadow-serial-control", "1001", _runner("serial")),
        _provider_job("shadow-collect", "1002", _runner("collect")),
    ]
    for index in range(2):
        jobs.append(_provider_job(f"partition-{index}", str(1010 + index), _runner(index)))
        manifest_value["partitions"][index]["expected_runner"] = _runner(index)
        manifest_value["partitions"][index]["job_name"] = f"partition-{index}"
    provider = _provider(jobs, lab.lab.checkout_sha)
    provider["repository"] = REPOSITORY
    provider["workflow"] = WORKFLOW
    provider["run_id"] = RUN_ID
    manifest_value["schema"] = MANIFEST_SCHEMA_V2
    manifest_value["provider_jobs"] = provider
    manifest_value["serial_job"]["job_name"] = "shadow-serial-control"
    manifest_value["collection_job"]["job_name"] = "shadow-collect"
    result = _aggregate(lab, manifest_value)
    assert result["status"] == "PASS"

    forged = deepcopy(lab)
    target = 0
    forged_runner = "forged runner & $(dangerous)"
    forged_job_id = "forged-job-id"
    record = forged.records[target]
    result_path = forged.results[target]
    packet_path = record / "packet.json"
    packet = json.loads(packet_path.read_text(encoding="utf-8"))
    packet["identity"]["runner"] = forged_runner
    packet["identity"]["job_id"] = forged_job_id
    packet.pop("seal")
    body = json.dumps(packet, sort_keys=True, indent=2) + "\n"
    packet["seal"] = {
        "kind": "complete",
        "packet_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
    }
    packet_path.write_text(json.dumps(packet, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    value = json.loads(result_path.read_text(encoding="utf-8"))
    value["identity"]["runner"] = forged_runner
    value["identity"]["job_id"] = forged_job_id
    value["evidence"]["packet"]["sha256"] = _sha256(packet_path)
    result_path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    refused = _aggregate(forged, manifest_value)
    assert refused["status"] == "FAIL"
    errors = " ".join(refused["errors"])
    assert "attribution" in errors or "identity" in errors


@pytest.mark.parametrize(
    ("kind", "edit"),
    [
        ("missing", lambda document: document["jobs"].pop(2)),
        ("duplicate", lambda document: document["jobs"].append(document["jobs"][2])),
        ("stale-checkout", lambda document: document.update({"checkout_sha": "d" * 40})),
        ("wrong-run", lambda document: document.update({"run_id": "807"})),
        ("wrong-attempt", lambda document: document.update({"attempt": "2"})),
        ("unsuccessful", lambda document: document["jobs"][2].update({"conclusion": "failed"})),
        ("unavailable", lambda document: document["jobs"][2].update({"conclusion": None})),
        ("wrong-job", lambda document: document["jobs"][2].update({"name": "partition-9"})),
        ("wrong-runner", lambda document: document["jobs"][2].update({"runner": "not-the-provider-runner"})),
    ],
)
def test_provider_metadata_refuses_incomplete_current_attempt_facts(
    tmp_path: Path, kind: str, edit
) -> None:
    """T002: provider pages are complete, current, distinct evidence, not claimant bytes."""
    lab = _run_partitions(tmp_path)
    manifest_value = _manifest(lab)
    jobs = [
        _provider_job("shadow-serial-control", "1001", RUNNER),
        _provider_job("shadow-collect", "1002", RUNNER),
        *_provider_partition_jobs(2, RUNNER),
    ]
    for index in range(2):
        manifest_value["partitions"][index]["expected_runner"] = RUNNER
        manifest_value["partitions"][index]["job_name"] = f"partition-{index}"
    value = _provider(jobs, lab.lab.checkout_sha)
    value["repository"] = REPOSITORY
    value["workflow"] = WORKFLOW
    value["run_id"] = RUN_ID
    edit(value)
    manifest_value["schema"] = MANIFEST_SCHEMA_V2
    manifest_value["provider_jobs"] = value
    manifest_value["serial_job"]["job_name"] = "shadow-serial-control"
    manifest_value["collection_job"]["job_name"] = "shadow-collect"
    refused = _aggregate(lab, manifest_value)
    assert refused["status"] == "FAIL", (kind, refused.get("errors"))
    errors = " ".join(refused["errors"])
    assert {
        "missing": "one distinct job for every expected worker",
        "duplicate": "duplicated",
        "stale-checkout": "mismatch: checkout_sha",
        "wrong-run": "mismatch: run_id",
        "wrong-attempt": "mismatch: attempt",
        "unsuccessful": "conclusion",
        "unavailable": "conclusion",
        "wrong-job": "lacks expected job",
        "wrong-runner": "provider runner does not equal",
    }[kind] in errors


def test_declared_deadlines_preserve_boundaries_and_time_out_failing(tmp_path: Path) -> None:
    """T003: hosted and local deadlines remain distinct and timeout is failure."""
    workflow = _workflow()
    assert workflow["jobs"]["serial-control"]["timeout-minutes"] == 60
    assert workflow["jobs"]["partition"]["timeout-minutes"] == 60
    serial_run = _step_run(workflow, "serial-control", "record")
    worker_run = _step_run(workflow, "partition", "worker")
    assert "SHADOW_SERIAL_TIMEOUT_SECONDS" in serial_run
    assert "SHADOW_PARTITION_TIMEOUT_SECONDS" in worker_run
    assert workflow["jobs"]["serial-control"]["env"]["SHADOW_SERIAL_TIMEOUT_SECONDS"] == "3300"
    assert workflow["jobs"]["partition"]["env"]["SHADOW_PARTITION_TIMEOUT_SECONDS"] == "1800"
    assert "test: 1800" in ERGANE_PATH.read_text(encoding="utf-8")
    assert "timeout-seconds 1800 --" not in serial_run

    lab = _lab(tmp_path / "timeout", HANG_SUITE, workers=1, serial_nodeids=("test_suite.py::test_ready",))
    record = tmp_path / "timeout-record"
    command = _worker_command(
        lab,
        "run",
        0,
        record,
        result=tmp_path / "timeout-result.json",
        extra=["--timeout-seconds", "2"],
    )
    proc = subprocess.run(command, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 124, proc.stderr
    result = json.loads((tmp_path / "timeout-result.json").read_text(encoding="utf-8"))
    assert result["process"]["status"] == "timeout"
    assert result["terminal"]["state"] == "incomplete"
    assert "seal" not in result


def test_hosted_serial_threshold_refuses_restored_short_cutoff(tmp_path: Path) -> None:
    """T003: only explicit 3300-second child headroom survives policy editing."""
    workflow = _workflow()
    restored = deepcopy(workflow)
    restored["jobs"]["serial-control"]["env"]["SHADOW_SERIAL_TIMEOUT_SECONDS"] = "1800"
    with pytest.raises(AssertionError):
        _shadow_policy(restored)
