"""Full local verification with fresh collection and parent-observed processes.

No serial reference is manufactured here. Cold equivalence qualification is a
separate consumer of these retained raw records and an exact serial reference.
"""
from __future__ import annotations

import argparse
import ctypes
import resource
import select
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import tempfile
from types import SimpleNamespace
import uuid

from scripts.ci_evidence import aggregate, partition, run_partition as raw, timing_history, execution_profiles

Refusal = raw.Refusal
ARGS = ("-o", "addopts=", "-q")
SCHEMA = "ergane.parallel-gate/1"
#: How often a running gate re-reads the source tree it is testing. An edit
#: made mid-run means the evidence would describe a tree that is no longer the
#: one handed off, which `consume` already refuses, but only once every worker
#: has finished. Re-reading costs about 0.25 s on this repository, so the run
#: stops within seconds of the edit instead of 20 minutes later.
SOURCE_RECHECK_S = 10.0
#: Open files each worker may hold. systemd's default soft limit is 1,024, which
#: a factory worker's gates inherited, while a builder runs at 524,288: on
#: 2026-10-14 a gate worker ran out after one Temporal test server failed to
#: start, and 429 tests errored behind it, where the builder's own gate could
#: not. The Operator chose this figure on 2026-10-15. `factory/worker.py` now
#: raises its own limit too; this covers a gate that something else started.
OPEN_FILES = 65536


#: How many skipped tests a passing run names. The gate's recorded output keeps
#: its last 32 KiB, and this list has to fit there beside the verdict.
SKIPS_NAMED = 200


def skip_report(outcomes: dict) -> list[str]:
    """Which tests a passing run did not execute, for whoever reads the green.

    A skip is not a failure, so without this a test that is always skipped looks
    exactly like one that passed. An expected failure is recorded as skipped too,
    but it ran, so it is left out.
    """
    skipped = sorted(nodeid for nodeid, phases in outcomes.items()
                     if any(phase["outcome"] == "skipped" and "wasxfail" not in phase
                            for phase in phases.values()))
    if not skipped:
        return []
    dropped = len(skipped) - SKIPS_NAMED
    return [f"{len(skipped)} skipped: these tests did not run",
            *(f"SKIPPED {nodeid}" for nodeid in skipped[:SKIPS_NAMED]),
            *([f"{dropped} skipped tests are not named here"] if dropped > 0 else [])]


def changed_paths(before: dict, after: dict) -> list[str]:
    """Which files differ between two source identities, HEAD included."""
    names = set(before["files"]) | set(after["files"])
    changed = sorted(name for name in names if before["files"].get(name) != after["files"].get(name))
    if before["head"] != after["head"]:
        changed.insert(0, "HEAD")
    return changed


def _changed_source_refusal(changed: list[str], elapsed_s: float) -> str:
    shown = ", ".join(changed[:5]) + (f" and {len(changed) - 5} more" if len(changed) > 5 else "")
    return (f"source tree changed during the run ({shown}) after {elapsed_s:.0f}s; "
            "stopped instead of testing a tree that is no longer the one handed off. "
            "Make no edits while the gate runs, then run it again.")


def write(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, sort_keys=True) + "\n")


def read(path: Path):
    return json.loads(path.read_text())


def git(repo: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(repo), *args], stderr=subprocess.PIPE)


def source_identity(repo: Path) -> dict:
    paths = sorted(set(git(repo, "ls-files", "-z", "--cached", "--others",
                           "--exclude-standard").decode().split("\0")) - {""})
    files = {}
    for name in paths:
        path = repo / name
        if path.is_symlink():
            data, mode = os.readlink(path).encode(), "symlink"
        elif path.is_file():
            # Git records the executable bit, not a checkout's umask. Local
            # group-write permissions must not invalidate an identical VM tree.
            data, mode = path.read_bytes(), '100755' if path.stat().st_mode & 0o111 else '100644'
        elif not path.exists():
            continue
        else:
            raise Refusal(f"unsupported source entry: {name}")
        files[name] = [mode, hashlib.sha256(data).hexdigest()]
    return {"head": git(repo, "rev-parse", "HEAD").decode().strip(),
            "files": files, "sha256": raw._canonical_sha256(files)}


