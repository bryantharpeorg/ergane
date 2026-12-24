"""Fresh policy-bound pytest collection and deterministic whole-group planning.

Reviewed module declarations, bounded inputs and exact validation; never runs tests.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import stat
import signal
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

import pytest
from scripts.ci_evidence import execution_profiles

SCHEMA_VERSION = 1
MAX_WORKERS = 4
MAX_JSON_BYTES = 64 * 1024 * 1024
MAX_PACKET_BYTES = 256 * 1024 * 1024
MAX_NODE_IDS = 100_000
MAX_NODE_ID_BYTES = 128 * 1024
COLLECTION_TIMEOUT_S = 600
_COLLECTOR = None


class PartitionError(RuntimeError):
    """A planner input or reviewed grouping declaration is invalid."""


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _sha256(value: object) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _no_symlinks(path: Path) -> None:
    absolute = path.absolute()
    if ".." in absolute.parts or any(part.is_symlink() for part in (absolute, *absolute.parents)):
        raise PartitionError("unsafe traversal or symlink input/output path")


def _read_bytes(path: Path, description: str, remaining: int = MAX_PACKET_BYTES) -> bytes:
    try:
        _no_symlinks(path)
        # Refuse links/FIFOs without blocking, then require an opened regular file.
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise PartitionError(f"{description} must be a regular file: {path}")
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                raw = stream.read(min(MAX_JSON_BYTES, remaining) + 1)
        finally:
            os.close(descriptor)
    except OSError as error:
        raise PartitionError(f"cannot read {description}: {path}") from error
    if len(raw) > MAX_JSON_BYTES:
        raise PartitionError(f"{description} exceeds {MAX_JSON_BYTES} bytes: {path}")
    if len(raw) > remaining:
        raise PartitionError(f"total packet inputs exceed {MAX_PACKET_BYTES} bytes at {description}: {path}")
    return raw


class _Inputs:
    """One operation's bounded snapshot: count each declared file path once."""

    def __init__(self, **values):
        self.remaining = MAX_PACKET_BYTES
        self.files: dict[Path, bytes] = {}
        for name, value in values.items():
            size = 0
            encoder = json.JSONEncoder(ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
            for chunk in encoder.iterencode(value):
                count = len(chunk.encode("utf-8"))
                size += count
                if size > MAX_JSON_BYTES:
                    raise PartitionError(f"{name} exceeds {MAX_JSON_BYTES} bytes")
                self.remaining -= count
                if self.remaining < 0:
                    raise PartitionError(f"total packet inputs exceed {MAX_PACKET_BYTES} bytes at {name}")

    def read(self, path: Path, description: str) -> bytes:
        path = path.absolute()
        if path not in self.files:
            raw = _read_bytes(path, description, self.remaining)
            self.remaining -= len(raw)
            self.files[path] = raw
        return self.files[path]


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise PartitionError(f"duplicate JSON key: {key[:120]}")
        result[key] = value
    return result


def _decode_json(raw: bytes, description: str) -> object:
    def reject_constant(value: str):
        raise PartitionError(f"non-finite JSON value in {description}: {value}")
    def finite_float(value: str):
        result = float(value)
        if not math.isfinite(result):
            raise PartitionError(f"non-finite JSON number in {description}")
        return result
    try:
        value = json.loads(raw, object_pairs_hook=_unique_object,
                           parse_constant=reject_constant, parse_float=finite_float)
        for chunk in json.JSONEncoder(ensure_ascii=False).iterencode(value):
            chunk.encode("utf-8")  # Refuse escaped lone surrogates before use.
        return value
    except (ValueError, RecursionError) as error:
        raise PartitionError(f"invalid JSON in {description}") from error


def _read_json(path: Path, description: str) -> object:
    return _decode_json(_read_bytes(path, description), description)


def _closed(value: object, required: set[str], optional: set[str], description: str) -> dict:
    if not isinstance(value, dict) or not required <= value.keys() or value.keys() - required - optional:
        raise PartitionError(f"invalid or unexpected fields in {description}")
    return value


def _nodeid(value: object) -> str:
    if (not isinstance(value, str) or not value or any(0xD800 <= ord(c) <= 0xDFFF for c in value)
            or len(value.encode("utf-8")) > MAX_NODE_ID_BYTES):
        raise PartitionError(f"node id must be valid UTF-8, nonempty and at most {MAX_NODE_ID_BYTES} bytes")
    module = value.split("::", 1)[0]
    path = PurePosixPath(module)
    if path.is_absolute() or ".." in path.parts or "\\" in module or any(ord(c) < 32 for c in value):
        raise PartitionError("unsafe node id path")
    return value


class _InventoryCollector:
    """A subprocess-local pytest hook that records the complete policy inventory."""

    def __init__(self, output_path: Path):
        self.output_path = output_path
        self.selected: list[dict[str, object]] = []
        self.deselected: list[dict[str, object]] = []
        self.collection_errors: list[dict[str, object]] = []
        self.rootdir = ""
        self.arguments: list[str] = []
        self.configuration: dict[str, object] = {}

    def _entry(self, item: pytest.Item) -> dict[str, object]:
        from _pytest.skipping import evaluate_skip_marks, evaluate_xfail_marks

        if not item.path.resolve().is_relative_to(item.config.rootpath.resolve()):
            raise PartitionError("collected test escapes repository root")
        skip = evaluate_skip_marks(item)
        xfail = evaluate_xfail_marks(item)
        # Pytest itself resolves conditional marks in the collected item's
        # globals. Recording names or condition strings alone loses policy.
        def exception_name(value):
            if value is None:
                return None
            if isinstance(value, tuple):
                return [exception_name(member) for member in value]
            if isinstance(value, type) and issubclass(value, BaseException):
                return f"{value.__module__}.{value.__qualname__}"
            raise PartitionError("unsupported xfail raises policy")

        return {
            "nodeid": item.nodeid,
            "markers": sorted({marker.name for marker in item.iter_markers()}),
            "outcome_policy": {
                "skip": None if skip is None else {"reason": skip.reason},
                "xfail": None if xfail is None else {
                    "reason": xfail.reason, "run": xfail.run,
                    "strict": xfail.strict, "raises": exception_name(xfail.raises),
                },
            },
        }

    def pytest_collection(self, session: pytest.Session) -> None:
        self.selected = [self._entry(item) for item in session.items]
        self.rootdir = str(session.config.rootpath)
        self.arguments = list(session.config.invocation_params.args)
        self.configuration = {
            key: session.config.getini(key)
            for key in (
                "addopts",
                "markers",
                "testpaths",
                "python_files",
                "python_classes",
                "python_functions",
                "xfail_strict",
            )
        }
        self.configuration["runxfail"] = session.config.getoption("runxfail")
        self.configuration["keyword"] = session.config.getoption("keyword")
        self.configuration["markexpr"] = session.config.getoption("markexpr")
        self.configuration["pytest_version"] = pytest.__version__
        # The version alone: the build string in sys.version differs between two
        # point images of one runner label, and each worker recomputes this hash.
        self.configuration["python_version"] = platform.python_version()

    def pytest_deselected(self, items: list[pytest.Item]) -> None:
        self.deselected.extend(self._entry(item) for item in items)

    def pytest_collectreport(self, report: pytest.CollectReport) -> None:
        if report.outcome != "passed":
            self.collection_errors.append(
                {"nodeid": str(report.nodeid), "outcome": str(report.outcome)}
            )

    def write(self) -> None:
        payload = {
            "selected": self.selected,
            "deselected": self.deselected,
            "collection_errors": self.collection_errors,
            "rootdir": self.rootdir,
            "args": self.arguments,
            "configuration": self.configuration,
        }
        self.output_path.write_bytes(_canonical_bytes(payload) + b"\n")


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("ci-evidence-partition")
    group.addoption(
        "--inventory-out",
        action="store",
        default=None,
        help="write the collection policy inventory; inert when unset",
    )


def pytest_configure(config: pytest.Config) -> None:
    global _COLLECTOR
    inventory_out = config.getoption("inventory_out")
    _COLLECTOR = _InventoryCollector(Path(inventory_out)) if inventory_out else None


def pytest_unconfigure(config: pytest.Config) -> None:
    global _COLLECTOR
    if _COLLECTOR is not None:
        _COLLECTOR.write()
        _COLLECTOR = None


@pytest.hookimpl(hookwrapper=True)
def pytest_collection(session: pytest.Session):
    yield
    if _COLLECTOR is not None:
        _COLLECTOR.pytest_collection(session)


def pytest_deselected(items: list[pytest.Item]) -> None:
    if _COLLECTOR is not None:
        _COLLECTOR.pytest_deselected(items)


def pytest_collectreport(report: pytest.CollectReport) -> None:
    if _COLLECTOR is not None:
        _COLLECTOR.pytest_collectreport(report)


def collect_inventory(repo_root: Path, pytest_args: tuple[str, ...]) -> dict:
    """Run one fresh pytest collection and return its policy inventory."""
    repo_root = repo_root.resolve()
    if not repo_root.is_dir():
        raise PartitionError(f"repo root is not a directory: {repo_root}")

    with tempfile.TemporaryDirectory(prefix=".ergane-partition-", dir=repo_root) as temp:
        output_path = Path(temp) / "inventory.json"
        environment = os.environ.copy()
        # The collector module is this implementation, even for a disposable
        # target outside this checkout. Relative inherited paths are not roots.
        module_root = Path(__file__).resolve().parents[2]
        python_paths = [str(module_root), str(repo_root)]
        python_paths.extend(str(Path(part).resolve()) for part in environment.get("PYTHONPATH", "").split(os.pathsep) if part)
        environment["PYTHONPATH"] = os.pathsep.join(dict.fromkeys(python_paths))
        command = [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "--inventory-out",
            str(output_path),
            "-p",
            "scripts.ci_evidence.partition",
            *pytest_args,
        ]
        # The bounded inventory and parent-observed exit are the evidence;
        # arbitrary collector console output is neither proof nor safe to
        # accumulate. Fence the complete owned process group on every exit.
        with subprocess.Popen(command, cwd=repo_root, env=environment,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              start_new_session=True) as process:
            try:
                return_code = process.wait(timeout=COLLECTION_TIMEOUT_S)
            except subprocess.TimeoutExpired as error:
                raise PartitionError("pytest collection timed out") from error
            finally:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
        if return_code != 0:
            raise PartitionError(f"pytest collection exit {return_code}; no plan allowed")
        try:
            payload = _read_json(output_path, "collector inventory")
        except (OSError, PartitionError) as error:
            raise PartitionError(
                "pytest collection did not produce an inventory; "
                f"exit {return_code}; bounded inventory missing or invalid"
            ) from error

    _closed(payload, {"selected", "deselected", "collection_errors", "rootdir", "args", "configuration"}, set(), "collector inventory")
    selected = payload.get("selected")
    deselected = payload.get("deselected")
    if not isinstance(selected, list) or not all(
        isinstance(entry, dict)
        and isinstance(entry.get("nodeid"), str)
        and isinstance(entry.get("markers"), list)
        for entry in selected
    ):
        raise PartitionError("pytest collector returned an invalid selected inventory")
    if not isinstance(deselected, list) or not all(
        isinstance(entry, dict)
        and isinstance(entry.get("nodeid"), str)
        and isinstance(entry.get("markers"), list)
        for entry in deselected
    ):
        raise PartitionError("pytest collector returned an invalid deselection inventory")
    collection_errors = payload.get("collection_errors")
    if collection_errors:
        raise PartitionError(f"pytest collection errors: {collection_errors[:8]}")

    configuration = payload.get("configuration")
    if not isinstance(configuration, dict):
        raise PartitionError("pytest collector returned no configuration")
    rootdir = str(payload.get("rootdir", ""))
    arguments = list(pytest_args)
    inventory_entries = selected
    deselection_entries = deselected
    inventory_value = {
        "selected": inventory_entries,
        "deselected": deselection_entries,
    }
    configuration_value = {
        "rootdir": rootdir,
        "arguments": arguments,
        "configuration": configuration,
    }
    inventory = {
        "selected": inventory_entries,
        "deselected": deselection_entries,
        "rootdir": rootdir,
        "args": arguments,
        "configuration": configuration,
        "binding": {
            "inventory_sha256": _sha256(inventory_value),
            "configuration_sha256": _sha256(configuration_value),
        },
    }
    _validate_inventory(inventory)
    return inventory


def _validate_inventory(inventory: dict) -> list[dict[str, object]]:
    _closed(inventory, {"selected", "deselected", "rootdir", "args", "configuration", "binding"}, set(), "inventory")
    root, arguments = inventory["rootdir"], inventory["args"]
    if not isinstance(root, str) or not Path(root).is_absolute() or not isinstance(arguments, list) or not all(isinstance(arg, str) for arg in arguments):
        raise PartitionError("invalid inventory root or arguments")
    lists = {"addopts", "markers", "testpaths", "python_files", "python_classes", "python_functions"}
    flags = {"xfail_strict", "runxfail"}
    strings = {"keyword", "markexpr", "pytest_version", "python_version"}
    configuration = _closed(inventory["configuration"], lists | flags | strings, set(), "inventory configuration")
    if (any(not isinstance(configuration[key], list) or not all(isinstance(value, str) for value in configuration[key]) for key in lists)
            or any(type(configuration[key]) is not bool and not (key == "xfail_strict" and configuration[key] is None) for key in flags)
            or any(not isinstance(configuration[key], str) for key in strings)):
        raise PartitionError("invalid inventory configuration types")
    selected = inventory.get("selected")
    if not isinstance(selected, list):
        raise PartitionError("inventory has no selected list")
    entries: list[dict[str, object]] = []
    seen: set[str] = set()
    deselected = inventory.get("deselected")
    if not isinstance(deselected, list) or len(selected) + len(deselected) > MAX_NODE_IDS:
        raise PartitionError(f"inventory must contain at most {MAX_NODE_IDS} ids")
    if not selected:
        raise PartitionError("collected inventory is empty")
    for entry in selected + deselected:
        _closed(entry, {"nodeid", "markers", "outcome_policy"}, set(), "inventory entry")
        nodeid = _nodeid(entry["nodeid"])
        if nodeid in seen:
            raise PartitionError(f"duplicate node id: {nodeid}")
        seen.add(nodeid)
        markers = entry.get("markers", [])
        if not isinstance(markers, list) or not all(isinstance(marker, str) for marker in markers):
            raise PartitionError(f"inventory entry has invalid markers: {nodeid}")
        if markers != sorted(set(markers)):
            raise PartitionError("inventory markers are not canonical")
        policy = _closed(entry["outcome_policy"], {"skip", "xfail"}, set(), "outcome policy")
        if policy["skip"] is not None:
            _closed(policy["skip"], {"reason"}, set(), "skip policy")
            if not isinstance(policy["skip"]["reason"], str):
                raise PartitionError("invalid skip reason")
        if policy["xfail"] is not None:
            xfail = _closed(policy["xfail"], {"reason", "run", "strict", "raises"}, set(), "xfail policy")
            if not isinstance(xfail["reason"], str) or type(xfail["run"]) is not bool or type(xfail["strict"]) is not bool:
                raise PartitionError("invalid xfail policy")
            def valid_raises(value, depth=0):
                return depth <= 32 and (value is None or isinstance(value, str) and bool(value)
                    or isinstance(value, list) and all(valid_raises(item, depth + 1) for item in value))
            if not valid_raises(xfail["raises"]):
                raise PartitionError("invalid xfail raises policy")
    binding = _closed(inventory["binding"], {"inventory_sha256", "configuration_sha256"}, set(), "inventory binding")
    if binding["inventory_sha256"] != _sha256({"selected": selected, "deselected": deselected}):
        raise PartitionError("inventory digest is not internally bound")
    if binding["configuration_sha256"] != _sha256({"rootdir": inventory["rootdir"], "arguments": inventory["args"], "configuration": inventory["configuration"]}):
        raise PartitionError("inventory configuration digest is not internally bound")
    return selected


def _relative_file(value: object) -> Path:
    if not isinstance(value, str) or not value or len(value.encode()) > 4096:
        raise PartitionError("split isolation has an invalid evidence/source path")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or "\\" in value or str(path) != value:
        raise PartitionError("split isolation has an unsafe evidence/source path")
    return Path(value)


def _split_isolation(proof: object, policy_path: Path, inventory: dict, binding: dict, module: str, inputs: _Inputs) -> None:
    """Bind reviewed observations to current sources/identity, not certify claims.

    Helper/external-state coverage is the reviewer's duty. No tests run here;
    repository splits default off. Hashes alone cannot prove independence.
    """
    proof = _closed(proof, {"path", "sha256"}, set(), "split isolation proof")
    raw = inputs.read(policy_path.parent / _relative_file(proof["path"]), "split isolation evidence")
    if hashlib.sha256(raw).hexdigest() != proof["sha256"]:
        raise PartitionError("split isolation evidence digest changed")
    evidence = _closed(_decode_json(raw, "split isolation evidence"),
        {"schema_version", "binding", "sources", "runs"}, set(), "split isolation evidence")
    if type(evidence["schema_version"]) is not int or evidence["schema_version"] != 1 or evidence["binding"] != binding:
        raise PartitionError("split isolation execution binding is stale or invalid")
    sources = evidence["sources"]
    if not isinstance(sources, dict) or not sources or len(sources) > MAX_NODE_IDS:
        raise PartitionError("split isolation source coverage is missing")
    root = Path(inventory["rootdir"])
    required = {module}
    for parent in Path(module).parents:
        candidate = parent / "conftest.py"
        if (root / candidate).exists():
            required.add(candidate.as_posix())
    required.update(name for name in ("pyproject.toml", "pytest.ini", "setup.cfg", "tox.ini") if (root / name).exists())
    if not required <= sources.keys():
        raise PartitionError("split isolation source coverage omits module, conftest or configuration")
    for name, digest in sources.items():
        if hashlib.sha256(inputs.read(root / _relative_file(name), "split isolation source")).hexdigest() != digest:
            raise PartitionError("split isolation source changed")
    members = [entry["nodeid"] for entry in inventory["selected"] if entry["nodeid"].split("::", 1)[0] == module]
    runs = evidence["runs"]
    if len(members) < 2 or not isinstance(runs, list) or not 3 <= len(runs) <= MAX_WORKERS + 1:
        raise PartitionError("split isolation needs serial and at least two partition executions")
    roots: list[PurePosixPath] = []
    partitioned: list[str] = []
    for ordinal, run in enumerate(runs):
        _closed(run, {"nodeids", "exit_code", "observations"}, set(), "split isolation run")
        ids, observations = run["nodeids"], run["observations"]
        if type(run["exit_code"]) is not int or run["exit_code"] != 0 or not isinstance(ids, list) or not ids:
            raise PartitionError("split isolation execution did not succeed")
        if any(not isinstance(nodeid, str) or nodeid not in members for nodeid in ids) or len(ids) != len(set(ids)):
            raise PartitionError("split isolation execution contains foreign or duplicate members")
        if ids != [nodeid for nodeid in members if nodeid in ids] or ordinal == 0 and ids != members:
            raise PartitionError("split isolation serial inventory or execution order differs")
        if not isinstance(observations, list) or len(observations) != len(ids):
            raise PartitionError("split isolation observations are incomplete")
        if ordinal:
            partitioned.extend(ids)
        for nodeid, row in zip(ids, observations, strict=True):
            _closed(row, {"nodeid", "temporary_root", "store", "mutable_state"}, set(), "split isolation observation")
            if row["nodeid"] != nodeid:
                raise PartitionError("split isolation observation has wrong member")
            paths = []
            for field in ("temporary_root", "store", "mutable_state"):
                value = row[field]
                if not isinstance(value, str) or not value or len(value.encode()) > 4096:
                    raise PartitionError("split isolation resource path is invalid")
                path = PurePosixPath(value)
                if not path.is_absolute() or ".." in path.parts or "\\" in value or str(path) != value or value.startswith("//"):
                    raise PartitionError("split isolation resource path is unsafe")
                paths.append(path)
            temporary, store, state = paths
            if store == state or any(path == temporary or not path.is_relative_to(temporary) for path in (store, state)):
                raise PartitionError("split isolation store or mutable state escapes its root")
            roots.append(temporary)
    # Sorting puts every ancestor immediately before its first descendant.
    # Avoid a quadratic comparison over a bounded but potentially large corpus.
    roots.sort(key=lambda path: path.parts)
    if any(right.is_relative_to(left) for left, right in zip(roots, roots[1:])):
        raise PartitionError("split isolation temporary roots overlap")
    if len(partitioned) != len(members) or set(partitioned) != set(members):
        raise PartitionError("split isolation partition executions omit or duplicate members")


# Historical proof helpers above are dormant; declared splits never consult them.
def _load_groups(path: Path, nodeids: list[str], inventory: dict, binding: dict, inputs: _Inputs,
                 runner_class: str = 'local') -> tuple[dict[str, str], bytes]:
    raw = inputs.read(path, "group policy")
    policy = _decode_json(raw, "group policy")
    _closed(policy, {"version"}, {"default_grouping", "coupled_groups", "corpus_splits", "split_modules", "timing_history", "timing_history_file"}, "group policy")
    if type(policy.get("version")) is not int or policy.get("version") != 1:
        raise PartitionError("unsupported group policy version")
    default_grouping = policy.get("default_grouping", "module")
    if default_grouping != "module":
        raise PartitionError("only whole-module default grouping is supported")

    known = set(nodeids)
    assignments = {nodeid: f"module:{nodeid.split('::', 1)[0]}" for nodeid in nodeids}
    coupled_groups = policy.get("coupled_groups", [])
    split_modules = policy.get("split_modules", [])
    if not isinstance(coupled_groups, list) or not isinstance(split_modules, list):
        raise PartitionError("group policy lists are invalid")
    # Empty legacy declarations remain readable. No proof can activate the
    # retired per-node mechanism; review of a whole module is the authority.
    if policy.get("corpus_splits", []) != []:
        raise PartitionError("undeclared per-node split: use reviewed split_modules")
    modules = {nodeid.split("::", 1)[0] for nodeid in nodeids}
    declared: set[str] = set()
    for module in split_modules:
        if not isinstance(module, str) or module not in modules:
            raise PartitionError(f"unknown split module: {module}")
        if module in declared:
            raise PartitionError(f"duplicate split module: {module}")
        declared.add(module)
    for nodeid in nodeids:
        if nodeid.split("::", 1)[0] in declared:
            assignments[nodeid] = f"split:{nodeid}"

    seen_grouped: set[str] = set()
    group_ids: set[str] = set()
    for declaration in coupled_groups:
        _closed(declaration, {"id", "nodeids"}, {"reason", "scope"}, "coupled group")
        scope = declaration.get('scope', 'external')
        if scope not in ('host-local', 'external'):
            raise PartitionError('unrecognized conflict scope')
        if not isinstance(declaration, dict) or not isinstance(declaration.get("id"), str):
            raise PartitionError("coupled group has no id")
        members = declaration.get("nodeids")
        if not isinstance(members, list) or not members or not all(isinstance(member, str) for member in members):
            raise PartitionError(f"coupled group has no member list: {declaration.get('id')}")
        group_id = f"coupled:{declaration['id']}"
        if not declaration["id"] or group_id in group_ids:
            raise PartitionError("empty or duplicate coupled group id")
        group_ids.add(group_id)
        # A coupling rule may join whole modules but cannot silently split a
        # module merely by naming a subset of its cases.
        touched_modules = {nodeid.split("::", 1)[0] for nodeid in members}
        overlap = declared & touched_modules
        if overlap:
            raise PartitionError(f"split module overlaps coupled group {group_id}: {sorted(overlap)}")
        whole_modules = {nodeid for nodeid in nodeids if nodeid.split("::", 1)[0] in touched_modules}
        if set(members) != whole_modules:
            raise PartitionError("coupled declaration must include each whole module")
        for nodeid in members:
            if nodeid not in known:
                raise PartitionError(f"unknown grouped node: {nodeid}")
            if nodeid in seen_grouped:
                raise PartitionError(f"node id appears in more than one group: {nodeid}")
            seen_grouped.add(nodeid)
            if scope != 'host-local' or runner_class == 'local':
                assignments[nodeid] = group_id
    return assignments, raw


def _timing_binding(inventory: dict, checkout_sha: str, lock_bytes: bytes) -> dict:
    return {
        "checkout_sha": checkout_sha,
        "dependency_lock_sha256": hashlib.sha256(lock_bytes).hexdigest(),
        **inventory["binding"],
    }


def _read_timings(path: Path, binding: dict, inputs: _Inputs) -> dict:
    return _validate_timings(_decode_json(inputs.read(path, "timing records"), "timing records"), binding)


def _validate_timings(value: object, binding: dict) -> dict:
    historical = isinstance(value, dict) and value.get('schema_version') == 2
    record = _closed(value, {"schema_version", "binding", "durations"},
        {'runner_class', 'history', 'estimates', 'acceptance'} if historical else set(), "timing record binding")
    if type(record["schema_version"]) is not int or record["schema_version"] not in (1, 2):
        raise PartitionError("unsupported timing record binding schema")
    identity = _closed(record["binding"], set(binding), set(), "timing record binding")
    for field, expected in binding.items():
        if identity[field] != expected:
            name = "dependency lock" if field == "dependency_lock_sha256" else field
            raise PartitionError(f"timing record binding does not match current {name}")
    if historical:
        from scripts.ci_evidence import timing_history
        try:
            if record.get('acceptance', 'not-evidence-of-current-pass') != 'not-evidence-of-current-pass':
                raise PartitionError('historical hints are not evidence of a current pass')
            if record['durations'] != {} or not isinstance(record['history'], list):
                raise PartitionError('historical hints cannot claim current measured durations')
            expected = timing_history.estimates(record['history'],
                list(record['estimates']['durations']), runner_class=record['runner_class'],
                inventory_sha256=binding['inventory_sha256'])
            if _canonical_bytes(expected) != _canonical_bytes(record['estimates']):
                raise PartitionError('historical estimates differ from sealed observations')
        except (KeyError, TypeError, ValueError, timing_history.Refusal) as error:
            raise PartitionError(f'invalid historical timing hints: {error}') from error
        return record
    return {"schema_version": 1, "binding": dict(identity),
            "durations": _validate_durations(record["durations"])}


def _validate_durations(value: object) -> dict[str, float]:
    if not isinstance(value, dict) or not all(
        isinstance(key, str) and isinstance(duration, (int, float)) and not isinstance(duration, bool)
        for key, duration in value.items()
    ):
        raise PartitionError("timing records must map node ids to numbers")
    if len(value) > MAX_NODE_IDS:
        raise PartitionError("too many timing records")
    try:
        timings = {_nodeid(key): float(duration) for key, duration in value.items()}
    except OverflowError as error:
        raise PartitionError("timing records exceed finite numeric bounds") from error
    if any(math.isnan(duration) or math.isinf(duration) for duration in timings.values()):
        raise PartitionError("timing records contain non-finite values")
    if any(duration < 0 for duration in timings.values()):
        raise PartitionError("timing records contain a negative duration")
    return timings


def build_plan(
    *,
    inventory: dict,
    timings_path: Path,
    groups_path: Path,
    workers: int,
    checkout_sha: str,
    dependency_lock_path: Path,
    profile: str | None = None,
) -> dict:
    """Build an exact, disjoint plan under a reviewed executor allocation."""
    allocation = _allocation(profile, workers)
    if allocation is None and (type(workers) is not int or not 1 <= workers <= MAX_WORKERS):
        raise PartitionError(f"workers must be between 1 and {MAX_WORKERS}")
    if not isinstance(checkout_sha, str) or len(checkout_sha) != 40 or any(c not in '0123456789abcdef' for c in checkout_sha):
        raise PartitionError("checkout_sha must be a complete commit identity")

    inputs = _Inputs(inventory=inventory)
    entries = _validate_inventory(inventory)
    nodeids = [str(entry["nodeid"]) for entry in entries]
    lock_bytes = inputs.read(dependency_lock_path, "dependency lock")
    binding = _timing_binding(inventory, checkout_sha, lock_bytes)
    assignments, group_bytes = _load_groups(groups_path, nodeids, inventory, binding, inputs,
        allocation['runner_class'] if allocation else 'local')
    timing_records = _read_timings(timings_path, binding, inputs)
    return _make_plan(inventory, entries, assignments, group_bytes, timing_records, workers, checkout_sha, lock_bytes, allocation)


def _allocation(name, workers):
    if name is None:
        return None
    try:
        return execution_profiles.validate(execution_profiles.profile(name), workers)
    except ValueError as error:
        raise PartitionError(str(error)) from error


def _make_plan(inventory, entries, assignments, group_bytes, timing_records, workers, checkout_sha, lock_bytes, allocation=None):
    """Pure scheduling projection; validation rebuilds it from fresh inputs."""
    timings = timing_records["durations"]
    nodeids = [entry["nodeid"] for entry in entries]

    groups: dict[str, list[str]] = {}
    for nodeid in nodeids:
        groups.setdefault(assignments[nodeid], []).append(nodeid)
    if not groups:
        raise PartitionError("collected inventory is empty")
    if any(not group for group in groups.values()):
        raise PartitionError("grouping produced an empty group")

    unknown_seconds = max(1.0, max(timings.values(), default=0.0))
    hints = timing_records.get('estimates', {}).get('durations', {})
    if timing_records['schema_version'] == 2:
        if set(hints) != set(nodeids):
            raise PartitionError('historical hints do not cover the current selection')
        unknown_seconds = timing_records['estimates']['unknown_seconds']
    estimates = {node: hints.get(node, unknown_seconds) for node in nodeids if node not in timings}
    weights = {
        group_id: sum(timings[node] if node in timings else estimates[node] for node in members)
        for group_id, members in groups.items()
    }
    if timing_records['schema_version'] == 2:
        for group_id, members in groups.items():
            if not group_id.startswith('split:'):
                weights[group_id] = sum(timing_records['estimates']['module_estimates'][module]
                    for module in {node.split('::', 1)[0] for node in members})
    if not all(math.isfinite(weight) for weight in weights.values()) or not math.isfinite(sum(weights.values())):
        raise PartitionError("group timing sums exceed finite bounds")
    ordered = sorted(groups, key=lambda group_id: (-weights[group_id], group_id))
    partition_members: list[list[str]] = [[] for _ in range(workers)]
    partition_loads = [0.0] * workers
    exclusive = {group for group in ordered if group.startswith('coupled:exclusive-')}
    reserve = None
    if allocation and allocation['runner_class'] == 'local' and exclusive:
        # Host observers run after the concurrent wave. Do not accidentally
        # serialize ordinary modules by packing them into that final executor.
        reserve = min(workers - 1, len(groups) - len(exclusive))
    for group_id in ordered:
        eligible = ([reserve] if group_id in exclusive else range(reserve)) if reserve is not None else range(workers)
        worker = min(eligible, key=lambda index: (partition_loads[index], len(partition_members[index]), index))
        partition_members[worker].extend(groups[group_id])
        partition_loads[worker] += weights[group_id]

    unknown_count = sum(1 for nodeid in nodeids if nodeid not in timings)
    longest_group_id = next(
        group_id for group_id in ordered if weights[group_id] == max(weights.values())
    )
    partitions = [
        {
            "index": index,
            "nodeids": members,
            "group_ids": list(dict.fromkeys(assignments[nodeid] for nodeid in members)),
            "measured_seconds": sum(timings.get(nodeid, 0.0) for nodeid in members),
            "estimated_seconds": partition_loads[index] - sum(timings.get(nodeid, 0) for nodeid in members),
            "planned_seconds": partition_loads[index],
            "unknown_count": sum(nodeid not in timings for nodeid in members),
        }
        for index, members in enumerate(partition_members)
        if members
    ]
    if not partitions:
        raise PartitionError("collected inventory is empty")

    selected_ranks = {nodeid: rank for rank, nodeid in enumerate(nodeids)}
    for partition in partitions:
        partition["nodeids"].sort(key=lambda nodeid: selected_ranks[nodeid])
        partition["group_ids"] = list(dict.fromkeys(assignments[nodeid] for nodeid in partition["nodeids"]))

    inventory_binding = inventory.get("binding")
    if not isinstance(inventory_binding, dict):
        raise PartitionError("inventory has no binding digests")
    plan = {
        "schema_version": SCHEMA_VERSION,
        "workers": workers,
        "binding": {
            "checkout_sha": checkout_sha,
            "dependency_lock_sha256": hashlib.sha256(lock_bytes).hexdigest(),
            "inventory_sha256": str(inventory_binding.get("inventory_sha256", "")),
            "configuration_sha256": str(inventory_binding.get("configuration_sha256", "")),
            "group_policy_sha256": hashlib.sha256(group_bytes).hexdigest(),
            "timing_records_sha256": _sha256(timing_records),
        },
        "inventory": inventory,
        "timing_records": timing_records,
        "partitions": partitions,
        "report": {
            "group_seconds": {
                group_id: {"measured": sum(timings.get(nodeid, 0.0) for nodeid in members),
                    "estimated": weights[group_id] - sum(timings.get(nodeid, 0) for nodeid in members),
                    "planned": weights[group_id]}
                for group_id, members in groups.items()
            },
            "longest_group": {
                "id": longest_group_id,
                "seconds": max(weights.values()),
                "nodeids": groups[longest_group_id],
            },
            "worker_seconds": partition_loads[: len(partitions)],
            "worker_imbalance_seconds": max(partition_loads) - min(partition_loads),
            "unknown_durations": unknown_count,
            "unknown_estimate_seconds": unknown_seconds,
        },
    }
    if allocation is not None:
        plan['execution_profile'] = allocation
    return plan


def validate_plan(
    *,
    plan: dict | Path,
    inventory: dict,
    groups_path: Path,
    checkout_sha: str,
    dependency_lock_path: Path,
    timings_path: Path | None = None,
) -> list[str]:
    """Check a plan object or file; file input counts all raw bytes, not just JSON."""
    errors: list[str] = []
    try:
        if isinstance(plan, Path):
            inputs = _Inputs(inventory=inventory)
            plan = _decode_json(inputs.read(plan, "plan"), "plan")
        else:
            inputs = _Inputs(inventory=inventory, plan=plan)
        if not isinstance(plan, dict) or type(plan.get("schema_version")) is not int or plan.get("schema_version") != SCHEMA_VERSION:
            return ["unsupported plan schema"]
        _closed(plan, {"schema_version", "workers", "binding", "inventory", "timing_records", "partitions", "report"}, {'execution_profile'}, "plan")
        allocation = None
        if 'execution_profile' in plan:
            allocation = execution_profiles.validate(plan['execution_profile'], plan['workers'])
        _validate_inventory(inventory)
        _validate_inventory(plan["inventory"])
        lock_bytes = inputs.read(dependency_lock_path, "dependency lock")
        timing_binding = _timing_binding(inventory, checkout_sha, lock_bytes)
        timing_records = _validate_timings(plan["timing_records"], timing_binding)
        if timings_path is not None and timing_records != _read_timings(timings_path, timing_binding, inputs):
            return ["timing records do not match declared input"]
    except (PartitionError, ValueError, TypeError) as error:
        return [str(error)[:1024]]
    workers = plan.get("workers")
    if allocation is None and (type(workers) is not int or not 1 <= workers <= MAX_WORKERS):
        return [f"workers must be between 1 and {MAX_WORKERS}"]
    partitions = plan.get("partitions")
    if not isinstance(partitions, list) or not partitions or any(
        not isinstance(partition, dict) or not isinstance(partition.get("nodeids"), list)
        for partition in partitions
    ):
        return ["plan has no complete partitions"]
    if len(partitions) > workers:
        errors.append("more partitions than declared workers")
    for partition in partitions:
        try:
            _closed(partition, {"index", "nodeids", "group_ids", "measured_seconds", "estimated_seconds", "planned_seconds", "unknown_count"}, set(), "partition")
        except PartitionError as error:
            return [str(error)]
        if type(partition["index"]) is not int or not 0 <= partition["index"] < workers:
            return ["invalid partition index"]
        if not all(isinstance(nodeid, str) for nodeid in partition["nodeids"]):
            return ["invalid partition node ids"]
    if len({partition["index"] for partition in partitions}) != len(partitions):
        return ["duplicate partition index"]

    nodeids = [str(entry["nodeid"]) for entry in inventory.get("selected", [])]
    ranks = {nodeid: rank for rank, nodeid in enumerate(nodeids)}
    assigned: list[str] = []
    seen: set[str] = set()
    for partition in partitions:
        partition_ids = [str(nodeid) for nodeid in partition["nodeids"]]
        if not partition_ids:
            errors.append(f"partition {partition.get('index')} is empty")
        if [ranks.get(nodeid, -1) for nodeid in partition_ids] != sorted(
            ranks.get(nodeid, -1) for nodeid in partition_ids
        ):
            errors.append(f"partition {partition.get('index')} does not preserve collection order")
        assigned.extend(partition_ids)
        seen.update(partition_ids)
    if len(assigned) != len(set(assigned)):
        errors.append("membership contains a duplicate node id")
    if set(assigned) != set(nodeids) or len(assigned) != len(nodeids):
        errors.append("incomplete membership; plan does not equal the fresh inventory")

    binding = plan.get("binding")
    if not isinstance(binding, dict):
        return errors + ["plan has no binding"]
    try:
        _closed(binding, {"checkout_sha", "dependency_lock_sha256", "inventory_sha256", "configuration_sha256", "group_policy_sha256", "timing_records_sha256"}, set(), "plan binding")
    except PartitionError as error:
        return errors + [str(error)]
    current_inventory_binding = inventory.get("binding")
    if not isinstance(current_inventory_binding, dict):
        return errors + ["fresh inventory has no binding"]
    if binding.get("checkout_sha") != checkout_sha:
        errors.append("checkout_sha does not match the declared execution")
    try:
        lock_bytes = inputs.read(dependency_lock_path, "dependency lock")
        lock_digest = hashlib.sha256(lock_bytes).hexdigest()
    except (OSError, PartitionError):
        lock_bytes = b""
        lock_digest = ""
    if binding.get("dependency_lock_sha256") != lock_digest:
        errors.append("dependency lock does not match the declared execution")
    if binding.get("inventory_sha256") != current_inventory_binding.get("inventory_sha256"):
        errors.append("inventory digest does not match the fresh collection")
    if binding.get("configuration_sha256") != current_inventory_binding.get("configuration_sha256"):
        errors.append("collector configuration does not match the fresh collection")
    try:
        assignments, group_bytes = _load_groups(groups_path, nodeids, inventory, timing_binding, inputs,
            allocation['runner_class'] if allocation else 'local')
        group_digest = hashlib.sha256(group_bytes).hexdigest()
    except (OSError, PartitionError) as error:
        errors.append(str(error)[:1024])
        group_digest = ""
    if binding.get("group_policy_sha256") != group_digest:
        errors.append("group policy does not match the declared execution")
    if binding.get("inventory_sha256") != _sha256(
        {
            "selected": inventory.get("selected", []),
            "deselected": inventory.get("deselected", []),
        }
    ):
        errors.append("plan inventory digest is not internally bound")
    if binding.get("timing_records_sha256") != _sha256(timing_records):
        errors.append("plan timing digest is not internally bound")
    if not errors:
        try:
            expected = _make_plan(inventory, inventory["selected"], assignments, group_bytes, timing_records, workers, checkout_sha, lock_bytes, allocation)
            # Byte-canonical comparison distinguishes booleans from numbers,
            # rejects extras at every level and recomputes group ownership,
            # weights, ties, order, indices and every reported metric.
            if _canonical_bytes(plan) != _canonical_bytes(expected):
                errors.append("plan differs from deterministic fresh-input assignment or report")
        except (PartitionError, TypeError, ValueError, RecursionError) as error:
            errors.append(str(error)[:1024])
    return errors


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("plan")
    plan.add_argument("--repo-root", type=Path, required=True)
    plan.add_argument("--checkout-sha", required=True)
    plan.add_argument("--dependency-lock", type=Path, required=True)
    plan.add_argument("--timings", type=Path, required=True)
    plan.add_argument("--groups", type=Path, required=True)
    plan.add_argument("--workers", type=int, default=MAX_WORKERS)
    plan.add_argument('--profile', choices=(*execution_profiles.LOCAL_PROFILES, execution_profiles.HOSTED))
    plan.add_argument("--pytest-arg", action="append", default=[])
    plan.add_argument("--output", type=Path)
    validate = commands.add_parser("validate")
    validate.add_argument("--plan", type=Path, required=True)
    validate.add_argument("--repo-root", type=Path, required=True)
    validate.add_argument("--checkout-sha", required=True)
    validate.add_argument("--dependency-lock", type=Path, required=True)
    validate.add_argument("--groups", type=Path, required=True)
    validate.add_argument("--timings", type=Path, required=True)
    validate.add_argument("--pytest-arg", action="append", default=[])
    return parser


def _seal_output(path: Path, payload: bytes) -> None:
    """Atomic, no-replace publication; exact replays are idempotent."""
    _no_symlinks(path)
    if len(payload) > MAX_JSON_BYTES:
        raise PartitionError("plan output exceeds JSON bound")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".partition-seal-", delete=False) as stream:
        staged = Path(stream.name)
        try:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
            try:
                os.link(staged, path)
            except FileExistsError:
                if _read_bytes(path, "existing sealed output") != payload:
                    raise PartitionError("different evidence already exists at output path")
        finally:
            staged.unlink()


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    pytest_args = tuple(arguments.pytest_arg)
    try:
        if arguments.command == "plan":
            inventory = collect_inventory(arguments.repo_root, pytest_args)
            result = build_plan(
                inventory=inventory,
                timings_path=arguments.timings,
                groups_path=arguments.groups,
                workers=arguments.workers,
                checkout_sha=arguments.checkout_sha,
                dependency_lock_path=arguments.dependency_lock,
                profile=arguments.profile,
            )
            payload = _canonical_bytes(result) + b"\n"
            if arguments.output:
                _seal_output(arguments.output, payload)
                print(json.dumps({"status": "PLANNED", "output": str(arguments.output),
                                  "sha256": hashlib.sha256(payload).hexdigest()}))
            else:
                sys.stdout.buffer.write(payload)
        else:
            inventory = collect_inventory(arguments.repo_root, pytest_args)
            errors = validate_plan(
                plan=arguments.plan,
                inventory=inventory,
                groups_path=arguments.groups,
                checkout_sha=arguments.checkout_sha,
                dependency_lock_path=arguments.dependency_lock,
                timings_path=arguments.timings,
            )
            print(json.dumps({"status": "HOLD" if errors else "PASS", "errors": errors}))
            if errors:
                return 2
        return 0
    except (OSError, PartitionError) as error:
        print(json.dumps({"status": "HOLD", "errors": [str(error)[:1024]]}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
