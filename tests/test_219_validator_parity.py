"""US2: independent old/new validator parity, profile and qualification."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "ci_evidence" / "compare_validator.py"
BASELINE_REVISION = "787ba8503855dca30a5b67c39feca463d0663666"
BASELINE_MODELS_SHA = "1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e"
MODELS_SOURCE = "factory/roadmap/models.py"
PROFILE_SCHEMA = "ergane.ci-evidence.validator-profile-pair/1"
QUALIFICATION_SCHEMA = "ergane.ci-evidence.validator-qualification/1"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source_hash_at(repo: Path, revision: str, relative: str) -> str:
    return hashlib.sha256(
        subprocess.check_output(["git", "-C", str(repo), "show", f"{revision}:{relative}"])
    ).hexdigest()


def _run(*args: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=900,
    )


def _success(result: subprocess.CompletedProcess[str]) -> None:
    assert result.returncode == 0, result.stdout + result.stderr


def _git(repo: Path, *args: str, check: bool = True) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=check)
    return result.stdout.strip()


def _clone(destination: Path, source: Path, shallow: bool = False) -> None:
    command = ["git", "clone", "--depth", "1"] if shallow else ["git", "clone", "--no-hardlinks"]
    subprocess.run([*command, f"file://{source}", str(destination)], check=True, capture_output=True)


@pytest.fixture(scope="module")
def target(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A disposable git checkout of the current tree and corpus."""
    target = tmp_path_factory.mktemp("validator-target") / "target"
    _clone(target, REPO_ROOT)
    (target / "unrelated-marker.txt").write_text("preserve me\n")
    return target


def _work(target: Path) -> Path:
    return target / ".us2-work"


def _members(target: Path) -> list[str]:
    return sorted(
        path.name
        for path in (target / "specs").iterdir()
        if path.is_dir() and (path / "spec.md").is_file()
    )


def _clean_work(target: Path) -> None:
    work = _work(target)
    work.mkdir(exist_ok=True)
    shutil.rmtree(work / "run-parity", ignore_errors=True)


def _parity(
    target: Path,
    work: Path,
    output: Path,
    *members: str,
    repository: Path | None = REPO_ROOT,
) -> subprocess.CompletedProcess[str]:
    arguments = [
        "parity", "--target", target, "--baseline-revision", BASELINE_REVISION,
        "--work-dir", work, "--output", output,
    ]
    if repository is not None:
        arguments.extend(["--baseline-repository", repository])
    if members:
        arguments.extend(["--members", *members])
    return _run(*arguments)


def _test_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_scenario_1_full_corpus_repeats_without_mutation(target: Path) -> None:
    """T007. Two staged invocations agree and preserve their separate inputs."""
    work = _work(target)
    _clean_work(target)
    members = _members(target)
    sentinel = (target / "unrelated-marker.txt").read_bytes()
    source = (target / MODELS_SOURCE).read_bytes()
    output = work / "parity.json"
    first = _parity(target, work, output)
    _success(first)
    document = _test_json(output)
    assert document["corpus"]["members"] == members
    assert document["corpus"]["member_count"] == len(members)
    reference = document["reference"]
    assert reference["revision"] == BASELINE_REVISION
    assert reference["source_sha256"] == BASELINE_MODELS_SHA
    assert document["candidate"]["source_sha256"] == _sha256(target / MODELS_SOURCE)
    assert reference["store"] != document["candidate"]["store"]
    assert reference["anchor"] != document["candidate"]["anchor"]
    assert reference["process_id"] != document["candidate"]["process_id"]
    assert all(row["agreement"] for row in document["executions"])
    assert all(row["reference"]["streams"] == row["candidate"]["streams"] for row in document["executions"])
    assert output.is_relative_to(work)

    first_inputs = _test_json(work / "input-manifest.json")
    repeated = _parity(target, work, work / "parity-repeat.json", *members[:3])
    _success(repeated)
    repeat_inputs = _test_json(work / "input-manifest.json")
    first_side = first_inputs["reference"]
    for side in ("reference", "candidate"):
        inputs = repeat_inputs[side]
        assert inputs["members"] == first_inputs[side]["members"][:3]
        assert inputs["spec_sha256"] == {
            member: first_inputs[side]["spec_sha256"][member] for member in inputs["members"]
        }
        assert inputs["models_sha256"] == first_inputs[side]["models_sha256"]
        assert inputs["anchor_sha256"] == first_inputs[side]["anchor_sha256"]
    assert repeat_inputs["reference"]["anchor_sha256"] == repeat_inputs["candidate"]["anchor_sha256"]
    assert not (work / "candidate" / ".us2-work").exists()
    assert not (work / "reference" / ".us2-work").exists()
    assert (target / "unrelated-marker.txt").read_bytes() == sentinel
    assert (target / MODELS_SOURCE).read_bytes() == source
    assert output.exists()


