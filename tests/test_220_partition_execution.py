"""US2 public controls: a partition worker proves its assignment and termination.

The worker under test is ``scripts/ci_evidence/run_partition.py``; the recorder it
drives is the landed 218 ``scripts/ci_evidence/record_serial.py``.  Every
disposable suite, git checkout, lock, group policy, recorded packet and result
lives under this test's own ``tmp_path``; nothing asserts on ambient host state
(constitution II).  Outcome signatures are compared with the *serial control*
recorder run of the same checkout, so a partition's semantics must equal the
serial semantics rather than merely look plausible.

The negative controls mutate copies of real recorded evidence and repair the
packet's artifact digest and seal, so each refusal names the single fact that
made the record unattributable -- including the plan's three-versus-six
raw-phase control, where a sealed one-pass summary still hides a duplicate
execution.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from scripts.ci_evidence import partition

REPO_ROOT = Path(__file__).resolve().parent.parent
RECORDER = REPO_ROOT / "scripts" / "ci_evidence" / "record_serial.py"
WORKER_MODULE = "scripts.ci_evidence.run_partition"
SERIAL_SCHEMA = "ergane.ci-evidence.serial/1"
RESULT_SCHEMA = "ergane.ci-evidence.partition-result/1"

REPOSITORY = "ergane-hosted"
SOURCE_HEAD = "b" * 40
EVENT_SHA = "c" * 40
WORKFLOW = "test.yml"
RUN_ID = "4"
ATTEMPT = "1"
RUNNER = "ubuntu-latest"
SERIAL_JOB = "serial-control"
PARTITION_JOB = "partition"
PYTEST_ARGS = ("-q",)
PHASES = ("setup", "call", "teardown")

TWO_MODULE_SUITE = {
    "test_alpha.py": "def test_alpha_one():\n    pass\n\n\ndef test_alpha_two():\n    pass\n",
    "test_beta.py": "def test_beta_one():\n    pass\n\n\ndef test_beta_two():\n    pass\n",
}

POLICY_SUITE = {
    "test_policy.py": (
        "import os\n\nimport pytest\n\n\n"
        "def test_policy_pass():\n    assert True\n\n\n"
        '@pytest.mark.skip(reason="declared-skip")\n'
        "def test_policy_skip():\n    assert False\n\n\n"
        '@pytest.mark.xfail(strict=True, reason="declared-xfail")\n'
        "def test_policy_xfail():\n    assert False\n\n\n"
        '@pytest.mark.xfail(strict=False, reason="declared-xpass")\n'
        "def test_policy_xpass():\n    assert True\n\n\n"
        "def test_policy_runtime_skip():\n"
        "    if os.getenv('CI_TEST_RUNTIME_SKIP') == '1':\n"
        "        pytest.skip('runtime-skip')\n"
        "    assert True\n"
    )
}

SETUP_FAILURE_SUITE = {
    "test_suite.py": (
        "import pytest\n\n\n"
        "@pytest.fixture\n"
        "def bomb():\n"
        "    raise RuntimeError('setup boom')\n\n\n"
        "def test_setup_bomb(bomb):\n    assert True\n"
    )
}

TEARDOWN_FAILURE_SUITE = {
    "test_suite.py": (
        "import pytest\n\n\n"
        "@pytest.fixture\n"
        "def bomb():\n"
        "    yield\n"
        "    raise RuntimeError('teardown boom')\n\n\n"
        "def test_teardown_bomb(bomb):\n    assert True\n"
    )
}

HANG_SUITE = {
    "test_suite.py": (
        "import time\n\n\n"
        "def test_ready():\n    assert True\n\n\n"
        "def test_hangs():\n    time.sleep(300)\n"
    )
}

SLOW_FIRST_SUITE = {
    "test_suite.py": (
        "import time\n\n\n"
        "def test_slow_first():\n    time.sleep(3)\n    assert True\n\n\n"
        "def test_hangs():\n    time.sleep(300)\n"
    )
}

GHOST_NODEID = "test_ghost.py::test_ghost"


def _canonical_digest(value: object) -> str:
    """Independent statement of the assignment digest the worker must publish."""
    payload = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(root: Path, *arguments: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(root), *arguments], capture_output=True, text=True, timeout=120
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


def _init_repo(root: Path) -> str:
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(
        root,
        "-c",
        "user.email=us2@factory.invalid",
        "-c",
        "user.name=us2",
        "commit",
        "-q",
        "-m",
        "fixture",
    )
    return _git(root, "rev-parse", "HEAD")


def _write_files(root: Path, files: dict) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


@dataclasses.dataclass
class Lab:
    repo_root: Path
    checkout_sha: str
    lock: Path
    groups: Path
    timings: Path
    plan: dict
    plan_path: Path
    inventory: dict
    serial_dir: Path
    pytest_args: tuple = PYTEST_ARGS

    @property
    def order(self) -> list:
        return [entry["nodeid"] for entry in self.inventory["selected"]]

    def policy(self, nodeid: str) -> dict:
        for entry in self.plan["inventory"]["selected"]:
            if entry["nodeid"] == nodeid:
                return entry
        raise AssertionError(f"no declared policy for {nodeid}")


def _lab(
    tmp_path: Path,
    files: dict,
    *,
    workers: int = 2,
    durations: dict | None = None,
    serial_nodeids: tuple = (),
) -> Lab:
    repo_root = tmp_path / "repo"
    _write_files(repo_root, files)
    (repo_root / "deps.lock").write_text("lock-1\n")
    checkout_sha = _init_repo(repo_root)
    lock = repo_root / "deps.lock"
    groups = tmp_path / "groups.json"
    groups.write_text(
        json.dumps({"version": 1, "default_grouping": "module", "coupled_groups": [], "corpus_splits": []})
    )
    inventory = partition.collect_inventory(repo_root, PYTEST_ARGS)
    assert inventory["selected"], "fixture suite must collect at least one node"
    timings = tmp_path / "timings.json"
    timings.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "binding": {
                    "checkout_sha": checkout_sha,
                    "dependency_lock_sha256": _sha256_file(lock),
                    **inventory["binding"],
                },
                "durations": durations
                or {entry["nodeid"]: 0.25 for entry in inventory["selected"]},
            }
        )
    )
    plan = partition.build_plan(
        inventory=inventory,
        timings_path=timings,
        groups_path=groups,
        workers=workers,
        checkout_sha=checkout_sha,
        dependency_lock_path=lock,
    )
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(plan))
    lab = Lab(
        repo_root=repo_root,
        checkout_sha=checkout_sha,
        lock=lock,
        groups=groups,
        timings=timings,
        plan=plan,
        plan_path=plan_path,
        inventory=inventory,
        serial_dir=tmp_path / "serial",
    )
    serial = _recorder(lab, lab.serial_dir, job_id=SERIAL_JOB, nodeids=serial_nodeids)
    assert (lab.serial_dir / "packet.json").exists(), serial.stderr
    return lab


def _recorder(lab: Lab, record_dir: Path, *, job_id: str, nodeids: tuple, extra=()) -> subprocess.CompletedProcess:
    command = [
        sys.executable,
        str(RECORDER),
        "--record-dir",
        str(record_dir),
        "--repo",
        REPOSITORY,
        "--checkout-sha",
        lab.checkout_sha,
        "--source-head",
        SOURCE_HEAD,
        "--event-sha",
        EVENT_SHA,
        "--workflow",
        WORKFLOW,
        "--run-id",
        RUN_ID,
        "--attempt",
        ATTEMPT,
        "--job-id",
        job_id,
        "--runner",
        RUNNER,
        "--dependency-lock",
        str(lab.lock),
        *extra,
        "--",
        *lab.pytest_args,
        *nodeids,
    ]
    return subprocess.run(command, cwd=lab.repo_root, capture_output=True, text=True, timeout=600)


def _worker_command(
    lab: Lab,
    mode: str,
    index: int,
    record_dir: Path,
    *,
    result: Path | None = None,
    job_id: str = PARTITION_JOB,
    attempt: str = ATTEMPT,
    checkout_sha: str | None = None,
    extra=(),
) -> list:
    command = [
        sys.executable,
        "-m",
        WORKER_MODULE,
        mode,
        "--plan",
        str(lab.plan_path),
        "--partition-index",
        str(index),
        "--repo-root",
        str(lab.repo_root),
        "--checkout-sha",
        checkout_sha or lab.checkout_sha,
        "--dependency-lock",
        str(lab.lock),
        "--groups",
        str(lab.groups),
        "--timings",
        str(lab.timings),
        "--serial-record-dir",
        str(lab.serial_dir),
        "--record-dir",
        str(record_dir),
        "--repository",
        REPOSITORY,
        "--source-head",
        SOURCE_HEAD,
        "--event-sha",
        EVENT_SHA,
        "--workflow",
        WORKFLOW,
        "--run-id",
        RUN_ID,
        "--attempt",
        attempt,
        "--job-id",
        job_id,
        "--runner",
        RUNNER,
        *(f"--pytest-arg={argument}" for argument in lab.pytest_args),
    ]
    if result is not None:
        command += ["--result", str(result)]
    return command + list(extra)


def _worker(lab: Lab, mode: str, index: int, record_dir: Path, *, env=None, **kwargs) -> subprocess.CompletedProcess:
    environment = dict(os.environ)
    environment.update(env or {})
    return subprocess.run(
        _worker_command(lab, mode, index, record_dir, **kwargs),
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=900,
        env=environment,
    )


def _read_events(record_dir: Path) -> list:
    text = (record_dir / "events.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _rows_for(events: list, nodeid: str) -> dict:
    rows = {}
    for event in events:
        if event.get("event") == "phase" and event.get("nodeid") == nodeid:
            rows[event["phase"]] = event
    return rows


def _signature(rows: dict) -> list:
    return [
        [phase, rows[phase]["outcome"], rows[phase].get("wasxfail")] if phase in rows else [phase, None, None]
        for phase in PHASES
    ]


def _signatures(record_dir: Path) -> dict:
    events = _read_events(record_dir)
    return {
        event["nodeid"]: _signature(_rows_for(events, event["nodeid"]))
        for event in events
        if event.get("event") == "phase"
    }


def _packet(record_dir: Path) -> dict:
    return json.loads((record_dir / "packet.json").read_text(encoding="utf-8"))


def _copy_build(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True)
    for path in src.rglob("*"):
        relative = path.relative_to(src)
        if path.is_dir():
            (dst / relative).mkdir(parents=True, exist_ok=True)
        else:
            (dst / relative).parent.mkdir(parents=True, exist_ok=True)
            (dst / relative).write_bytes(path.read_bytes())


def _reseal(record_dir: Path) -> None:
    """Repair the packet's event digest and seal after a deliberate mutation."""
    events_path = record_dir / "events.jsonl"
    packet_path = record_dir / "packet.json"
    packet = json.loads(packet_path.read_text(encoding="utf-8"))
    packet["artifacts"]["events"]["sha256"] = _sha256_file(events_path)
    packet["artifacts"]["events"]["bytes"] = events_path.stat().st_size
    packet.pop("seal", None)
    body = json.dumps(packet, sort_keys=True, indent=2) + "\n"
    packet["seal"] = {
        "kind": "complete",
        "packet_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
    }
    packet_path.write_text(json.dumps(packet, sort_keys=True, indent=2) + "\n")


