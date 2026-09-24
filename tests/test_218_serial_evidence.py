"""Acceptance tests for the US1 serial pytest evidence recorder."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


RECORD_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ci_evidence" / "record_serial.py"
IDENTITY_SCHEMA = "ergane.ci_evidence.identity/1"


def _suite(tmp_path: Path, source: str) -> Path:
    directory = tmp_path / "suite"
    directory.mkdir(parents=True)
    (directory / "test_serial.py").write_text(source, encoding="utf-8")
    return directory


def _identity_file(tmp_path: Path, **overrides: object) -> Path:
    identity = {
        "repository": "example/repository",
        "checkout_sha": "a" * 40,
        "source_head": "feature/source-head",
        "event_sha": "b" * 40,
        "workflow": {"name": "test", "id": "11"},
        "run": {"id": "22", "attempt": "1"},
        "job": {"name": "test", "id": "33"},
    }
    identity.update(overrides)
    path = tmp_path / "identity.json"
    path.write_text(
        json.dumps({"schema_version": IDENTITY_SCHEMA, "identity": identity}),
        encoding="utf-8",
    )
    return path


def _record(
    tmp_path: Path,
    suite: Path,
    *,
    timeout: str | None = None,
    cancel_after: str | None = None,
    extra: list[str] | None = None,
) -> tuple[dict[str, object], subprocess.CompletedProcess[str]]:
    output = tmp_path / "packet.json"
    lock = tmp_path / "requirements.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("pytest==8.4.2\n", encoding="utf-8")
    argv = [
        sys.executable,
        str(RECORD_SCRIPT),
        "--output",
        str(output),
        "--repository",
        "example/repository",
        "--checkout-sha",
        "a" * 40,
        "--source-head",
        "feature/source-head",
        "--event-sha",
        "b" * 40,
        "--workflow-name",
        "test",
        "--workflow-id",
        "11",
        "--run-id",
        "22",
        "--attempt-id",
        "1",
        "--job-name",
        "test",
        "--job-id",
        "33",
        "--runner",
        sys.executable,
        "--runner-name",
        "pytest",
        "--runner-arg=-m",
        "--runner-arg=pytest",
        "--dependency-lock",
        str(lock),
        "--working-directory",
        str(suite),
        "--pytest-arg",
        "test_serial.py",
        "--secret",
        "supersecretvalue",
    ]
    if timeout is not None:
        argv += ["--timeout", timeout]
    if cancel_after is not None:
        argv += ["--cancel-after", cancel_after]
    if extra:
        argv += extra
    result = subprocess.run(
        argv,
        capture_output=True,
        text=True,
        check=False,
        cwd=tmp_path,
    )
    if not output.exists():
        return {}, result
    packet = json.loads(output.read_text(encoding="utf-8"))
    return packet, result


def _phase(packet: dict[str, object], nodeid: str, phase: str) -> dict[str, object]:
    matching = [
        result
        for result in packet["results"]
        if result["nodeid"] == nodeid and result["phase"] == phase
    ]
    assert len(matching) == 1, (nodeid, phase, packet["results"])
    return matching[0]


def test_serial_run_retains_inventory_phases_status_and_summary(tmp_path: Path) -> None:
    suite = _suite(
        tmp_path,
        """import pytest

@pytest.fixture
def value():
    yield 1

@pytest.mark.skip(reason="known skip")
def test_skip():
    assert False

@pytest.mark.xfail(strict=True, reason="known xfail")
def test_xfail():
    assert False

@pytest.mark.xfail(strict=True, reason="known strict xpass")
def test_xpass_strict():
    assert True

@pytest.mark.xfail(strict=False, reason="known lenient xpass")
def test_xpass_lenient():
    assert True

def test_pass(value):
    assert value == 1

@pytest.fixture
def broken_after_call():
    yield
    raise AssertionError("known teardown failure")

def test_teardown_failure(broken_after_call):
    assert True