def test_scenario_1_all_report_channels_and_streams_agree(tmp_path: Path, target: Path) -> None:
    """T008. Library reports and CLI streams are compared on both revisions."""
    _clean_work(target)
    work = _work(target)
    result = _parity(target, work, work / "channels.json", "001-usage-tracking", "003-merge-queue")
    _success(result)
    document = _test_json(work / "channels.json")
    required = {"refusals", "advisories", "information", "skipped", "checked", "findings", "judge_evidence"}
    for row in document["executions"]:
        for side in ("reference", "candidate"):
            assert required <= set(row[side]["report"])
        assert "stdout_sha256" in row["reference"]["streams"]
        assert "stderr_sha256" in row["candidate"]["streams"]


def test_shallow_baseline_refuses_without_origin_and_recovers_from_declaration(
    tmp_path: Path, target: Path
) -> None:
    """The missing pinned object is refused, not guessed from checkout history."""
    shallow = tmp_path / "shallow"
    _clone(shallow, target, shallow=True)
    assert _git(shallow, "cat-file", "-t", BASELINE_REVISION, check=False) != "commit"
    work = shallow / ".us2-work"
    work.mkdir()
    absent = _parity(shallow, work, work / "absent.json", "001-usage-tracking", repository=None)
    assert absent.returncode == 2, absent.stdout + absent.stderr
    assert "baseline revision 787b" in absent.stderr
    assert "baseline-repository" in absent.stderr

    result = _parity(shallow, work, work / "absent.json", "001-usage-tracking")
    _success(result)
    document = _test_json(work / "absent.json")
    assert document["reference"]["revision"] == BASELINE_REVISION
    assert document["reference"]["source_sha256"] == BASELINE_MODELS_SHA

    full_origin = tmp_path / "full-origin"
    declared = tmp_path / "declared-shallow"
    separate = tmp_path / "separate-target"
    _clone(full_origin, REPO_ROOT)
    _clone(declared, full_origin, shallow=True)
    _clone(separate, full_origin, shallow=True)
    declared_head = _git(declared, "rev-parse", "HEAD")
    separate_head = _git(separate, "rev-parse", "HEAD")
    assert _git(declared, "cat-file", "-t", BASELINE_REVISION, check=False) != "commit"
    assert _git(separate, "cat-file", "-t", BASELINE_REVISION, check=False) != "commit"
    separate_work = separate / ".us2-work"
    separate_work.mkdir()
    two_hop = _parity(
        separate, separate_work, separate_work / "two-hop.json", "001-usage-tracking", repository=declared
    )
    _success(two_hop)
    for repo in (declared, separate):
        assert _git(repo, "cat-file", "-t", BASELINE_REVISION) == "commit"
        assert _source_hash_at(repo, BASELINE_REVISION, MODELS_SOURCE) == BASELINE_MODELS_SHA
    assert _git(declared, "rev-parse", "HEAD") == declared_head
    assert _git(separate, "rev-parse", "HEAD") == separate_head


def test_scenario_2_deliberate_corruptions_fail_individually(tmp_path: Path, target: Path) -> None:
    """T009. Mutating one side cannot pass; reports are independent objects."""
    _clean_work(target)
    work = _work(target)
    result = _parity(target, work, work / "controls.json", "001-usage-tracking", "003-merge-queue")
    _success(result)
    document = _test_json(work / "controls.json")
    reference = document["executions"][0]["reference"]
    candidate = document["executions"][0]["candidate"]
    assert reference is not candidate
    assert reference["tree"] != candidate["tree"]
    for corruption in ("severity", "missing-layer", "invented-finding", "removed-member"):
        audit = _run("audit", "--comparison", work / "controls.json", "--corrupt", corruption)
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
        "profiles", "--target", target, "--baseline-revision", BASELINE_REVISION,
        "--baseline-repository", REPO_ROOT, "--work-dir", _work(target), "--output", output,
        "--specs-root", specs_root, "--observations", "3",
        "--members", "000-cacheable", "001-cacheable-repeat",
    )
    _success(result)
    return _test_json(output)


def test_scenario_3_profile_reduction_and_later_row_controls(tmp_path: Path, target: Path) -> None:
    """T009. Every matched profile row is checked; reduction is bounded."""
    output = _work(target) / "profiles.json"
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
        assert all(row["identity"]["checkout_sha"] == document["identity"][f"{side}_revision"] for row in rows)
        assert [row["corpus"]["source_digest"] for row in rows] == [rows[0]["corpus"]["source_digest"]] * 3
        assert "variance_seconds" in rows[0]["time_distribution"]
        for corruption in ("corpus", "environment"):
            audit = _run(
                "audit-profiles", "--profiles", output, "--corrupt-side", side,
                "--corrupt-observation", "1", "--corrupt", corruption,
            )
            assert audit.returncode == 1, audit.stdout + audit.stderr
            expected = f"later {side} observation"
            assert expected in audit.stderr
            if corruption == "environment":
                assert f"{expected} has environment mismatch" in audit.stderr


