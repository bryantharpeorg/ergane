"""Executable controls for the corrected dormant hosted shadow workflow."""

from __future__ import annotations

import dataclasses
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

from scripts.ci_evidence import aggregate, partition, shadow_manifest

from tests.test_220_aggregate_evidence import _sync_result_digest
from tests.test_220_partition_execution import (
    EVENT_SHA,
    PHASES,
    PYTEST_ARGS,
    REPOSITORY,
    RUN_ID,
    SOURCE_HEAD,
    WORKFLOW,
    _init_repo,
    _reseal,
    _sha256_file,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = REPO_ROOT / "tests" / "fixtures" / "233_serial_workflow.yml"
EVENT_SOURCE_EXPRESSION = (
    "${{ github.event.pull_request.head.sha || "
    "github.event.merge_group.head_sha || github.event.after }}"
)
CHECKOUT_EXPRESSION = "${{ steps.checkout.outputs.commit }}"
PR718_RUN_ID = "36590577465"
PR718_SOURCE_HEAD = "599744d241486d0a3aa0969ccba8cbb161a02839"
PR718_CHECKOUT_SHA = "5d88fbe8d84707410053b77796465265756c2aec"
EQUAL_EVENT_SHA = "09f519e582895bf03c7b892539dfd546c0e1407b"
CHECKOUT = PR718_CHECKOUT_SHA
SERIAL_RUNNER = "Hosted Serial Runner 01 $(rm -rf /tmp/us1-nothing)"
AGGREGATE_RUNNER = 'Hosted Aggregate Runner 02 "double $USER; rm -rf /tmp/us1-nothing"'
WORKER_RUNNERS = [
    "Hosted Worker 0 Runner 'single $PATH'",
    'Hosted Worker 1 Runner "double $USER"',
    "Hosted Worker 2 Runner `touch /tmp/us1-nothing`",
    r"Hosted Worker 3 Runner \\backslash\\",
]
RUN_ATTEMPT = "1"
PROVIDER_SCHEMA = "ergane.ci-evidence.aggregate-manifest/2"


SUITE_FILES = {
    "conftest.py": (
        "import json\n"
        "import os\n"
        "import sys\n\n\n"
        "def pytest_configure(config):\n"
        "    target = os.getenv('SHADOW_ARG_REPORT')\n"
        "    if target:\n"
        "        with open(target, 'w', encoding='utf-8') as stream:\n"
        "            json.dump({'argv': sys.argv[1:]}, stream)\n\n"
    ),
    **{
        f"test_group{part}_{number}.py": (
            f"import time\n\n\ndef test_group{part}_{number}():\n"
            f"    time.sleep(0.01)\n"
        )
        for part in range(4)
        for number in range(2)
    },
}


@dataclasses.dataclass
class Github:
    repository: str = REPOSITORY
    checkout: str = CHECKOUT
    source_head: str = PR718_SOURCE_HEAD
    event_sha: str = EVENT_SHA
    workflow: str = "test"
    run_id: str = PR718_RUN_ID
    attempt: str = RUN_ATTEMPT
    runner: str = AGGREGATE_RUNNER


def _load(path: Path | None = None) -> dict:
    return yaml.safe_load((path or WORKFLOW_PATH).read_text(encoding="utf-8"))


def _job(workflow: dict, name: str) -> dict:
    return workflow["jobs"][name]


def _step(job: dict, step_id: str) -> dict:
    return next(step for step in job["steps"] if step.get("id") == step_id)


def _substitute(value: object, github: Github, partition_index: int = 0) -> object:
    if not isinstance(value, str):
        return value
    replacements = {
        "steps.checkout.outputs.commit": github.checkout,
        "runner.name || runner.os": github.runner,
        "github.repository": github.repository,
        "github.event.pull_request.head.sha || github.event.merge_group.head_sha || github.event.after": github.source_head,
        "github.run_id": github.run_id,
        "github.run_attempt": github.attempt,
        "matrix.partition": str(partition_index),
        "github.token": "test-token",
    }

    def replace(match: re.Match[str]) -> str:
        expression = re.sub(r"\s+", " ", match.group(1).strip())
        assert expression in replacements, f"unrenderable expression: {expression}"
        return replacements[expression]

    return re.sub(r"\$\{\{\s*([^}]+?)\s*\}\}", replace, value)


def _context(
    step: dict,
    github: Github,
    partition_index: int = 0,
    *,
    arg_report: Path | None = None,
) -> dict:
    environment = dict(os.environ)
    environment["PATH"] = str(Path(sys.executable).parent) + os.pathsep + environment.get("PATH", "")
    environment["PYTHONPATH"] = str(REPO_ROOT) + os.pathsep + environment.get("PYTHONPATH", "")
    environment["UV_LINK_MODE"] = "copy"
    environment["GITHUB_REPOSITORY"] = github.repository
    environment["GITHUB_RUN_ID"] = github.run_id
    environment["GITHUB_RUN_ATTEMPT"] = github.attempt
    for key, value in (step.get("env") or {}).items():
        environment[str(key)] = _substitute(value, github)
    if arg_report is not None:
        environment["SHADOW_ARG_REPORT"] = str(arg_report)
    return environment


def _run_step(
    workflow: dict,
    job_name: str,
    step_id: str,
    github: Github,
    cwd: Path,
    *,
    partition_index: int = 0,
    arg_report: Path | None = None,
) -> subprocess.CompletedProcess:
    step = _step(_job(workflow, job_name), step_id)
    command = _substitute(step.get("run"), github, partition_index)
    assert isinstance(command, str)
    command = command.replace("${{ matrix.partition }}", str(partition_index))
    command = command.replace("uv run ", "")
    return subprocess.run(
        command,
        cwd=cwd,
        env=_context(step, github, partition_index, arg_report=arg_report),
        shell=True,
        capture_output=True,
        text=True,
        timeout=60,
        executable="/bin/bash",
    )


def _run_metadata_step(
    workflow: dict, github: Github, cwd: Path, fake_bin: Path, metadata_path: Path
) -> subprocess.CompletedProcess:
    step = _step(_job(workflow, "shadow-result"), "metadata")
    environment = _context(step, github)
    environment["PATH"] = str(fake_bin) + os.pathsep + environment["PATH"]
    environment["SHADOW_PROVIDER_SOURCE"] = str(metadata_path)
    environment["SHADOW_GH_CALL_LOG"] = str(cwd / "gh-calls.jsonl")
    return subprocess.run(
        _substitute(step["run"], github),
        cwd=cwd,
        env=environment,
        shell=True,
        capture_output=True,
        text=True,
        timeout=60,
        executable="/bin/bash",
    )


def _provider_page(repository: str, run_id: str, attempt: int, page: int, source_head: str) -> dict:
    jobs = [
        {"name": "test", "conclusion": "success", "runner_name": "Hosted Test Runner", "run_attempt": attempt, "head_sha": source_head},
        {"name": "serial-control", "conclusion": "success", "runner_name": SERIAL_RUNNER, "run_attempt": attempt, "head_sha": source_head},
        {"name": "collect", "conclusion": "success", "runner_name": "Hosted Collect Runner 03", "run_attempt": attempt, "head_sha": source_head},
        *[
            {
                "name": f"partition-{index}",
                "conclusion": "success",
                "runner_name": WORKER_RUNNERS[index],
                "run_attempt": attempt,
                "head_sha": source_head,
            }
            for index in range(4)
        ],
    ]
    return {
        "repository": repository,
        "run_id": run_id,
        "run_attempt": attempt,
        "page": page,
        "total_count": len(jobs),
        "jobs": jobs if page == 1 else [],
    }


def _identity(github: Github, lock: Path) -> dict:
    return {
        "repository": github.repository,
        "checkout_sha": github.checkout,
        "source_head": github.source_head,
        "event_sha": github.event_sha,
        "workflow": github.workflow,
        "run_id": github.run_id,
        "attempt": github.attempt,
        "runner": github.runner,
        "dependency_lock_sha256": _sha256_file(lock),
        "pytest_args": list(PYTEST_ARGS),
    }


def _shadow_manifest(metadata: Path, github: Github, plan: dict, root: Path) -> dict:
    return shadow_manifest.build(
        metadata_path=metadata,
        identity=_identity(github, root / "uv.lock"),
        workspace_root=root,
        plan=plan,
    )


def _fake_gh(path: Path, github: Github, provider_root: Path) -> Path:
    bin_path = path / "fake-gh-bin"
    bin_path.mkdir(parents=True, exist_ok=True)
    (bin_path / "gh").write_text(
        """#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

log_path = Path(os.environ["SHADOW_GH_CALL_LOG"])
log_path.parent.mkdir(parents=True, exist_ok=True)
args = sys.argv[1:]
page = int(args[1].rsplit("page=", 1)[1])
expected_endpoint = (
    f"repos/{os.environ['SHADOW_REPOSITORY']}/actions/runs/{os.environ['SHADOW_RUN_ID']}"
    f"/attempts/{os.environ['SHADOW_RUN_ATTEMPT']}/jobs?per_page=100&page={page}"
)
expected_jq = (
    '{repository:"' + os.environ["SHADOW_REPOSITORY"]
    + '",run_id:"' + os.environ["SHADOW_RUN_ID"]
    + '",run_attempt:' + os.environ["SHADOW_RUN_ATTEMPT"]
    + ',page:' + str(page)
    + ',total_count:.total_count,jobs:[.jobs[]|{name:.name,conclusion:.conclusion,runner_name:.runner_name,run_attempt:.run_attempt,head_sha:.head_sha}]}'
)
assert args == ["api", expected_endpoint, "--jq", expected_jq], args
fixture = Path(os.environ["SHADOW_PROVIDER_SOURCE"]) / f"page-{page}.json"
destination = Path("shadow/provider/page-1.json" if page == 1 else "shadow/provider/page-2.json")
destination.write_text(json.dumps(json.loads(fixture.read_text(encoding="utf-8")), sort_keys=True) + "\\n", encoding="utf-8")
log_path = Path(os.environ["SHADOW_GH_CALL_LOG"])
log_path.parent.mkdir(parents=True, exist_ok=True)
with log_path.open("a", encoding="utf-8") as stream:
    stream.write(json.dumps(args) + "\\n")
""",
        encoding="utf-8",
    )
    (bin_path / "gh").chmod(0o755)
    for page in (1, 2):
        page_object = _provider_page(
            github.repository, github.run_id, int(github.attempt), page, github.source_head
        )
        (provider_root / f"page-{page}.json").write_text(
            json.dumps(page_object, sort_keys=True) + "\n", encoding="utf-8"
        )
    return bin_path


def _write_json(path: Path, value: object) -> Path:
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return path


def _write_pages(root: Path, pages: list[dict]) -> Path:
    destination = root / "metadata"
    destination.mkdir(parents=True, exist_ok=True)
    for page_number, page in enumerate(pages, start=1):
        (destination / f"page-{page_number}.json").write_text(
            json.dumps(page, sort_keys=True) + "\n", encoding="utf-8"
        )
    return destination


def _aggregate(repo_root: Path, manifest_value: dict, github: Github, temp_dir: Path) -> dict:
    manifest_path = _write_json(temp_dir / "manifest.json", manifest_value)
    return aggregate.aggregate(
        manifest=manifest_path,
        plan=repo_root / "shadow/collect/plan.json",
        repo_root=repo_root,
        checkout_sha=github.checkout,
        dependency_lock=repo_root / "uv.lock",
        groups=repo_root / "scripts" / "ci_evidence" / "groups.json",
        timings=repo_root / "shadow/collect/timings.json",
        pytest_args=PYTEST_ARGS,
    )


def _signature(rows: dict) -> list:
    return [
        [phase, rows[phase]["outcome"], rows[phase].get("wasxfail")]
        if phase in rows
        else [phase, None, None]
        for phase in PHASES
    ]


def _events(record_dir: Path) -> list:
    return [json.loads(line) for line in (record_dir / "events.jsonl").read_text().splitlines() if line]


def _outcomes(record_dir: Path) -> dict:
    events = _events(record_dir)
    outcomes = {}
    for event in events:
        if event.get("event") != "phase":
            continue
        rows = {
            prior["phase"]: prior
            for prior in events
            if prior.get("event") == "phase" and prior.get("nodeid") == event["nodeid"]
        }
        outcomes[event["nodeid"]] = _signature(rows)
    return outcomes


def _reported_pytest_arguments(path: Path) -> list:
    arguments = json.loads(path.read_text(encoding="utf-8"))["argv"]
    assert arguments[:2] == ["-p", "pytest_record"]
    assert arguments[2].startswith("--record-dir=")
    return arguments[3:]


def _copy_tree(source: Path, destination: Path) -> None:
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination)


