"""Scaled real-process controls; these never recursively execute the full suite."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest

from tests.test_235_disk_backed_sandbox_temp import disk_state

from factory.verify.gates import run_gates
from scripts.ci_evidence import parallel_gate as gate
from scripts.ci_evidence import aggregate, run_partition as raw

ROOT = Path(__file__).resolve().parents[1]


def test_collection_failure_retains_supervisor_refusal(tmp_path):
    root = fixture_repo(tmp_path / 'repo')
    entries = gate.partition.collect_inventory(root, gate.ARGS)['selected']
    (root / 'tests/test_0.py').write_text('this is invalid Python !\n')
    output = root / '.cache/owned'
    output.mkdir(parents=True)
    result = gate.run_owned([sys.executable, '-c', 'raise AssertionError("must not run")'],
                            root, output, 10, entries)
    assert result.returncode != 0
    ownership = gate.read(output / 'ownership.json')
    assert ownership['reason'] == 'supervisor_error'
    assert ownership['recorder_pid'] is None
    assert ownership['remaining'] == []


@pytest.mark.parametrize('inherited', ['systemd-default', 'already-high'])
def test_a_worker_never_runs_at_a_low_open_files_limit(tmp_path, inherited):
    root = fixture_repo(tmp_path / 'repo')
    output = root / '.cache/owned'
    output.mkdir(parents=True)
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    given = min(hard, 1024) if inherited == 'systemd-default' else hard
    report = 'import json,resource,sys; json.dump(resource.getrlimit(resource.RLIMIT_NOFILE),open(sys.argv[1],"w"))'
    resource.setrlimit(resource.RLIMIT_NOFILE, (given, hard))
    try:
        result = gate.run_owned([sys.executable, '-c', report, str(output / 'limits.json')], root, output, 10,
                                gate.partition.collect_inventory(root, gate.ARGS)['selected'])
    finally:
        resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))
    assert result.returncode == 0, result.stdout
    assert gate.read(output / 'limits.json') == [max(given, min(hard, 65536)), hard]


def fixture_repo(root: Path, *, failure: bool = False) -> Path:
    root.mkdir()
    shutil.copytree(ROOT / "scripts/ci_evidence", root / "scripts/ci_evidence",
                    ignore=shutil.ignore_patterns("__pycache__"))
    gate.write(root / 'scripts/ci_evidence/groups.json', {
        'version': 1, 'default_grouping': 'module', 'coupled_groups': [], 'corpus_splits': []})
    (root / "tests").mkdir()
    (root / "pytest.ini").write_text("[pytest]\ntestpaths = tests\n")
    (root / ".gitignore").write_text(".cache/\n.venv/\n__pycache__/\n.pytest_cache/\n")
    (root / "uv.lock").write_text("fixture lock\n")
    for index in range(4):
        (root / f"tests/test_{index}.py").write_text(
            "import os\nfrom pathlib import Path\n"
            "def test_owned():\n"
            "    import scripts.ci_evidence.parallel_gate as reader\n"
            "    assert Path(reader.__file__).resolve().is_relative_to(Path.cwd())\n"
            "    assert Path(os.environ['TMPDIR']).is_dir()\n"
            f"    assert {not (failure and index == 0)!r}, 'retained raw failure'\n"
        )
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    git(root, "add", ".")
    git(root, "commit", "-qm", "scaled source")
    return root


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(root), "-c", "user.name=Fixture", "-c",
         "user.email=fixture@example.invalid", *args], text=True).strip()


@pytest.fixture(scope="module")
def completed(tmp_path_factory):
    root = fixture_repo(tmp_path_factory.mktemp("parallel") / "repo")
    # A working-tree edit must be part of every independently imported snapshot.
    with (root / "tests/test_0.py").open("a") as stream:
        stream.write("def test_uncommitted():\n    assert 2 + 2 == 4\n")
    output = root / ".cache/result"
    result = gate.run(root, output, timeout=30, scaled=True)
    assert result["status"] == "PASS", result
    return root, output, result


def test_exhaustive_real_workers_and_raw_phases(completed):
    root, output, result = completed
    assert len(result["workers"]) == 4
    assert len({worker["pid"] for worker in result["workers"]}) == 4
    assignments = [node for worker in result["workers"] for node in worker["assignment"]]
    assert len(assignments) == len(set(assignments)) == 5
    assert all(worker["exit_code"] == 0 for worker in result["workers"])
    assert all(worker["duration_s"] > 0 for worker in result["workers"])
    assert result['cpu_budget'] == sorted(os.sched_getaffinity(0))[:result['maximum_workers']]
    for worker in result['workers']:
        ownership = gate.read(output / f"worker-{worker['index']}/ownership.json")
        assert ownership['cpus'] == result['cpu_budget']
    assert result["cost_usd"] is None
    assert len(result["outcomes"]) == 5
    assert result['maximum_workers'] == 1  # Finite scaled controls never fan out.
    assert all(len(phases) == 3 for phases in result["outcomes"].values())
    assert result["source"] == gate.source_identity(root)
    assert gate.consume(root, output)["status"] == "PASS"
    assert not (output / "serial").exists()


def test_fresh_serial_reference_and_real_qualification_consumer(completed):
    root, output, result = completed
    serial = output / "qualification-serial"
    identity = dict(repository=str(root), checkout_sha=result["source"]["head"],
                    source_head=result["source"]["head"], event_sha=result["source"]["head"],
                    workflow="local-full", run_id=result["run_id"], attempt="1", runner="local")
    command = [sys.executable, str(root / "scripts/ci_evidence/record_serial.py"),
               "--record-dir", str(serial), "--repo", str(root), "--job-id", "serial-control",
               "--dependency-lock", str(root / "uv.lock")]
    for key, value in identity.items():
        if key != "repository":
            command.extend(("--" + key.replace("_", "-"), value))
    temporary = output / "serial-tmp"
    temporary.mkdir()
    process = subprocess.run([*command, "--", *gate.ARGS], cwd=root,
                             env=os.environ | {"TMPDIR": str(temporary)},
                             capture_output=True, text=True, check=False)
    assert process.returncode == 0, process.stdout + process.stderr
    plan = gate.read(output / "plan.json")
    manifest = {"schema": aggregate.MANIFEST_SCHEMA, "identity": identity | {
        "dependency_lock_sha256": raw._sha256_file(root / "uv.lock"), "pytest_args": list(gate.ARGS)},
        "collection_job": {"job_id": "collect", "conclusion": "success"},
        "serial_job": {"job_id": "serial-control", "conclusion": "success", "record_dir": str(serial)},
        "partitions": []}
    for worker in result["workers"]:
        index, assignment = worker["index"], worker["assignment"]
        record = output / f"worker-{index}/record"
        args = SimpleNamespace(**identity, plan=output / "plan.json", job_id=f"worker-{index}",
            dependency_lock=root / "uv.lock", record_dir=record, serial_record_dir=serial,
            pytest_arg=list(gate.ARGS), observed_exit=worker["exit_code"],
            entries={entry["nodeid"]: entry for entry in plan["inventory"]["selected"]},
            full_order=[entry["nodeid"] for entry in plan["inventory"]["selected"]])
        evidence = raw._check_record(args, index, assignment)
        document = raw._build_result(args, index, assignment, plan, evidence, worker["exit_code"], record)
        path = output / f"worker-{index}/qualification.json"
        gate.write(path, document)
        manifest["partitions"].append({"partition_index": index, "job_id": args.job_id,
            "conclusion": "success" if worker["exit_code"] == 0 else "failure",
            "record_dir": str(record), "result_path": str(path)})
    manifest_path = output / "qualification-manifest.json"
    gate.write(manifest_path, manifest)
    report = aggregate.aggregate(manifest=manifest_path, plan=output / "plan.json",
        repo_root=root, checkout_sha=identity["checkout_sha"], dependency_lock=root / "uv.lock",
        groups=output / "groups.json", timings=output / "timings.json", pytest_args=gate.ARGS)
    assert report["status"] == "PASS", report
    assert report["summary"] == {"nodeids": 5, "partitions": 4}
    assert {node: phases for part in report["partitions"] for node, phases in part["outcomes"].items()} == result["outcomes"]


@pytest.mark.parametrize("mutation", [
    "absent", "foreign", "stale", "repeated", "exit", "phase",
    "cancelled", "worker-bound", "invalid-pid", "cpu-budget",
])
def test_real_consumer_refuses_corrupted_complete_run(completed, mutation):
    root, output, result = completed
    # Establish that this exact construction passes before each negative.
    assert gate.consume(root, output)["status"] == "PASS"
    path = output / "supervisor.json"
    original = path.read_bytes()
    report = json.loads(original)
    raw_path = output / "worker-0/record/events.jsonl"
    raw = raw_path.read_bytes()
    if mutation == "absent":
        report["workers"].pop()
    elif mutation == "foreign":
        report["source"]["head"] = "f" * 40
    elif mutation == "stale":
        report["run_id"] = "prior-run"
    elif mutation == "repeated":
        report["workers"][1] = copy.deepcopy(report["workers"][0])
    elif mutation == "exit":
        report["workers"][0]["exit_code"] = -15
    elif mutation == "cancelled":
        report["cancelled"] = True
    elif mutation == "worker-bound":
        report["maximum_workers"] = 5
    elif mutation == "invalid-pid":
        report["workers"][0]["pid"] = -1
    elif mutation == 'cpu-budget':
        report['cpu_budget'] = list(range(5))
    else:
        raw_path.write_bytes(b"\n".join(raw.splitlines()[:-2]) + b"\n")
    path.write_text(json.dumps(report))
    try:
        refused = gate.consume(root, output)
        assert refused["status"] == "FAIL", refused
        assert refused["errors"]
        if mutation == 'phase':
            process = subprocess.run([sys.executable, '-m', 'scripts.ci_evidence.parallel_gate',
                '--repo', str(root), '--audit', str(output)], capture_output=True, text=True)
            assert process.returncode == 1, process.stdout + process.stderr
            assert json.loads(process.stdout)['status'] == 'FAIL'
    finally:
        path.write_bytes(original)
        raw_path.write_bytes(raw)


def test_failure_retains_actual_raw_assertion(tmp_path):
    root = fixture_repo(tmp_path / "repo", failure=True)
    output = root / ".cache/result"
    result = gate.run(root, output, timeout=30, scaled=True)
    assert result["status"] == "FAIL"
    assert len(result["workers"]) == 4
    assert any(worker["exit_code"] == 1 for worker in result["workers"])
    assert "retained raw failure" in (output / "worker-0/record/artifacts/child-output.txt").read_text()


def test_nested_full_driver_refuses_before_collection(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_PARALLEL_EXECUTOR", "owned-allocation")
    with pytest.raises(gate.Refusal, match="nested"):
        gate.run(tmp_path, tmp_path / "output", timeout=1)
    assert not (tmp_path / "output").exists()


def test_scaled_command_through_real_declared_backend(tmp_path):
    base = fixture_repo(tmp_path / "base")
    root = tmp_path / "repo"
    git(base, "worktree", "add", "-qb", "gate", str(root))
    # The existing backend discovers the fixture's own installed interpreter.
    # An interpreter in another worktree is deliberately outside its mounts.
    shutil.copytree(Path(sys.prefix), root / ".venv", symlinks=True)
    (root / "ergane.yaml").write_text(
        "version: 2\nruntime: bwrap\ngates:\n  test: >-\n"
        "    .venv/bin/python -m scripts.ci_evidence.parallel_gate --repo . "
        "--output .cache/boundary --timeout 30 --scaled\ntimeouts:\n  test: 60\n")
    git(root, "add", ".")
    git(root, "commit", "-qm", "declared runtime")
    results = run_gates(root)
    assert len(results) == 1
    assert results[0].status.value == "PASS", results
    report = json.loads((root / ".cache/boundary/aggregate.json").read_text())
    assert report["status"] == "PASS"
    assert len(report["outcomes"]) == 4


def test_a_passing_gate_names_the_tests_that_did_not_run(tmp_path):
    root = fixture_repo(tmp_path / 'repo')
    (root / 'tests/test_0.py').write_text(
        'import pytest\n'
        '@pytest.mark.skipif(True, reason="never here")\n'
        'def test_guarded(): raise AssertionError\n'
        '@pytest.mark.xfail(reason="known")\n'
        'def test_expected_failure(): raise AssertionError\n'
        '@pytest.mark.xfail\n'
        'def test_bare_expected_failure(): raise AssertionError\n'
        'def test_imperative_expected_failure(): pytest.xfail()\n')
    process = subprocess.run([sys.executable, '-m', 'scripts.ci_evidence.parallel_gate',
        '--repo', str(root), '--timeout', '30', '--scaled'], capture_output=True, text=True)
    assert process.returncode == 0, process.stdout + process.stderr
    lines = process.stdout.splitlines()
    assert [line for line in lines if line.startswith('SKIPPED ')] == ['SKIPPED tests/test_0.py::test_guarded']
    assert '1 skipped: these tests did not run' in lines
    # An expected failure ran, with or without a reason, and the machine-read
    # verdict stays the last line.
    assert 'expected_failure' not in process.stdout
    assert json.loads(lines[-1]) == {'status': 'PASS', 'errors': []}


def test_the_skip_report_is_bounded_and_counts_what_it_drops():
    skipped = {'setup': {'outcome': 'skipped'}}
    outcomes = {f'tests/test_{index:04}.py::test_live': skipped for index in range(gate.SKIPS_NAMED + 7)}
    lines = gate.skip_report(outcomes | {'tests/test_ran.py::test_ok': {'call': {'outcome': 'passed'}}})
    assert lines[0] == f'{gate.SKIPS_NAMED + 7} skipped: these tests did not run'
    assert len([line for line in lines if line.startswith('SKIPPED ')]) == gate.SKIPS_NAMED
    assert lines[-1] == '7 skipped tests are not named here'
    assert gate.skip_report({'tests/test_ran.py::test_ok': {'call': {'outcome': 'passed'}}}) == []


def test_exact_checkout_and_independent_receipt(completed):
    root, output, result = completed
    assert gate.receipt(root, output / 'aggregate.json', result['source']['head'])['status'] == 'PASS'
    with pytest.raises(gate.Refusal, match='checkout'):
        gate.receipt(root, output / 'aggregate.json', 'e' * 40)
    before = (output / 'aggregate.json').read_bytes()
    document = json.loads(before)
    document['outcomes'].pop(next(iter(document['outcomes'])))
    gate.write(output / 'aggregate.json', document)
    try:
        with pytest.raises(gate.Refusal, match='inventory'):
            gate.receipt(root, output / 'aggregate.json', result['source']['head'])
    finally:
        (output / 'aggregate.json').write_bytes(before)


@pytest.mark.parametrize('ending', ['normal', 'cancel', 'timeout', 'producer-loss'])
def test_real_owned_descendant_lifecycle_and_cpu(tmp_path, ending):
    import signal
    import time
    root = fixture_repo(tmp_path / 'repo')
    controls = root / '.cache/control'
    controls.mkdir(parents=True)
    if ending == 'timeout':
        # Slow fresh collection must not relabel a real recorder deadline as
        # cancellation. This delay affects only this fixture's policy reader.
        with (root / 'scripts/ci_evidence/partition.py').open('a') as stream:
            stream.write('\n_original_collect = collect_inventory\n'
                         'def collect_inventory(*args, **kwargs):\n'
                         '    import time\n    time.sleep(1.5)\n'
                         '    return _original_collect(*args, **kwargs)\n')
    (root / 'tests/test_0.py').write_text(
        'import os,subprocess,sys,time,json\nfrom pathlib import Path\n'
        'def test_child():\n'
        '    child=subprocess.Popen([sys.executable,"-c","import time;time.sleep(90)"],start_new_session=True)\n'
        f'    Path({str(controls / "ready")!r}).write_text(json.dumps([child.pid,sorted(os.sched_getaffinity(0))]))\n'
        + ('    child.terminate();child.wait()\n' if ending == 'normal' else '    time.sleep(90)\n'))
    output = root / '.cache/lifecycle'
    unrelated = subprocess.Popen([sys.executable, '-c', 'import time;time.sleep(90)'])
    log = (controls / 'driver.log').open('wb')
    driver = subprocess.Popen([sys.executable, '-m', 'scripts.ci_evidence.parallel_gate',
        '--repo', str(root), '--output', str(output), '--scaled', '--timeout',
        # The command deadline now includes all four nested serial allocations
        # and the deliberate collection delay. Production deadlines are fixed.
        '12' if ending == 'normal' else '7' if ending == 'timeout' else '3'],
        stdout=log, stderr=subprocess.STDOUT)
    try:
        deadline = time.monotonic() + 20
        while not (controls / 'ready').exists() and driver.poll() is None and time.monotonic() < deadline:
            time.sleep(.02)
        assert (controls / 'ready').exists(), (controls / 'driver.log').read_text()
        child, cpus = json.loads((controls / 'ready').read_text())
        assert 1 <= len(cpus) <= 4
        if ending == 'cancel': driver.send_signal(signal.SIGTERM)
        if ending == 'producer-loss': driver.kill()
        observed_exit = driver.wait(timeout=20)
        ownership = output / 'worker-0/ownership.json'
        while not ownership.exists() and time.monotonic() < deadline:
            time.sleep(.02)
        record = json.loads(ownership.read_text())
        assert record['remaining'] == []
        assert record['test_tmpdir_removed'] is True
        assert record['test_tmpdir_error'] is None
        assert not Path(record['test_tmpdir']).exists()
        assert record['test_tmpdir'] == gate.read(output / 'worker-0/launch.json')['test_tmpdir']
        assert record['cpu_seconds'] >= 0 and record['wall_seconds'] > 0
        assert record['cost_usd'] is None
        assert record['cpus'] == cpus
        assert record['cpus'] == gate.read(output / 'worker-0/launch.json')['cpus']
        assert record['observed_processes']
        assert record['reason'] == {'normal': 'completed', 'cancel': 'cancelled',
            'timeout': 'timeout', 'producer-loss': 'producer_lost'}[ending]
        assert unrelated.poll() is None
        if ending == 'normal':
            assert observed_exit == 0
        else:
            assert observed_exit != 0
            assert gate.consume(root, output)['status'] == 'FAIL'
        assert not Path(f'/proc/{child}').exists(), record
        if ending == 'timeout':
            packet = json.loads((output / 'worker-0/record/packet.json').read_text())
            assert packet['terminal']['state'] == 'incomplete'
            assert packet['process']['status'] == 'timeout'
            assert 'test_child' in (output / 'worker-0/record/events.jsonl').read_text()
    finally:
        if driver.poll() is None: driver.terminate(); driver.wait(timeout=20)
        unrelated.terminate(); unrelated.wait()
        log.close()


def test_declared_exclusive_group_has_no_overlapping_allocation(tmp_path):
    root = fixture_repo(tmp_path / 'repo')
    gate.write(root / 'scripts/ci_evidence/groups.json', {
        'version': 1, 'default_grouping': 'module', 'corpus_splits': [],
        'coupled_groups': [{'id': 'exclusive-fixture', 'reason': 'real scheduling control',
            'nodeids': ['tests/test_0.py::test_owned', 'tests/test_1.py::test_owned']}]})
    result = gate.run(root, root / '.cache/exclusive', timeout=30, scaled=True)
    assert result['status'] == 'PASS', result
    isolated = [row for row in result['workers'] if row['exclusive']]
    assert len(isolated) == 1
    assert sum(len(row['assignment']) for row in result['workers']) == 4
    assert all(row['finished'] <= isolated[0]['started'] for row in result['workers'] if not row['exclusive'])


def test_actual_address_space_bound_and_failure_before_timeout(tmp_path):
    root = fixture_repo(tmp_path / 'repo')
    (root / 'tests/test_0.py').write_text(
        'import mmap,resource,time,pytest\n'
        'def test_a_limit():\n'
        '    assert resource.getrlimit(resource.RLIMIT_AS) == (8*1024**3,8*1024**3)\n'
        '    with mmap.mmap(-1,3*1024**3) as reservation: assert len(reservation) == 3*1024**3\n'
        '    with pytest.raises(MemoryError): bytearray(8*1024**3)\n'
        'def test_b_failure(capsys):\n'
        '    with capsys.disabled(): print("failure retained before timeout", flush=True)\n'
        '    assert False, "failure retained before timeout"\n'
        'def test_z_hang():\n'
        '    time.sleep(90)\n')
    output = root / '.cache/timeout'
    result = gate.run(root, output, timeout=2, scaled=True)
    assert result['status'] == 'FAIL'
    worker = next(row for row in result['workers'] if 'tests/test_0.py::test_a_limit' in row['assignment'])
    record = output / f"worker-{worker['index']}/record"
    assert json.loads((record / 'packet.json').read_text())['process']['status'] == 'timeout'
    rows = [json.loads(line) for line in (record / 'events.jsonl').read_text().splitlines()]
    assert any(row.get('nodeid') == 'tests/test_0.py::test_a_limit' and row.get('phase') == 'call'
               and row.get('outcome') == 'passed' for row in rows)
    assert any(row.get('nodeid') == 'tests/test_0.py::test_b_failure' and row.get('outcome') == 'failed' for row in rows)
    assert 'failure retained before timeout' in (record / 'artifacts/child-output.txt').read_text()


def test_worker_collection_cannot_introduce_a_new_skip(tmp_path, monkeypatch):
    root = fixture_repo(tmp_path / 'repo')
    (root / 'tests/test_0.py').write_text(
        'import os,pytest\n'
        '@pytest.mark.skipif(bool(os.environ.get("PARALLEL_POLICY_CHANGED")), reason="worker-only skip")\n'
        'def test_owned(): assert True\n')
    assert gate.run(root, root / '.cache/control', timeout=30, scaled=True)['status'] == 'PASS'
    original = gate.spawn_owned
    def changed(command, cwd, output, environment, *args):
        return original(command, cwd, output, environment | {'PARALLEL_POLICY_CHANGED': '1'}, *args)
    monkeypatch.setattr(gate, 'spawn_owned', changed)
    output = root / '.cache/changed'
    refused = gate.run(root, output, timeout=30, scaled=True)
    assert refused['status'] == 'FAIL'
    assert any('policy_drift' == json.loads(path.read_text()).get('reason')
               for path in output.glob('worker-*/ownership.json'))


def test_owned_short_temporary_root_preserves_fixture_semantics_and_unrelated_state(tmp_path):
    import tempfile
    root = fixture_repo(tmp_path / 'repo')
    (root / 'tests/test_0.py').write_text('''
import os, socket, subprocess, sys
from pathlib import Path
from scripts.ci_evidence import partition

def test_temporary_contract(tmp_path):
    temporary = Path(os.environ['TMPDIR'])
    assert temporary.parent == Path('/tmp')
    assert len(str(temporary)) < 32
    assert not tmp_path.is_relative_to(Path.cwd())
    outside = subprocess.run(['git', '-C', str(tmp_path), 'rev-parse', '--git-dir'], capture_output=True)
    assert outside.returncode != 0
    with socket.socket(socket.AF_UNIX) as stream:
        stream.bind(str(tmp_path / 'real.socket'))
    worktree = tmp_path / 'worktrees' / 'a-real-attempt-with-an-encoded-project-directory' / 'us1'
    worktree.mkdir(parents=True)
    encoded = str(worktree).replace('/', '-')
    project = tmp_path / '.claude' / 'projects' / encoded
    project.mkdir(parents=True)
    (project / 'transcript.jsonl').write_text('actual file creation')
    nested = tmp_path / 'nested'
    nested.mkdir()
    (nested / 'test_inner.py').write_text('def test_inner(): assert True\\n')
    inventory = partition.collect_inventory(nested, ('-q',))
    assert inventory['rootdir'] == str(nested)
    assert [row['nodeid'] for row in inventory['selected']] == ['test_inner.py::test_inner']
    result = subprocess.run([sys.executable, '-m', 'pytest', '-q'], cwd=nested, capture_output=True)
    assert result.returncode == 0, result.stdout + result.stderr
''')
    with tempfile.TemporaryDirectory(prefix='237-unrelated-', dir='/tmp') as unrelated:
        marker = Path(unrelated) / 'preserved'
        marker.write_bytes(b'unrelated state')
        before = marker.stat()
        output = root / '.cache/temporary-control'
        result = gate.run(root, output, timeout=30, scaled=True)
        assert result['status'] == 'PASS', result
        assert marker.read_bytes() == b'unrelated state'
        assert marker.stat().st_ino == before.st_ino
        owned = []
        for worker in result['workers']:
            directory = output / f"worker-{worker['index']}"
            ownership = gate.read(directory / 'ownership.json')
            launch = gate.read(directory / 'launch.json')
            assert ownership['test_tmpdir'] == launch['test_tmpdir']
            assert ownership['test_tmpdir_removed'] is True
            assert ownership['test_tmpdir_error'] is None
            owned.append(ownership['test_tmpdir'])
            assert not Path(ownership['test_tmpdir']).exists()
        assert len(set(owned)) == 4


def test_an_edit_mid_run_stops_the_gate_within_seconds(tmp_path, monkeypatch):
    """A tree edited while its gate runs is refused at the next recheck, not at the end.

    Seen on spec 142's us4 (2026-11-24): the builder edited a docstring a minute
    into its gate, and the refusal came 22 minutes later, when a late worker's
    snapshot no longer matched. The evidence of a changed tree was never going
    to count (`consume` refuses it too), so the run now stops as soon as a
    recheck sees the change, and the refusal names the file.
    """
    import time
    root = fixture_repo(tmp_path / "repo")
    edited = root / "tests/test_3.py"
    (root / "tests/test_0.py").write_text(
        "import time\nfrom pathlib import Path\n"
        "def test_edits_its_own_source_then_waits():\n"
        f"    Path({str(edited)!r}).write_text('def test_owned():\\n    assert True\\n# edited\\n')\n"
        "    time.sleep(60)\n")
    git(root, "commit", "-qam", "a test that edits the source mid-run")
    monkeypatch.setattr(gate, "SOURCE_RECHECK_S", 0.5)
    output = root / ".cache/edited"
    started = time.monotonic()
    with pytest.raises(gate.Refusal, match=r"source tree changed during the run \(tests/test_3\.py\)"):
        gate.run(root, output, timeout=120, scaled=True)
    assert time.monotonic() - started < 40, "the edit was seen at a recheck, not after the sleeper"
    supervisor = gate.read(output / "supervisor.json")
    assert supervisor["cancelled"] is True
    assert not (output / "aggregate.json").exists(), "no aggregate is written for a changed tree"


def test_rechecks_of_an_unchanged_tree_never_stop_the_run(tmp_path, monkeypatch):
    """The control: rechecking often, an untouched tree still passes."""
    root = fixture_repo(tmp_path / "repo")
    monkeypatch.setattr(gate, "SOURCE_RECHECK_S", 0.01)
    rechecks = []
    original = gate.source_identity
    monkeypatch.setattr(gate, "source_identity",
                        lambda repo: rechecks.append(repo) or original(repo))
    result = gate.run(root, root / ".cache/unchanged", timeout=60, scaled=True)
    assert result["status"] == "PASS", result
    assert len(rechecks) > len(result["workers"]) + 2, "the run did recheck its source"


def test_changed_paths_names_every_difference_and_a_moved_head():
    before = {"head": "a", "files": {"x.py": ["100644", "1"], "y.py": ["100644", "2"]}}
    after = {"head": "b", "files": {"x.py": ["100644", "1"], "y.py": ["100755", "2"], "z.py": ["100644", "3"]}}
    assert gate.changed_paths(before, after) == ["HEAD", "y.py", "z.py"]
    assert gate.changed_paths(before, before) == []