def _duplicate_phase_rows(record_dir: Path, nodeid: str) -> None:
    """The plan's three-versus-six control: same phases twice, still increasing."""
    events_path = record_dir / "events.jsonl"
    events = _read_events(record_dir)
    highest = max(event["mono_ns"] for event in events)
    originals = [event for event in events if event.get("event") == "phase" and event.get("nodeid") == nodeid]
    assert len(originals) == len(PHASES) == 3
    with events_path.open("a", encoding="utf-8") as handle:
        for offset, event in enumerate(originals, start=1):
            duplicate = dict(event)
            duplicate["mono_ns"] = highest + offset
            handle.write(json.dumps(duplicate, sort_keys=True) + "\n")
    _reseal(record_dir)


def _drop_node(record_dir: Path, nodeid: str) -> None:
    events_path = record_dir / "events.jsonl"
    kept = []
    for event in _read_events(record_dir):
        if event.get("event") == "phase" and event.get("nodeid") == nodeid:
            continue
        if event.get("event") == "collection":
            event = dict(event, nodeids=[node for node in event["nodeids"] if node != nodeid])
        kept.append(event)
    events_path.write_text(
        "".join(json.dumps(event, sort_keys=True) + "\n" for event in kept), encoding="utf-8"
    )
    _reseal(record_dir)