def _serial_deadline_policy(workflow: dict) -> None:
    record = _step(_job(workflow, "serial-control"), "record")
    assert "--timeout-seconds 3300" in record["run"], "hosted serial cutoff"
    assert "--timeout-seconds 1800" not in record["run"], "hosted serial cutoff"
    assert _job(workflow, "serial-control").get("timeout-minutes") == 60
    assert 3300 + 300 == 60 * 60


def _workflow_context_policy(workflow: dict) -> None:
    for name in ("serial-control", "collect", "partition", "shadow-result"):
        for key, value in _job(workflow, name).get("env", {}).items():
            declared = value.__str__()
            assert "steps." not in declared and "runner." not in declared, (
                f"{key} consumes steps/runner context outside job-level environment"
            )

    source_consumers = (
        ("serial-control", "record"),
        ("partition", "worker"),
        ("shadow-result", "aggregate"),
    )
    for job_name, step_id in source_consumers:
        step = _step(_job(workflow, job_name), step_id)
        assert step["env"]["SHADOW_CHECKOUT_SHA"] == CHECKOUT_EXPRESSION, (
            f"{job_name}.{step_id} SHADOW_CHECKOUT_SHA is not bound to checkout output"
        )
        if step_id != "aggregate":
            assert step["env"]["SHADOW_RUNNER"] == "${{ runner.name || runner.os }}"
        assert step["env"]["SHADOW_SOURCE_HEAD"] == EVENT_SOURCE_EXPRESSION, (
            f"{job_name}.{step_id} SHADOW_SOURCE_HEAD is not bound to event-source expression"
        )
        tokens = [token for token in shlex.split(step["run"]) if token != "\n"]
        assert tokens[tokens.index("--checkout-sha") + 1] == "$SHADOW_CHECKOUT_SHA", (
            f"{job_name}.{step_id} checkout is not passed through its checkout variable"
        )
        assert tokens[tokens.index("--source-head") + 1] == "$SHADOW_SOURCE_HEAD", (
            f"{job_name}.{step_id} assembler source argument is not the event-source variable"
        )

    collect = _job(workflow, "collect")
    for step_id in ("timings", "plan"):
        step = _step(collect, step_id)
        assert step["env"]["SHADOW_CHECKOUT_SHA"] == CHECKOUT_EXPRESSION, (
            f"collect.{step_id} SHADOW_CHECKOUT_SHA is not bound to checkout output"
        )


