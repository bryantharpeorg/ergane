from __future__ import annotations

import json
import shutil
import subprocess
import sys
import copy
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "ci_evidence" / "compare_validator.py"
BASELINE_REVISION = "787ba8503855dca30a5b67c39feca463d0663666"
BASELINE_MODELS_SHA = "1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e"
PARITY_SCHEMA = "ergane.ci-evidence.validator-parity/1"
PROFILE_SCHEMA = "ergane.ci-evidence.validator-profile-pair/1"
QUALIFICATION_SCHEMA = "ergane.ci-evidence.validator-qualification/1"


def _run(*args: str | Path, cwd: Path = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=900,
    )


@pytest.fixture(scope="module")
def target(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("validator-target")
    target = root / "target"
    target.mkdir()
    for name in (
        "factory",
        "specs",
        "scripts",
        "tests",
        "docs",
        "pyproject.toml",
        "uv.lock",
        ".python-version",
        "ergane.yaml",
        "personas.yaml",
    ):
        source = REPO_ROOT / name
        if source.is_dir():
            subprocess.run(["cp", "-a", str(source), str(target / name)], check=True)
        elif source.is_file():
            target.joinpath(name).write_bytes(source.read_bytes())
    subprocess.run(["git", "init", "-q"], cwd=target, check=True)
    subprocess.run(["git", "add", "-A"], cwd=target, check=True)
    subprocess.run(
        ["git", "-c", "user.name=fixture", "-c", "user.email=t@example.test", "commit", "-qm", "candidate"],
        cwd=target,
        check=True,
    )
    (target / "unrelated-marker.txt").write_text("preserve me\n")
    return target


def _work(target: Path) -> Path:
    return target / ".us2-work"


def _members(target: Path) -> list[str]:
    return sorted(path.name for path in (target / "specs").iterdir() if path.is_dir() and (path / "spec.md").is_file())


def _clean_work(target: Path) -> None:
    work = _work(target)
    if work.exists():
        shutil.rmtree(work)
    work.mkdir()


def _parity(target: Path, output: Path, *members: str):
    arguments = [
        "parity", "--target", target, "--baseline-revision", BASELINE_REVISION,
        "--baseline-repository", REPO_ROOT, "--work-dir", _work(target), "--output", output,
    ]
    if members:
        arguments.extend(("--members", *members))
    return _run(*arguments)


def test_scenario_1_full_corpus_repeats_without_mutation(target: Path) -> None:
    before_work = _work(target)
    _clean_work(target)
    before = _members(target)
    sentinels = {
        "unrelated": (target / "unrelated-marker.txt").read_bytes(),
        "models": (target / "factory" / "roadmap" / "models.py").read_bytes(),
    }
    output = before_work / "parity.json"
    first = _parity(target, output)
    assert first.returncode == 0, first.stdout + first.stderr
    document = json.loads(output.read_text(encoding="utf-8"))
    reference, candidate = document["reference"], document["candidate"]
    assert document["corpus"]["members"] == before
    assert document["corpus"]["member_count"] == len(before)
    assert reference["revision"] == BASELINE_REVISION
    assert reference["source_sha256"] == BASELINE_MODELS_SHA
    assert reference["store"] != candidate["store"]
    assert reference["anchor"] != candidate["anchor"]
    assert reference["process_id"] != candidate["process_id"]
    required = {"refusals", "advisories", "information", "skipped", "checked", "findings", "judge_evidence"}
    assert all(
        row["agreement"]
        and row["reference"]["streams"] == row["candidate"]["streams"]
        and all(required <= set(side["report"]) for side in (row["reference"], row["candidate"]))
        for row in document["executions"]
    )
    assert output.is_relative_to(_work(target))
    first_inputs = json.loads((before_work / "input-manifest.json").read_text(encoding="utf-8"))
    members = document["corpus"]["members"][:3]
    repeated = _parity(target, before_work / "parity-repeat.json", *members)
    assert repeated.returncode == 0, repeated.stdout + repeated.stderr
    repeat_inputs = json.loads((before_work / "input-manifest.json").read_text(encoding="utf-8"))
    for side in ("reference", "candidate"):
        first_side, repeat_side = first_inputs[side], repeat_inputs[side]
        assert repeat_side == {
            **first_side,
            "members": first_side["members"][:3],
            "spec_sha256": {
                member: first_side["spec_sha256"][member]
                for member in first_side["members"][:3]
            },
        }
    assert repeat_inputs["reference"]["anchor_sha256"] == repeat_inputs["candidate"]["anchor_sha256"]
    assert all(not (_work(target) / side / ".us2-work").exists() for side in ("reference", "candidate"))
    assert (target / "unrelated-marker.txt").read_bytes() == sentinels["unrelated"]
    assert (target / "factory" / "roadmap" / "models.py").read_bytes() == sentinels["models"]


def test_shallow_baseline_refuses_without_origin_and_recovers_from_declaration(
    tmp_path: Path, target: Path
) -> None:
    shallow = tmp_path / "shallow"
    subprocess.run(
        ["git", "clone", "--depth", "1", f"file://{target}", str(shallow)],
        check=True,
        capture_output=True,
        text=True,
    )
    probe = subprocess.run(
        ["git", "-C", str(shallow), "cat-file", "-t", BASELINE_REVISION],
        capture_output=True,
        text=True,
    )
    assert probe.returncode != 0
    work = shallow / ".us2-work"
    work.mkdir()
    arguments = ("parity", "--target", shallow, "--baseline-revision", BASELINE_REVISION, "--work-dir", work, "--output", work / "absent.json", "--members", "001-usage-tracking")
    absent = _run(*arguments)
    assert absent.returncode == 2, absent.stdout + absent.stderr
    assert "baseline revision 787b" in absent.stderr
    assert "baseline-repository" in absent.stderr

    result = _run(*arguments, "--baseline-repository", REPO_ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    document = json.loads((work / "absent.json").read_text(encoding="utf-8"))
    assert document["reference"]["revision"] == BASELINE_REVISION
    assert document["reference"]["source_sha256"] == BASELINE_MODELS_SHA


def test_scenario_2_deliberate_corruptions_fail_individually(
    tmp_path: Path, target: Path
) -> None:
    _clean_work(target)
    work = _work(target)
    result = _parity(
        target,
        work / "controls.json",
        "001-usage-tracking",
        "003-merge-queue",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    document = json.loads((work / "controls.json").read_text(encoding="utf-8"))
    reference = document["executions"][0]["reference"]
    candidate = document["executions"][0]["candidate"]
    assert reference is not candidate
    assert reference["tree"] != candidate["tree"]
    for corruption in ("severity", "missing-layer", "invented-finding", "removed-member"):
        audit = _run(
            "audit",
            "--comparison",
            str(work / "controls.json"),
            "--corrupt",
            corruption,
        )
        assert audit.returncode == 1, audit.stdout + audit.stderr
        assert corruption in audit.stderr


def _profile_pair(tmp_path: Path, target: Path, output: Path) -> dict:
    _clean_work(target)
    specs_root = tmp_path / "profile-corpus"
    for name, body in (
        ("000-cacheable", "---\nstate: ready\n---\n\n# cacheable profile workload\n"),
        ("001-cacheable-repeat", "---\nstate: ready\n---\n\n# repeated cache workload\n"),
    ):
        (specs_root / name).mkdir(parents=True)
        (specs_root / name / "spec.md").write_text(body)
    result = _run(
        "profiles",
        "--target",
        target,
        "--baseline-revision",
        BASELINE_REVISION,
        "--baseline-repository",
        REPO_ROOT,
        "--work-dir",
        _work(target),
        "--output",
        output,
        "--specs-root",
        specs_root,
        "--observations",
        "3",
        "--members",
        "000-cacheable",
        "001-cacheable-repeat",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(output.read_text(encoding="utf-8"))


def test_scenario_3_profile_reduction_and_later_row_controls(
    tmp_path: Path, target: Path
) -> None:
    work = _work(target)
    output = work / "profiles.json"
    document = _profile_pair(tmp_path, target, output)
    assert document["schema"] == PROFILE_SCHEMA
    assert len(document["reference_observations"]) == 3
    assert len(document["candidate_observations"]) == 3
    assert document["corpus"]["member_count"] == 2
    assert document["identity"]["reference_revision"] == BASELINE_REVISION
    assert document["reduction"]["yaml_parses"] is True
    assert document["reduction"]["raw_file_reads"] is False
    assert "30 percent" not in output.read_text(encoding="utf-8")
    for side in ("reference", "candidate"):
        rows = document[f"{side}_observations"]
        assert all(
            row["identity"]["checkout_sha"]
            == document["identity"][f"{side}_revision"]
            for row in rows
        )
        for field in ("corpus", "identity", "environment"):
            assert [row[field] for row in rows] == [rows[0][field]] * 3
        assert "variance_seconds" in rows[0]["time_distribution"]

    for side in ("candidate", "reference"):
        original = output.read_text(encoding="utf-8")
        corrupted_document = copy.deepcopy(document)
        corrupted_document[f"{side}_observations"][1]["environment"][
            "python_version"
        ] = "9.9-fixture"
        output.write_text(json.dumps(corrupted_document), encoding="utf-8")
        changed = _run("audit-profiles", "--profiles", output)
        assert changed.returncode == 1
        assert f"later {side} observation has environment mismatch" in changed.stderr
        output.write_text(original, encoding="utf-8")
        corrupted = _run(
            "audit-profiles",
            "--profiles",
            output,
            "--corrupt-side",
            side,
            "--corrupt-observation",
            "1",
            "--corrupt",
            "corpus",
        )
        assert corrupted.returncode == 1
        assert f"later {side} observation" in corrupted.stderr


def _serial_identity() -> list[str]:
    return [
        "--repo",
        "ergane",
        "--checkout-sha",
        "a" * 40,
        "--source-head",
        "b" * 40,
        "--event-sha",
        "c" * 40,
        "--workflow",
        "test.yml",
        "--run-id",
        "219",
        "--attempt",
        "1",
        "--job-id",
        "9",
        "--runner",
        "ubuntu-latest",
        "--dependency-lock",
        str(REPO_ROOT / "uv.lock"),
        "--run-input",
        "readiness_armed=true",
    ]


def _record(
    record_dir: Path,
    suite: Path,
    *extra: str,
) -> subprocess.CompletedProcess[str]:
    return _run(
        "serial",
        "--record-dir",
        record_dir,
        "--suite",
        suite,
        "--",
        *extra,
    )


def test_scenario_4_phase_failures_hold_and_passing_control_releases(
    tmp_path: Path,
) -> None:
    packets = []
    for phase in ("call", "setup", "teardown"):
        arm_path = tmp_path / f"armed-{phase}"
        suite = tmp_path / f"suite-{phase}"
        suite.mkdir()
        if phase == "setup":
            failure_body = '@pytest.fixture\ndef bomb():\n    os.write(1, b"setup boom\\n")\n    raise RuntimeError("setup boom")\n\n\ndef test_earlier(bomb):\n    pass\n'
        elif phase == "teardown":
            failure_body = '@pytest.fixture\ndef bomb():\n    yield\n    os.write(1, b"teardown boom\\n")\n    raise RuntimeError("teardown boom")\n\n\ndef test_earlier(bomb):\n    pass\n'
        else:
            failure_body = 'def test_earlier():\n    os.write(1, b"call boom\\n")\n    raise AssertionError("call boom")\n'
        (suite / "test_serial.py").write_text(
            "import os\nimport pytest\nimport time\nfrom pathlib import Path\n"
            f"ARM = Path({str(arm_path)!r})\n\n\n"
            + failure_body
            + "\n\ndef test_later_hangs():\n    ARM.touch()\n    while True:\n        time.sleep(.01)\n"
        )
        record = tmp_path / f"record-{phase}"
        result = _record(
            record,
            suite,
            *_serial_identity(),
            "--timeout-seconds", "1", "--armed-timeout-seconds", "0.1",
            "--arm-timeout-on", str(arm_path), "-s",
        )
        assert result.returncode == 0, result.stdout + result.stderr
        packet_path = record / "packet.json"
        packet = json.loads(packet_path.read_text(encoding="utf-8"))
        assert packet["process"]["status"] == "timeout"
        assert packet["terminal"]["state"] == "incomplete"
        assert f"{phase}-failed:" in " ".join(packet["terminal"]["reasons"])
        assert any("process-timeout" == reason for reason in packet["terminal"]["reasons"])
        assert [entry["nodeid"] for entry in packet["inventory"]] == [
            "test_serial.py::test_earlier", "test_serial.py::test_later_hangs"
        ]
        if phase == "setup":
            assert packet["inventory"][0]["setup"]["outcome"] == "failed"
            assert packet["inventory"][0]["call_absent_reason"] == "setup-failed"
            assert packet["inventory"][1]["call_absent_reason"] == "process-terminated"
        elif phase == "call":
            assert packet["inventory"][0]["call"]["outcome"] == "failed"
            assert packet["inventory"][1]["call_absent_reason"] == "process-terminated"
        else:
            assert packet["inventory"][0]["call"]["outcome"] == "passed"
            assert packet["inventory"][0]["teardown"]["outcome"] == "failed"
            assert packet["inventory"][1]["call_absent_reason"] == "process-terminated"
        message = f"{phase} boom"
        raw_output_path = packet["artifacts"]["child_output"]["path"]
        assert message in (record / raw_output_path).read_text(encoding="utf-8")
        packets.append(packet_path)

    failure = _run(
        "qualification",
        "--packets",
        *map(str, packets),
        "--output",
        str(tmp_path / "held.json"),
    )
    assert failure.returncode == 1
    held = json.loads((tmp_path / "held.json").read_text(encoding="utf-8"))
    assert held["schema"] == QUALIFICATION_SCHEMA
    assert held["optimization_released"] is False
    assert held["complete_passing_control"] is False
    assert any(row["timeout"] for row in held["failures"])
    for phase in ("call", "setup", "teardown"):
        rows = [row for row in held["failures"] if row["phase"] == phase]
        assert rows and all(
            f"{phase} boom" in row["assertion"] and row["child_output_sha256"]
            for row in rows
        )

def test_scenario_4_passing_packet_cannot_erase_collection_error(tmp_path: Path) -> None:
    passing_suite = tmp_path / "passing-suite"
    passing_suite.mkdir()
    (passing_suite / "test_serial.py").write_text("def test_complete():\n    assert True\n")
    passing_record = tmp_path / "record-passing"
    passing = _record(passing_record, passing_suite, *_serial_identity())
    assert passing.returncode == 0, passing.stdout + passing.stderr

    collection_suite = tmp_path / "collection-suite"
    collection_suite.mkdir()
    (collection_suite / "test_control.py").write_text(
        "raise RuntimeError('collection boom')\n"
    )
    collection_record = tmp_path / "record-collection"
    collection = _record(collection_record, collection_suite, *_serial_identity())
    assert collection.returncode == 0, collection.stdout + collection.stderr
    packet = json.loads((collection_record / "packet.json").read_text(encoding="utf-8"))
    assert packet["terminal"]["state"] == "failed"
    assert "collection-error:test_control.py" in packet["terminal"]["reasons"]

    combined = _run(
        "qualification",
        "--packets",
        str(passing_record / "packet.json"),
        str(collection_record / "packet.json"),
        "--output",
        str(tmp_path / "combined.json"),
    )
    assert combined.returncode == 1
    held = json.loads((tmp_path / "combined.json").read_text(encoding="utf-8"))
    assert held["complete_passing_control"] is True
    assert held["optimization_released"] is False
    assert any(
        row["phase"] == "collection"
        and row["test"] == "test_control.py"
        and "collection-error:test_control.py" in row["reason"]
        for row in held["failures"]
    )
