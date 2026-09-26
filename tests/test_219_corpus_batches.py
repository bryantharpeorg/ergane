"""US3: bounded corpus execution and independently distributable parity cases."""

from __future__ import annotations

import json
import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "ci_evidence" / "compare_validator.py"
BASELINE_REVISION = "787ba8503855dca30a5b67c39feca463d0663666"
PARITY_SCHEMA = "ergane.ci-evidence.validator-parity/1"
CASES_SCHEMA = "ergane.ci-evidence.validator-member-cases/1"


def _run(*args: object, cwd: Path = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


@pytest.fixture(scope="module")
def target(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A disposable git snapshot of the current tree, including its corpus."""
    root = tmp_path_factory.mktemp("corpus-batch-target")
    target = root / "target"
    target.mkdir()
    for name in (
        "factory specs scripts tests docs pyproject.toml uv.lock"
        " .python-version ergane.yaml personas.yaml"
    ).split():
        source = REPO_ROOT / name
        if source.is_dir():
            subprocess.run(["cp", "-a", str(source), str(target / name)], check=True)
        elif source.is_file():
            target.joinpath(name).write_bytes(source.read_bytes())
    subprocess.run(["git", "init", "-q"], cwd=target, check=True)
    subprocess.run(["git", "add", "-A"], cwd=target, check=True)
    subprocess.run(
        [
            "git", "-c", "user.name=fixture", "-c", "user.email=t@example.test",
            "commit", "-qm", "candidate",
        ],
        cwd=target,
        check=True,
    )
    return target


def _specs(target: Path) -> Path:
    return target / ".us3-corpus"


def _members(count: int = 4) -> list[str]:
    return [f"{index:03d}-batch-member" for index in range(count)]


@pytest.fixture()
def synthetic_specs(target: Path) -> Path:
    specs = _specs(target)
    if not specs.exists():
        specs.mkdir()
        for member in _members():
            directory = specs / member
            directory.mkdir()
            (directory / "spec.md").write_text(
                "---\nstate: ready\n---\n\n# " + member + "\n"
            )
    return specs


def _work(target: Path) -> Path:
    work = target / ".us3-work"
    work.mkdir(exist_ok=True)
    return work


def _parity(
    target: Path,
    specs: Path,
    output: Path,
    *,
    members: list[str] | None = None,
    workers: int | None = None,
    hosted: bool = False,
) -> subprocess.CompletedProcess[str]:
    args: list[object] = [
        "parity",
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
        specs,
    ]
    if members is not None:
        args.extend(("--members", *members))
    if workers is not None:
        args.extend(("--workers", workers))
    if hosted:
        args.append("--hosted")
    return _run(*args)


def test_member_cases_are_fresh_and_exact(tmp_path: Path, synthetic_specs: Path) -> None:
    """The collectable inventory is read now, not frozen into a fixture."""
    result = _run("cases", "--specs-root", synthetic_specs)
    assert result.returncode == 0, result.stdout + result.stderr
    document = json.loads(result.stdout)
    assert document["schema"] == CASES_SCHEMA
    assert document["members"] == _members()
    (synthetic_specs / "999-added-member").mkdir()
    (synthetic_specs / "999-added-member" / "spec.md").write_text("# added\n")
    refreshed = _run("cases", "--specs-root", synthetic_specs)
    assert json.loads(refreshed.stdout)["members"] == _members() + ["999-added-member"]


def test_serial_and_parallel_batches_preserve_complete_channel_agreement(
    tmp_path: Path, target: Path, synthetic_specs: Path
) -> None:
    """Every member is independently compared through both library and CLI APIs."""
    serial_output = _work(target) / "serial.json"
    parallel_output = _work(target) / "parallel.json"
    serial = _parity(
        target, synthetic_specs, serial_output, workers=1, members=_members()
    )
    parallel = _parity(
        target, synthetic_specs, parallel_output, workers=3, members=_members()
    )
    assert serial.returncode == 0, serial.stdout + serial.stderr
    assert parallel.returncode == 0, parallel.stdout + parallel.stderr
    serial_document = json.loads(serial_output.read_text(encoding="utf-8"))
    parallel_document = json.loads(parallel_output.read_text(encoding="utf-8"))
    assert serial_document["schema"] == PARITY_SCHEMA
    assert parallel_document["schema"] == PARITY_SCHEMA
    assert serial_document["corpus"]["members"] == _members()
    assert parallel_document["corpus"]["members"] == _members()
    assert [row["member"] for row in parallel_document["executions"]] == _members()
    assert parallel_document["execution"]["workers"] == 3
    assert parallel_document["execution"]["library_launches"] == {
        "reference": 3,
        "candidate": 3,
    }
    assert parallel_document["execution"]["cli_launches"] == {
        "reference": len(_members()),
        "candidate": len(_members()),
    }
    for row in serial_document["executions"]:
        assert row["agreement"]
        assert set(row["reference"]["report"]) >= {
            "refusals", "advisories", "information", "skipped", "checked",
            "findings", "judge_evidence",
        }
        assert set(row["reference"]["streams"]) >= {"stdout_sha256", "stderr_sha256", "exit_code"}
    assert [
        (row["member"], row["reference"]["report"], row["reference"]["streams"])
        for row in serial_document["executions"]
    ] == [
        (row["member"], row["reference"]["report"], row["reference"]["streams"])
        for row in parallel_document["executions"]
    ]
    assert [
        (row["member"], row["candidate"]["report"], row["candidate"]["streams"])
        for row in serial_document["executions"]
    ] == [
        (row["member"], row["candidate"]["report"], row["candidate"]["streams"])
        for row in parallel_document["executions"]
    ]


@pytest.mark.parametrize("member", _members()[:2])
def test_parametrized_member_case_is_independent(
    tmp_path: Path, target: Path, synthetic_specs: Path, member: str
) -> None:
    """Each collected identity runs as its own assignable isolated invocation."""
    output = _work(target) / f"case-{member}.json"
    result = _parity(
        target, synthetic_specs, output, workers=1, members=[member]
    )
    assert result.returncode == 0, result.stdout + result.stderr
    document = json.loads(output.read_text(encoding="utf-8"))
    assert document["corpus"]["members"] == [member]
    assert document["execution"]["workers"] == 1
    assert document["execution"]["library_launches"] == {
        "reference": 1,
        "candidate": 1,
    }
    assert document["execution"]["cli_launches"] == {
        "reference": 1,
        "candidate": 1,
    }
    assert document["executions"][0]["agreement"]


def test_worker_values_and_hosted_single_worker_are_enforced(
    tmp_path: Path, target: Path, synthetic_specs: Path
) -> None:
    """Only explicit integers 1..4 are accepted and hosted stays one worker."""
    for workers in (0, 5, "2.5"):
        refused = _parity(
            target, synthetic_specs, _work(target) / f"refused-{workers}.json", workers=workers
        )
        assert refused.returncode == 2
        assert "workers" in refused.stderr
    for workers in (1, 2, 3, 4):
        result = _parity(
            target,
            synthetic_specs,
            _work(target) / f"workers-{workers}.json",
            workers=workers,
            members=_members()[:1],
        )
        assert result.returncode == 0, result.stdout + result.stderr
        document = json.loads(
            (_work(target) / f"workers-{workers}.json").read_text(encoding="utf-8")
        )
        assert document["execution"]["workers"] == workers
        assert document["execution"]["library_launches"] == {
            "reference": workers, "candidate": workers
        }
    hosted = _parity(
        target,
        synthetic_specs,
        _work(target) / "hosted.json",
        workers=4,
        hosted=True,
    )
    assert hosted.returncode == 0
    assert json.loads(
        (_work(target) / "hosted.json").read_text(encoding="utf-8")
    )["execution"]["workers"] == 1


def test_missing_duplicate_failed_and_foreign_case_results_refuse(tmp_path: Path) -> None:
    """Merging independently supplied packets accepts only one fresh complete set."""
    members = _members(3)
    def _case(name: str, member: str, agreement: bool = True) -> Path:
        path = tmp_path / f"{name}.json"
        path.write_text(
            json.dumps({
                "executions": [{"member": member, "agreement": agreement}],
                "agreement": agreement,
            }),
            encoding="utf-8",
        )
        return path

    result = _run(
        "merge-cases",
        "--case-documents",
        tmp_path / "duplicate.json",
        tmp_path / "duplicate.json",
        tmp_path / "other.json",
        "--expected",
        *members,
        "--output",
        tmp_path / "merged.json",
    )
    assert result.returncode == 2
    assert "duplicate corpus member" in result.stderr
    for documents, failure in (
        ([_case("missing-one", members[0]), _case("missing-two", members[1])], "missing corpus member"),
        ([_case("foreign-seed", members[0]), _case("foreign", "999-foreign")], "foreign corpus member"),
        ([_case("failed", members[0], agreement=False)], "failed corpus member"),
    ):
        result = _run(
            "merge-cases",
            "--case-documents",
            *documents,
            "--expected",
            *members,
            "--output",
            tmp_path / f"{failure.split()[0]}.json",
        )
        assert result.returncode == 2
        assert failure in result.stderr


def test_mutated_inputs_and_invocations_are_isolated(
    tmp_path: Path, target: Path, synthetic_specs: Path
) -> None:
    """A mutable byte change reaches both fresh sides and runs do not share state."""
    first_output = _work(target) / "before-mutation.json"
    result = _parity(
        target, synthetic_specs, first_output, workers=2,
        members=_members()[:2],
    )
    assert result.returncode == 0, result.stdout + result.stderr
    first = json.loads(first_output.read_text(encoding="utf-8"))
    assert all(row["agreement"] for row in first["executions"])
    spec = synthetic_specs / _members()[0] / "spec.md"
    spec.write_text(spec.read_text(encoding="utf-8") + "\nchanged")
    second_output = _work(target) / "after-mutation.json"
    result = _parity(
        target, synthetic_specs, second_output, workers=2,
        members=_members()[:2],
    )
    assert result.returncode == 0, result.stdout + result.stderr
    second = json.loads(second_output.read_text(encoding="utf-8"))
    first_members = [row["member"] for row in first["executions"]]
    second_members = [row["member"] for row in second["executions"]]
    assert first_members == second_members
    assert first["corpus"]["source_digest"] != second["corpus"]["source_digest"]
    for document in (first, second):
        assert document["reference"]["store"] != document["candidate"]["store"]
        assert document["reference"]["anchor"] != document["candidate"]["anchor"]
        assert document["reference"]["tree"] != document["candidate"]["tree"]
    assert first["reference"]["tree"] != second["reference"]["tree"]
    assert first["candidate"]["store"] != second["candidate"]["store"]


def test_concurrent_invocations_use_separate_side_state(
    tmp_path: Path, target: Path, synthetic_specs: Path
) -> None:
    """Two calls in one work directory cannot alias execution or results."""
    processes = []
    outputs = []
    for name in ("concurrent-one", "concurrent-two"):
        output = _work(target) / f"{name}.json"
        outputs.append(output)
        command = [
            sys.executable,
            str(SCRIPT),
            "parity",
            "--target",
            str(target),
            "--baseline-revision",
            BASELINE_REVISION,
            "--baseline-repository",
            str(REPO_ROOT),
            "--work-dir",
            str(_work(target)),
            "--output",
            str(output),
            "--specs-root",
            str(synthetic_specs),
            "--workers",
            "1",
            "--members",
            _members()[0],
            _members()[1],
        ]
        processes.append(
            subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        )
    completed = [
        (process.communicate(), process.returncode)
        for process in processes
    ]
    for (stdout, stderr), returncode in completed:
        assert returncode == 0, stdout + stderr
    documents = [json.loads(output.read_text(encoding="utf-8")) for output in outputs]
    assert [row["member"] for row in documents[0]["executions"]] == _members()[:2]
    assert [row["member"] for row in documents[1]["executions"]] == _members()[:2]
    assert documents[0]["corpus"]["source_digest"] == documents[1]["corpus"]["source_digest"]
    assert documents[0]["reference"]["tree"] != documents[1]["reference"]["tree"]
    assert documents[0]["candidate"]["tree"] != documents[1]["candidate"]["tree"]
    assert documents[0]["reference"]["store"] != documents[1]["reference"]["store"]
    assert documents[0]["candidate"]["store"] != documents[1]["candidate"]["store"]


def test_phase_metrics_and_launch_counts_are_recorded(
    tmp_path: Path, target: Path, synthetic_specs: Path
) -> None:
    """Durations and counts are evidence fields, not performance assertions."""
    output = _work(target) / "metrics.json"
    result = _parity(target, synthetic_specs, output, workers=2, members=_members()[:3])
    assert result.returncode == 0, result.stdout + result.stderr
    document = json.loads(output.read_text(encoding="utf-8"))
    repeated_output = _work(target) / "metrics-repeat.json"
    repeated = _parity(
        target,
        synthetic_specs,
        repeated_output,
        workers=2,
        members=_members()[:3],
    )
    assert repeated.returncode == 0, repeated.stdout + repeated.stderr
    repeated_document = json.loads(repeated_output.read_text(encoding="utf-8"))
    assert document["corpus"]["members"] == repeated_document["corpus"]["members"]
    assert (
        document["corpus"]["source_digest"]
        == repeated_document["corpus"]["source_digest"]
    )
    assert document["execution"]["workers"] == repeated_document["execution"]["workers"]
    assert (
        document["execution"]["worker_batches"]
        == repeated_document["execution"]["worker_batches"]
    )
    execution = document["execution"]
    assert execution["library_launches"] == {"reference": 2, "candidate": 2}
    assert execution["cli_launches"] == {"reference": 3, "candidate": 3}
    assert len(execution["processes"]) == 4
    assert all(process["process_id"] > 0 for process in execution["processes"])
    for key in ("startup_seconds", "members_seconds", "merge_seconds", "longest_batch_seconds"):
        value = execution["phases"][key]
        assert isinstance(value, (int, float))
        assert value >= 0
    assert all("member_seconds" in row for row in document["executions"])
    assert all(row["mismatches"] == [] for row in document["executions"])