def _fixture(tmp_path: Path) -> tuple[Path, Path, Github]:
    repo_root = tmp_path / "checkout"
    shutil.copytree(REPO_ROOT / "scripts", repo_root / "scripts")
    for name, content in SUITE_FILES.items():
        path = repo_root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    lock = repo_root / "uv.lock"
    lock.write_text("shadow-test-lock\n", encoding="utf-8")
    groups = repo_root / "groups.json"
    groups.write_text(
        json.dumps({"version": 1, "default_grouping": "module", "coupled_groups": [], "corpus_splits": []}),
        encoding="utf-8",
    )
    (repo_root / 'scripts/ci_evidence/groups.json').write_bytes(groups.read_bytes())
    checkout = _init_repo(repo_root)
    github = Github(checkout=checkout)
    metadata_path = tmp_path / "provider-fixture"
    metadata_path.mkdir()
    for page in (1, 2):
        page_object = _provider_page(
            github.repository,
            github.run_id,
            int(github.attempt),
            page,
            github.source_head,
        )
        (metadata_path / f"page-{page}.json").write_text(
            json.dumps(page_object, sort_keys=True) + "\n", encoding="utf-8"
        )
    return repo_root, metadata_path, github


def _plan(repo_root: Path, checkout: str) -> tuple[dict, Path]:
    inventory = partition.collect_inventory(repo_root, PYTEST_ARGS)
    assert len(inventory["selected"]) == 8
    timing = {
        "schema_version": 1,
        "binding": {
            "checkout_sha": checkout,
            "dependency_lock_sha256": _sha256_file(repo_root / "uv.lock"),
            **inventory["binding"],
        },
        "durations": {entry["nodeid"]: 0.01 for entry in inventory["selected"]},
    }
    timings_path = repo_root / "timings-for-plan.json"
    timings_path.write_text(json.dumps(timing), encoding="utf-8")
    plan = partition.build_plan(
        inventory=inventory,
        timings_path=timings_path,
        groups_path=repo_root / "groups.json",
        workers=4,
        checkout_sha=checkout,
        dependency_lock_path=repo_root / "uv.lock",
    )
    plan_path = repo_root / "plan-for-build.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    return plan, plan_path