def snapshot(repo: Path, destination: Path, source: dict) -> None:
    subprocess.run(["git", "clone", "--quiet", "--shared", str(repo), str(destination)],
                   check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    for name in git(destination, "ls-files", "-z").decode().split("\0"):
        if name and name not in source["files"]:
            (destination / name).unlink(missing_ok=True)
    for name in source["files"]:
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.unlink(missing_ok=True)
        shutil.copy2(repo / name, target, follow_symlinks=False)
    copied = source_identity(destination)
    if copied != source:
        raise Refusal("independent checkout did not reproduce the exact source"
                      f" (differs at: {', '.join(changed_paths(source, copied)[:5])})")


def consume(repo: Path, output: Path) -> dict:
    """Audit records afresh; worker-written success fields are never authority."""
    errors, outcomes = [], {}
    report = {"schema": SCHEMA, "status": "FAIL", "errors": errors}
    try:
        supervisor = read(output / "supervisor.json")
        report.update(supervisor)
        report["errors"] = errors
        if supervisor["schema"] != SCHEMA or supervisor["source"] != source_identity(repo):
            raise Refusal("foreign or changed source")
        if supervisor["cancelled"] is not False:
            raise Refusal("supervisor cancelled or cancellation evidence absent")
        plan = raw._load_plan(output / "plan.json")
        declared = execution_profiles.local_profile(single_lane=supervisor['maximum_workers'] == 1)
        allocation = execution_profiles.validate(plan.get('execution_profile'), plan.get('workers'), expected=declared['name'])
        if (type(supervisor["maximum_workers"]) is not int
                or supervisor["maximum_workers"] not in (1, allocation['workers'])):
            raise Refusal("invalid supervisor worker bound")
        cpu_budget = supervisor['cpu_budget']
        if (not isinstance(cpu_budget, list) or len(cpu_budget) != supervisor['maximum_workers']
                or any(type(cpu) is not int or cpu < 0 for cpu in cpu_budget)
                or sorted(set(cpu_budget)) != cpu_budget):
            raise Refusal('invalid shared CPU budget')
        if (output / 'groups.json').read_bytes() != (repo / 'scripts/ci_evidence/groups.json').read_bytes():
            raise Refusal('group declaration differs from the current source')
        fresh = partition.collect_inventory(repo, ARGS)
        problems = partition.validate_plan(
            plan=plan, inventory=fresh, groups_path=output / "groups.json",
            checkout_sha=supervisor["source"]["head"],
            dependency_lock_path=repo / "uv.lock", timings_path=output / "timings.json")
        if problems or fresh["deselected"]:
            raise Refusal(f"stale or incomplete full plan: {problems}")
        workers = supervisor["workers"]
        if [worker["index"] for worker in workers] != list(range(len(plan["partitions"]))):
            raise Refusal("absent or repeated worker")
        if len({worker["pid"] for worker in workers}) != len(workers):
            raise Refusal("repeated process identity")
        if any(type(worker["pid"]) is not int or worker["pid"] <= 0 for worker in workers):
            raise Refusal("invalid process identity")
        for worker in workers:
            overlap = [other for other in workers if
                other['started'] <= worker['started'] < other['finished']]
            if len(overlap) > supervisor['maximum_workers']:
                raise Refusal('observed worker overlap exceeded its allocation')
            if worker['exclusive'] and any(other is not worker and
                    other['started'] < worker['finished'] and worker['started'] < other['finished']
                    for other in workers):
                raise Refusal('exclusive process group overlapped another allocation')
        entries = {entry["nodeid"]: entry for entry in fresh["selected"]}
        for worker, assignment in zip(workers, plan["partitions"], strict=True):
            index, ids = worker["index"], assignment["nodeids"]
            try:
                if worker["assignment"] != ids or type(worker["exit_code"]) is not int:
                    raise Refusal("assignment or observed exit absent")
                root = output / f"worker-{index}"
                if source_identity(root / "checkout") != supervisor["source"]:
                    raise Refusal("worker source changed")
                record = root / "record"
                ownership = read(root / 'ownership.json')
                if ownership.get('reason') != 'completed':
                    raise Refusal('executor refused: ' + str(ownership.get('reason')))
                if (ownership['watcher_pid'] != worker['pid'] or ownership['remaining']
                        or ownership['reason'] != 'completed' or ownership['cpus'] != cpu_budget):
                    raise Refusal('executor ownership, resource or completion evidence refused')
                if (ownership['test_tmpdir'] != read(root / 'launch.json')['test_tmpdir']
                        or ownership['test_tmpdir_removed'] is not True or ownership['test_tmpdir_error']):
                    raise Refusal('owned test temporary directory cleanup is incomplete')
                if ownership['policy_sha256'] != raw._canonical_sha256([entries[node] for node in ids]):
                    raise Refusal('executor collection changed the node/skip/xfail contract')
                if ownership['reader_path'] != str(root / 'checkout/scripts/ci_evidence/parallel_gate.py'):
                    raise Refusal('executor imported a foreign reader')
                packet = raw._load_packet(record)
                _, rows, _, _, _ = raw._events_binding(record, packet, f"worker {index}")
                raw._check_rows(rows)
                collection, session = raw._collection_facts(rows)
                raw._check_session_rows(packet, rows, session, "worker")
                raw._check_assignment_rows(rows, collection, ids)
                identity = SimpleNamespace(
                    repository=str(repo), checkout_sha=supervisor["source"]["head"],
                    source_head=supervisor["source"]["head"], event_sha=supervisor["source"]["head"],
                    workflow="local-full", run_id=supervisor["run_id"], attempt="1",
                    job_id=f"worker-{index}", runner="local", dependency_lock=repo / "uv.lock",
                    pytest_arg=list(ARGS))
                raw._check_identity(packet, identity, index, ids)
                raw._check_process(packet, worker["exit_code"])
                state, reasons = raw._derive_terminal(rows, collection, session, ids, packet)
                raw._check_summary(packet, state, rows, collection, session)
                raw._check_seal(packet)
                by_node = raw._by_node(rows)
                raw._check_policy(entries, by_node, ids)
                outcomes.update(aggregate._outcome_projection({"by_node": by_node}, ids))
                if state != "complete" or worker["exit_code"] != 0:
                    raise Refusal(f"{state}: {reasons}")
            except (Refusal, OSError, ValueError, KeyError, TypeError) as error:
                errors.append(f"worker {index}: {error}")
        if set(outcomes) != set(entries):
            errors.append("raw union is not the exhaustive full inventory")
        report["inventory_sha256"] = fresh["binding"]["inventory_sha256"]
    except (Refusal, partition.PartitionError, OSError, ValueError, KeyError, TypeError) as error:
        errors.append(str(error))
    report.update(status="FAIL" if errors else "PASS", outcomes=outcomes)
    return report


def process_table() -> dict:
    """Only parent/start-time facts; no unrelated commands, environments or signals."""
    table = {}
    for path in Path('/proc').glob('[0-9]*/stat'):
        try:
            row = path.read_text().rsplit(')', 1)[1].split()
            table[int(path.parent.name)] = {
                'ppid': int(row[1]), 'start': int(row[19]), 'state': row[0],
                'rss': max(0, int(row[21])) * os.sysconf('SC_PAGE_SIZE')}
        except (OSError, ValueError, IndexError):
            continue
    return table


def descendants(pid: int, table: dict) -> dict:
    found = {pid}
    while True:
        children = {child for child, row in table.items() if row['ppid'] in found}
        updated = found | children
        if updated == found:
            return {child: table[child] for child in found - {pid} if child in table}
        found = updated


def signal_owned(rows: dict, signum: int) -> None:
    current = process_table()
    for pid, identity in rows.items():
        if current.get(pid, {}).get('start') == identity['start']:
            try:
                os.kill(pid, signum)
            except ProcessLookupError:
                pass


def watch(root: Path, producer_fd: int) -> int:
    """Independent Linux subreaper: producer loss cannot strand its allocation.

    Affinity is inherited by descendants. Address-space bounds are per process;
    aggregate RSS and process count are additionally sampled and enforced here.
    This is lifecycle ownership inside the declared backend, not a new sandbox.
    """
    launch = read(root / 'launch.json')
    if ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0) != 0:
        raise Refusal('Linux child subreaper is unavailable')
    cpus = set(launch['cpus'])
    if len(cpus) not in (1, 2, 4, 8, 12) or not cpus <= os.sched_getaffinity(0):
        raise Refusal('executor CPU allocation is unavailable')
    os.sched_setaffinity(0, cpus)
    # Temporal's native Java test server reserves address space well beyond
    # resident usage. Bound virtual reservation separately from the RSS budget.
    resource.setrlimit(resource.RLIMIT_AS, (8 * 1024**3, 8 * 1024**3))
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    if soft < min(hard, OPEN_FILES):
        resource.setrlimit(resource.RLIMIT_NOFILE, (min(hard, OPEN_FILES), hard))
    started = time.monotonic()
    observed, remaining = {}, {}
    peak_rss, peak_processes = 0, 0
    reason, signalled_at = 'completed', None
    expected = launch['policy_entries']
    child = None
    child_exit = None
    interrupted = False
    temporary = None
    temporary_identity = None
    temporary_removed = False
    temporary_error = None
    def interrupt(signum, frame):
        nonlocal interrupted
        interrupted = True
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, interrupt)
    try:
        # Test fixtures need a short root outside every source checkout. The
        # declared bwrap backend already provides private /tmp; records stay
        # in the checkout. The watcher owns this exact directory until teardown.
        temporary = tempfile.TemporaryDirectory(prefix='ep-', dir='/tmp', delete=False)
        temporary_path = Path(temporary.name)
        temporary_identity = temporary_path.stat()
        launch['test_tmpdir'] = temporary.name
        write(root / 'launch.json', launch)
        os.environ.update({key: temporary.name for key in ('TMPDIR', 'TMP', 'TEMP')})
        tempfile.tempdir = None
        current = partition.collect_inventory(Path(launch['cwd']),
            (*ARGS, *[entry['nodeid'] for entry in expected]))
        if current['deselected'] or current['selected'] != expected:
            reason = 'policy_drift'
            return 2
        execution_started = time.monotonic()
        if launch.get('deadline') is not None:
            # Collection/startup consume the same command budget. Let the
            # original recorder observe its own timeout and retain that packet.
            position = launch['command'].index('--timeout-seconds') + 1
            launch['timeout'] = max(.001, launch['deadline'] - execution_started)
            launch['command'][position] = str(launch['timeout'])
            write(root / 'launch.json', launch)
        child = subprocess.Popen(launch['command'], cwd=launch['cwd'])
        while True:
            now = time.monotonic()
            rows = descendants(os.getpid(), process_table())
            # A killed grandchild may be adopted while pytest remains alive.
            # Reap only exited direct adoptees, never Popen's recorder child.
            # Otherwise liveness probes see our zombies for the entire suite.
            for pid, row in rows.items():
                if pid != child.pid and row['ppid'] == os.getpid() and row['state'] == 'Z':
                    try:
                        os.waitpid(pid, os.WNOHANG)
                    except ChildProcessError:
                        pass
            for pid, row in rows.items():
                observed[f"{pid}:{row['start']}"] = {'pid': pid, 'start': row['start'], 'ppid': row['ppid']}
            peak_rss = max(peak_rss, sum(row['rss'] for row in rows.values()))
            peak_processes = max(peak_processes, len(rows))
            if signalled_at is None:
                if select.select([producer_fd], [], [], 0)[0] and not os.read(producer_fd, 1):
                    reason = 'producer_lost'
                elif interrupted or (root / 'cancel').exists():
                    reason = 'cancelled'
                elif now - execution_started >= launch['timeout'] + 5:
                    reason = 'timeout'
                elif peak_rss > 2 * 1024**3 or len(rows) > 256:
                    reason = 'resource_limit'
                else:
                    for pid, row in rows.items():
                        try:
                            if row['state'] != 'Z' and not os.sched_getaffinity(pid) <= cpus:
                                reason = 'cpu_escape'
                        except ProcessLookupError:
                            pass
                if reason != 'completed':
                    # The recorder owns its deadline and timeout packet. Give
                    # it bounded startup/teardown headroom without turning that
                    # timeout into a cancellation-file observation.
                    if reason != 'timeout':
                        (root / 'cancel').touch()
                    signalled_at = now
            child_exit = child.poll()
            if child_exit is not None:
                if child_exit == 124 and reason == 'completed':
                    reason = 'timeout'
                # Reparented setsid descendants remain ours because of subreaping.
                signal_owned(rows, signal.SIGKILL)
                while True:
                    try:
                        if os.waitpid(-1, os.WNOHANG)[0] == 0:
                            break
                    except ChildProcessError:
                        break
                remaining = descendants(os.getpid(), process_table())
                if not remaining:
                    break
            if signalled_at is not None and now - signalled_at > 2:
                signal_owned(rows, signal.SIGKILL)
            time.sleep(.02)
    except BaseException:
        reason = 'supervisor_error'
        raise
    finally:
        signal_owned(descendants(os.getpid(), process_table()), signal.SIGKILL)
        if child is not None:
            child.wait()
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            try:
                pid, _ = os.waitpid(-1, os.WNOHANG)
                if pid == 0:
                    time.sleep(.01)
            except ChildProcessError:
                break
        remaining = descendants(os.getpid(), process_table())
        if temporary is not None and not remaining:
            try:
                current_identity = Path(temporary.name).lstat()
                if not os.path.samestat(temporary_identity, current_identity):
                    raise Refusal('test temporary directory identity changed')
                temporary.cleanup()
                temporary_removed = not Path(temporary.name).exists()
            except FileNotFoundError:
                temporary_removed = True
            except (OSError, Refusal) as error:
                reason = 'temporary_cleanup_refused'
                temporary_error = str(error)
        usage = resource.getrusage(resource.RUSAGE_CHILDREN)
        write(root / 'ownership.json', {
            'watcher_pid': os.getpid(), 'recorder_pid': child.pid if child is not None else None,
            'test_tmpdir': temporary.name if temporary is not None else None,
            'test_tmpdir_removed': temporary_removed,
            'test_tmpdir_error': temporary_error,
            'policy_sha256': raw._canonical_sha256(expected),
            'reader_path': str(Path(__file__).resolve()), 'recorder_path': launch['command'][1],
            'recorder_exit': child.returncode if child is not None else None, 'reason': reason,
            'cpus': sorted(os.sched_getaffinity(0)), 'observed_processes': list(observed.values()),
            'remaining': list(remaining), 'peak_rss_bytes': peak_rss,
            'peak_processes': peak_processes, 'address_space_per_process_bytes': 8 * 1024**3,
            'aggregate_rss_limit_bytes': 2 * 1024**3, 'process_limit': 256,
            'wall_seconds': time.monotonic() - started,
            'cpu_seconds': usage.ru_utime + usage.ru_stime,
            'supervisor_cpu_seconds': resource.getrusage(resource.RUSAGE_SELF).ru_utime
                + resource.getrusage(resource.RUSAGE_SELF).ru_stime,
            'cost_usd': None})
        os.close(producer_fd)
    return (child.returncode if child.returncode is not None and child.returncode >= 0 else 1) if reason == 'completed' and not remaining else 124


