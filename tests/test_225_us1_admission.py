"""Independent admission limits, measured through the production worktree reader."""

from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from temporalio.testing import ActivityEnvironment

from factory.activities import agent_activities as aa, verify_activities as va
from factory.cli.main import main
from factory.config import WriteScope
from factory.usage.models import KeyLease
from factory.verify import diffbounds
from factory.verify.diffbounds import assembled, file_listing, OVERSIZE_FILES_NAMED
from factory.verify.diffcheck import check_output, decide_passed, judge_input
from factory.verify.factory_yaml import FactoryConfigError, parse_factory_config
from factory.verify.models import JudgeOutcome, JudgeVerdict, OverallVerdict, OutputCheck
from factory.verify.store import connect, node_history, upsert_result
from factory.workgraph import workflow as wm
from factory.workgraph.models import ResolvedNode, ResolvedPersona
from factory.workgraph.worktree import PreparedWorktree
from tests.test_092_manifest_threshold import manifest_text
from tests.test_238_complete_review_input import roundtrip
from tests.test_diff_size import commit, green_gates, stored_result, write
from tests.test_interpreter import criteria_for, make_graph, make_node
from tests.test_output_preflight import git, repo_at_base


ROOT = Path(__file__).resolve().parents[1]


def test_independent_named_defaults_and_a_smaller_declared_ceiling():
    assert diffbounds.DIFF_PREFERRED_BYTES == 65_536
    assert diffbounds.DIFF_REFUSAL_THRESHOLD == 98_304
    assert diffbounds.DIFF_INPUT_LIMIT == 98_304
    assert parse_factory_config(manifest_text()).diff_refusal_bytes == 98_304
    root_manifest = ROOT / "ergane.yaml"
    config = parse_factory_config(root_manifest.read_text(), source=str(root_manifest))
    assert config.diff_refusal_bytes == 98_304
    assert config.verify_order == ("diff_check", "gates", "judge")
    smaller = parse_factory_config(manifest_text("diff_refusal_bytes: 65536\n"))
    assert smaller.diff_refusal_bytes == 65_536


@pytest.mark.parametrize("value,rule", [
    ("true", "type"), ("null", "type"), ("0", "min"), ("-1", "min"),
])
def test_invalid_manifest_values_still_name_the_rule(value, rule):
    with pytest.raises(FactoryConfigError) as raised:
        parse_factory_config(manifest_text(f"diff_refusal_bytes: {value}\n"))
    assert raised.value.rule == f"diff_refusal_bytes_{rule}"


def sized_worktree(tmp_path, total, *, untracked=True):
    """Adjust content bytes, keeping headers and the full listing in the total."""
    repo, _ = repo_at_base(tmp_path)
    write(repo, "ignored.txt", "unchanged base-tracked content\n")
    for index in range(6):
        write(repo, f"part{index}.py", "before\n")
    if not untracked:
        write(repo, "bulk.py", "before\n")
    commit(repo, "tracked baseline")
    base = git(repo, "rev-parse", "HEAD")
    write(repo, ".gitignore", "ignored.txt\n")
    write(repo, "module.py", "VALUE = 2\n")
    for index in range(6):
        write(repo, f"part{index}.py", f"VALUE = {index}\n")
    write(repo, "bulk.py", 'VALUE = "x"\n')
    initial, _ = assembled(judge_input(repo, base))
    write(repo, "bulk.py", 'VALUE = "' + "x" * (1 + total - initial) + '"\n')
    assert assembled(judge_input(repo, base))[0] == total
    return repo, base


@pytest.mark.parametrize("untracked", [False, True], ids=["tracked", "untracked"])
@pytest.mark.parametrize("total", [65_536, 65_537, 98_304, 98_305])
def test_exact_assembled_boundaries_and_ignored_base_path(tmp_path, total, untracked):
    repo, base = sized_worktree(tmp_path, total, untracked=untracked)
    patch = judge_input(repo, base)
    measured, sections = assembled(patch)
    assert measured == total
    assert "diff --git a/ignored.txt" not in patch
    assert "ignored.txt" not in file_listing(sections)
    assert ("bulk.py" in git(repo, "ls-files")) == (not untracked)

    result = check_output(repo, WriteScope.WORKTREE, base_ref=base, diff_size_limit=98_304)
    assert result.abridgement.total_bytes == total
    assert result.hygiene_violations == []
    assert result.passed is (total <= 98_304)
    assert (result.size_warning is not None) is (65_536 < total <= 98_304)
    assert (result.size_refusal is not None) is (total > 98_304)
    record = result.size_warning or result.size_refusal
    if record is not None:
        assert record.total_bytes == total
        if result.size_warning:
            assert record.preferred_bytes == 65_536
        else:
            assert record.limit_bytes == 98_304
        expected = sorted(sections, key=lambda section: section.size, reverse=True)
        assert [(entry.path, entry.size_bytes) for entry in record.largest_files] == [
            (section.path, section.size) for section in expected[:OVERSIZE_FILES_NAMED]
        ]
        assert len(record.largest_files) == OVERSIZE_FILES_NAMED == 5
        assert record.largest_files[0].path == "bulk.py"