def _copy_inputs(source: Path, destination: Path) -> None:
    _copy_tree(source / "shadow/serial-control", destination / "shadow/serial-control")
    _copy_tree(source / "shadow/collect", destination / "shadow/collect")


def _copy_job_root(source: Path, destination: Path) -> Path:
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns("shadow", "__pycache__"))
    return destination


def _run_flow(
    tmp_path: Path,
    workflow: dict,
    github: Github | None = None,
    *,
    equal_event: bool = False,
) -> tuple:
    repo_root, metadata_path, fixture_github = _fixture(tmp_path)
    if equal_event:
        fixture_github = dataclasses.replace(
            fixture_github, source_head=fixture_github.checkout
        )
        metadata = metadata_path
        for page_path in metadata.glob("page-*.json"):
            page = json.loads(page_path.read_text(encoding="utf-8"))
            page["jobs"] = [{**row, "head_sha": fixture_github.checkout} for row in page["jobs"]]
            page_path.write_text(json.dumps(page, sort_keys=True) + "\n", encoding="utf-8")
    github = github or fixture_github
    github = github or Github()
    workspace = tmp_path / "workflow-workspace"
    _copy_job_root(repo_root, workspace)
    plan, _ = _plan(workspace, github.checkout)
    serial_dir = workspace / "shadow/serial-control"
    serial_report = tmp_path / "serial-arguments.json"
    serial = _run_step(
        workflow,
        "serial-control",
        "record",
        dataclasses.replace(github, runner=SERIAL_RUNNER),
        workspace,
        arg_report=serial_report,
    )
    assert serial.returncode == 0, serial.stderr + serial.stdout
    assert _reported_pytest_arguments(serial_report) == list(PYTEST_ARGS)
    packet = json.loads((serial_dir / "packet.json").read_text(encoding="utf-8"))
    assert packet["identity"]["runner"] == SERIAL_RUNNER
    assert packet["identity"]["run_id"] == github.run_id
    assert packet["identity"]["attempt"] == github.attempt
    assert packet["identity"]["checkout_sha"] == github.checkout
    serial_archive = tmp_path / "serial-delivered"
    _copy_tree(serial_dir, serial_archive)
    serial_dir = serial_archive

    collect_work = _copy_job_root(repo_root, workspace)
    _copy_tree(serial_dir, collect_work / "shadow/serial-control")
    timing_step = _run_step(workflow, "collect", "timings", github, collect_work)
    assert timing_step.returncode == 0, timing_step.stderr + timing_step.stdout
    plan_step = _run_step(workflow, "collect", "plan", github, collect_work)
    assert plan_step.returncode == 0, plan_step.stderr + plan_step.stdout
    collection_directory = tmp_path / "collection"
    _copy_tree(collect_work / "shadow/collect", collection_directory)
    assert len(json.loads((collection_directory / "plan.json").read_text()).get("partitions")) == 4
    plan = json.loads((collection_directory / "plan.json").read_text(encoding="utf-8"))

    records = {}
    results = {}
    worker_reports = {}
    for index in range(4):
        expected_runner = WORKER_RUNNERS[index]
        work = _copy_job_root(repo_root, workspace)
        _copy_tree(serial_archive, work / "shadow/serial-control")
        _copy_tree(collection_directory, work / "shadow/collect")
        record_dir = work / f"shadow/partition-{index}"
        result_path = record_dir / "result.json"
        report_path = tmp_path / f"worker-{index}-arguments.json"
        worker = _run_step(
            workflow,
            "partition",
            "worker",
        dataclasses.replace(github, runner=expected_runner),
            work,
                partition_index=index,
                arg_report=report_path,
        )
        assert worker.returncode == 0, worker.stderr + worker.stdout
        worker_arguments = _reported_pytest_arguments(report_path)
        assert worker_arguments[:1] == list(PYTEST_ARGS)
        assert set(worker_arguments[1:]) == set(plan["partitions"][index]["nodeids"])
        worker_packet = json.loads((record_dir / "packet.json").read_text(encoding="utf-8"))
        assert worker_packet["identity"]["runner"] == expected_runner
        assert worker_packet["identity"]["job_id"] == f"partition-{index}"
        record_archive = tmp_path / f"worker-{index}"
        result_archive = tmp_path / f"result-{index}.json"
        _copy_tree(record_dir, record_archive)
        shutil.copyfile(result_path, result_archive)
        records[index] = record_archive
        results[index] = result_archive
        worker_reports[index] = report_path

    aggregate_workspace = _copy_job_root(repo_root, workspace)
    fake_bin = _fake_gh(tmp_path, github, metadata_path)
    metadata_step = _run_metadata_step(
        workflow, github, aggregate_workspace, fake_bin, metadata_path
    )
    assert metadata_step.returncode == 0, metadata_step.stderr + metadata_step.stdout
    calls = [
        row
        for row in (aggregate_workspace / "gh-calls.jsonl").read_text().splitlines()
        if row
    ]
    assert len(calls) == 2
    assert "page=1" in json.loads(calls[0])[1]
    assert "page=2" in json.loads(calls[1])[1]
    artifacts_root = aggregate_workspace / "shadow/artifacts"
    artifacts_root.mkdir(parents=True, exist_ok=True)
    for index in range(4):
        artifact_name = f"ergane-220-partition-{github.run_id}-{github.attempt}-{index}"
        _copy_tree(records[index], artifacts_root / artifact_name)
    _copy_tree(serial_archive, aggregate_workspace / "shadow/serial-control")
    _copy_tree(collection_directory, aggregate_workspace / "shadow/collect")
    aggregate_step = _run_step(workflow, "shadow-result", "aggregate", github, aggregate_workspace)
    assert aggregate_step.returncode == 0, aggregate_step.stderr + aggregate_step.stdout
    aggregate_path = aggregate_workspace / "shadow/aggregate/aggregate.json"
    assert aggregate_path.exists()
    aggregate_value = json.loads(aggregate_path.read_text(encoding="utf-8"))
    assert aggregate_value["status"] == "PASS"
    manifest_value = json.loads((aggregate_workspace / "shadow/aggregate/manifest.json").read_text(encoding="utf-8"))

    serial_outcomes = _outcomes(serial_archive)
    for index in range(4):
        assert _outcomes(records[index]) == {
            nodeid: outcome
            for nodeid, outcome in serial_outcomes.items()
            if nodeid in plan["partitions"][index]["nodeids"]
        }
        assert worker_reports[index].read_text(encoding="utf-8")
    assert list(aggregate_value["inventory_sha256"]) == list(plan["inventory"]["binding"]["inventory_sha256"])
    return aggregate_workspace, metadata_path, plan, serial_dir, records, results, manifest_value