def spawn_owned(command: list[str], cwd: Path, root: Path, environment: dict,
                timeout: float, cpu: int | list[int], policy_entries: list, deadline=None):
    write(root / 'launch.json', {'command': command, 'cwd': str(cwd),
                               'cpus': [cpu] if isinstance(cpu, int) else cpu, 'timeout': timeout,
                               'deadline': deadline, 'policy_entries': policy_entries})
    read_fd, write_fd = os.pipe()
    log = (root / 'supervisor-output.txt').open('wb')
    try:
        process = subprocess.Popen([sys.executable, '-m', 'scripts.ci_evidence.parallel_gate',
            '_watch', str(root), str(read_fd)], cwd=cwd, env=environment,
            pass_fds=(read_fd,), stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    except BaseException:
        os.close(write_fd)
        log.close()
        raise
    finally:
        os.close(read_fd)
    return process, write_fd, log


def run_owned(command: list[str], repo: Path, root: Path, timeout: float, policy_entries: list,
              *, cpus_per_vm: int = 1):
    """One hosted partition uses one allocation and forbids nested full fanout."""
    environment = os.environ | {'ERGANE_PARALLEL_EXECUTOR': str(root),
        'PYTHONPATH': str(repo), 'PYTHONDONTWRITEBYTECODE': '1'}
    if type(cpus_per_vm) is not int or cpus_per_vm not in (1, 2):
        raise Refusal('one hosted executor may own at most two CPUs')
    cpus = sorted(os.sched_getaffinity(0))[:cpus_per_vm]
    if len(cpus) != cpus_per_vm:
        raise Refusal('declared CPU allocation is unavailable')
    process, producer_fd, log = spawn_owned(command, repo, root, environment,
        timeout, cpus, policy_entries)
    try:
        code = process.wait(timeout=timeout + 15)
    finally:
        os.close(producer_fd)
        log.close()
    result = subprocess.CompletedProcess(command, code,
        (root / 'supervisor-output.txt').read_text(errors='replace'), '')
    result.pid = process.pid
    return result


def run(repo: Path, output: Path, *, timeout: float, scaled: bool = False,
        history_paths: tuple[Path, ...] = ()) -> dict:
    nested = bool(os.environ.get("ERGANE_PARALLEL_EXECUTOR"))
    if nested and not scaled:
        raise Refusal("nested full parallel driver is forbidden")
    if not math.isfinite(timeout) or timeout <= 0:
        raise Refusal("a finite positive deadline is required")
    allocation = execution_profiles.local_profile(single_lane=nested or scaled)
    deadline = time.monotonic() + timeout
    repo, output = repo.resolve(), output.resolve()
    if not output.is_relative_to(repo / ".cache"):
        raise Refusal("scratch must be within the declared checkout .cache")
    if output.exists():
        raise Refusal("output already exists; no evidence is overwritten")
    source = source_identity(repo)
    fresh = partition.collect_inventory(repo, ARGS)
    if fresh["deselected"] or not fresh["selected"]:
        raise Refusal("full inventory is empty or deselected")
    if scaled and len(fresh["selected"]) > 16:
        raise Refusal("scaled controls cannot execute the complete repository")
    output.mkdir(parents=True)
    historical = timing_history.declared(repo) + [partition._read_json(path, 'timing history') for path in history_paths]
    write(output / "timings.json", timing_history.scheduling_record(historical, fresh, {
        "checkout_sha": source["head"], "dependency_lock_sha256": raw._sha256_file(repo / "uv.lock"),
        **fresh["binding"]}, runner_class='local'))
    shutil.copyfile(repo / "scripts/ci_evidence/groups.json", output / "groups.json")
    plan = partition.build_plan(inventory=fresh, timings_path=output / "timings.json",
        groups_path=output / "groups.json", workers=allocation['workers'],
        profile=allocation['name'],
        checkout_sha=source["head"], dependency_lock_path=repo / "uv.lock")
    write(output / "plan.json", plan)
    run_id, workers, active = uuid.uuid4().hex, [], []
    maximum = 1 if nested or scaled else allocation['workers']
    cpus = sorted(os.sched_getaffinity(0))[:1 if nested or scaled else allocation['total_cpus']]
    cancelled = False
    expired = False
    def cancel(signum, frame):
        nonlocal cancelled
        cancelled = True
    handlers = {sig: signal.signal(sig, cancel) for sig in (signal.SIGTERM, signal.SIGINT)}
    def exclusive(assignment):
        return any(name.startswith('coupled:exclusive-') for name in assignment['group_ids'])
    pending = sorted(plan['partitions'], key=exclusive)
    run_started = time.monotonic()
    next_recheck = run_started + SOURCE_RECHECK_S
    changed: list[str] = []
    try:
        while pending or active:
            if time.monotonic() >= deadline:
                cancelled = True
                expired = True
            if not changed and time.monotonic() >= next_recheck:
                next_recheck = time.monotonic() + SOURCE_RECHECK_S
                try:
                    current = source_identity(repo)
                except (OSError, subprocess.CalledProcessError):
                    current = None  # caught mid-write; read it again at the next recheck
                changed = changed_paths(source, current) if current is not None else []
                if changed:
                    cancelled = True
            while pending and len(active) < maximum and not cancelled:
                if active and (exclusive(pending[0]) or any(exclusive(item[3]) for item in active)):
                    break
                assignment = pending.pop(0)
                index = assignment["index"]
                root = output / f"worker-{index}"
                root.mkdir()
                snapshot(repo, root / "checkout", source)
                remaining = max(.001, deadline - time.monotonic())
                environment = os.environ | {"PYTHONPATH": str(root / "checkout"),
                    "ERGANE_PARALLEL_EXECUTOR": run_id, "PYTHONDONTWRITEBYTECODE": "1"}
                command = [sys.executable, str(root / "checkout/scripts/ci_evidence/record_serial.py")]
                for key, value in {"record-dir": root / "record", "repo": repo,
                    "checkout-sha": source["head"], "source-head": source["head"],
                    "event-sha": source["head"], "workflow": "local-full", "run-id": run_id,
                    "attempt": "1", "job-id": f"worker-{index}", "runner": "local",
                    "dependency-lock": root / "checkout/uv.lock", "timeout-seconds": remaining,
                    "cancel-file": root / "cancel"}.items():
                    command.extend((f"--{key}", str(value)))
                command.extend(("--run-input", f"partition={index}", "--run-input",
                    f"assignment_sha256={raw._canonical_sha256(assignment['nodeids'])}",
                    "--", *ARGS, *assignment["nodeids"]))
                started = time.monotonic()
                process, producer_fd, log = spawn_owned(command, root / 'checkout', root,
                    environment, remaining, cpus,
                    [entry for entry in fresh['selected'] if entry['nodeid'] in set(assignment['nodeids'])], deadline)
                active.append((process, started, root, assignment, producer_fd, log))
            for item in list(active):
                process, started, root, assignment, producer_fd, log = item
                if cancelled and not expired:
                    (root / "cancel").touch()
                if time.monotonic() > deadline + 15:
                    signal_owned(descendants(process.pid, process_table()), signal.SIGKILL)
                    process.kill()
                if process.poll() is not None:
                    workers.append({"index": assignment["index"], "assignment": assignment["nodeids"],
                        "pid": process.pid, "exit_code": process.wait(),
                        "started": started, "finished": time.monotonic(),
                        "exclusive": exclusive(assignment), "duration_s": time.monotonic() - started})
                    os.close(producer_fd)
                    log.close()
                    active.remove(item)
            if cancelled and not active:
                break
            if active:
                time.sleep(.02)
    finally:
        for process, _, root, _, producer_fd, log in active:
            (root / 'cancel').touch()
            os.close(producer_fd)
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                signal_owned(descendants(process.pid, process_table()), signal.SIGKILL)
                process.kill(); process.wait()
            log.close()
        for sig, handler in handlers.items():
            signal.signal(sig, handler)
        write(output / "supervisor.json", {"schema": SCHEMA, "source": source, "run_id": run_id,
            "workers": sorted(workers, key=lambda worker: worker["index"]),
            "cancelled": cancelled, "maximum_workers": maximum, "cpu_budget": cpus, "cost_usd": None})
    if changed:
        raise Refusal(_changed_source_refusal(changed, time.monotonic() - run_started))
    report = consume(repo, output)
    write(output / "aggregate.json", report)
    return report


def receipt(repo: Path, path: Path, expected_head: str) -> dict:
    document = read(path)
    identity = source_identity(repo)
    if identity['head'] != expected_head or document.get('source') != identity:
        raise Refusal('receipt checkout differs from the exact tested source')
    inventory = partition.collect_inventory(repo, ARGS)
    if (inventory['deselected'] or document.get('inventory_sha256') != inventory['binding']['inventory_sha256']
            or set(document.get('outcomes', {})) != {entry['nodeid'] for entry in inventory['selected']}):
        raise Refusal('receipt full inventory is incomplete or stale')
    if document.get('status') != 'PASS' or document.get('errors') or document.get('cancelled') is not False:
        raise Refusal('receipt has no complete successful aggregate')
    return document


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--expected-head")
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--timeout", type=float, default=2400)
    parser.add_argument("--scaled", action="store_true")
    parser.add_argument('--timing-history', type=Path, action='append', default=[])
    args = parser.parse_args()
    try:
        if args.expected_head and source_identity(args.repo)['head'] != args.expected_head:
            raise Refusal('declared checkout differs from the actual Git identity')
        if args.audit:
            report = consume(args.repo.resolve(), args.audit.resolve())
        elif args.receipt:
            if not args.expected_head:
                raise Refusal('receipt requires an exact checkout declaration')
            report = receipt(args.repo, args.receipt, args.expected_head)
        else:
            output = args.output or args.repo / '.cache' / ('parallel-' + uuid.uuid4().hex)
            print('parallel gate records: ' + str(output), flush=True)
            report = run(args.repo, output, timeout=args.timeout, scaled=args.scaled,
                         history_paths=tuple(args.timing_history))
        if report["status"] == "PASS":
            print("".join(line + "\n" for line in skip_report(report["outcomes"])), end="")
        print(json.dumps({key: report[key] for key in ("status", "errors")}))
        return 0 if report["status"] == "PASS" else 1
    except (Refusal, partition.PartitionError) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == '_watch':
        raise SystemExit(watch(Path(sys.argv[2]), int(sys.argv[3])))
    raise SystemExit(main())