""",
    )
    control = subprocess.run(
        [sys.executable, "-m", "pytest", "test_serial.py", "-q"],
        capture_output=True,
        text=True,
        check=False,
        cwd=suite,
    )
    packet, result = _record(tmp_path, suite)

    assert result.returncode == 0
    assert packet["schema_version"] == "ergane.ci_evidence.serial_record/1"
    assert [item["nodeid"] for item in packet["inventory"]] == [
        "test_serial.py::test_skip",
        "test_serial.py::test_xfail",
        "test_serial.py::test_xpass_strict",
        "test_serial.py::test_xpass_lenient",
        "test_serial.py::test_pass",
        "test_serial.py::test_teardown_failure",
    ]
    assert _phase(packet, "test_serial.py::test_pass", "setup")["outcome"] == "passed"
    assert _phase(packet, "test_serial.py::test_pass", "call")["outcome"] == "passed"
    assert _phase(packet, "test_serial.py::test_pass", "teardown")["outcome"] == "passed"
    assert _phase(packet, "test_serial.py::test_skip", "setup")["outcome"] == "skipped"
    assert _phase(packet, "test_serial.py::test_xfail", "call")["outcome"] == "skipped"
    assert _phase(packet, "test_serial.py::test_xfail", "call")["wasxfail"] is True
    assert _phase(packet, "test_serial.py::test_xpass_strict", "call")["outcome"] == "failed"
    assert _phase(packet, "test_serial.py::test_xpass_strict", "call")["wasxfail"] is True
    assert _phase(packet, "test_serial.py::test_xpass_lenient", "call")["outcome"] == "passed"
    assert _phase(packet, "test_serial.py::test_xpass_lenient", "call")["wasxfail"] is True
    assert _phase(packet, "test_serial.py::test_teardown_failure", "teardown")["outcome"] == "failed"
    assert all(value >= 0 for value in packet["phase_durations"].values())
    assert packet["phase_durations"]["collection"] >= 0
    assert packet["final_status"] == "complete_failure"
    assert packet["terminal"]["status"] == "failed"
    assert packet["terminal"]["exit_code"] == control.returncode == 1
    assert packet["summary"]["inventory_count"] == 6
    assert packet["summary"]["passed"] is False
    assert packet["summary"]["phase_outcomes"]["call"]["passed"] == 3
    assert packet["summary"]["phase_outcomes"]["call"]["failed"] == 1
    assert packet["summary"]["phase_outcomes"]["call"]["skipped"] == 1
    assert "skip" in packet["inventory"][0]["markers"]
    assert "xfail" in packet["inventory"][1]["markers"]
    assert packet["summary"]["phase_outcomes"]["teardown"]["failed"] == 1
    assert packet["summary"]["full_artifacts"]


def _failure_suite(kind: str) -> str:
    if kind == "setup_failure":
        return """import pytest

def test_pass():
    assert True

@pytest.fixture
def failing_setup():
    raise AssertionError("known setup failure")

def test_setup_failure(failing_setup):
    assert True
"""
    if kind == "teardown_failure":
        return """import pytest

def test_pass():
    assert True

@pytest.fixture
def broken():
    yield
    raise AssertionError("known teardown failure")

def test_teardown_failure(broken):
    assert True
"""
    if kind in {"timeout", "cancel"}:
        return """import time

def test_pass():
    assert True

def test_slow():
    time.sleep(2)
"""
    return """def test_pass():
    assert True