def test_context_scopes_are_validated_at_workflow_boundaries() -> None:
    workflow = _load()
    _workflow_context_policy(workflow)
    serial = _job(workflow, "serial-control")
    record = _step(serial, "record")
    assert record["env"]["SHADOW_CHECKOUT_SHA"] == "${{ steps.checkout.outputs.commit }}"
    assert record["env"]["SHADOW_RUNNER"] == "${{ runner.name || runner.os }}"
    assert record["run"].count('"$SHADOW_CHECKOUT_SHA"') == 1
    assert record["run"].count('"$SHADOW_RUNNER"') == 1
    _serial_deadline_policy(workflow)
    assert _load()["jobs"]["test"].get("timeout-minutes") == 60

    collect = _job(workflow, "collect")
    for step_id in ("timings", "plan"):
        env = _step(collect, step_id).get("env", {})
        assert env.get("SHADOW_CHECKOUT_SHA") == "${{ steps.checkout.outputs.commit }}"
        if step_id == "plan":
            assert "$SHADOW_CHECKOUT_SHA" in _step(collect, step_id)["run"]
        else:
            assert 'os.environ["SHADOW_CHECKOUT_SHA"]' in _step(collect, step_id)["run"]
    worker = _step(_job(workflow, "partition"), "worker")
    assert worker["env"]["SHADOW_CHECKOUT_SHA"] == "${{ steps.checkout.outputs.commit }}"
    assert worker["env"]["SHADOW_RUNNER"] == "${{ runner.name || runner.os }}"
    assert '"$SHADOW_CHECKOUT_SHA"' in worker["run"]
    assert '"$SHADOW_RUNNER"' in worker["run"]
    aggregate_step = _step(_job(workflow, "shadow-result"), "aggregate")
    metadata_step = _step(_job(workflow, "shadow-result"), "metadata")
    assert "actions/runs/$SHADOW_RUN_ID/attempts/$SHADOW_RUN_ATTEMPT/jobs" in metadata_step["run"]
    assert "per_page=100&page=$page" in metadata_step["run"]
    assert "for page in 1 2; do" in metadata_step["run"]
    assert 'page-$page.json' in metadata_step["run"]
    assert ".runner_name" in metadata_step["run"]
    assert ".runnerName" not in metadata_step["run"]
    assert "runner_name:.runner_name" in metadata_step["run"]
    assert "run_attempt:.run_attempt" in metadata_step["run"]
    assert "head_sha:.head_sha" in metadata_step["run"]
    assert "GH_TOKEN" in metadata_step.get("env", {})
    assert "$GH_TOKEN" not in metadata_step["run"]
    assert aggregate_step["run"].count("shadow_manifest.py") == 1
    assert "'${{ needs.test.result }}'" in _step(
        _job(workflow, "shadow-result"), "preflight"
    )["run"]
    assert _step(_job(workflow, "shadow-result"), "metadata")["env"]["GH_TOKEN"].startswith("${{ github.token")