def _append_ghost_node(record_dir: Path) -> None:
    events_path = record_dir / "events.jsonl"
    events = _read_events(record_dir)
    highest = max(event["mono_ns"] for event in events)
    with events_path.open("w", encoding="utf-8") as handle:
        for event in events:
            if event.get("event") == "collection":
                event = dict(event, nodeids=[*event["nodeids"], GHOST_NODEID])
            handle.write(json.dumps(event, sort_keys=True) + "\n")
        for offset, phase in enumerate(PHASES, start=1):
            handle.write(
                json.dumps(
                    {
                        "event": "phase",
                        "phase": phase,
                        "nodeid": GHOST_NODEID,
                        "outcome": "passed",
                        "duration_ms": 0.0,
                        "mono_ns": highest + offset,
                    },
                    sort_keys=True,
                )
                + "\n"
            )
    _reseal(record_dir)


def test_scenario_1_worker_seals_the_assignment_phases_and_process(tmp_path):
    """T007 [US2-S1]: exact identity, ordered inventory, phases and exit status."""
    lab = _lab(tmp_path, TWO_MODULE_SUITE, workers=2)
    assert len(lab.plan["partitions"]) == 2

    seen = []
    store = tmp_path / "identity-store.json"
    for index, part in enumerate(lab.plan["partitions"]):
        assignment = part["nodeids"]
        record_dir = tmp_path / f"record-{index}"
        result_path = tmp_path / f"result-{index}.json"
        proc = _worker(
            lab,
            "run",
            index,
            record_dir,
            result=result_path,
            job_id=f"partition-{index}",
            extra=["--identity-store", str(store), "--redact", "s3cr3t"],
        )
        assert proc.returncode == 0, proc.stderr
        summary = json.loads(proc.stdout)
        assert summary["status"] == "PASS" and summary["partition_index"] == index

        result = json.loads(result_path.read_text(encoding="utf-8"))
        assert result["schema"] == RESULT_SCHEMA
        assert "seal" not in result, "a worker result is transport, never a completion seal"
        assert result["identity"]["partition_index"] == index
        assert result["identity"]["checkout_sha"] == lab.checkout_sha
        assert result["identity"]["attempt"] == ATTEMPT
        assert result["identity"]["assignment_sha256"] == _canonical_digest(assignment)
        assert result["collection"]["nodeids"] == assignment
        assert result["job_conclusion"]["source"] == "unavailable"
        assert result["terminal"]["state"] == "complete"

        packet = _packet(record_dir)
        assert packet["schema"] == SERIAL_SCHEMA
        assert packet["seal"]["kind"] == "complete"
        assert packet["identity"]["checkout_sha"] == lab.checkout_sha
        assert packet["identity"]["attempt"] == ATTEMPT
        assert packet["identity"]["run_inputs"]["partition"] == str(index)
        assert packet["identity"]["run_inputs"]["assignment_sha256"] == _canonical_digest(assignment)
        assert packet["identity"]["run_inputs"]["pytest_args"] == [*PYTEST_ARGS, *assignment]
        # Collected order is the assigned order, and it is what the recorder saw.
        assert packet["phases"]["collection"]["nodeids"] == assignment
        assert result["process"]["observed_exit_code"] == 0
        assert result["process"]["exit_code"] == 0
        assert result["evidence"]["packet"]["sha256"] == _sha256_file(record_dir / "packet.json")
        assert result["evidence"]["events"]["sha256"] == _sha256_file(record_dir / "events.jsonl")

        for nodeid in assignment:
            entry = result["outcomes"][nodeid]
            for phase in PHASES:
                assert entry[phase]["outcome"] == "passed", nodeid
                assert entry[phase]["duration_ms"] >= 0
        # The recorder's own declared passthroughs bind the partition identity.
        bindings = json.loads(store.read_text(encoding="utf-8"))["bindings"]
        key = f"{WORKFLOW}/{RUN_ID}/{ATTEMPT}/partition-{index}"
        assert bindings[key]["run_inputs"]["partition"] == str(index)
        assert bindings[key]["run_inputs"]["assignment_sha256"] == _canonical_digest(assignment)
        seen.extend(assignment)

    # Checkout identity and the assigned inventory are checked before execution:
    # a wrong checkout refuses and leaves no recorded evidence behind.
    refused_dir = tmp_path / "refused"
    refused = _worker(lab, "run", 0, refused_dir, checkout_sha="d" * 40)
    assert refused.returncode == 2
    assert "checkout" in refused.stderr
    assert not refused_dir.exists() or not any(refused_dir.iterdir())

    # Every collected node has exactly one owner, and order survives the split.
    assert seen == lab.order
    assert len(seen) == len(set(seen))


