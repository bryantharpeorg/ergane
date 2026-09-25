"""US2: independent old/new validation parity, profile and qualification."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "ci_evidence" / "compare_validator.py"
BASELINE_REVISION = "787ba8503855dca30a5b67c39feca463d0663666"
BASELINE_MODELS_SHA = (
    "1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e"
)
PARITY_SCHEMA = "ergane.ci-evidence.validator-parity/1"
PROFILE_SCHEMA = "ergane.ci-evidence.validator-profile-pair/1"
QUALIFICATION_SCHEMA = "ergane.ci-evidence.validator-qualification/1"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
    """A disposable git snapshot of the current tree, including its corpus."""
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
    return sorted(
        path.name
        for path in (target / "specs").iterdir()
        if path.is_dir() and (path / "spec.md").is_file()
    )


def _clean_work(target: Path) -> None:
    work = _work(target)
    if work.exists():
        subprocess.run(["rm", "-rf", str(work)], check=True)
    work.mkdir()


def test_scenario_1_full_corpus_repeats_without_mutation(
    target: Path
) -> None:
    """T007. Two staged invocations agree and preserve their separate inputs."""
    before_work = _work(target)
    _clean_work(target)
    before = _members(target)
    sentinel_before = (target / "unrelated-marker.txt").read_bytes()
    source_before = (target / "factory" / "roadmap" / "models.py").read_bytes()
    output = before_work / "parity.json"
    first = _run(
        "parity",
        "--target",
        target,
        "--baseline-revision",
        BASELINE_REVISION,
        "--baseline-repository",
        REPO_ROOT,
        "--work-dir",
        before_work,
        "--output",
        output,
    )
    assert first.returncode == 0, first.stdout + first.stderr
    document = json.loads(output.read_text(encoding="utf-8"))
    assert document["corpus"]["members"] == before
    assert document["corpus"]["member_count"] == len(before)
    assert document["reference"]["revision"] == BASELINE_REVISION
    assert document["reference"]["source_sha256"] == BASELINE_MODELS_SHA
    assert document["reference"]["store"] != document["candidate"]["store"]
    assert document["reference"]["anchor"] != document["candidate"]["anchor"]
    assert document["reference"]["process_id"] != document["candidate"]["process_id"]
    assert all(row["agreement"] for row in document["executions"])
    assert all(
        row["reference"]["streams"] == row["candidate"]["streams"]
        for row in document["executions"]
    )
    assert output.is_relative_to(_work(target))

    first_inputs = json.loads(
        (before_work / "input-manifest.json").read_text(encoding="utf-8")
    )
    repeated = _run(
        "parity",
        "--target",
        target,
        "--baseline-revision",
        BASELINE_REVISION,
        "--baseline-repository",
        REPO_ROOT,
        "--work-dir",
        before_work,
        "--output",
        before_work / "parity-repeat.json",
        "--members",
        *document["corpus"]["members"][:3],
    )
    assert repeated.returncode == 0, repeated.stdout + repeated.stderr
    repeat_inputs = json.loads(
        (before_work / "input-manifest.json").read_text(encoding="utf-8")
    )
    assert repeat_inputs["reference"]["members"] == first_inputs["reference"]["members"][:3]
    assert repeat_inputs["candidate"]["members"] == first_inputs["candidate"]["members"][:3]
    for side in ("reference", "candidate"):
        assert (
            repeat_inputs[side]["spec_sha256"]
            == {
                member: first_inputs[side]["spec_sha256"][member]
                for member in repeat_inputs[side]["members"]
            }
        )
        assert (
            repeat_inputs[side]["models_sha256"]
            == first_inputs[side]["models_sha256"]
        )
        assert (
            repeat_inputs[side]["anchor_sha256"]
            == first_inputs[side]["anchor_sha256"]
        )
    assert (
        repeat_inputs["reference"]["anchor_sha256"]
        == repeat_inputs["candidate"]["anchor_sha256"]
    )
    assert not (_work(target) / "candidate" / ".us2-work").exists()
    assert not (_work(target) / "reference" / ".us2-work").exists()
    assert (target / "unrelated-marker.txt").read_bytes() == sentinel_before
    assert (target / "factory" / "roadmap" / "models.py").read_bytes() == source_before
    assert output.exists()


def test_scenario_1_all_report_channels_and_streams_agree(
    tmp_path: Path, target: Path
) -> None:
    """T008. The library face and CLI streams are compared on both revisions."""
    _clean_work(target)
    work = _work(target)
    output = work / "channels.json"
    result = _run(
        "parity",
        "--target",
        target,
        "--baseline-revision",
        BASELINE_REVISION,
        "--baseline-repository",
        REPO_ROOT,
        "--work-dir",
        work,
        "--output",
        output,
        "--members",
        "001-usage-tracking",
        "003-merge-queue",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    document = json.loads(output.read_text(encoding="utf-8"))
    required = {
        "refusals",
        "advisories",
        "information",
        "skipped",
        "checked",
        "findings",
        "judge_evidence",
    }
    assert all(
        required <= set(row["reference"]["report"]) for row in document["executions"]
    )
    assert all(
        required <= set(row["candidate"]["report"]) for row in document["executions"]
    )
    assert all("stdout_sha256" in row["reference"]["streams"] for row in document["executions"])
    assert all("stderr_sha256" in row["candidate"]["streams"] for row in document["executions"])


def test_shallow_baseline_refuses_without_origin_and_recovers_from_declaration(
    tmp_path: Path, target: Path
) -> None:
    """The missing pinned object is refused, not guessed from checkout history."""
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
    arguments = [
        "parity",
        "--target",
        shallow,
        "--baseline-revision",
        BASELINE_REVISION,
        "--work-dir",
        work,
        "--output",
        work / "absent.json",
        "--members",
        "001-usage-tracking",
    ]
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
    """T009. Mutating one side cannot pass; the reports are independent objects."""
    _clean_work(target)
    work = _work(target)
    result = _run(
        "parity",
        "--target",
        target,
        "--baseline-revision",
        BASELINE_REVISION,
        "--baseline-repository",
        REPO_ROOT,
        "--work-dir",
        work,
        "--output",
        work / "controls.json",
        "--members",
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
        "2",
        "--members",
        "000-cacheable",
        "001-cacheable-repeat",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(output.read_text(encoding="utf-8"))


def test_scenario_3_profile_reduction_and_later_row_controls(
    tmp_path: Path, target: Path
) -> None:
    """T010. Every matched profile row is checked; reduction is bounded."""
    work = _work(target)
    output = work / "profiles.json"
    document = _profile_pair(tmp_path, target, output)
    assert document["schema"] == PROFILE_SCHEMA
    assert len(document["reference_observations"]) == 2
    assert len(document["candidate_observations"]) == 2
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
        assert [row["corpus"]["source_digest"] for row in rows] == [
            rows[0]["corpus"]["source_digest"]
        ] * 2
        assert "variance_seconds" in rows[0]["time_distribution"]

    for side in ("candidate", "reference"):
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
    """T010. Call, setup and teardown reds survive a readiness-armed timeout."""
    suites = tmp_path / "suites"
    suites.mkdir()
    fixtures = {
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
        if name == "call":
            source = "import pytest\n\n\n" + body
        elif name == "timeout":
            source = "import time\n\n\n" + body
        else:
            source = "import pytest\n\n\n" + body
        (suite / "test_serial.py").write_text(source)
        record = tmp_path / f"record-{name}"
        extra: list[str] = []
        if name == "timeout":
            extra = [
                "--timeout-seconds",
                "1",
                "--armed-timeout-seconds",
                "0.1",
                "--arm-timeout-on",
                str(suites / "armed"),
            ]
        result = _record(record, suite, *_serial_identity(), *extra)
        assert result.returncode == 0, result.stdout + result.stderr
        packets[name] = record / "packet.json"
    (suites / "armed").touch()

    failure = _run(
        "qualification",
        "--packets",
        *[str(packets[name]) for name in ("call", "setup", "teardown", "timeout")],
        "--output",
        str(tmp_path / "held.json"),
    )
    assert failure.returncode == 1
    held = json.loads((tmp_path / "held.json").read_text(encoding="utf-8"))
    assert held["schema"] == QUALIFICATION_SCHEMA
    assert held["optimization_released"] is False
    assert held["complete_passing_control"] is False
    phases = {row["phase"] for row in held["failures"]}
    assert {"call", "setup", "teardown"} <= phases
    assert any(row["timeout"] for row in held["failures"])
    assert all(row["assertion"] for row in held["failures"])

    passing = _run(
        "qualification",
        "--packets",
        str(packets["passing"]),
        "--output",
        str(tmp_path / "released.json"),
    )
    assert passing.returncode == 0
    released = json.loads((tmp_path / "released.json").read_text(encoding="utf-8"))
    assert released["optimization_released"] is True
    assert released["complete_passing_control"] is True