"""


def test_failure_and_interruption_packets_cannot_become_green(tmp_path: Path) -> None:
    for kind in ("setup_failure", "teardown_failure", "collection_error"):
        if kind == "collection_error":
            suite = tmp_path / f"{kind}-suite"
            suite.mkdir(parents=True)
            (suite / "test_serial.py").write_text("def broken(:\n", encoding="utf-8")
            (suite / "test_other.py").write_text("def test_pass():\n    assert True\n", encoding="utf-8")
        else:
            suite = _suite(tmp_path / kind, _failure_suite(kind))
        packet, result = _record(tmp_path / kind, suite)
        assert result.returncode == 0
        assert packet["final_status"] != "complete_success"
        assert packet["summary"]["passed"] is False
        assert packet["terminal"]["status"] in {"failed", "incomplete"}
        if kind != "collection_error":
            assert packet["summary"]["phase_outcomes"]["call"]["passed"] >= 1
        if kind == "setup_failure":
            assert packet["summary"]["phase_outcomes"]["setup"]["failed"] == 1
        if kind == "teardown_failure":
            assert packet["summary"]["phase_outcomes"]["teardown"]["failed"] == 1
        if kind == "collection_error":
            assert packet["summary"]["collection_error_count"] == 1

    interrupted = tmp_path / "interrupted"
    for mode, option in (("timeout", "--timeout"), ("cancel", "--cancel-after")):
        suite = _suite(interrupted / mode, _failure_suite(mode))
        packet, result = _record(
            interrupted / mode,
            suite,
            **({"timeout": "0.2"} if mode == "timeout" else {"cancel_after": "0.2"}),
        )
        assert result.returncode == 0
        assert packet["final_status"] == "incomplete"
        assert packet["summary"]["passed"] is False
        assert packet["summary"]["phase_outcomes"]["call"]["passed"] == 1
        assert packet["terminal"]["interrupted"] is True
        assert "completion_seal" not in packet["terminal"]


def test_schema_binds_identity_and_refuses_conflicts(tmp_path: Path) -> None:
    suite = _suite(tmp_path, "def test_pass():\n    assert True\n")
    packet, result = _record(tmp_path, suite)
    identity = packet["identity"]
    assert identity["checkout_sha"] == "a" * 40
    assert identity["source_head"] == "feature/source-head"
    assert identity["event_sha"] == "b" * 40
    assert identity["workflow"] == {"name": "test", "id": "11"}
    assert identity["run"] == {"id": "22", "attempt": "1"}
    assert identity["job"] == {"name": "test", "id": "33"}
    assert packet["tool_versions"]["pytest"] is not None
    assert packet["tool_versions"]["python"]
    assert packet["dependency_lock"]["sha256"]
    assert packet["runner"]["name"] == "pytest"

    conflict = _identity_file(tmp_path, event_sha="c" * 40)
    output = tmp_path / "conflict-packet.json"
    result = subprocess.run(
        [
            sys.executable,
            str(RECORD_SCRIPT),
            "--output",
            str(output),
            "--repository",
            "example/repository",
            "--checkout-sha",
            "a" * 40,
            "--source-head",
            "feature/source-head",
            "--event-sha",
            "b" * 40,
            "--workflow-name",
            "test",
            "--workflow-id",
            "11",
            "--run-id",
            "22",
            "--attempt-id",
            "1",
            "--job-name",
            "test",
            "--job-id",
            "33",
            "--runner",
            sys.executable,
            "--runner-name",
            "pytest",
            "--dependency-lock",
            str(tmp_path / "requirements.lock"),
            "--working-directory",
            str(suite),
            "--identity-file",
            str(conflict),
        ],
        capture_output=True,
        text=True,
        check=False,
        cwd=tmp_path,
    )
    assert result.returncode != 0
    assert "identity conflicts" in result.stderr
    assert not output.exists()


def test_secrets_excluded_and_summary_references_hashed_artifacts(tmp_path: Path) -> None:
    suite = _suite(
        tmp_path,
        """def test_secret_diagnostics():
    print("api_token=supersecretvalue")
    raise AssertionError("api_token=supersecretvalue")
""",
    )
    packet, result = _record(tmp_path, suite)
    assert result.returncode == 0
    assert packet["final_status"] == "complete_failure"
    artifact_paths = [Path(item["path"]) for item in packet["summary"]["full_artifacts"]]
    assert artifact_paths
    for path in artifact_paths:
        assert path.is_file()
        assert "supersecretvalue" not in path.read_text(encoding="utf-8")
        assert packet["summary"]["full_artifacts"][artifact_paths.index(path)]["sha256"]
    packet_text = json.dumps(packet)
    assert "supersecretvalue" not in packet_text
