"""218-US1: a serial run retains every phase and its actual identity.

US1 builds the serial recorder as two owning halves: ``pytest_record.py``
observes pytest phases into durable per-phase reports and owns none of the
verdicts; ``record_serial.py`` owns the real process exit, the declared
identity and the completion seal, because a plugin cannot certify its own
process succeeded.

Every disposable suite, record directory and marker file lives under this
test's own ``tmp_path``; nothing here asserts on ambient host state
(constitution II).  Interruption readiness is taken from the recorder's
durable event evidence (a marker the hook touches only after at least one
passing call-phase report is fsynced), never from elapsed time since launch.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
WRAPPER = REPO_ROOT / "scripts" / "ci_evidence" / "record_serial.py"
SCHEMA = "ergane.ci-evidence.serial/1"
CHECKOUT_SHA = "a" * 40
SOURCE_HEAD = "b" * 40
EVENT_SHA = "c" * 40
EXCERPT_BOUND = 2048

HAPPY_SUITE = (
    "import pytest\n"
    "\n"
    "\n"
    "@pytest.fixture(autouse=True)\n"
    "def _phase_witness():\n"
    "    yield\n"
    "\n"
    "\n"
    "def test_pass():\n"
    "    assert True\n"
    "\n"
    "\n"
    '@pytest.mark.skip(reason="not today")\n'
    "def test_skip():\n"
    "    assert False\n"
    "\n"
    "\n"
    '@pytest.mark.xfail(strict=True, reason="known")\n'
    "def test_xfail():\n"
    "    assert False\n"
    "\n"
    "\n"
    '@pytest.mark.xfail(strict=False, reason="loose")\n'
    "def test_xpass():\n"
    "    assert True\n"
)

FAILURE_SUITES = {
    "setup_fail": (
        "import pytest\n"
        "\n"
        "\n"
        "@pytest.fixture\n"
        "def bomb():\n"
        "    raise RuntimeError('setup boom')\n"
        "\n"
        "\n"
        "def test_setup_fail(bomb):\n"
        "    pass\n"
    ),
    "teardown_fail": (
        "import pytest\n"
        "\n"
        "\n"
        "@pytest.fixture\n"
        "def bomb():\n"
        "    yield\n"
        "    raise RuntimeError('teardown boom')\n"
        "\n"
        "\n"
        "def test_teardown_fail(bomb):\n"
        "    assert True\n"
    ),
    "collection_error": (
        "import nonexistent_module_ci_evidence_218\n"
        "\n"
        "\n"
        "def test_never_collected():\n"
        "    pass\n"
    ),
}


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_suite(suite: Path, body: str) -> Path:
    suite.mkdir(parents=True)
    (suite / "test_serial.py").write_text(body)
    return suite


def _run_control(suite: Path, *flags: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", *flags, str(suite)],
        capture_output=True,
        text=True,
        timeout=300,
    )


def _collect_control(suite: Path) -> list[str]:
    proc = _run_control(suite, "--collect-only")
    return [line.strip() for line in proc.stdout.splitlines() if "::" in line]


def _run_recorder(
    record_dir: Path,
    suite: Path,
    *extra: str,
    pytest_args: tuple[str, ...] = ("-q",),
    timeout: float = 300.0,
) -> subprocess.CompletedProcess:
    command = [
        sys.executable,
        str(WRAPPER),
        "--record-dir",
        str(record_dir),
        "--repo",
        "ergane",
        "--checkout-sha",
        CHECKOUT_SHA,
        "--source-head",
        SOURCE_HEAD,
        "--event-sha",
        EVENT_SHA,
        "--workflow",
        "test.yml",
        "--run-id",
        "4",
        "--attempt",
        "1",
        "--job-id",
        "9",
        "--runner",
        "ubuntu-latest",
        "--dependency-lock",
        str(REPO_ROOT / "uv.lock"),
        "--tool-versions",
        "pytest=8.2.0,python=3.11.0",
        *extra,
        *pytest_args,
        str(suite),
    ]
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout)


def _packet(record_dir: Path) -> dict:
    return json.loads((record_dir / "packet.json").read_text(encoding="utf-8"))


def _events(record_dir: Path) -> list[dict]:
    text = (record_dir / "events.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def _by_test_name(inventory: list[dict]) -> dict:
    return {entry["nodeid"].split("::")[-1]: entry for entry in inventory}


def _terminal_not_green(packet: dict, expected_state: str) -> None:
    assert packet["terminal"]["state"] == expected_state
    assert "seal" not in packet


def test_scenario_1_complete_serial_run_retains_every_phase(tmp_path):
    """T001 [US1-S1]: ordered inventory, phases, durations, status, summary.

    Selection, ordering and exit status must match an uninstrumented
    control run of the same disposable suite.
    """
    suite = _write_suite(tmp_path / "suite", HAPPY_SUITE)
    control_exit = _run_control(suite)
    control_nodeids = _collect_control(suite)

    record_dir = tmp_path / "record"
    proc = _run_recorder(record_dir, suite)
    packet = _packet(record_dir)

    assert proc.returncode == control_exit.returncode
    assert packet["schema"] == SCHEMA
    assert packet["terminal"]["state"] == "complete"
    assert packet["seal"]["kind"] == "complete"
    assert packet["process"]["exit_code"] == control_exit.returncode
    assert packet["process"]["duration_ms"] >= 0
    assert packet["phases"]["session"]["observed"] is True
    collection = packet["phases"]["collection"]
    assert collection["nodeids"] == control_nodeids
    assert collection["duration_ms"] >= 0

    inventory = packet["inventory"]
    assert [entry["nodeid"] for entry in inventory] == control_nodeids
    entries = _by_test_name(inventory)
    assert entries["test_pass"]["setup"]["outcome"] == "passed"
    assert entries["test_pass"]["call"]["outcome"] == "passed"
    assert entries["test_pass"]["teardown"]["outcome"] == "passed"
    assert entries["test_skip"]["setup"]["outcome"] == "skipped"
    assert entries["test_skip"]["call_absent_reason"] == "skipped-in-setup"
    assert entries["test_skip"]["teardown"]["outcome"] == "passed"
    xfail = entries["test_xfail"]["call"]
    assert xfail["outcome"] == "skipped"
    assert xfail["wasxfail"] == "known"
    assert xfail["xfail_strict"] is True
    xpass = entries["test_xpass"]["call"]
    assert xpass["outcome"] == "passed"
    assert xpass["wasxfail"] == "loose"
    assert xpass["xfail_strict"] is False

    for entry in inventory:
        for phase in ("setup", "call", "teardown"):
            if phase in entry:
                assert entry[phase]["duration_ms"] >= 0

    summary = packet["summary"]
    assert summary["collected"] == 4
    assert summary["passed"] == 1
    assert summary["skipped"] == 1
    assert summary["xfailed"] == 1
    assert summary["xpassed"] == 1
    assert summary["failed"] == 0
    assert summary["setup_failed"] == 0
    assert summary["teardown_failed"] == 0
    assert summary["collection_errors"] == 0

    events = _events(record_dir)
    monotonic = [event["mono_ns"] for event in events]
    assert monotonic == sorted(monotonic)
    assert [event["event"] for event in events].count("collection") == 1
    assert events[-1]["event"] == "sessionfinish"
    assert events[-1]["exitstatus"] == control_exit.returncode

    artifacts = packet["artifacts"]
    assert artifacts["child_output"]["sha256"] == _sha256_file(
        record_dir / artifacts["child_output"]["path"]
    )
    assert artifacts["events"]["sha256"] == _sha256_file(record_dir / "events.jsonl")


@pytest.mark.parametrize("kind", sorted(FAILURE_SUITES))
def test_scenario_2_failure_fixtures_cannot_become_green(tmp_path, kind):
    """T002 [US1-S2]: a passing call report never upgrades a failed packet."""
    suite = _write_suite(tmp_path / "suite", FAILURE_SUITES[kind])
    control_exit = _run_control(suite)

    record_dir = tmp_path / "record"
    proc = _run_recorder(record_dir, suite)
    packet = _packet(record_dir)

    _terminal_not_green(packet, "failed")
    assert packet["process"]["exit_code"] == control_exit.returncode
    assert packet["phases"]["session"]["observed"] is True
    if kind == "setup_fail":
        entry = _by_test_name(packet["inventory"])["test_setup_fail"]
        assert entry["setup"]["outcome"] == "failed"
        assert entry["call_absent_reason"] == "setup-failed"
        assert packet["summary"]["setup_failed"] == 1
    elif kind == "teardown_fail":
        entry = _by_test_name(packet["inventory"])["test_teardown_fail"]
        assert entry["call"]["outcome"] == "passed"
        assert entry["teardown"]["outcome"] == "failed"
        assert packet["summary"]["teardown_failed"] == 1
        assert packet["summary"]["passed"] == 1
    else:
        assert packet["inventory"] == []
        assert packet["phases"]["collection"]["nodeids"] == []
        assert packet["summary"]["collection_errors"] == 1
        assert any(
            reason.startswith("collection-error:")
            for reason in packet["terminal"]["reasons"]
        )


def test_scenario_3_identity_binds_separately_and_refuses_conflict(tmp_path):
    """T003 [US1-S3]: declared identity is bound field by field."""
    suite = _write_suite(tmp_path / "suite", HAPPY_SUITE)
    record_dir = tmp_path / "record"
    proc = _run_recorder(record_dir, suite)
    assert proc.returncode == 0

    identity = _packet(record_dir)["identity"]
    assert set(identity) == {
        "schema",
        "repository",
        "checkout_sha",
        "source_head",
        "event_sha",
        "workflow",
        "run_id",
        "attempt",
        "job_id",
        "runner",
        "dependency_lock",
        "tool_versions",
        "run_inputs",
    }
    assert identity["repository"] == "ergane"
    assert identity["checkout_sha"] == CHECKOUT_SHA
    assert identity["source_head"] == SOURCE_HEAD
    assert identity["event_sha"] == EVENT_SHA
    assert identity["workflow"] == "test.yml"
    assert identity["run_id"] == "4"
    assert identity["attempt"] == "1"
    assert identity["job_id"] == "9"
    assert identity["runner"] == "ubuntu-latest"
    assert identity["dependency_lock"]["sha256"] == _sha256_file(
        REPO_ROOT / "uv.lock"
    )
    assert identity["tool_versions"] == {"pytest": "8.2.0", "python": "3.11.0"}
    assert identity["run_inputs"]["pytest_args"] == ["-q", str(suite)]

    store = tmp_path / "identity-store.json"
    first = _run_recorder(tmp_path / "record-1", suite, "--identity-store", str(store))
    assert first.returncode == 0
    key = "test.yml/4/1/9"
    binding = json.loads(store.read_text(encoding="utf-8"))["bindings"][key]
    assert binding["checkout_sha"] == CHECKOUT_SHA

    conflict = _run_recorder(
        tmp_path / "record-2",
        suite,
        "--source-head",
        "d" * 40,
        "--identity-store",
        str(store),
    )
    assert conflict.returncode == 2
    assert "conflicting identity" in conflict.stderr
    assert not (tmp_path / "record-2" / "packet.json").exists()
    assert not (tmp_path / "record-2" / "events.jsonl").exists()
    assert (
        json.loads(store.read_text(encoding="utf-8"))["bindings"][key]["source_head"]
        == SOURCE_HEAD
    )

    malformed = _run_recorder(tmp_path / "record-3", suite, "--checkout-sha", "not-a-sha")
    assert malformed.returncode == 2
    assert "refusal" in malformed.stderr


def test_scenario_4_interrupted_output_and_secret_diagnostics(tmp_path):
    """T004 [US1-S4]: interruption is armed on durable readiness evidence.

    The fixture polls the recorder's ready marker — written only after a
    passing call-phase report is fsynced — and the wrapper then applies a
    real armed timeout while later work is still incomplete.  The packet
    must lack the completion seal, keep the observed passing call, exclude
    the declared secret, and reference the full output artifact by hash.
    """
    suite = tmp_path / "suite"
    suite.mkdir()
    (suite / "test_interrupted.py").write_text(
        "import time\n"
        "\n"
        "\n"
        "def test_ready():\n"
        "    print('token=s3cr3t-token-value')\n"
        "    assert True\n"
        "\n"
        "\n"
        "def test_hangs():\n"
        "    time.sleep(300)\n"
    )
    ready = tmp_path / "ready.marker"
    record_dir = tmp_path / "record"

    command = [
        sys.executable,
        str(WRAPPER),
        "--record-dir",
        str(record_dir),
        "--repo",
        "ergane",
        "--checkout-sha",
        CHECKOUT_SHA,
        "--source-head",
        SOURCE_HEAD,
        "--event-sha",
        EVENT_SHA,
        "--workflow",
        "test.yml",
        "--run-id",
        "4",
        "--attempt",
        "1",
        "--job-id",
        "9",
        "--runner",
        "ubuntu-latest",
        "--dependency-lock",
        str(REPO_ROOT / "uv.lock"),
        "--tool-versions",
        "pytest=8.2.0,python=3.11.0",
        "--redact",
        "s3cr3t-token-value",
        "--ready-file",
        str(ready),
        "--arm-timeout-on",
        str(ready),
        "--armed-timeout-seconds",
        "2",
        "--timeout-seconds",
        "60",
        "-q",
        "-s",
        str(suite),
    ]
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    deadline = time.monotonic() + 30
    while not ready.exists():
        assert time.monotonic() < deadline, "recorder never observed a passing call"
        assert proc.poll() is None, proc.communicate()
        time.sleep(0.02)
    proc.wait(timeout=120)

    packet = _packet(record_dir)
    packet_text = json.dumps(packet)
    assert proc.returncode != 0
    assert packet["process"]["status"] == "timeout"
    _terminal_not_green(packet, "incomplete")
    assert packet["phases"]["session"]["observed"] is False

    entries = _by_test_name(packet["inventory"])
    assert entries["test_ready"]["call"]["outcome"] == "passed"
    assert entries["test_hangs"].get("call") is None
    assert entries["test_hangs"]["call_absent_reason"] == "process-terminated"
    assert packet["summary"]["passed"] == 1
    assert packet["summary"]["collected"] == 2

    artifact = packet["artifacts"]["child_output"]
    artifact_path = record_dir / artifact["path"]
    artifact_bytes = artifact_path.read_bytes()
    assert artifact["bytes"] == len(artifact_bytes)
    assert artifact["sha256"] == hashlib.sha256(artifact_bytes).hexdigest()
    artifact_text = artifact_bytes.decode("utf-8", "replace")
    assert "s3cr3t-token-value" not in packet_text
    assert "s3cr3t-token-value" not in artifact_text
    assert "[REDACTED]" in artifact_text
    assert artifact["redacted"] is True
    assert artifact["excerpt_bytes"] <= EXCERPT_BOUND
