"""US3: bounded corpus execution and independently distributable parity cases."""

from __future__ import annotations

import json
import hashlib
import copy
import fcntl
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "ci_evidence" / "compare_validator.py"
BASELINE_REVISION = "787ba8503855dca30a5b67c39feca463d0663666"
PARITY_SCHEMA = "ergane.ci-evidence.validator-parity/1"
CASES_SCHEMA = "ergane.ci-evidence.validator-member-cases/1"


@pytest.mark.parametrize("registration_in_progress", [False, True])
def test_reference_stage_preserves_other_registered_worktrees(
    tmp_path: Path, registration_in_progress: bool
) -> None:
    """A sibling unavailable in this namespace is not this invocation's residue."""
    from scripts.ci_evidence import compare_validator as driver

    source = tmp_path / "source"
    source.mkdir()
    shutil.copytree(REPO_ROOT / "factory", source / "factory")
    specs = source / "specs"
    member = specs / "001-fixture"
    member.mkdir(parents=True)
    (member / "spec.md").write_text("# isolated staging fixture\n")
    executable = source / "pinned-executable"
    executable.write_text("pinned revision\n")
    executable.chmod(0o755)
    for args in (
        ("init", "-q"), ("add", "-A"),
        ("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture"),
    ):
        subprocess.run(["git", "-C", str(source), *args], check=True, capture_output=True)
    revision = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    executable.write_text("uncommitted candidate contents\n")
    index_before = (source / ".git" / "index").read_bytes()
    sibling = tmp_path / "sibling"
    subprocess.run(["git", "-C", str(source), "worktree", "add", "--detach", str(sibling), revision], check=True, capture_output=True)
    metadata = source / ".git" / "worktrees" / "sibling"
    # Model a sibling hidden by a different mount namespace without requiring a
    # platform-specific sandbox binary in this portable regression control.
    hidden = tmp_path / "sibling-outside-view"
    sibling.rename(hidden)
    # Git creates commondir before filling it. Freeze that real concurrent-add
    # window; staging must not consult or mutate the sibling's registration.
    if registration_in_progress:
        (metadata / "commondir").rename(metadata / "commondir-pending")
        (metadata / "commondir").write_bytes(b"")
    before = {p.relative_to(metadata): p.read_bytes() for p in metadata.rglob("*") if p.is_file()}
    work = source / ".stage-work"
    run = work / "run"
    run.mkdir(parents=True)
    try:
        stage = driver._stage(
            side="reference", revision=revision, source=source, work_dir=work,
            run_dir=run, specs_root=specs, members=[member.name], source_sha="fixture",
        )
        assert stage.tree.is_dir()
        assert (stage.tree / "pinned-executable").read_text() == "pinned revision\n"
        assert (stage.tree / "pinned-executable").stat().st_mode & 0o111
        assert (source / ".git" / "index").read_bytes() == index_before
        assert executable.read_text() == "uncommitted candidate contents\n"
        assert not (run / "baseline-checkout").exists()
        assert not (run / "baseline-index").exists()
        after = {p.relative_to(metadata): p.read_bytes() for p in metadata.rglob("*") if p.is_file()}
        assert after == before, "reference cleanup removed another worktree's registration"
    finally:
        if registration_in_progress:
            (metadata / "commondir-pending").replace(metadata / "commondir")
        hidden.rename(sibling)
    assert subprocess.run(["git", "-C", str(sibling), "status", "--short"], capture_output=True).returncode == 0