@pytest.mark.parametrize(
    "kind,suite,expected_exit,expected_state",
    [
        ("setup_fail", SETUP_FAILURE_SUITE, 1, "failed"),
        ("teardown_fail", TEARDOWN_FAILURE_SUITE, 1, "failed"),
        ("cancelled", HANG_SUITE, 125, "incomplete"),
        ("timeout", HANG_SUITE, 124, "incomplete"),
    ],
)
def test_scenario_2_failure_or_absent_seal_survives(tmp_path, kind, suite, expected_exit, expected_state):
    """T008 [US2-S2]: passing call counts never upgrade a failed or killed run."""
    # The sleeping suite would hold the serial control too long; the ready node
    # is the only outcome those interrupted runs ever compare against.
    serial_nodeids = ("test_suite.py::test_ready",) if suite is HANG_SUITE else ()
    lab = _lab(tmp_path, suite, workers=1, serial_nodeids=serial_nodeids)
    record_dir = tmp_path / "record"
    result_path = tmp_path / "result.json"

    if kind == "cancelled":
        marker = tmp_path / "ready.marker"
        cancel = tmp_path / "cancel"
        proc = subprocess.Popen(
            _worker_command(
                lab,
                "run",
                0,
                record_dir,
                result=result_path,
                extra=["--ready-file", str(marker), "--cancel-file", str(cancel)],
            ),
            cwd=REPO_ROOT,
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
        # The deadline is armed on recorded evidence -- the ready file the plugin
        # touches once the first passing call is durably written -- rather than on
        # elapsed time since launch.  Armed at launch, a host slow enough to boot
        # the child pytest in more than a second kills it before it records
        # anything, so ambient host speed, not the recorder's timeout path,
        # decides this control (constitution II).  The 120-second launch deadline
        # stays as a bounded backstop if that evidence never appears.
        ready = tmp_path / "timeout.ready"
        proc = _worker(
            lab,
            "run",
            0,
            record_dir,
            result=result_path,
            extra=[
                "--timeout-seconds",
                "120",
                "--ready-file",
                str(ready),
                "--arm-timeout-on",
                str(ready),
                "--armed-timeout-seconds",
                "1",
            ],
        )
    else:
        proc = _worker(lab, "run", 0, record_dir, result=result_path)

    assert proc.returncode == expected_exit, proc.stderr
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result["terminal"]["state"] == expected_state
    assert "seal" not in result
    assert result["evidence"]["packet"]["seal_kind"] is None
    packet = _packet(record_dir)
    assert "seal" not in packet
    assert packet["terminal"]["state"] == expected_state

    if kind == "setup_fail":
        entry = result["outcomes"]["test_suite.py::test_setup_bomb"]
        assert entry["setup"]["outcome"] == "failed"
        assert entry.get("call") is None
        assert any("setup-failed" in reason for reason in result["terminal"]["reasons"])
    elif kind == "teardown_fail":
        entry = result["outcomes"]["test_suite.py::test_teardown_bomb"]
        assert entry["call"]["outcome"] == "passed", "a passing call is present and still not enough"
        assert entry["teardown"]["outcome"] == "failed"
        assert any("teardown-failed" in reason for reason in result["terminal"]["reasons"])
    else:
        # A passing call survived the kill; the missing seal did too.  The
        # interrupted node may have no row at all (the kill can land before its
        # setup is reported) or a setup row with no call: both are "no completed
        # call", and neither may stand in for the absent seal.
        assert result["outcomes"]["test_suite.py::test_ready"]["call"]["outcome"] == "passed"
        interrupted = result["outcomes"].get("test_suite.py::test_hangs", {})
        assert interrupted.get("call") is None, "the interrupted node records no completed call"
        assert result["process"]["status"] == ("cancelled" if kind == "cancelled" else "timeout")


def test_scenario_2_the_timeout_is_armed_on_evidence_not_on_launch(tmp_path):
    """T008 [US2-S2]: a slow first call cannot be killed by the launch deadline.

    The armed window is one second and the first passing call spends three of
    them, so a deadline armed at launch -- or armed on its window rather than on
    the recorded call -- kills the child before it records anything, and this
    control goes red.  Armed on the ready file the reporter touches after that
    call is durably written, the same window refuses only the sleeping node and
    the recorded call survives.
    """
    lab = _lab(
        tmp_path,
        SLOW_FIRST_SUITE,
        workers=1,
        serial_nodeids=("test_suite.py::test_slow_first",),
    )
    record_dir = tmp_path / "record"
    result_path = tmp_path / "result.json"
    ready = tmp_path / "slow.ready"
    proc = _worker(
        lab,
        "run",
        0,
        record_dir,
        result=result_path,
        extra=[
            "--timeout-seconds",
            "120",
            "--ready-file",
            str(ready),
            "--arm-timeout-on",
            str(ready),
            "--armed-timeout-seconds",
            "1",
        ],
    )
    assert proc.returncode == 124, proc.stderr
    assert ready.exists(), "the fixture never recorded a passing call to arm on"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result["process"]["status"] == "timeout"
    assert result["terminal"]["state"] == "incomplete"
    assert "seal" not in result
    assert result["outcomes"]["test_suite.py::test_slow_first"]["call"]["outcome"] == "passed"
    assert result["outcomes"].get("test_suite.py::test_hangs", {}).get("call") is None


def test_scenario_2_a_launch_armed_window_records_nothing_to_compare(tmp_path):
    """T008 [US2-S2]: the launch-armed window cannot tell a slow call from a hang.

    The launch-armed half of the pair above: the same fixture, the same
    one-second window and the same slow first call, but the window is armed at
    launch instead of on the recorded call.  It closes inside the fixture's
    three-second first call, so the partition times out having recorded no
    passing call at all -- exactly the evidence a host slow enough to spend
    that window booting pytest produces too.  A window armed on elapsed time
    since launch therefore measures ambient host speed rather than the
    recorder's timeout path (constitution II), which is why the control it
    guards is armed on the recorder's own evidence.
    """
    lab = _lab(
        tmp_path,
        SLOW_FIRST_SUITE,
        workers=1,
        serial_nodeids=("test_suite.py::test_slow_first",),
    )
    record_dir = tmp_path / "launch-record"
    result_path = tmp_path / "launch-result.json"
    ready = tmp_path / "launch.ready"
    proc = _worker(
        lab,
        "run",
        0,
        record_dir,
        result=result_path,
        extra=["--timeout-seconds", "1", "--ready-file", str(ready)],
    )
    assert proc.returncode == 124, proc.stderr
    assert not ready.exists(), "the window closed before any passing call was recorded"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result["process"]["status"] == "timeout"
    assert result["terminal"]["state"] == "incomplete"
    assert "seal" not in result
    assert result["outcomes"].get("test_suite.py::test_slow_first", {}).get("call") is None


def test_scenario_2_a_truncated_transport_cannot_stand_in_for_the_seal(tmp_path):
    """T008 [US2-S2]: losing the raw stream is not replaced by a sealed summary."""
    lab = _lab(tmp_path, TWO_MODULE_SUITE, workers=1)
    record_dir = tmp_path / "record"
    assert _worker(lab, "run", 0, record_dir, result=tmp_path / "result.json").returncode == 0

    truncated = tmp_path / "truncated"
    _copy_build(record_dir, truncated)
    lines = (truncated / "events.jsonl").read_text(encoding="utf-8").splitlines()
    (truncated / "events.jsonl").write_text(
        "\n".join(lines[: len(lines) // 2]) + "\n", encoding="utf-8"
    )
    packet = _packet(truncated)
    assert packet["terminal"]["state"] == "complete" and packet["seal"]["kind"] == "complete"
    result_path = tmp_path / "truncated.json"
    refused = _worker(lab, "verify", 0, truncated, result=result_path)
    assert refused.returncode == 2
    assert "raw phase stream" in refused.stderr
    assert not result_path.exists(), "an unattributable upload publishes no result"


def test_scenario_3_outcome_multiset_and_declared_policy_match_the_serial_control(tmp_path):
    """T009 [US2-S3]: expected policy is explicit and serial semantics are kept."""
    lab = _lab(tmp_path, POLICY_SUITE, workers=1)
    assignment = lab.plan["partitions"][0]["nodeids"]
    assert sorted(assignment) == sorted(lab.order)

    record_dir = tmp_path / "record"
    result_path = tmp_path / "result.json"
    proc = _worker(lab, "run", 0, record_dir, result=result_path)
    assert proc.returncode == 0, proc.stderr
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result["terminal"]["state"] == "complete"

    serial = _signatures(lab.serial_dir)
    partition = _signatures(record_dir)
    assert serial == partition, "the complete outcome multiset must equal the serial control"

    skip = lab.policy("test_policy.py::test_policy_skip")["outcome_policy"]["skip"]
    assert skip == {"reason": "declared-skip"}
    assert partition["test_policy.py::test_policy_skip"] == [
        ["setup", "skipped", None],
        ["call", None, None],
        ["teardown", "passed", None],
    ]
    xfail = lab.policy("test_policy.py::test_policy_xfail")["outcome_policy"]["xfail"]
    assert xfail["reason"] == "declared-xfail" and xfail["strict"] is True
    assert partition["test_policy.py::test_policy_xfail"][1] == ["call", "skipped", "declared-xfail"]
    xpass = lab.policy("test_policy.py::test_policy_xpass")["outcome_policy"]["xfail"]
    assert xpass["strict"] is False
    assert partition["test_policy.py::test_policy_xpass"][1] == ["call", "passed", "declared-xpass"]
    assert result["summary"]["xfailed"] == 1 and result["summary"]["xpassed"] == 1
    assert result["summary"]["skipped"] == 1


def test_scenario_3_undeclared_outcome_drift_is_refused(tmp_path):
    """T009 [US2-S3]: a changed outcome the serial control never saw is drift."""
    lab = _lab(tmp_path, POLICY_SUITE, workers=1)
    record_dir = tmp_path / "drifted"
    result_path = tmp_path / "drifted.json"
    proc = _worker(lab, "run", 0, record_dir, result=result_path, env={"CI_TEST_RUNTIME_SKIP": "1"})
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "outcome-drift:test_policy.py::test_policy_runtime_skip" in proc.stderr
    assert not result_path.exists(), "a drifting partition publishes no result"


def test_scenario_4_duplicate_and_foreign_evidence_is_refused(tmp_path):
    """T010 [US2-S4]: a sealed summary never hides the raw phase stream."""
    lab = _lab(tmp_path, TWO_MODULE_SUITE, workers=1)
    assignment = lab.plan["partitions"][0]["nodeids"]
    record_dir = tmp_path / "record"
    result_path = tmp_path / "result.json"
    proc = _worker(lab, "run", 0, record_dir, result=result_path)
    assert proc.returncode == 0, proc.stderr

    # Positive control: the untouched record verifies complete.
    verified = _worker(lab, "verify", 0, record_dir, result=tmp_path / "verify.json")
    assert verified.returncode == 0, verified.stderr
    assert json.loads(verified.stdout)["status"] == "PASS"

    # Two executions of the same node: exactly one call of each phase.
    duplicated = tmp_path / "duplicated"
    _copy_build(record_dir, duplicated)
    _duplicate_phase_rows(duplicated, assignment[0])
    packet = _packet(duplicated)
    assert packet["terminal"]["state"] == "complete" and packet["seal"]["kind"] == "complete"
    refused = _worker(lab, "verify", 0, duplicated, result=tmp_path / "duplicated.json")
    assert refused.returncode == 2
    assert f"duplicate-phase-execution:{assignment[0]}:call=2" in refused.stderr
    assert len(refused.stderr) < 2048, "a refusal names the cause inside a bounded reason"
    assert not (tmp_path / "duplicated.json").exists()

    # An unexpected test id that no assignment owns.
    ghosted = tmp_path / "ghosted"
    _copy_build(record_dir, ghosted)
    _append_ghost_node(ghosted)
    refused = _worker(lab, "verify", 0, ghosted, result=tmp_path / "ghosted.json")
    assert refused.returncode == 2
    assert f"unexpected-test-id:{GHOST_NODEID}" in refused.stderr

    # An assigned node the record never collected, as a deselection would leave it.
    dropped = tmp_path / "dropped"
    _copy_build(record_dir, dropped)
    _drop_node(dropped, assignment[1])
    refused = _worker(lab, "verify", 0, dropped, result=tmp_path / "dropped.json")
    assert refused.returncode == 2
    assert f"missing-test-id:{assignment[1]}" in refused.stderr

    # A record produced under another run attempt.
    refused = _worker(lab, "verify", 0, record_dir, attempt="2")
    assert refused.returncode == 2
    assert "attempt" in refused.stderr


def test_scenario_4_stale_assignment_is_refused_before_execution(tmp_path):
    """T010 [US2-S4]: changed collection refuses and no test runs."""
    lab = _lab(tmp_path, TWO_MODULE_SUITE, workers=1)
    (lab.repo_root / "test_late.py").write_text("def test_late():\n    pass\n")
    record_dir = tmp_path / "stale-record"
    proc = _worker(lab, "run", 0, record_dir)
    assert proc.returncode == 2
    assert "inventory" in proc.stderr or "membership" in proc.stderr
    assert not record_dir.exists() or not any(record_dir.iterdir()), "nothing may run on a stale assignment"


@pytest.mark.parametrize("corruption", [
    "raw_session_failure", "negative_duration", "nan_duration", "infinite_duration",
    "duplicate_raw_key", "unknown_raw_field", "serial_stale_digest",
    "serial_failure_resealed", "serial_missing_other_partition", "serial_collection_mismatch",
    "child_path_traversal", "child_symlink_escape", "events_symlink_escape",
    "malformed_events_block", "partition_session_null", "serial_collection_null",
    "serial_run_inputs_null", "huge_duration",
])
def test_raw_and_serial_evidence_fail_closed(tmp_path, corruption):
    """Operator-observed draft gaps: real positive, then one private mutation.

    Preserve independent process/phase facts and validate the entire serial
    reference before using it as an oracle for one assigned partition.
    """
    import shutil

    lab = _lab(tmp_path / "fixture", TWO_MODULE_SUITE, workers=2)
    record = tmp_path / "record"
    positive = _worker(lab, "run", 0, record, result=tmp_path / "positive.json")
    assert positive.returncode == 0, positive.stderr
    assert json.loads(positive.stdout)["status"] == "PASS"
    assigned = set(_signatures(record))
    unassigned = set(lab.order) - assigned
    assert assigned and unassigned
    copied = tmp_path / "mutated"
    shutil.copytree(record, copied)
    serial = tmp_path / "serial-mutated"
    shutil.copytree(lab.serial_dir, serial)
    changed_lab = dataclasses.replace(lab, serial_dir=serial)

    def write_rows(directory, rows):
        (directory / "events.jsonl").write_text(
            "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows)
        )

    def change_packet(directory, mutate):
        packet = _packet(directory)
        mutate(packet)
        packet.pop("seal", None)
        body = json.dumps(packet, sort_keys=True, indent=2) + "\n"
        packet["seal"] = {"kind": "complete", "packet_sha256": hashlib.sha256(body.encode()).hexdigest()}
        (directory / "packet.json").write_text(json.dumps(packet, sort_keys=True, indent=2) + "\n")

    if corruption in ("partition_session_null", "serial_collection_null", "serial_run_inputs_null"):
        if corruption == "partition_session_null":
            change_packet(copied, lambda p: p["phases"].update(session=None))
        elif corruption == "serial_collection_null":
            change_packet(serial, lambda p: p["phases"].update(collection=None))
        else:
            change_packet(serial, lambda p: p["identity"].update(run_inputs=None))
    elif corruption in ("raw_session_failure", "negative_duration", "nan_duration", "infinite_duration", "huge_duration", "unknown_raw_field"):
        rows = _read_events(copied)
        if corruption == "raw_session_failure":
            next(row for row in rows if row["event"] == "sessionfinish")["exitstatus"] = 1
        else:
            row = next(row for row in rows if row["event"] == "phase")
            if corruption == "unknown_raw_field":
                row["unrecognized_control_field"] = True
            else:
                row["duration_ms"] = {
                    "negative_duration": -1, "nan_duration": float("nan"),
                    "infinite_duration": float("inf"), "huge_duration": 10**500,
                }[corruption]
        write_rows(copied, rows)
        _reseal(copied)
    elif corruption == "duplicate_raw_key":
        lines = (copied / "events.jsonl").read_text().splitlines()
        index = next(i for i, line in enumerate(lines) if json.loads(line)["event"] == "phase")
        lines[index] = '{"outcome":"failed",' + lines[index][1:]
        (copied / "events.jsonl").write_text("\n".join(lines) + "\n")
        _reseal(copied)
    elif corruption.startswith("serial_"):
        rows = _read_events(serial)
        if corruption in ("serial_stale_digest", "serial_failure_resealed"):
            next(row for row in rows if row["event"] == "sessionfinish")["exitstatus"] = 1
        elif corruption == "serial_missing_other_partition":
            rows = [row for row in rows if row.get("nodeid") not in unassigned]
        else:
            next(row for row in rows if row["event"] == "collection")["nodeids"] = sorted(assigned)
        write_rows(serial, rows)
        if corruption != "serial_stale_digest":
            _reseal(serial)
    elif corruption in ("child_path_traversal", "child_symlink_escape"):
        child = copied / _packet(copied)["artifacts"]["child_output"]["path"]
        external = tmp_path / "outside-child.txt"
        external.write_bytes(child.read_bytes())
        if corruption == "child_path_traversal":
            change_packet(copied, lambda p: p["artifacts"]["child_output"].update(path="../outside-child.txt"))
        else:
            child.unlink()
            child.symlink_to(external)
    elif corruption == "events_symlink_escape":
        events = copied / "events.jsonl"
        external = tmp_path / "outside-events.jsonl"
        external.write_bytes(events.read_bytes())
        events.unlink()
        events.symlink_to(external)
    else:
        change_packet(copied, lambda p: p["artifacts"].update(events=None))

    checked = _worker(changed_lab, "verify", 0, copied, result=tmp_path / "negative.json")
    assert checked.returncode != 0, f"{corruption} was accepted: {checked.stdout}"
    assert "Traceback" not in checked.stderr, checked.stderr
    refusal = json.loads(checked.stdout)
    assert refusal["status"] in ("REFUSED", "FAIL", "INCOMPLETE")
    assert refusal.get("errors") or refusal.get("reasons")