def _serial_identity() -> list[str]:
    return [
        "--repo", "ergane", "--checkout-sha", "a" * 40, "--source-head", "b" * 40,
        "--event-sha", "c" * 40, "--workflow", "test.yml", "--run-id", "219",
        "--attempt", "1", "--job-id", "9", "--runner", "ubuntu-latest",
        "--dependency-lock", str(REPO_ROOT / "uv.lock"), "--run-input", "readiness_armed=true",
    ]


def _record(record_dir: Path, suite: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return _run("serial", "--record-dir", record_dir, "--suite", suite, "--", *extra)


def _qualification(output: Path, *packets: Path) -> subprocess.CompletedProcess[str]:
    return _run("qualification", "--packets", *map(str, packets), "--output", output)


def test_scenario_4_phase_failures_hold_and_passing_control_releases(tmp_path: Path) -> None:
    """T010. Red phases and one bad packet cannot be erased by a passing one."""
    suites = tmp_path / "suites"
    suites.mkdir()
    fixtures = {
        "collection": "def test_control(:\n",
        "call": "def test_call():\n    raise RuntimeError('call boom')\n",
        "setup": "@pytest.fixture\ndef bomb():\n    raise RuntimeError('setup boom')\n\n\ndef test_setup(bomb):\n    pass\n",
        "teardown": "@pytest.fixture\ndef bomb():\n    yield\n    raise RuntimeError('teardown boom')\n\n\ndef test_teardown(bomb):\n    assert True\n",
        "timeout": "import time\n\n\ndef test_pass_then_hang():\n    assert True\n    while True:\n        time.sleep(.01)\n",
        "passing": "def test_complete():\n    assert True\n",
    }
    packets = {}
    for name, body in fixtures.items():
        suite = suites / name
        suite.mkdir()
        imports = "import time\n\n\n" if name == "timeout" else "import pytest\n\n\n"
        filename = "test_control.py" if name == "collection" else "test_serial.py"
        (suite / filename).write_text(imports + body)
        record = tmp_path / f"record-{name}"
        extra: list[str] = []
        if name == "timeout":
            extra = ["--timeout-seconds", "1", "--armed-timeout-seconds", "0.1", "--arm-timeout-on", str(suites / "armed")]
        result = _record(record, suite, *_serial_identity(), *extra)
        _success(result)
        packets[name] = record / "packet.json"
    collection_packet = packets["collection"]
    (suites / "armed").touch()

    passing = _qualification(tmp_path / "released.json", packets["passing"])
    assert passing.returncode == 0
    released = _test_json(tmp_path / "released.json")
    assert released["optimization_released"] is True
    assert released["complete_passing_control"] is True

    failure_packets = [packets[name] for name in ("call", "setup", "teardown", "timeout")]
    held_process = _qualification(tmp_path / "held.json", packets["passing"], *failure_packets)
    assert held_process.returncode == 1
    held = _test_json(tmp_path / "held.json")
    assert held["schema"] == QUALIFICATION_SCHEMA
    assert held["optimization_released"] is False
    assert held["complete_passing_control"] is True
    assert {"call", "setup", "teardown"} <= {row["phase"] for row in held["failures"]}
    assert any(row["timeout"] for row in held["failures"])
    for row in held["failures"]:
        artifact = Path(row["packet"]).parent / row["raw_output_path"]
        assert row["raw_output_sha256"] == _sha256(artifact)
        assert row["assertion"]
        if row["phase"] in {"call", "setup", "teardown"}:
            assert row["assertion"] in artifact.read_text(encoding="utf-8")

    collection = _qualification(tmp_path / "collection-held.json", packets["passing"], collection_packet)
    assert collection.returncode == 1
    held_collection = _test_json(tmp_path / "collection-held.json")
    assert held_collection["complete_passing_control"] is True
    assert held_collection["optimization_released"] is False
    assert held_collection["failures"] == [
        {
            "packet": str(collection_packet.resolve()),
            "packet_sha256": _sha256(collection_packet),
            "raw_output_path": "artifacts/child-output.txt",
            "raw_output_sha256": _sha256(collection_packet.parent / "artifacts" / "child-output.txt"),
            "test": "test_control.py",
            "phase": "collection",
            "assertion": "collection-error:test_control.py",
            "timeout": False,
        }
    ]

    unknown = tmp_path / "unknown.json"
    unknown.write_text(
        json.dumps({"schema": "ergane.ci-evidence.serial/1", "terminal": {"state": "failed", "reasons": []}}) + "\n",
        encoding="utf-8",
    )
    opaque = _qualification(tmp_path / "opaque-held.json", packets["passing"], unknown)
    assert opaque.returncode == 1
    held_opaque = _test_json(tmp_path / "opaque-held.json")
    assert held_opaque["optimization_released"] is False
    assert held_opaque["failures"][0]["phase"] == "unknown"