def _run(*args: object, cwd: Path = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("linked_declaration", [False, True])
@pytest.mark.parametrize("transport_fails", [False, True])
def test_cold_baseline_transport_owns_common_metadata_until_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    linked_declaration: bool, transport_fails: bool,
) -> None:
    """Another invocation cannot publish or clean the same transient refs."""
    from scripts.ci_evidence import compare_validator as driver

    source, target = tmp_path / "source", tmp_path / "target"
    for repository in (source, target):
        repository.mkdir()
        model = repository / driver.MODELS_SOURCE
        model.parent.mkdir(parents=True)
        model.write_text(f"# {repository.name} fixture\n")
        driver._git(repository, "init", "-q")
        driver._git(repository, "add", "-A")
        driver._git(repository, "-c", "user.name=fixture", "-c",
                    "user.email=fixture@example.invalid", "commit", "-qm", repository.name)
    revision = driver._git(source, "rev-parse", "HEAD")
    monkeypatch.setattr(driver, "BASELINE_MODELS_SHA", driver._sha256_file(source / driver.MODELS_SOURCE))
    declared = source
    if linked_declaration:
        declared = tmp_path / "linked-declaration"
        driver._git(source, "worktree", "add", "--detach", str(declared), revision)
    repositories = {"target": target, "declared-repository": declared}
    before = driver._transport_state(repositories)
    locks = [Path(driver._git(repository, "rev-parse", "--path-format=absolute", "--git-common-dir"))
             / "ergane-validator-baseline.lock" for repository in repositories.values()]
    original = driver._transport_hops
    cleanup = driver._transport_cleanup
    entered = []

    def assert_guarded(phase):
        for path in locks:
            with path.open("a") as stream:
                with pytest.raises(BlockingIOError):
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        entered.append(phase)

    def guarded_hops(*args):
        assert_guarded("hops")
        if transport_fails:
            raise driver.Refusal("controlled cold transport failure")
        return original(*args)

    def guarded_cleanup(*args):
        assert_guarded("cleanup")
        return cleanup(*args)

    monkeypatch.setattr(driver, "_transport_hops", guarded_hops)
    monkeypatch.setattr(driver, "_transport_cleanup", guarded_cleanup)
    if transport_fails:
        with pytest.raises(driver.Refusal, match="controlled cold transport failure"):
            driver._probe_baseline(target, revision, declared)
    else:
        assert driver._probe_baseline(target, revision, declared)["mechanism"] == "declared"
        assert driver._probe_baseline(target, revision, declared)["mechanism"] == "declared-present"
    assert entered == ["hops", "cleanup"]
    assert driver._transport_state(repositories) == before
    for path in locks:
        with path.open("a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)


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
def synthetic_specs(tmp_path: Path) -> Path:
    specs = tmp_path / "specs"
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
    (synthetic_specs / "999-added-member").rename(synthetic_specs / "998-renamed-member")
    refreshed = _run("cases", "--specs-root", synthetic_specs)
    assert json.loads(refreshed.stdout)["members"] == _members() + ["998-renamed-member"]
    (synthetic_specs / "998-renamed-member" / "spec.md").unlink()
    refreshed = _run("cases", "--specs-root", synthetic_specs)
    assert json.loads(refreshed.stdout)["members"] == _members()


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


@pytest.fixture(scope="module")
def genuine_cases(target: Path) -> list[dict]:
    specs = _specs(target)
    specs.mkdir()
    documents = []
    for member in _members(2):
        directory = specs / member
        directory.mkdir()
        (directory / "spec.md").write_text("# incomplete but genuinely validated\n")
    for member in _members(2):
        output = _work(target) / f"merge-input-{member}.json"
        result = _parity(target, specs, output, members=[member])
        assert result.returncode == 0, result.stdout + result.stderr
        documents.append(json.loads(output.read_text()))
    return documents


@pytest.mark.parametrize("corruption", [
    "none", "missing", "duplicate", "foreign", "failed", "row-failed",
    "unevidenced", "report", "channel", "stdout", "stderr", "exit",
    "identity", "inventory", "no-expected", "duplicate-expected",
])
def test_missing_duplicate_failed_and_foreign_case_results_refuse(
    tmp_path: Path, genuine_cases: list[dict], corruption: str,
) -> None:
    """Corrupt genuine library/CLI packets; no hand-written success stubs."""
    documents = copy.deepcopy(genuine_cases)
    row = documents[0]["executions"][0]
    expected = _members(2)
    if corruption == "missing":
        documents.pop()
    elif corruption == "duplicate":
        documents[1] = copy.deepcopy(documents[0])
    elif corruption == "foreign":
        row["member"] = "999-foreign"
    elif corruption == "failed":
        documents[0]["agreement"] = False
    elif corruption == "row-failed":
        row["agreement"], row["mismatches"] = False, ["library-report"]
    elif corruption == "unevidenced":
        documents[0] = {"executions": [{"member": expected[0], "agreement": True}], "agreement": True}
    elif corruption == "report":
        row["candidate"]["report"]["checked"].append("invented-layer")
    elif corruption == "channel":
        for side in ("reference", "candidate"):
            del row[side]["report"]["findings"]
    elif corruption in ("stdout", "stderr"):
        row["candidate"]["streams"][f"{corruption}_sha256"] = "0" * 64
    elif corruption == "exit":
        row["candidate"]["streams"]["exit_code"] += 1
    elif corruption == "identity":
        documents[1]["candidate"]["source_sha256"] = "0" * 64
    elif corruption == "inventory":
        documents[0]["corpus"]["members"] = ["999-foreign"]
    elif corruption == "duplicate-expected":
        expected.append(expected[0])
    paths = []
    for index, document in enumerate(documents):
        path = tmp_path / f"case-{index}.json"
        path.write_text(json.dumps(document))
        paths.append(path)
    output = tmp_path / "merged.json"
    args = ["merge-cases", "--case-documents", *reversed(paths), "--output", output]
    if corruption != "no-expected":
        args.extend(["--expected", *expected])
    result = _run(*args)
    if corruption == "none":
        assert result.returncode == 0, result.stdout + result.stderr
        merged = json.loads(output.read_text())
        assert merged["corpus"]["members"] == expected
        assert [row["member"] for row in merged["executions"]] == expected
        assert merged["agreement"] is True
    else:
        assert result.returncode == 2, (corruption, result.stdout, result.stderr)
        assert not output.exists()


def test_real_corpus_pytest_collection_is_exact() -> None:
    """Independently enumerate disk and actual pytest cases, not driver's list."""
    members = sorted(p.name for p in (REPO_ROOT / "specs").iterdir() if (p / "spec.md").is_file())
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-o", "addopts=", "--collect-only", "-q", "tests/test_219_validator_parity.py"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True,
    )
    prefix = "tests/test_219_validator_parity.py::test_full_corpus_member["
    observed = [line[len(prefix):-1] for line in result.stdout.splitlines() if line.startswith(prefix)]
    assert observed == members, "each real member needs exactly one independent pytest case"