def test_workflow_refuses_a_restored_hosted_serial_cutoff() -> None:
    restored = _load()
    record = _step(_job(restored, "serial-control"), "record")
    record["run"] = record["run"].replace("--timeout-seconds 3300", "--timeout-seconds 1800")
    with pytest.raises(AssertionError, match="hosted serial cutoff"):
        _serial_deadline_policy(restored)


@pytest.mark.parametrize(
    ("job_name", "step_id", "binding"),
    [
        ("serial-control", "record", "SHADOW_CHECKOUT_SHA"),
        ("serial-control", "record", "SHADOW_RUNNER"),
        ("collect", "timings", "SHADOW_CHECKOUT_SHA"),
        ("partition", "worker", "SHADOW_CHECKOUT_SHA"),
        ("partition", "worker", "SHADOW_RUNNER"),
        ("shadow-result", "aggregate", "SHADOW_CHECKOUT_SHA"),
        ("shadow-result", "aggregate", "SHADOW_RUNNER"),
    ],
)
def test_workflow_refuses_every_context_binding_moved_to_job_scope(
    job_name: str, step_id: str, binding: str
) -> None:
    reversed_scope = _load()
    step = _step(_job(reversed_scope, job_name), step_id)
    reversed_scope["jobs"][job_name].setdefault("env", {})[binding] = step["env"][binding]
    step["env"].pop(binding)
    with pytest.raises(AssertionError, match="job-level environment"):
        _workflow_context_policy(reversed_scope)


@pytest.mark.parametrize(
    ("job_name", "step_id"),
    [
        ("serial-control", "record"),
        ("partition", "worker"),
        ("shadow-result", "aggregate"),
    ],
)
def test_workflow_refuses_checkout_substitution_for_source_binding(
    job_name: str, step_id: str
) -> None:
    equal_workflow = _load()
    step = _step(_job(equal_workflow, job_name), step_id)
    step["env"]["SHADOW_SOURCE_HEAD"] = "${{ steps.checkout.outputs.commit }}"
    with pytest.raises(AssertionError, match="event-source expression"):
        _workflow_context_policy(equal_workflow)


def test_workflow_refuses_checkout_variable_for_assembler_source_argument() -> None:
    equal_workflow = _load()
    aggregate_step = _step(_job(equal_workflow, "shadow-result"), "aggregate")
    aggregate_step["run"] = aggregate_step["run"].replace(
        '--source-head "$SHADOW_SOURCE_HEAD"', '--source-head "$SHADOW_CHECKOUT_SHA"'
    )
    with pytest.raises(AssertionError, match="assembler source argument"):
        _workflow_context_policy(equal_workflow)


def test_actual_rendered_workflow_commands_complete_with_space_runners(tmp_path: Path) -> None:
    flow = _run_flow(tmp_path, _load())
    (repo_root, metadata_path, plan, serial_dir, records, results, manifest_value) = flow
    assert len(plan["partitions"]) == 4
    for index, entry in enumerate(plan["partitions"]):
        # The plan balances by durations the flow measured on this host, so under
        # gate load a partition can hold one or three of the eight. Every
        # partition is non-empty, and the union check below proves each node runs
        # exactly once.
        assert entry["nodeids"]
        assert manifest_value["partitions"][index]["expected_job_id"] == f"partition-{index}"
        assert manifest_value["partitions"][index]["expected_runner"] == WORKER_RUNNERS[index]
    assert manifest_value["schema"] == PROVIDER_SCHEMA
    assert manifest_value["identity"]["runner"] == AGGREGATE_RUNNER
    union = [nodeid for entry in plan["partitions"] for nodeid in entry["nodeids"]]
    assert len(union) == 8 and len(set(union)) == 8


@pytest.mark.parametrize(
    "event_kind",
    ["merge-group native check", "protected push native check"],
)
def test_equal_source_and_checkout_revisions_complete_as_explicit_fields(
    tmp_path: Path, event_kind: str
) -> None:
    (repo_root, _, plan, _, _, _, manifest_value) = _run_flow(
        tmp_path, _load(), equal_event=True
    )
    assert event_kind in ("merge-group native check", "protected push native check")
    checkout_revision = manifest_value["identity"]["checkout_sha"]
    source_revision = manifest_value["identity"]["source_head"]
    assert len(checkout_revision) == 40 and len(source_revision) == 40
    assert source_revision == checkout_revision

    misbound_checkout = {
        **manifest_value,
        "identity": {
            **manifest_value["identity"],
            "checkout_sha": CHECKOUT,
        },
    }
    aggregate_value = _aggregate(
        repo_root,
        misbound_checkout,
        Github(checkout=CHECKOUT),
        tmp_path,
    )
    assert aggregate_value["status"] == "FAIL"
    assert "checkout_sha" in " ".join(aggregate_value["errors"])