@pytest.mark.asyncio
@pytest.mark.parametrize("total", [98_305, 98_304])
async def test_real_verify_refuses_before_cost_and_keeps_post_gate_warning(tmp_path, monkeypatch, total):
    repo, base = sized_worktree(tmp_path, total)
    config = parse_factory_config((ROOT / "ergane.yaml").read_text())
    node = make_node("us1", "US1")
    graph = make_graph([node], target_repo=str(repo), specs_root=str(repo / "specs"))
    request = wm.EpicInput(graph, "http://proxy.test", verify_order=config.verify_order,
                           diff_refusal_bytes=config.diff_refusal_bytes)
    engine = wm.EpicWorkflow()
    engine._teardown = AsyncMock()
    monkeypatch.setattr(wm, "_now", lambda: "2026-10-15T00:00:00Z")
    monkeypatch.setattr(wm.workflow, "info", lambda: SimpleNamespace(
        workflow_id="us1-admission", run_id="boundary-run"))
    monkeypatch.setattr(wm.workflow, "uuid4", lambda: "fixture-invocation")
    monkeypatch.setattr(wm.workflow, "patched", lambda name: name != "attempt-git-evidence")
    calls, outputs = [], []
    environment = ActivityEnvironment()

    async def execute(fn, activity_input, **kwargs):
        calls.append(fn.__name__)
        activity_input = await roundtrip(activity_input)
        if fn == va.check_output:
            output = await roundtrip(await environment.run(fn, activity_input))
            outputs.append(output)
            return output
        if fn == aa.read_worktree_diff:
            return await environment.run(fn, activity_input)
        if fn == wm.run_gates:
            return green_gates()
        if fn == wm.issue_attempt_key:
            return KeyLease("fixture", "fixture-alias", "us1", graph.epic_id, 1,
                            "judge", node.spec_ref, "now")
        if fn == wm.run_judge:
            assert assembled(activity_input.diff_text)[0] == total
            return JudgeVerdict(JudgeOutcome.PASS, [], "fixture", 1, False, "fixture-alias")
        if fn == wm.record_verification:
            return activity_input.result
        raise AssertionError(fn)

    monkeypatch.setattr(wm.workflow, "execute_activity", execute)
    result, verdict = await engine._verify(
        await roundtrip(request), ResolvedNode(node, "fixture-builder", [], "worktree", 100),
        criteria_for(node, scenarios=True), PreparedWorktree(str(repo), "fixture", base),
        1, ResolvedPersona("judge", "fixture-alias", ["fixture-alias"]), None,
    )
    if total == 98_305:
        assert result.verdict == OverallVerdict.FAIL
        assert verdict is None
        assert calls == ["check_output", "record_verification"]
        for activity in ("run_gates", "read_worktree_diff", "run_judge"):
            assert calls.count(activity) == 0
    else:
        assert calls[:3] == ["check_output", "run_gates", "check_output"]
        assert calls.count("read_worktree_diff") == calls.count("run_judge") == 1
        assert len(outputs) == 2
        assert outputs[0].size_warning == outputs[1].size_warning == result.output_check.size_warning
        assert result.output_check.size_warning.total_bytes == total
        assert result.verdict == OverallVerdict.PASS
        assert verdict.outcome == JudgeOutcome.PASS


def test_cli_warning_and_durable_rows_are_informational(tmp_path, capsys):
    repo, base = sized_worktree(tmp_path, 65_537)
    code = main(["check", "output", str(repo), "--base-ref", base,
                 "--write-scope", "worktree", "--diff-size-limit", "98304"])
    shown = capsys.readouterr().out
    assert code == 0
    assert "output: PASS" in shown
    assert "size_warning: 65537 > 65536 preferred bytes" in shown
    assert "largest_files:" in shown and "bulk.py:" in shown
    output = check_output(repo, WriteScope.WORKTREE, base_ref=base)
    assert output.size_warning is not None
    assert output.passed == replace(output, size_warning=None).passed == decide_passed(
        output.write_scope, has_diff=output.has_diff, artifacts_present=output.artifacts_present,
        violations=output.hygiene_violations, refusal=output.size_refusal,
    )
    connection = connect(tmp_path / "verification.db")
    try:
        result = stored_result(output)
        upsert_result(connection, result)
        saved = node_history(connection, result.epic_id, result.node_id)[0]
        assert saved.output_check == output
        assert saved.output_check.size_warning == output.size_warning
        raw = json.loads(connection.execute("SELECT output_check FROM verification_results").fetchone()[0])
        assert raw.pop("size_warning")["total_bytes"] == 65_537
        connection.execute("UPDATE verification_results SET output_check = ?", (json.dumps(raw),))
        connection.commit()
        older = node_history(connection, result.epic_id, result.node_id)[0]
        assert older.output_check == replace(output, size_warning=None)
        assert older.output_check.size_warning is None
    finally:
        connection.close()


@pytest.mark.asyncio
async def test_old_temporal_output_has_no_warning():
    older = await roundtrip({
        "write_scope": "worktree", "has_diff": True, "expected_artifacts": [],
        "artifacts_present": None, "passed": True,
    }, OutputCheck)
    assert older.size_warning is None