def test_duplicate_requested_member_refuses(target: Path, synthetic_specs: Path) -> None:
    output = _work(target) / "duplicate-request.json"
    result = _parity(target, synthetic_specs, output, members=[_members()[0]] * 2)
    assert result.returncode == 2 and "duplicate" in result.stderr
    assert not output.exists()


def test_hosted_execution_has_no_pool_and_failure_closes_its_processes(
    target: Path, synthetic_specs: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from scripts.ci_evidence import compare_validator as driver

    def unexpected_pool(*args, **kwargs):
        raise AssertionError("hosted execution created a nested pool")

    def fail_cli(*args, **kwargs):
        raise driver.Refusal("injected real request follow-up failure")

    monkeypatch.setattr(driver, "ThreadPoolExecutor", unexpected_pool)
    args = driver._parse_args([
        "parity", "--target", str(target), "--baseline-revision", BASELINE_REVISION,
        "--baseline-repository", str(REPO_ROOT), "--specs-root", str(synthetic_specs),
        "--work-dir", str(_work(target)), "--output", str(_work(target) / "hosted-no-pool.json"),
        "--hosted", "--workers", "4", "--members", _members()[0],
    ])
    document, _ = driver._run_parity(args)
    assert document["execution"]["library_launches"] == {"reference": 1, "candidate": 1}
    monkeypatch.setattr(driver, "_cli_validation", fail_cli)
    with pytest.raises(driver.Refusal, match="injected real request"):
        with driver.parity_session(args) as run:
            run.compare(run.members[0])
    assert not run.reference.tree.exists() and not run.candidate.tree.exists()
    assert all(library.process.poll() == 0 for pair in run.libraries for library in pair)


def test_batch_pipes_and_actual_launches_are_bounded(
    target: Path, synthetic_specs: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Observe real subprocesses and requests, not counters emitted by the driver."""
    from scripts.ci_evidence import compare_validator as driver

    launched = []
    real_popen = subprocess.Popen
    real_request = driver._LibraryProcess.request
    active = set()
    lock = threading.Lock()

    def launch(command, *args, **kwargs):
        process = real_popen(command, *args, **kwargs)
        if "--worker" in command or "factory.cli.main" in command:
            launched.append((command, process))
        return process

    def request(library, *args, **kwargs):
        with lock:
            assert library.process.pid not in active, "concurrent members shared one worker pipe"
            active.add(library.process.pid)
        try:
            return real_request(library, *args, **kwargs)
        finally:
            with lock:
                active.remove(library.process.pid)

    monkeypatch.setattr(driver.subprocess, "Popen", launch)
    monkeypatch.setattr(driver._LibraryProcess, "request", request)
    output = _work(target) / "observed-launches.json"
    args = driver._parse_args([
        "parity", "--target", str(target), "--baseline-revision", BASELINE_REVISION,
        "--baseline-repository", str(REPO_ROOT), "--specs-root", str(synthetic_specs),
        "--work-dir", str(_work(target)), "--output", str(output), "--workers", "2",
    ])
    document, _ = driver._run_parity(args)
    library_pids = {p.pid for cmd, p in launched if "--worker" in cmd}
    assert len(library_pids) == 4
    assert library_pids == {p["process_id"] for p in document["execution"]["processes"]}
    assert sum("factory.cli.main" in cmd for cmd, _ in launched) == 2 * len(_members())
    assert all(p.poll() is not None for _, p in launched)
    stores = [row[side]["store"] for row in document["executions"] for side in ("reference", "candidate")]
    assert len(set(stores)) == len(stores)


def test_reused_library_reads_current_bytes_and_returns_fresh_results(
    target: Path, synthetic_specs: Path,
) -> None:
    from scripts.ci_evidence import compare_validator as driver

    args = driver._parse_args([
        "parity", "--target", str(target), "--baseline-revision", BASELINE_REVISION,
        "--baseline-repository", str(REPO_ROOT), "--specs-root", str(synthetic_specs),
        "--work-dir", str(_work(target)), "--output", str(_work(target) / "reuse.json"),
    ])
    with driver.parity_session(args) as run:
        library = run.libraries[0][1]
        pid = library.process.pid
        member = _members()[0]

        def read():
            text, code = driver._library_report_persistent(run.candidate, member, library)
            assert code == 0 and library.process.pid == pid
            return json.loads(text)

        pristine = read()
        reference, code = driver._library_report_persistent(run.reference, member, run.libraries[0][0])
        assert code == 0
        for stage in (run.reference, run.candidate):
            responses = [json.loads(p.read_text()) for p in stage.tree.glob("library-worker-*.response")]
            assert responses
            assert all(r["models_file"] == str(stage.tree / driver.MODELS_SOURCE) for r in responses)
            assert all(r["models_sha256"] == stage.source_sha256 for r in responses)
        returned = read()
        returned["checked"].append("poisoned-returned-object")
        assert read() == pristine
        spec = run.candidate.corpus / member / "spec.md"
        old = spec.read_bytes()
        metadata = spec.stat()
        spec.write_bytes(old.replace(b"ready", b"bogus"))
        os.utime(spec, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))
        assert spec.stat().st_size == metadata.st_size and spec.stat().st_mtime_ns == metadata.st_mtime_ns
        assert read() != pristine
        reference, code = driver._library_report_persistent(run.reference, member, run.libraries[0][0])
        assert code == 0
        assert driver._normalize(json.loads(reference), "reference", run.reference.tree) == driver._normalize(pristine, "candidate", run.candidate.tree)
        spec.write_bytes(old)
        os.utime(spec, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))
        assert read() == pristine
    assert library.process.poll() == 0 and not run.candidate.tree.exists()


def test_isolated_member_stores_preserve_predecessor_diagnostics(
    target: Path, synthetic_specs: Path,
) -> None:
    """Actual old launch seam and CLI must agree with the reused, isolated run."""
    from scripts.ci_evidence import compare_validator as driver

    member = _members()[0]
    (synthetic_specs / member / "spec.md").write_text(
        "---\nstate: ready\nfixes: [ci/unknown-parity-control]\n---\n# store diagnostics\n"
    )
    args = driver._parse_args([
        "parity", "--target", str(target), "--baseline-revision", BASELINE_REVISION,
        "--baseline-repository", str(REPO_ROOT), "--specs-root", str(synthetic_specs),
        "--work-dir", str(_work(target)), "--output", str(_work(target) / "store-diagnostics.json"),
        "--members", member,
    ])
    with driver.parity_session(args) as run:
        expected = {}
        for stage in (run.reference, run.candidate):
            text, code = driver._library_report(stage, member)
            assert code == 0
            report = driver._normalize(json.loads(text), stage.side, stage.tree)
            assert any("unknown-parity-control" in finding["message"] for finding in report["findings"])
            stdout, stderr, exit_code = driver._cli_validation(stage, member)
            expected[stage.side] = {"report": report, "streams": {
                "stdout_sha256": hashlib.sha256(stdout.replace(str(stage.tree).encode(), b"<declared-tree>")).hexdigest(),
                "stderr_sha256": hashlib.sha256(stderr.replace(str(stage.tree).encode(), b"<declared-tree>")).hexdigest(),
                "exit_code": exit_code,
            }}
        row = run.compare(member)
        for side in ("reference", "candidate"):
            assert row[side]["report"] == expected[side]["report"]
            assert row[side]["streams"] == expected[side]["streams"]
            assert row[side]["library_store"] != row[side]["cli_store"]
            assert Path(row[side]["library_store"]).is_dir()
            assert Path(row[side]["cli_store"]).is_dir()


def test_store_normalization_preserves_foreign_paths_and_semantic_changes(tmp_path: Path) -> None:
    from scripts.ci_evidence import compare_validator as driver

    tree = tmp_path / "candidate"
    store = tree / "member-state" / "member" / "library"
    logical = "<declared-tree>/findings-store/doctor.db"
    original = {"findings": [{"message": f"missing key (store: {store}/doctor.db)",
                              "severity": "refusal"}], "checked": ["first", "second"]}
    normalized = driver._normalize(original, "candidate", tree, store)
    assert normalized == {"findings": [{"message": f"missing key (store: {logical})",
                                        "severity": "refusal"}], "checked": ["first", "second"]}
    assert driver._normalize(f"{store}/doctor.db".encode(), "candidate", tree, store) == logical.encode()
    for changed in (str(store) + "/other.db", str(store) + "-foreign/doctor.db",
                    str(store.parent / "cli" / "doctor.db"), str(tmp_path / "foreign" / "doctor.db")):
        assert driver._normalize(changed, "candidate", tree, store) != logical
        assert driver._normalize(changed.encode(), "candidate", tree, store) != logical.encode()
    altered = json.loads(json.dumps(original))
    altered["findings"][0]["severity"] = "advisory"
    assert driver._normalize(altered, "candidate", tree, store) != normalized
    altered = json.loads(json.dumps(original))
    altered["checked"].reverse()
    assert driver._normalize(altered, "candidate", tree, store) != normalized
    assert original["findings"][0]["message"] == f"missing key (store: {store}/doctor.db)"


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
    before_stat = spec.stat()
    spec.write_bytes(spec.read_bytes().replace(b"ready", b"bogus"))
    os.utime(spec, ns=(before_stat.st_atime_ns, before_stat.st_mtime_ns))
    assert spec.stat().st_size == before_stat.st_size
    assert spec.stat().st_mtime_ns == before_stat.st_mtime_ns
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
    assert first["executions"][0]["candidate"]["report"] != second["executions"][0]["candidate"]["report"]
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
    assert [(b["worker"], b["members"]) for b in document["execution"]["worker_batches"]] == [
        (b["worker"], b["members"]) for b in repeated_document["execution"]["worker_batches"]
    ]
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
    pids = {(p["side"], p["worker"]): p["process_id"] for p in execution["processes"]}
    for row in document["executions"]:
        for side in ("reference", "candidate"):
            assert row[side]["process_id"] == pids[side, row["worker"]]
        assert row["member_seconds"] >= sum(row[side]["seconds"] for side in ("reference", "candidate"))
    durations = [batch["seconds"] for batch in execution["worker_batches"]]
    assert execution["phases"]["longest_batch_seconds"] == max(durations)
    for batch in execution["worker_batches"]:
        assert batch["seconds"] >= sum(row["member_seconds"] for row in document["executions"] if row["worker"] == batch["worker"])