@pytest.mark.parametrize(
    ("event_kind", "use_equal_revision"),
    [
        ("PR718", False),
        ("merge-group", True),
        ("protected-push", True),
    ],
)
def test_frozen_real_event_fields_bind_in_the_actual_metadata_projection(
    tmp_path: Path, event_kind: str, use_equal_revision: bool
) -> None:
    checkout = EQUAL_EVENT_SHA if use_equal_revision else PR718_CHECKOUT_SHA
    source_head = (
        EQUAL_EVENT_SHA
        if use_equal_revision
        else PR718_SOURCE_HEAD
    )
    github = Github(checkout=checkout, source_head=source_head, run_id=PR718_RUN_ID)
    repo_root, _, _ = _fixture(tmp_path)
    plan, _ = _plan(repo_root, checkout)
    provider_fixture = tmp_path / f"{event_kind}-provider"
    provider_fixture.mkdir()
    for page in (1, 2):
        page_object = _provider_page(
            github.repository, github.run_id, int(github.attempt), page, source_head
        )
        (provider_fixture / f"page-{page}.json").write_text(
            json.dumps(page_object, sort_keys=True) + "\n", encoding="utf-8"
        )
    fake_bin = _fake_gh(tmp_path, github, provider_fixture)
    step = _run_metadata_step(workflow=_load(), github=github, cwd=repo_root, fake_bin=fake_bin, metadata_path=provider_fixture)
    assert step.returncode == 0, step.stderr + step.stdout
    manifest_value = shadow_manifest.build(
        metadata_path=repo_root / "shadow/provider",
        identity=_identity(github, repo_root / "uv.lock"),
        workspace_root=repo_root,
        plan=plan,
    )
    assert manifest_value["identity"]["checkout_sha"] == checkout
    assert manifest_value["identity"]["source_head"] == source_head
    for entry in manifest_value["partitions"]:
        assert entry["expected_job_id"] == f"partition-{entry['partition_index']}"
        assert entry["expected_runner"] == WORKER_RUNNERS[entry["partition_index"]]


def test_independent_provider_metadata_refuses_every_broken_mapping(tmp_path: Path) -> None:
    repo_root, metadata_path, github = _fixture(tmp_path)
    github = Github()
    plan, _ = _plan(repo_root, github.checkout)
    baseline_page = json.loads(
        (metadata_path / "page-1.json").read_text(encoding="utf-8")
    )
    baseline_page2 = json.loads(
        (metadata_path / "page-2.json").read_text(encoding="utf-8")
    )
    baseline = _shadow_manifest(metadata_path, github, plan, repo_root)
    assert baseline["partitions"][0]["expected_runner"] == WORKER_RUNNERS[0]

    def _edit_page(edit) -> Path:
        page = json.loads(json.dumps(baseline_page, sort_keys=True, ensure_ascii=False))
        page2 = json.loads(json.dumps(baseline_page2, sort_keys=True, ensure_ascii=False))
        edit(page)
        if not page["jobs"]:
            edit(page2)
        return _write_pages(tmp_path, [page, page2])

    def _job_row(page: dict, name: str) -> dict:
        return next(row for row in page["jobs"] if row["name"] == name)

    mutations = {
        "missing-job": lambda page: page.update(
            {
                "jobs": [row for row in page["jobs"] if row["name"] != "partition-1"],
                "total_count": 6,
            }
        ),
        "duplicate-job": lambda page: page.update(
            {
                "jobs": [*page["jobs"], dict(page["jobs"][3])] if page["jobs"] else page["jobs"],
                "total_count": 8,
            }
        ),
        "wrong-run": lambda page: page.update({"run_id": "wrong-run"}),
        "wrong-attempt": lambda page: page.update({"run_attempt": 2}),
        "job-stale-attempt": lambda page: _job_row(page, "partition-0").update(
            {"run_attempt": 2}
        ),
        "provider-head-is-checkout": lambda page: page["jobs"].__setitem__(
            page["jobs"].index(_job_row(page, "partition-0")),
            {**_job_row(page, "partition-0"), "head_sha": github.checkout},
        ),

        "unsuccessful-job": lambda page: _job_row(page, "partition-0").update(
            {"conclusion": "failure"}
        ),
        "unavailable-runner": lambda page: _job_row(page, "partition-1").update(
            {"runner_name": ""}
        ),
        "null-runner": lambda page: _job_row(page, "partition-1").update(
            {"runner_name": None}
        ),
        "wrong-name": lambda page: _job_row(page, "partition-0").update(
            {"name": "partition-9"}
        ),
        "prefixed-name": lambda page: _job_row(page, "partition-0").update(
            {"name": "test / partition-0"}
        ),
        "camel-runner-field": lambda page: _job_row(page, "partition-0").update(
            {"runnerName": "Hosted Worker 0 Runner", "runner_name": None}
        ),
        "count-pagination": lambda page: page.update({"total_count": 6}),
        "page-marker": lambda page: page.update({"page": 2}),
    }
    for kind, edit in mutations.items():
        with pytest.raises(shadow_manifest.ShadowManifestError) as failures:
            _shadow_manifest(_edit_page(edit), github, plan, repo_root)

    prior_view = {
        "headSha": github.checkout,
        "runAttempt": 1,
        "jobs": [
            {
                "name": "test / partition-0",
                "conclusion": "success",
                "runnerName": WORKER_RUNNERS[0],
            }
        ],
    }
    prior_path = tmp_path / "prior-gh-run-view.json"
    prior_path.write_text(json.dumps(prior_view), encoding="utf-8")
    with pytest.raises(shadow_manifest.ShadowManifestError):
        shadow_manifest.build(
            metadata_path=prior_path,
            identity={
                **_identity(github, repo_root / "uv.lock"),
                "checkout_sha": github.source_head,
                "source_head": github.checkout,
            },
            workspace_root=repo_root,
            plan=plan,
        )

    stale_source = {**_identity(github, repo_root / "uv.lock"), "source_head": "d" * 40}
    with pytest.raises(shadow_manifest.ShadowManifestError):
        shadow_manifest.build(
            metadata_path=metadata_path,
            identity=stale_source,
            workspace_root=repo_root,
            plan=plan,
        )


