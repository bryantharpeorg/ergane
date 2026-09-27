"""US1 public controls: fresh policy, complete ownership and reviewed grouping.

Uses disposable pytest fixtures and actual repository collection.
"""

from __future__ import annotations

import hashlib
import json
import copy
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.ci_evidence.partition import (
    PartitionError,
    build_plan,
    collect_inventory,
    validate_plan,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
GROUPS = REPO_ROOT / "scripts" / "ci_evidence" / "groups.json"
LOCK = REPO_ROOT / "uv.lock"
CHECKOUT = "a" * 40
IDENTITY = dict(checkout_sha=CHECKOUT, dependency_lock_path=LOCK)


def _timing_record(inventory: dict, durations: dict) -> dict:
    """Declared fixture observations, bound independently of planner internals."""
    return {
        "schema_version": 1,
        "binding": {"checkout_sha": CHECKOUT,
                    "dependency_lock_sha256": hashlib.sha256(LOCK.read_bytes()).hexdigest(),
                    **inventory["binding"]},
        "durations": durations,
    }


@pytest.fixture
def regression_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Real four-module collection, including an observable strict-xfail switch."""
    suite = tmp_path / "regression-suite"
    suite.mkdir()
    for module in ("a", "b", "c", "d"):
        (suite / f"test_{module}.py").write_text(
            "import os\nimport pytest\n"
            + ("@pytest.mark.xfail(reason='policy-drift', strict=os.getenv('CI_TEST_STRICT') == '1')\n"
               if module == "a" else "")
            + f"def test_{module}_one():\n    pass\n\ndef test_{module}_two():\n    pass\n"
        )
    (suite / "conftest.py").write_text(
        "import os\n"
        "def pytest_sessionfinish(session, exitstatus):\n"
        "    if os.getenv('CI_TEST_COLLECTION_EXIT') == '1':\n"
        "        session.exitstatus = 1\n"
    )
    monkeypatch.setenv("PYTHONPATH", str(REPO_ROOT))
    monkeypatch.delenv("CI_TEST_STRICT", raising=False)
    monkeypatch.delenv("CI_TEST_COLLECTION_EXIT", raising=False)
    inventory = collect_inventory(suite, ("-q",))
    groups = _groups(tmp_path)
    timings = tmp_path / "regression-timings.json"
    timings.write_text(json.dumps(_timing_record(inventory, {entry["nodeid"]: 1.0 for entry in inventory["selected"]})))
    arguments = dict(inventory=inventory, groups_path=groups, **IDENTITY)
    plan = build_plan(**arguments, workers=4, timings_path=timings)
    assert len(plan["partitions"]) == 4 and validate_plan(plan=plan, **arguments) == []
    return suite, inventory, arguments, timings, plan


def test_total_input_budget_applies_to_build_and_validation(regression_inputs, monkeypatch) -> None:
    from scripts.ci_evidence import partition

    _, inventory, arguments, timings, plan = regression_inputs
    def size(value):
        return len(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())

    file_sizes = [path.stat().st_size for path in (LOCK, arguments["groups_path"], timings)]
    build_bytes = size(inventory) + sum(file_sizes)
    validate_bytes = build_bytes + size(plan)
    assert max(file_sizes) < build_bytes - 1  # Each file alone is within budget.
    for operation, limit in (("build", build_bytes), ("validate", validate_bytes)):
        monkeypatch.setattr(partition, "MAX_PACKET_BYTES", limit - 1, raising=False)
        if operation == "build":
            with pytest.raises(PartitionError, match="total packet inputs"):
                build_plan(**arguments, workers=4, timings_path=timings)
        else:
            assert any("total packet inputs" in error for error in
                       validate_plan(plan=plan, **arguments, timings_path=timings))
        monkeypatch.setattr(partition, "MAX_PACKET_BYTES", limit)
        assert build_plan(**arguments, workers=4, timings_path=timings) == plan
        if operation == "validate":
            assert validate_plan(plan=plan, **arguments, timings_path=timings) == []


def test_cli_budget_counts_raw_plan_not_only_normalized_json(regression_inputs, monkeypatch, capsys) -> None:
    from scripts.ci_evidence import partition

    suite, inventory, arguments, timings, plan = regression_inputs
    path = timings.parent / "padded-plan.json"
    path.write_text(json.dumps(plan) + " " * 8192)
    size = len(json.dumps(inventory, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())
    limit = size + sum(p.stat().st_size for p in (path, LOCK, arguments["groups_path"], timings))
    command = ["validate", "--repo-root", str(suite), "--plan", str(path),
        "--checkout-sha", CHECKOUT, "--dependency-lock", str(LOCK),
        "--groups", str(arguments["groups_path"]), "--timings", str(timings), "--pytest-arg=-q"]
    monkeypatch.setattr(partition, "MAX_PACKET_BYTES", limit - 1)
    assert partition.main(command) == 2, "JSON normalization must not hide bytes read from a plan"
    refusal = json.loads(capsys.readouterr().out)
    assert refusal["status"] == "HOLD" and any("total packet inputs" in e for e in refusal["errors"])
    monkeypatch.setattr(partition, "MAX_PACKET_BYTES", limit)
    assert partition.main(command) == 0
    assert json.loads(capsys.readouterr().out) == {"status": "PASS", "errors": []}


def test_unknown_weights_are_positive_conservative_estimates(regression_inputs) -> None:
    _, inventory, arguments, timings, _ = regression_inputs
    timings.write_text(json.dumps(_timing_record(inventory, {})))
    plan = build_plan(**arguments, workers=4, timings_path=timings)
    assert len(plan["partitions"]) == 4, "missing timings must not collapse all groups onto worker zero"
    assert plan["report"]["longest_group"]["seconds"] > 0
    assert all(weight > 0 for weight in plan["report"]["worker_seconds"])


def test_planning_estimates_are_not_reported_as_measured_time(regression_inputs) -> None:
    _, inventory, arguments, timings, _ = regression_inputs
    nodeids = [entry["nodeid"] for entry in inventory["selected"]]
    for known in ({}, {nodeids[0]: 2.5}, {nodeid: 0.5 for nodeid in nodeids}):
        timings.write_text(json.dumps(_timing_record(inventory, known)))
        plan = build_plan(**arguments, workers=4, timings_path=timings)
        estimate = plan["report"]["unknown_estimate_seconds"]
        for part in plan["partitions"]:
            measured = sum(known.get(nodeid, 0.0) for nodeid in part["nodeids"])
            estimated = sum(nodeid not in known for nodeid in part["nodeids"]) * estimate
            assert part["measured_seconds"] == measured, "estimated work is not a measurement"
            assert part["estimated_seconds"] == estimated
            assert part["planned_seconds"] == measured + estimated
            assert plan["report"]["worker_seconds"][part["index"]] == part["planned_seconds"]
        assert validate_plan(plan=plan, **arguments, timings_path=timings) == []
        _assert_exact_assignment(plan, inventory)
        for field in ("measured_seconds", "estimated_seconds", "planned_seconds"):
            altered = copy.deepcopy(plan)
            altered["partitions"][0][field] += 1
            assert validate_plan(plan=altered, **arguments, timings_path=timings), field


def test_report_exposes_each_indivisible_groups_weight(regression_inputs) -> None:
    _, inventory, arguments, timings, _ = regression_inputs
    ids = [row["nodeid"] for row in inventory["selected"]]
    for known in ({}, {ids[0]: 2.5}):
        timings.write_text(json.dumps(_timing_record(inventory, known)))
        plan = build_plan(**arguments, workers=4, timings_path=timings)
        expected = {}
        for module in sorted({nodeid.split("::")[0] for nodeid in ids}):
            members = [nodeid for nodeid in ids if nodeid.split("::")[0] == module]
            measured = sum(known.get(nodeid, 0.0) for nodeid in members)
            estimated = sum(nodeid not in known for nodeid in members) * plan["report"]["unknown_estimate_seconds"]
            expected[f"module:{module}"] = dict(measured=measured, estimated=estimated, planned=measured + estimated)
        assert plan["report"]["group_seconds"] == expected
        altered = copy.deepcopy(plan)
        altered["report"]["group_seconds"][next(iter(expected))]["planned"] += 1
        assert validate_plan(plan=altered, **arguments)


def test_timing_records_require_matching_execution_identity(regression_inputs) -> None:
    suite, inventory, arguments, timings, _ = regression_inputs
    durations = {entry["nodeid"]: 1.0 for entry in inventory["selected"]}
    timings.write_text(json.dumps(durations))
    with pytest.raises(PartitionError, match="timing.*binding"):
        build_plan(**arguments, workers=4, timings_path=timings)

    qualified = {
        "schema_version": 1,
        "binding": {
            "checkout_sha": CHECKOUT,
            "dependency_lock_sha256": hashlib.sha256(LOCK.read_bytes()).hexdigest(),
            **inventory["binding"],
        },
        "durations": durations,
    }
    timings.write_text(json.dumps(qualified))
    current = build_plan(**arguments, workers=4, timings_path=timings)
    assert validate_plan(plan=current, **arguments, timings_path=timings) == []
    _assert_exact_assignment(current, inventory)
    for field in qualified["binding"]:
        stale = copy.deepcopy(qualified)
        stale["binding"][field] = "0" * len(stale["binding"][field])
        timings.write_text(json.dumps(stale))
        with pytest.raises(PartitionError, match="timing.*binding"):
            build_plan(**arguments, workers=4, timings_path=timings)
        assert validate_plan(plan=current, **arguments, timings_path=timings)
        substituted = copy.deepcopy(current)
        substituted["timing_records"] = stale
        assert validate_plan(plan=substituted, **arguments)

    (suite / "test_new.py").write_text("def test_new():\n    pass\n")
    fresh = collect_inventory(suite, ("-q",))
    fresh_arguments = {**arguments, "inventory": fresh}
    timings.write_text(json.dumps(qualified))
    with pytest.raises(PartitionError, match="timing.*binding"):
        build_plan(**fresh_arguments, workers=4, timings_path=timings)
    # Fresh work with no measurements still has a complete conservative plan.
    timings.write_text(json.dumps(_timing_record(fresh, {})))
    unknown = build_plan(**fresh_arguments, workers=4, timings_path=timings)
    _assert_exact_assignment(unknown, fresh)
    assert any("test_new.py::test_new" in part["nodeids"] for part in unknown["partitions"])
    assert unknown["report"]["unknown_durations"] == len(fresh["selected"])
    assert all(part["measured_seconds"] == 0 and part["planned_seconds"] > 0 for part in unknown["partitions"])
    assert validate_plan(plan=unknown, **fresh_arguments, timings_path=timings) == []


@pytest.mark.parametrize("corruption", ["split-module", "duplicate-index", "group-ids", "embedded-inventory", "timing-digest"])
def test_semantic_plan_corruption_refuses(regression_inputs, corruption: str) -> None:
    _, _, arguments, _, original = regression_inputs
    plan = copy.deepcopy(original)
    if corruption == "split-module":
        left, right = plan["partitions"][:2]
        left["nodeids"][1], right["nodeids"][0] = right["nodeids"][0], left["nodeids"][1]
    elif corruption == "duplicate-index":
        plan["partitions"][1]["index"] = plan["partitions"][0]["index"]
    elif corruption == "group-ids":
        plan["partitions"][0]["group_ids"] = ["module:invented.py"]
    elif corruption == "embedded-inventory":
        plan["inventory"]["selected"].pop()
    else:
        plan["binding"]["timing_records_sha256"] = "0" * 64
    assert validate_plan(plan=plan, **arguments), f"accepted {corruption} with otherwise exact membership/identity"


def test_actual_nonzero_collection_refuses(regression_inputs, monkeypatch: pytest.MonkeyPatch) -> None:
    suite, _, _, _, _ = regression_inputs
    monkeypatch.setenv("CI_TEST_COLLECTION_EXIT", "1")
    independent = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"],
                                 cwd=suite, capture_output=True)
    assert independent.returncode == 1
    with pytest.raises(PartitionError, match="exit"):
        collect_inventory(suite, ("-q",))


def test_effective_xfail_policy_changes_binding(regression_inputs, monkeypatch: pytest.MonkeyPatch) -> None:
    suite, lax, arguments, _, plan = regression_inputs
    passed = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=suite, capture_output=True)
    assert passed.returncode == 0
    monkeypatch.setenv("CI_TEST_STRICT", "1")
    strict = collect_inventory(suite, ("-q",))
    failed = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=suite, capture_output=True)
    assert failed.returncode == 1 and b"XPASS(strict)" in failed.stdout
    assert strict["binding"] != lax["binding"], "collection must retain outcome policy, not marker names alone"
    assert validate_plan(plan=plan, **{**arguments, "inventory": strict})


@pytest.mark.parametrize("workers", [True, False, 0, 5, 1.0, "2"])
def test_worker_count_is_an_explicit_bounded_integer(regression_inputs, workers) -> None:
    _, _, arguments, timings, _ = regression_inputs
    with pytest.raises(PartitionError):
        build_plan(**arguments, workers=workers, timings_path=timings)


def test_hashes_do_not_legalize_invalid_inventory_field_types(regression_inputs) -> None:
    _, inventory, arguments, timings, _ = regression_inputs
    for field, value in (("rootdir", {}), ("rootdir", "relative"), ("args", "-q"),
                         ("args", [1]), ("configuration", {}), ("runxfail", 1),
                         ("xfail_strict", 1), ("markers", "slow"), ("keyword", []), ("unexpected", 1),
                         ("raises", {"unreviewed": True})):
        altered = copy.deepcopy(inventory)
        if field == "raises":
            altered["selected"][0]["outcome_policy"]["xfail"]["raises"] = value
        elif field in ("rootdir", "args", "configuration"):
            altered[field] = value
        else:
            altered["configuration"][field] = value
        def digest(document):
            return hashlib.sha256(json.dumps(document, ensure_ascii=False, sort_keys=True,
                separators=(",", ":")).encode()).hexdigest()
        altered["binding"]["inventory_sha256"] = digest({key: altered[key] for key in ("selected", "deselected")})
        altered["binding"]["configuration_sha256"] = digest({"rootdir": altered["rootdir"],
            "arguments": altered["args"], "configuration": altered["configuration"]})
        timings.write_text(json.dumps(_timing_record(altered, {})))
        with pytest.raises(PartitionError, match="inventory|configuration|xfail"):
            build_plan(**{**arguments, "inventory": altered}, workers=4, timings_path=timings)


@pytest.mark.parametrize("payload", [
    '{"version":1,"version":1}',
    '{"version":true}',
    '{"version":1,"unreviewed_option":true}',
    '{"version":1,"coupled_groups":[{"id":"a","nodeids":[],"unexpected":1}]}',
    '{"version":1,"coupled_groups":[{"id":"\\ud800","nodeids":["test_a.py::test_a_one","test_a.py::test_a_two"]}]}',
])
def test_group_policy_is_closed_and_rejects_duplicate_keys(regression_inputs, payload: str) -> None:
    _, _, arguments, timings, _ = regression_inputs
    arguments["groups_path"].write_text(payload)
    with pytest.raises(PartitionError):
        build_plan(**arguments, workers=4, timings_path=timings)


@pytest.mark.parametrize("payload", [
    '{"test_a.py::test_a_one":1,"test_a.py::test_a_one":2}',
    '{"test_a.py::test_a_one":NaN}',
    '{"test_a.py::test_a_one":Infinity}',
    '{"test_a.py::test_a_one":-1}',
    '{"test_a.py::test_a_one":true}',
    '{"\\ud800":1}',
])
def test_timing_input_refuses_ambiguous_or_invalid_numbers(regression_inputs, payload: str) -> None:
    _, inventory, arguments, timings, _ = regression_inputs
    record = _timing_record(inventory, {})
    del record["durations"]
    timings.write_text(json.dumps(record)[:-1] + ', "durations":' + payload + '}')
    with pytest.raises(PartitionError):
        build_plan(**arguments, workers=4, timings_path=timings)


@pytest.mark.parametrize("corruption", [
    "extra-plan-field", "extra-partition-field", "wrong-worker-load", "wrong-longest-group",
    "missing-inventory-binding", "duplicate-deselection", "selected-and-deselected",
])
def test_plan_and_fresh_inventory_are_independently_validated(regression_inputs, corruption: str) -> None:
    _, inventory, arguments, _, original = regression_inputs
    plan = copy.deepcopy(original)
    fresh = copy.deepcopy(inventory)
    if corruption == "extra-plan-field":
        plan["unreviewed_option"] = True
    elif corruption == "extra-partition-field":
        plan["partitions"][0]["unreviewed_option"] = True
    elif corruption == "wrong-worker-load":
        plan["partitions"][0]["measured_seconds"] = -1
    elif corruption == "wrong-longest-group":
        plan["report"]["longest_group"]["nodeids"] = []
    elif corruption == "missing-inventory-binding":
        fresh["binding"].pop("configuration_sha256")
        plan["binding"].pop("configuration_sha256")
    elif corruption == "duplicate-deselection":
        fresh["deselected"] = [fresh["selected"][0], fresh["selected"][0]]
    else:
        fresh["deselected"] = [fresh["selected"][0]]
    assert validate_plan(plan=plan, **{**arguments, "inventory": fresh}), corruption


def _write_suite(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "test_alpha.py").write_text(
        "import pytest\n"
        "\n"
        "\n"
        "@pytest.mark.slow\n"
        "def test_alpha_slow():\n"
        "    pass\n"
        "\n"
        "\n"
        "def test_alpha_fast():\n"
        "    pass\n"
    )
    (root / "test_gamma.py").write_text(
        "import pytest\n"
        "\n"
        "\n"
        "@pytest.mark.parametrize(\"member\", [\"a\", \"b\"])\n"
        "def test_gamma_member(member):\n"
        "    pass\n"
    )
    (root / "test_beta.py").write_text(
        "def test_beta_one():\n"
        "    pass\n"
        "\n"
        "\n"
        "def test_beta_two():\n"
        "    pass\n"
    )
    return root


def test_missing_lock_is_a_refusal_not_a_validator_crash(regression_inputs, tmp_path: Path) -> None:
    _, _, arguments, _, plan = regression_inputs
    errors = validate_plan(plan=plan, **{**arguments, "dependency_lock_path": tmp_path / "absent.lock"})
    assert errors and "dependency lock" in errors[0]


@pytest.mark.parametrize("kind", ["duplicate-group-name", "partial-module"])
def test_coupled_declaration_cannot_weaken_module_indivisibility(regression_inputs, kind: str) -> None:
    _, inventory, arguments, timings, _ = regression_inputs
    ids = [entry["nodeid"] for entry in inventory["selected"]]
    groups = [{"id": "shared", "nodeids": ids[:2]}]
    if kind == "duplicate-group-name":
        groups.append({"id": "shared", "nodeids": ids[2:4]})
    else:
        groups[0]["nodeids"] = [ids[0], ids[2]]
    arguments["groups_path"].write_text(json.dumps({"version": 1, "coupled_groups": groups}))
    with pytest.raises(PartitionError):
        build_plan(**arguments, workers=4, timings_path=timings)


def test_input_cannot_escape_through_a_symlink_parent(regression_inputs, tmp_path: Path) -> None:
    _, _, arguments, timings, _ = regression_inputs
    actual = tmp_path / "external"
    actual.mkdir()
    (actual / "groups.json").write_text('{"version":1}')
    indirect = tmp_path / "indirect"
    indirect.symlink_to(actual, target_is_directory=True)
    with pytest.raises(PartitionError, match="symlink"):
        build_plan(**{**arguments, "groups_path": indirect / "groups.json"}, workers=4, timings_path=timings)


@pytest.mark.parametrize("kind", ["fifo", "directory"])
def test_nonregular_input_refuses_before_a_blocking_read(tmp_path: Path, kind: str) -> None:
    path = tmp_path / "input"
    os.mkfifo(path) if kind == "fifo" else path.mkdir()
    script = (
        "from pathlib import Path\n"
        "from scripts.ci_evidence.partition import _read_bytes, PartitionError\n"
        "import sys\n"
        "try: _read_bytes(Path(sys.argv[1]), 'group policy')\n"
        "except PartitionError as error:\n"
        " print(error); sys.exit(0)\n"
        "raise SystemExit('nonregular input was accepted')\n"
    )
    try:
        result = subprocess.run([sys.executable, "-c", script, str(path)],
                                capture_output=True, text=True, timeout=3)
    except subprocess.TimeoutExpired:
        pytest.fail("nonregular input blocked instead of refusing before read")
    assert result.returncode == 0, result.stderr
    assert "regular file" in result.stdout


@pytest.mark.parametrize("payload", [b'{"version":1,"reason":1e10000}', b'{"value":' + b'9' * 5000 + b'}'])
def test_extreme_json_numbers_have_a_bounded_typed_refusal(tmp_path: Path, payload: bytes) -> None:
    from scripts.ci_evidence.partition import _read_json

    path = tmp_path / "extreme.json"
    path.write_bytes(payload)
    with pytest.raises(PartitionError):
        _read_json(path, "group policy")


def test_unrepresentable_timing_integer_is_a_refusal(regression_inputs) -> None:
    _, inventory, arguments, timings, _ = regression_inputs
    timings.write_text(json.dumps(_timing_record(inventory, {inventory["selected"][0]["nodeid"]: 10 ** 400})))
    with pytest.raises(PartitionError):
        build_plan(**arguments, workers=4, timings_path=timings)


def test_real_noisy_collection_does_not_buffer_console_output(tmp_path: Path, monkeypatch) -> None:
    from scripts.ci_evidence import partition

    suite = _write_suite(tmp_path / "noisy")
    (suite / "conftest.py").write_text(
        "import os\ndef pytest_configure(config):\n"
        " os.write(1, b'x' * 1048576); os.write(2, b'y' * 1048576)\n"
    )
    original, observed = subprocess.Popen, []
    def launch(*args, **kwargs):
        observed.append(kwargs)
        return original(*args, **kwargs)
    monkeypatch.setattr(partition.subprocess, "Popen", launch)
    inventory = collect_inventory(suite, ("-q",))
    assert len(inventory["selected"]) == 6
    assert len(observed) == 1
    assert observed[0].get("stdout") == observed[0].get("stderr") == subprocess.DEVNULL


def test_collection_timeout_stops_actual_descendant(tmp_path: Path, monkeypatch) -> None:
    from scripts.ci_evidence import partition

    suite = _write_suite(tmp_path / "hanging")
    identity = suite / "child.pid"
    (suite / "conftest.py").write_text(
        "import subprocess, sys, time\nfrom pathlib import Path\n"
        "def pytest_configure(config):\n"
        " child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'],"
        " stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
        f" Path({str(identity)!r}).write_text(str(child.pid))\n"
        " time.sleep(30)\n"
    )
    # The same shortened deadline reaches both the original run() boundary and
    # its replacement Popen boundary. Neither the child nor its exit is mocked.
    original = subprocess.run
    def run(*args, **kwargs):
        kwargs["timeout"] = 2
        return original(*args, **kwargs)
    monkeypatch.setattr(partition.subprocess, "run", run)
    monkeypatch.setattr(partition, "COLLECTION_TIMEOUT_S", 2, raising=False)
    child = None
    try:
        with pytest.raises(PartitionError, match="timed out"):
            collect_inventory(suite, ("-q",))
        assert identity.is_file(), "timeout must exercise a started descendant"
        child = int(identity.read_text())
        state = Path(f"/proc/{child}/stat")
        assert not state.exists() or state.read_text().split(") ", 1)[1][0] == "Z", "collector left a live child"
    finally:
        if child is None and identity.exists():
            child = int(identity.read_text())
        if child is not None:
            try:
                os.kill(child, signal.SIGKILL)
            except ProcessLookupError:
                pass


def test_plan_output_is_idempotent_but_never_overwrites_different_evidence(regression_inputs, tmp_path: Path) -> None:
    suite, inventory, arguments, timings, _ = regression_inputs
    output = tmp_path / "sealed-plan.json"
    command = [sys.executable, "-m", "scripts.ci_evidence.partition", "plan",
               "--repo-root", str(suite), "--checkout-sha", CHECKOUT,
               "--dependency-lock", str(LOCK), "--timings", str(timings),
               "--groups", str(arguments["groups_path"]), "--output", str(output), "--pytest-arg=-q"]
    first = subprocess.run(command, capture_output=True)
    assert first.returncode == 0, first.stderr
    sealed = output.read_bytes()
    receipt = {"status": "PLANNED", "output": str(output),
               "sha256": hashlib.sha256(sealed).hexdigest()}
    assert json.loads(first.stdout) == receipt
    replay = subprocess.run(command, capture_output=True)
    assert replay.returncode == 0 and json.loads(replay.stdout) == receipt
    assert output.read_bytes() == sealed
    timings.write_text(json.dumps(_timing_record(inventory, {})))
    refused = subprocess.run(command, capture_output=True)
    assert refused.returncode != 0, "changed evidence overwrote a sealed plan"
    assert json.loads(refused.stdout) == {
        "status": "HOLD", "errors": ["different evidence already exists at output path"]}
    assert output.read_bytes() == sealed


def test_real_collector_refuses_node_id_above_approved_utf8_bound(tmp_path: Path) -> None:
    from scripts.ci_evidence.partition import MAX_NODE_ID_BYTES

    assert MAX_NODE_ID_BYTES == 131_072
    suite = tmp_path / "long-id"
    suite.mkdir()
    (suite / "pytest.ini").write_text(
        "[pytest]\ndisable_test_id_escaping_and_forfeit_all_rights_to_community_support=true\n")
    room = MAX_NODE_ID_BYTES - len("test_long.py::test_long[]")
    for excess in (0, 1):
        member = "é" * (room // 2) + "x" * (room % 2 + excess)
        (suite / "test_long.py").write_text(
            "import pytest\n@pytest.mark.parametrize('value',[1],ids=[" + repr(member) + "])\n"
            "def test_long(value): pass\n")
        if excess:
            with pytest.raises(PartitionError, match="131072 bytes"):
                collect_inventory(suite, ("-q",))
        else:
            inventory = collect_inventory(suite, ("-q",))
            assert len(inventory["selected"][0]["nodeid"].encode()) == MAX_NODE_ID_BYTES
    (suite / "test_long.py").write_text(
        "import pytest\n@pytest.mark.parametrize('value',[1],ids=[" + repr("x" * MAX_NODE_ID_BYTES) + "])\n"
        "def test_long(value): pass\n"
    )
    with pytest.raises(PartitionError, match="131072 bytes"):
        collect_inventory(suite, ("-q",))


def _groups(tmp_path: Path, *, value: dict | None = None) -> Path:
    path = tmp_path / "groups.json"
    path.write_text(
        json.dumps(value if value is not None else {"version": 1}, sort_keys=True),
        encoding="utf-8",
    )
    return path


def _timings(tmp_path: Path, inventory: dict, value: dict[str, float] | None = None) -> Path:
    path = tmp_path / "timings.json"
    path.write_text(
        json.dumps(_timing_record(inventory, value if value is not None else {"test_alpha.py::test_alpha_slow": 9.0}), sort_keys=True),
        encoding="utf-8",
    )
    return path


def _plan(tmp_path: Path, pytest_args: tuple[str, ...] = ("-q",)) -> dict:
    _write_suite(tmp_path)
    inventory = collect_inventory(
        repo_root=tmp_path, pytest_args=pytest_args,
    )
    return build_plan(
        inventory=inventory, timings_path=_timings(tmp_path, inventory), groups_path=_groups(tmp_path), workers=4,
        **IDENTITY,
    )


def _assert_exact_assignment(plan: dict, inventory: dict) -> None:
    expected = [entry["nodeid"] for entry in inventory["selected"]]
    rank = {nodeid: index for index, nodeid in enumerate(expected)}
    assigned = [nodeid for partition in plan["partitions"] for nodeid in partition["nodeids"]]
    assert len(assigned) == len(expected) == len(set(assigned))
    assert set(assigned) == set(expected)
    for partition in plan["partitions"]:
        assert partition["nodeids"] == sorted(partition["nodeids"], key=rank.__getitem__)


def test_complete_inventory_partitions_once_and_binds_policy(tmp_path: Path) -> None:
    """T001. Four nonempty owners cover every collected id in stable order."""
    suite = _write_suite(tmp_path / "suite")
    inventory = collect_inventory(repo_root=suite, pytest_args=("-q",))
    assert [{"nodeid": entry["nodeid"], "markers": entry["markers"]} for entry in inventory["selected"]] == [
        {"nodeid": "test_alpha.py::test_alpha_slow", "markers": ["slow"]},
        {"nodeid": "test_alpha.py::test_alpha_fast", "markers": []},
        {"nodeid": "test_beta.py::test_beta_one", "markers": []},
        {"nodeid": "test_beta.py::test_beta_two", "markers": []},
        {"nodeid": "test_gamma.py::test_gamma_member[a]", "markers": ["parametrize"]},
        {"nodeid": "test_gamma.py::test_gamma_member[b]", "markers": ["parametrize"]},
    ]
    assert all(entry["outcome_policy"] == {"skip": None, "xfail": None} for entry in inventory["selected"])
    real_inventory = collect_inventory(repo_root=REPO_ROOT, pytest_args=("tests", "-q"))
    real_ids = [entry["nodeid"] for entry in real_inventory["selected"]]
    assert "tests/test_220_partition_inventory.py::test_complete_inventory_partitions_once_and_binds_policy" in real_ids
    real_plan = build_plan(
        inventory=real_inventory, timings_path=_timings(tmp_path, real_inventory, {}), groups_path=GROUPS,
        workers=4, **IDENTITY,
    )
    real_assigned = [
        nodeid for partition in real_plan["partitions"] for nodeid in partition["nodeids"]
    ]
    assert len(real_plan["partitions"]) <= 4
    _assert_exact_assignment(real_plan, real_inventory)

    first = build_plan(
        inventory=inventory, timings_path=_timings(tmp_path, inventory), groups_path=_groups(tmp_path), workers=4,
        **IDENTITY,
    )
    second = build_plan(
        inventory=inventory, timings_path=_timings(tmp_path, inventory), groups_path=_groups(tmp_path), workers=4,
        **IDENTITY,
    )
    assert first == second
    assert first["workers"] == 4
    assert all(partition["nodeids"] for partition in first["partitions"])
    assigned = [nodeid for partition in first["partitions"] for nodeid in partition["nodeids"]]
    _assert_exact_assignment(first, inventory)
    assert len(assigned) == len(set(assigned))
    assert first["binding"]["inventory_sha256"]
    assert first["binding"]["configuration_sha256"]

    selected_change = collect_inventory(
        repo_root=suite, pytest_args=("-q", "-m", "slow"),
    )
    assert [entry["nodeid"] for entry in selected_change["selected"]] == [
        "test_alpha.py::test_alpha_slow"
    ]
    assert build_plan(
        inventory=selected_change, timings_path=_timings(tmp_path, selected_change), groups_path=_groups(tmp_path),
        workers=4, **IDENTITY,
    )["binding"]["configuration_sha256"] != first["binding"]["configuration_sha256"]

    deselected = collect_inventory(
        repo_root=suite, pytest_args=("-q", "-m", "not slow"),
    )
    assert [entry["nodeid"] for entry in deselected["selected"]][-1] == "test_gamma.py::test_gamma_member[b]"
    assert deselected["deselected"] == [
        {"nodeid": "test_alpha.py::test_alpha_slow", "markers": ["slow"], "outcome_policy": {"skip": None, "xfail": None}}
    ]
    assert deselected["binding"]["inventory_sha256"] != first["binding"]["inventory_sha256"]


def test_unknown_and_new_work_are_kept_while_invalid_membership_refuses(tmp_path: Path) -> None:
    """T002. Unknown duration stays conservative; duplicate and gaps fail."""
    plan = _plan(tmp_path)
    assert all(partition["unknown_count"] for partition in plan["partitions"])
    assert plan["report"]["unknown_durations"] == 5

    timings_path = tmp_path / "timings.json"
    inventory = collect_inventory(repo_root=tmp_path, pytest_args=("-q",))
    timings_path.write_text(json.dumps(_timing_record(inventory, {"test_alpha.py::test_alpha_fast": 5.0})), encoding="utf-8")
    updated = build_plan(
        inventory=inventory, timings_path=timings_path, groups_path=_groups(tmp_path), workers=4, **IDENTITY,
    )
    _assert_exact_assignment(updated, inventory)

    duplicate = dict(inventory)
    duplicate["selected"] = inventory["selected"] + [inventory["selected"][0]]
    with pytest.raises(PartitionError, match="duplicate node id"):
        build_plan(
            inventory=duplicate, timings_path=timings_path, groups_path=_groups(tmp_path), workers=4, **IDENTITY,
        )

    missing = dict(plan)
    missing["partitions"] = plan["partitions"][:-1]
    errors = validate_plan(
        plan=missing, inventory=inventory, groups_path=_groups(tmp_path), **IDENTITY,
    )
    assert "incomplete membership" in errors[0]


def _observed_split_policy(tmp_path: Path, *, coupled: bool = False):
    """Execute independent real stores, first serially and then case-by-case."""
    suite = tmp_path / "observed-suite"
    suite.mkdir()
    (suite / "conftest.py").write_text("# Reviewed fixture boundary for these executions.\n")
    (suite / "test_members.py").write_text(
        "import json, os, sqlite3\nfrom pathlib import Path\nimport pytest\n"
        "@pytest.mark.parametrize('member', ['a', 'b'])\n"
        "def test_member(member, tmp_path, request):\n"
        "    root = Path(os.getenv('CI_ISOLATION_SHARED_ROOT', str(tmp_path / member))); root.mkdir(exist_ok=True)\n"
        "    store = root / 'store.db'; state = root / 'mutable.json'\n"
        "    with sqlite3.connect(store) as db:\n"
        "        db.execute('create table if not exists members (name text)')\n"
        "        db.execute('insert into members values (?)', (member,))\n"
        "        assert db.execute('select name from members').fetchall() == [(member,)]\n"
        "    state.write_text(json.dumps([member]))\n"
        "    assert json.loads(state.read_text()) == [member]\n"
        "    row = dict(nodeid=request.node.nodeid, temporary_root=str(root),\n"
        "               store=str(store), mutable_state=str(state))\n"
        "    with Path(os.environ['CI_ISOLATION_WITNESS']).open('a') as stream:\n"
        "        stream.write(json.dumps(row) + '\\n')\n"
    )
    inventory = collect_inventory(suite, ("-q",))
    nodeids = [entry["nodeid"] for entry in inventory["selected"]]
    runs = []
    for ordinal, selection in enumerate([nodeids, *[[nodeid] for nodeid in nodeids]]):
        witness = tmp_path / f"witness-{ordinal}.jsonl"
        command = [sys.executable, "-m", "pytest", "-q", *selection]
        environment = {**os.environ, "CI_ISOLATION_WITNESS": str(witness)}
        environment.pop("CI_ISOLATION_SHARED_ROOT", None)
        if coupled:
            environment["CI_ISOLATION_SHARED_ROOT"] = str(tmp_path / "shared")
        result = subprocess.run(command, cwd=suite,
            env=environment,
            capture_output=True, text=True, timeout=30)
        if not coupled:
            assert result.returncode == 0, result.stdout + result.stderr
        observations = [json.loads(line) for line in witness.read_text().splitlines()] if witness.exists() else []
        if not coupled:
            assert [row["nodeid"] for row in observations] == selection
        for row in observations:
            assert Path(row["store"]).is_file() and Path(row["mutable_state"]).is_file()
        runs.append({"nodeids": selection, "exit_code": result.returncode,
                     "observations": observations})
    evidence = {"schema_version": 1, "binding": _timing_record(inventory, {})["binding"],
                "sources": {name: hashlib.sha256((suite / name).read_bytes()).hexdigest()
                            for name in ("test_members.py", "conftest.py")},
                "runs": runs}
    proof = tmp_path / "isolation.json"
    proof.write_text(json.dumps(evidence))
    policy = {"version": 1, "corpus_splits": [
        {"nodeid": nodeid, "proof": {"path": proof.name,
          "sha256": hashlib.sha256(proof.read_bytes()).hexdigest()}} for nodeid in nodeids]}
    return suite, inventory, proof, policy


def test_split_requires_source_bound_observed_isolation(tmp_path: Path, monkeypatch) -> None:
    suite, inventory, proof, policy = _observed_split_policy(tmp_path)
    arguments = dict(inventory=inventory, groups_path=_groups(tmp_path, value=policy),
                     **IDENTITY)
    timings = _timings(tmp_path, inventory)
    booleans = copy.deepcopy(policy)
    for declaration in booleans["corpus_splits"]:
        declaration["proof"] = dict(separate_temporary_roots=True,
            separate_stores=True, separate_mutable_state=True)
    arguments["groups_path"].write_text(json.dumps(booleans))
    with pytest.raises(PartitionError, match="split isolation proof"):
        build_plan(**arguments, timings_path=timings, workers=2)

    arguments["groups_path"].write_text(json.dumps(policy))
    plan = build_plan(**arguments, timings_path=timings, workers=2)
    assert len(plan["partitions"]) == 2
    _assert_exact_assignment(plan, inventory)
    assert validate_plan(plan=plan, **arguments, timings_path=timings) == []
    original = proof.read_bytes()
    from scripts.ci_evidence import partition
    files = [LOCK, timings, arguments["groups_path"], proof,
             *(suite / name for name in json.loads(original)["sources"])]
    size = len(json.dumps(inventory, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())
    limit = size + sum(path.stat().st_size for path in files)
    with monkeypatch.context() as bounded:
        bounded.setattr(partition, "MAX_PACKET_BYTES", limit - 1)
        with pytest.raises(PartitionError, match="total packet inputs"):
            build_plan(**arguments, timings_path=timings, workers=2)
        bounded.setattr(partition, "MAX_PACKET_BYTES", limit)
        assert build_plan(**arguments, timings_path=timings, workers=2) == plan
    for mutation in ("root-overlap", "store-escape", "mutable-escape", "missing-case",
                     "failed-process", "stale-binding", "unbound-source", "extra-field"):
        altered = json.loads(original)
        if mutation == "root-overlap":
            row = altered["runs"][0]["observations"][1]
            row["temporary_root"] = altered["runs"][0]["observations"][0]["temporary_root"] + "/nested"
            row["store"] = row["temporary_root"] + "/store.db"
            row["mutable_state"] = row["temporary_root"] + "/mutable.json"
        elif mutation in ("store-escape", "mutable-escape"):
            field = "store" if mutation == "store-escape" else "mutable_state"
            altered["runs"][0]["observations"][1][field] = altered["runs"][0]["observations"][0][field]
        elif mutation == "missing-case":
            altered["runs"].pop()
        elif mutation == "failed-process":
            altered["runs"][1]["exit_code"] = 1
        elif mutation == "stale-binding":
            altered["binding"]["checkout_sha"] = "b" * 40
        elif mutation == "unbound-source":
            altered["sources"] = {}
        else:
            altered["unreviewed"] = True
        proof.write_text(json.dumps(altered))
        # A recomputed artifact digest alone cannot legalize unsafe evidence.
        changed = copy.deepcopy(policy)
        for declaration in changed["corpus_splits"]:
            declaration["proof"]["sha256"] = hashlib.sha256(proof.read_bytes()).hexdigest()
        arguments["groups_path"].write_text(json.dumps(changed))
        with pytest.raises(PartitionError, match="roots overlap" if mutation == "root-overlap" else "split isolation"):
            build_plan(**arguments, timings_path=timings, workers=2)
        assert validate_plan(plan=plan, **arguments, timings_path=timings), mutation
    proof.write_bytes(original)
    arguments["groups_path"].write_text(json.dumps(policy))
    (suite / "test_members.py").write_text((suite / "test_members.py").read_text() + "\n# source changed\n")
    with pytest.raises(PartitionError, match="split isolation.*source"):
        build_plan(**arguments, timings_path=timings, workers=2)


def test_real_shared_store_is_not_split_evidence(tmp_path: Path) -> None:
    _, inventory, proof, policy = _observed_split_policy(tmp_path, coupled=True)
    evidence = json.loads(proof.read_bytes())
    assert evidence["runs"][0]["exit_code"] == 1, "serial execution must see the shared-store contamination"
    arguments = dict(inventory=inventory, groups_path=_groups(tmp_path, value=policy),
                     **IDENTITY)
    with pytest.raises(PartitionError, match="split isolation execution did not succeed"):
        build_plan(**arguments, timings_path=_timings(tmp_path, inventory), workers=2)


def test_split_witness_paths_hashes_and_fixture_sources_are_checked(tmp_path: Path) -> None:
    suite, inventory, proof, policy = _observed_split_policy(tmp_path)
    arguments = dict(inventory=inventory, groups_path=_groups(tmp_path, value=policy),
                     **IDENTITY)
    timings = _timings(tmp_path, inventory)
    (tmp_path / "linked-proof.json").symlink_to(proof)
    for value in ("../isolation.json", str(proof), "linked-proof.json"):
        changed = copy.deepcopy(policy)
        changed["corpus_splits"][0]["proof"]["path"] = value
        arguments["groups_path"].write_text(json.dumps(changed))
        with pytest.raises(PartitionError):
            build_plan(**arguments, timings_path=timings, workers=2)
    arguments["groups_path"].write_text(json.dumps(policy))
    original = proof.read_bytes()
    proof.write_bytes(original + b" ")
    with pytest.raises(PartitionError, match="split isolation evidence digest changed"):
        build_plan(**arguments, timings_path=timings, workers=2)
    proof.write_bytes(original)
    fixture_source = (suite / "conftest.py").read_bytes()
    (suite / "conftest.py").write_text("# fixture changed after the reviewed witness\n")
    with pytest.raises(PartitionError, match="split isolation source changed"):
        build_plan(**arguments, timings_path=timings, workers=2)
    (suite / "conftest.py").write_bytes(fixture_source)
    assert len(build_plan(**arguments, timings_path=timings, workers=2)["partitions"]) == 2
    # A new configuration cannot inherit observations recorded before it existed.
    (suite / "pytest.ini").write_text("[pytest]\n")
    with pytest.raises(PartitionError, match="split isolation source coverage"):
        build_plan(**arguments, timings_path=timings, workers=2)


def test_coupling_order_and_indivisible_capacity_are_reported(tmp_path: Path) -> None:
    """T003. Coupled modules stay whole; proved members may split separately."""
    suite = _write_suite(tmp_path / "suite")
    (suite / "conftest.py").write_text(
        "import pytest\n@pytest.fixture(scope='session')\ndef shared(): return []\n")
    (suite / "test_z_a.py").write_text("def test_seed(shared): shared.append('seed')\n")
    (suite / "test_z_b.py").write_text("def test_consume(shared): assert shared == ['seed']\n")
    inventory = collect_inventory(repo_root=suite, pytest_args=("-q",))
    nodeids = [entry["nodeid"] for entry in inventory["selected"]]
    assert len({nodeid.split('::')[0] for nodeid in nodeids[-2:]}) == 2
    coupled = {
        "version": 1,
        "coupled_groups": [
            {
                "id": "fixture-order-pair",
                "nodeids": nodeids[-2:],
                "reason": "shared session fixture order",
            }
        ],
    }
    pair_timing = tmp_path / "coupled-timings.json"
    pair_timing.write_text(
        json.dumps(_timing_record(inventory, {nodeid: 12.0 for nodeid in nodeids[-2:]})),
        encoding="utf-8",
    )
    plan = build_plan(
        inventory=inventory, timings_path=pair_timing, groups_path=_groups(tmp_path, value=coupled), workers=4,
        **IDENTITY,
    )
    pair_owner = next(partition for partition in plan["partitions"] if nodeids[-2] in partition["nodeids"])
    assert pair_owner["nodeids"] == nodeids[-2:]
    assert plan["report"]["longest_group"]["id"].startswith("coupled:")
    assert plan["report"]["longest_group"]["seconds"] > 0
    assert plan["report"]["worker_seconds"]
    for selection, expected_exit in ((pair_owner["nodeids"], 0),
            ([nodeids[-1]], 1), (list(reversed(nodeids[-2:])), 1)):
        result = subprocess.run([sys.executable, "-m", "pytest", "-q", *selection],
            cwd=suite, capture_output=True, text=True, timeout=30)
        assert result.returncode == expected_exit, result.stdout + result.stderr
        assert ("2 passed" if expected_exit == 0 else "assert [] == ['seed']") in result.stdout

    _, inventory, _, split = _observed_split_policy(tmp_path)
    split_id = "test_members.py::test_member[a]"
    split_plan = build_plan(
        inventory=inventory, timings_path=_timings(tmp_path, inventory),
        groups_path=_groups(tmp_path, value=split), workers=4, **IDENTITY,
    )
    split_owner = next(
        partition for partition in split_plan["partitions"] if split_id in partition["nodeids"]
    )
    assert "split:test_members.py::test_member[a]" in split_owner["group_ids"]
    assert split_owner["group_ids"] != ["module:test_members.py"]

    unsafe = dict(split)
    unsafe["corpus_splits"] = [
        {"nodeid": "test_absent.py::test_absent", "proof": {"separate_temporary_roots": True}}
    ]
    with pytest.raises(PartitionError, match="unknown grouped node"):
        build_plan(
            inventory=inventory, timings_path=_timings(tmp_path, inventory),
            groups_path=_groups(tmp_path, value=unsafe), workers=4, **IDENTITY,
        )


def test_validator_refuses_a_plan_on_changed_execution_identity(tmp_path: Path) -> None:
    """T004. Checkout, lock, policy and inventory changes prevent application."""
    plan = _plan(tmp_path)
    inventory = collect_inventory(repo_root=tmp_path, pytest_args=("-q",))
    groups_path = _groups(tmp_path)
    assert validate_plan(
        plan=plan, inventory=inventory, groups_path=groups_path, **IDENTITY,
    ) == []

    changed_checkout = validate_plan(
        plan=plan, inventory=inventory, groups_path=groups_path, checkout_sha="b" * 40, dependency_lock_path=LOCK,
    )
    assert "checkout_sha" in changed_checkout[0]

    changed_lock = tmp_path / "changed.lock"
    changed_lock.write_text("different\n", encoding="utf-8")
    assert "dependency lock" in validate_plan(
        plan=plan, inventory=inventory, groups_path=groups_path, checkout_sha=CHECKOUT,
        dependency_lock_path=changed_lock,
    )[0]

    changed_policy = _groups(tmp_path, value={"version": 1, "coupled_groups": []})
    assert "group policy" in validate_plan(
        plan=plan, inventory=inventory, groups_path=changed_policy, **IDENTITY,
    )[0]

    new_suite = tmp_path / "test_new.py"
    new_suite.write_text("def test_new():\n    pass\n", encoding="utf-8")
    changed_inventory = collect_inventory(repo_root=tmp_path, pytest_args=("-q",))
    assert "inventory" in validate_plan(
        plan=plan, inventory=changed_inventory, groups_path=groups_path, **IDENTITY,
    )[0]