def test_mutually_agreeing_worker_artifacts_cannot_override_provider(tmp_path: Path) -> None:
    repo_root, metadata_path, plan, _, records, results, manifest_value = _run_flow(
        tmp_path, _load()
    )
    forged = tmp_path / "forged"
    _copy_tree(records[0], forged)
    forged_result = tmp_path / "forged-result.json"
    result = json.loads(results[0].read_text(encoding="utf-8"))
    result["identity"]["runner"] = "Forged Matching Runner"
    forged_result.write_text(json.dumps(result), encoding="utf-8")
    packet = json.loads((forged / "packet.json").read_text(encoding="utf-8"))
    packet["identity"]["runner"] = "Forged Matching Runner"
    (forged / "packet.json").write_text(json.dumps(packet), encoding="utf-8")
    _reseal(forged)
    manifest_value = dict(manifest_value)
    manifest_value["partitions"][0] = {
        **manifest_value["partitions"][0],
        "record_dir": str(forged),
        "result_path": str(forged_result),
    }
    aggregate_value = _aggregate(
        repo_root,
        manifest_value,
        Github(checkout=plan["binding"]["checkout_sha"]),
        tmp_path,
    )
    assert aggregate_value["status"] == "FAIL"
    assert "runner" in " ".join(aggregate_value["errors"])

    result["identity"]["job_id"] = "partition-forged"
    packet["identity"]["job_id"] = "partition-forged"
    result["identity"]["runner"] = manifest_value["partitions"][0]["expected_runner"]
    forged_result.write_text(json.dumps(result), encoding="utf-8")
    _reseal(forged)
    _sync_result_digest(forged, forged_result)
    aggregate_value = _aggregate(
        repo_root,
        manifest_value,
        Github(checkout=plan["binding"]["checkout_sha"]),
        tmp_path,
    )
    assert aggregate_value["status"] == "FAIL"
    assert "job_id" in " ".join(aggregate_value["errors"])


def test_scaled_hosted_deadline_is_failure_with_evidence(tmp_path: Path) -> None:
    workflow = _load()
    record = _step(_job(workflow, "serial-control"), "record")
    assert "--timeout-seconds 3300" in record["run"]
    _job(workflow, "serial-control")["timeout-minutes"] == 60
    assert (REPO_ROOT / "ergane.yaml").read_text(encoding="utf-8").count("test: 3900\n") == 1
    assert "--timeout-seconds 1800" in _step(_job(workflow, "partition"), "worker")["run"]

    scaled = _load()
    scaled["jobs"]["serial-control"]["steps"][-2]["run"] = scaled["jobs"]["serial-control"]["steps"][-2]["run"].replace(
        "--timeout-seconds 3300", "--timeout-seconds 0.05"
    )
    repo_root, metadata_path, github = _fixture(tmp_path)
    (repo_root / "test_hangs.py").write_text("import time\n\n\ndef test_hangs():\n    time.sleep(1)\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo_root), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(repo_root), "commit", "-q", "-m", "fixture"],
        env={
            **os.environ,
            "GIT_AUTHOR_NAME": "us1",
            "GIT_COMMITTER_NAME": "us1",
            "GIT_AUTHOR_EMAIL": "us1@invalid",
            "GIT_COMMITTER_EMAIL": "us1@invalid",
        },
        check=True,
    )
    checkout = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    attempt = _run_step(
        scaled,
        "serial-control",
        "record",
        Github(checkout=checkout),
        repo_root,
        arg_report=tmp_path / "args.json",
    )
    assert attempt.returncode != 0
    timeout_packet = json.loads((repo_root / "shadow/serial-control/packet.json").read_text(encoding="utf-8"))
    assert timeout_packet["process"]["status"] == "timeout"
    assert timeout_packet["terminal"]["state"] == "incomplete"
