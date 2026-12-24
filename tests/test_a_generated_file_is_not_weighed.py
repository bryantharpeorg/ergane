"""A lockfile a tool rewrote does not make a story too big for the judge (D-139).

The output check added up every changed file, so a story that touched a 161 KB
lockfile was refused for its size on every attempt, whatever its own code was. A
repository can now list such files under `generated_paths`. The judge still sees
that they changed, and by how much. The list is read from the landing branch and
never from a copy the builder can edit.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from temporalio.testing import ActivityEnvironment

from factory.activities import agent_activities as aa
from factory.activities import verify_activities as va
from factory.cli.nouns.build import _judge_input_token, _why_attempt_lines
from factory.config import WriteScope
from factory.notify.messages import output_check_line
from factory.usage.models import KeyLease
from factory.verify.diffbounds import (
    DIFF_REFUSAL_THRESHOLD,
    assembled,
    elide_generated,
    file_listing,
)
from factory.verify.diffcheck import check_output, judge_input
from factory.verify.factory_yaml import FactoryConfigError, parse_factory_config
from factory.verify.judge import SYSTEM_PROMPT, build_prompt
from factory.verify.models import (
    JudgeOutcome,
    JudgeVerdict,
    OutputCheck,
    OverallVerdict,
    VerificationResult,
)
from factory.verify.store import _output_check_from_dict, _output_check_to_dict
from factory.workgraph import workflow as wm
from factory.workgraph import worktree as worktree_module
from factory.workgraph.models import ResolvedNode, ResolvedPersona
from factory.workgraph.prompt import OutputCeiling, _output_check_block
from factory.workgraph.worktree import DIFF_READ_LIMIT, PreparedWorktree, WorktreeError
from tests.target_repo import git
from tests.test_238_complete_review_input import cell, dispatched_prompt, roundtrip  # noqa: F401
from tests.test_269_us1_prompt_names_no_factory_cli import build as build_prompt_for_node
from tests.test_diff_size import green_gates, stored_result
from tests.test_interpreter import criteria_for, make_graph, make_node

BRANCH = "trunk"
LOCK = "deps.lock"
MANIFEST = f"""\
version: 2
runtime: bwrap
landing_branch: {BRANCH}
gates:
  test: "true"
"""
DECLARED = MANIFEST + f"generated_paths: [{LOCK}, 'dist/**']\n"

#: The lockfile the finding measured, in bytes.
LOCK_BYTES = 161_000


def lines(word: str, size: int) -> str:
    """`size` bytes or a little more, in lines no two of which are the same."""
    line = f"{word} 00000\n"
    return "".join(f"{word} {n:05d}\n" for n in range(size // len(line) + 1))


def write(root: Path, path: str, text: str) -> None:
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_bytes(text.encode())


@dataclass
class Target:
    """A clone the factory builds in, whose landing branch lives on a remote."""

    clone: Path

    def land(self, manifest: str) -> None:
        write(self.clone, "ergane.yaml", manifest)
        git(self.clone, "add", "-A")
        git(self.clone, "commit", "-qm", "landed")
        git(self.clone, "push", "-q", "origin", BRANCH)

    async def prepare(self) -> PreparedWorktree:
        """The node's worktree, as the worker hands it to the workflow."""
        return await roundtrip(await ActivityEnvironment().run(
            aa.prepare_worktree, aa.PrepareWorktreeInput("001-loans", "us1", str(self.clone)),
        ))


@pytest.fixture
def target(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Target:
    monkeypatch.delenv("FACTORY_ROOT", raising=False)
    monkeypatch.setenv("ERGANE_ROOT", str(tmp_path / "state"))
    origin, clone = tmp_path / "origin.git", tmp_path / "clone"
    clone.mkdir()
    git(tmp_path, "init", "-q", "--bare", "-b", BRANCH, str(origin))
    git(clone, "init", "-q", "-b", BRANCH)
    git(clone, "remote", "add", "origin", str(origin))
    write(clone, LOCK, "lock old\n")
    write(clone, "src/loans.py", "LOANS = 0\n")
    result = Target(clone)
    result.land(DECLARED)
    return result


def build_story(worktree: Path) -> None:
    """What a story that adds one dependency leaves behind."""
    write(worktree, LOCK, lines("lock", LOCK_BYTES))
    write(worktree, "src/loans.py", "LOANS = 1\n")
    git(worktree, "add", "-A")
    git(worktree, "commit", "-qm", "the story")


async def verify(
    monkeypatch: pytest.MonkeyPatch, clone: Path, prepared: PreparedWorktree,
) -> tuple[VerificationResult, str | None]:
    """The workflow's own verify step, with the real check and the real diff read.

    Returns its result and the diff the judge was asked about, if it was asked.
    """
    node = make_node("us1", "US1")
    graph = make_graph([node], target_repo=str(clone), specs_root=str(clone / "specs"))
    request = wm.EpicInput(graph, "http://proxy.test",
                           verify_order=("diff_check", "gates", "judge"))
    engine = wm.EpicWorkflow()
    engine._teardown = AsyncMock()
    monkeypatch.setattr(wm, "_now", lambda: "2026-12-23T00:00:00Z")
    monkeypatch.setattr(wm.workflow, "info", lambda: SimpleNamespace(
        workflow_id="generated-files", run_id="run"))
    monkeypatch.setattr(wm.workflow, "uuid4", lambda: "fixture-invocation")
    monkeypatch.setattr(wm.workflow, "patched", lambda name: name != "attempt-git-evidence")
    judged: list[str] = []

    async def execute(fn, activity_input, **_):
        activity_input = await roundtrip(activity_input)
        if fn in (va.check_output, aa.read_worktree_diff):
            return await roundtrip(await ActivityEnvironment().run(fn, activity_input))
        if fn == wm.run_gates:
            return green_gates()
        if fn == wm.issue_attempt_key:
            return KeyLease("fixture", "fixture-alias", "us1", graph.epic_id, 1,
                            "judge", node.spec_ref, "now")
        if fn == wm.run_judge:
            judged.append(activity_input.diff_text)
            return JudgeVerdict(JudgeOutcome.PASS, [], "fixture", 1, False, "fixture-alias")
        if fn == wm.record_verification:
            return activity_input.result
        raise AssertionError(fn)

    monkeypatch.setattr(wm.workflow, "execute_activity", execute)
    result, _ = await engine._verify(
        request, ResolvedNode(node, "fixture-builder", [], "worktree", 100),
        criteria_for(node, scenarios=True), prepared, 1,
        ResolvedPersona("judge", "fixture-alias", ["fixture-alias"]), None,
    )
    return result, judged[0] if judged else None


# --- the finding ---------------------------------------------------------------


async def test_a_story_with_a_big_lockfile_reaches_the_judge(
    target: Target, monkeypatch: pytest.MonkeyPatch,
) -> None:
    prepared = await target.prepare()
    build_story(Path(prepared.path))

    result, diff = await verify(monkeypatch, target.clone, prepared)

    assert result.output_check.size_refusal is None
    assert result.verdict == OverallVerdict.PASS
    prompt = build_prompt(criteria_for(make_node("us1", "US1"), scenarios=True), diff).messages
    text = "\n".join(message["content"] for message in prompt)
    # The code, whole. The lockfile, by name and line count and nothing more.
    assert "+LOANS = 1" in text
    count = lines("lock", LOCK_BYTES).count("\n")
    assert f"{LOCK} | +{count} -1 (generated: " in text
    assert f"[generated file: {count} lines added, 1 removed, " in text
    assert "lock 00007" not in text
    # What was weighed is what the judge was sent.
    assert result.output_check.abridgement.total_bytes == assembled(diff)[0] < 2_000


async def test_with_nothing_declared_the_lockfile_still_counts(
    target: Target, monkeypatch: pytest.MonkeyPatch,
) -> None:
    target.land(MANIFEST)
    prepared = await target.prepare()
    build_story(Path(prepared.path))

    result, diff = await verify(monkeypatch, target.clone, prepared)

    assert (result.verdict, diff) == (OverallVerdict.FAIL, None)
    refusal = result.output_check.size_refusal
    assert refusal.total_bytes > LOCK_BYTES
    assert refusal.largest_files[0].path == LOCK
    assert result.output_check.generated is None


# --- the builder cannot choose what the judge is not shown ---------------------


async def test_the_builders_own_manifest_hides_nothing(target: Target) -> None:
    """Edited, committed, and passed off as the landing branch: none of it counts.

    The output check refuses the edit too, but not when the spec asks for it.
    """
    target.land(MANIFEST)
    worktree = Path((await target.prepare()).path)
    write(worktree, "ergane.yaml", MANIFEST + "generated_paths: ['src/**']\n")
    write(worktree, "src/loans.py", "LOANS = 'hidden from the judge'\n")
    git(worktree, "add", "-A")
    git(worktree, "commit", "-qm", "the story")

    prepared = await target.prepare()
    git(worktree, "update-ref", f"refs/remotes/origin/{BRANCH}", "HEAD")

    assert prepared.generated_paths == worktree_module.landing_generated_paths(target.clone) == ()
    assert "+LOANS = 'hidden from the judge'" in judge_input(
        worktree, prepared.base_ref, generated_paths=prepared.generated_paths
    )


def test_the_landing_branch_is_read_where_it_stands_on_the_remote(
    target: Target, tmp_path: Path,
) -> None:
    """Neither the clone's checkout nor its last fetch has to be up to date."""
    target.land(MANIFEST)
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(tmp_path / "origin.git"), str(other))
    Target(other).land(DECLARED)

    assert worktree_module.landing_generated_paths(target.clone) == (LOCK, "dist/**")


def test_a_remote_that_does_not_answer_is_not_an_empty_list(target: Target) -> None:
    git(target.clone, "remote", "set-url", "origin", str(target.clone / "gone.git"))

    with pytest.raises(WorktreeError):
        worktree_module.landing_generated_paths(target.clone)


def test_a_landed_manifest_nobody_can_parse_declares_nothing(target: Target) -> None:
    """The gates refuse that manifest and say why, so this does not."""
    target.land(DECLARED + "no_such_key: 1\n")

    assert worktree_module.landing_generated_paths(target.clone) == ()


def test_a_clone_with_no_remote_leaves_nothing_out(target: Target) -> None:
    """Every branch it holds is one a node can move, so none can be believed."""
    git(target.clone, "remote", "remove", "origin")

    assert worktree_module.landing_generated_paths(target.clone) == ()


def test_a_slow_remote_gets_as_long_as_any_other_git_command(
    target: Target, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The short wait is for a verdict. Here it would end a story before its first attempt."""
    monkeypatch.setattr(worktree_module, "LANDING_PROOF_TIMEOUT_S", 0)

    assert worktree_module.landing_generated_paths(target.clone) == (LOCK, "dist/**")


# --- what is left out, exactly -------------------------------------------------


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q")
    write(path, LOCK, "lock old\n")
    write(path, "dist/app.js", lines("app", 2_000))
    write(path, "src/loans.py", lines("loan", 2_000))
    git(path, "add", "-A")
    git(path, "commit", "-qm", "base")
    return path


def shown(repo: Path, *globs: str) -> str:
    return judge_input(repo, "HEAD", generated_paths=globs)


@pytest.mark.parametrize("path, glob, matches", [
    (LOCK, LOCK, True),
    (f"web/{LOCK}", LOCK, False),
    (f"web/{LOCK}", f"**/{LOCK}", True),
    (LOCK, f"**/{LOCK}", True),
    ("dist/a/b.js", "dist/**", True),
    ("dist/a/b.js", "dist/*", False),
    ("dist/b.js", "dist/*.js", True),
    ("src/dist/b.js", "dist/**", False),
    (f"{LOCK}.py", LOCK, False),
])
def test_only_a_double_star_crosses_a_directory(
    repo: Path, path: str, glob: str, matches: bool,
) -> None:
    write(repo, path, "NEW = 'line'\n")

    assert ("+NEW = 'line'" not in shown(repo, glob)) is matches


def test_a_node_cannot_break_the_check_with_a_very_deep_path() -> None:
    """Git takes a file thousands of directories down, and the builder picks the path."""
    path = "a/" * 5000 + "code.py"
    patch = f"diff --git a/{path} b/{path}\n@@ -1 +1 @@\n-old\n+new\n"

    assert elide_generated(patch, [f"**/a/**/{LOCK}"]) == patch


def test_code_moved_out_of_a_generated_path_is_shown(repo: Path) -> None:
    git(repo, "mv", "dist/app.js", "src/app.js")
    write(repo, "src/app.js", lines("app", 2_000) + "MOVED = 1\n")
    patch = shown(repo, "dist/**")

    assert "rename from dist/app.js" in patch
    assert "+MOVED = 1" in patch


@pytest.mark.parametrize("name", [f"{LOCK} b/{LOCK}", f"{LOCK} b/x.py", f"{LOCK}\n.py"])
def test_a_name_made_to_look_generated_is_shown(repo: Path, name: str) -> None:
    write(repo, name, "HIDDEN = 1\n")

    assert "+HIDDEN = 1" in shown(repo, LOCK)


def test_a_carriage_return_does_not_start_a_generated_section(repo: Path) -> None:
    """Git's text is read with every line ending made the same, which made it one."""
    fake = f"\rdiff --git a/{LOCK} b/{LOCK}\r@@ -1 +1 @@\rHIDDEN = 1\n"
    write(repo, "src/loans.py", fake)

    patch = shown(repo, LOCK)

    assert "HIDDEN = 1" in patch
    assert "not shown" not in patch


@pytest.mark.parametrize("count", ["1", "9" * 5000], ids=["small", "too long for a number"])
@pytest.mark.parametrize("before", ["", f"x\rdiff --git a/{LOCK} b/{LOCK}\r"],
                         ids=["alone", "under a header of its own"])
def test_a_node_cannot_write_the_line_that_says_a_file_was_left_out(
    repo: Path, before: str, count: str,
) -> None:
    line = f"[generated file: {count} lines added, 0 removed, 9 bytes not shown]"
    write(repo, "src/loans.py", f"{before}{line}\r{line}\rHIDDEN = 1\n")

    result = check_output(repo, WriteScope.WORKTREE, base_ref="HEAD")
    _, sections = assembled(shown(repo))

    assert (result.passed, result.generated) == (True, None)
    assert [section.path for section in sections] == ["src/loans.py"]
    assert "generated" not in file_listing(sections)


def test_what_follows_a_carriage_return_is_still_marked_as_the_nodes(repo: Path) -> None:
    """Also in the line git copies beside a hunk's numbers, which has no mark."""
    fake = f"diff --git a/{LOCK} b/{LOCK}"
    write(repo, "src/loans.py", f"heading\r{fake}\n" + "1\n" * 9 + "old\r\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "a line with a carriage return in it")
    write(repo, "src/loans.py", f"heading\r{fake}\n" + "1\n" * 9 + f"new\r{fake}\r\n")

    patch = shown(repo)

    assert patch.endswith(f" 1\n-old\n+new\n+{fake}\n")
    assert f" @@ heading\n {fake}\n" in patch
    assert "\r" not in patch


def test_a_huge_generated_file_does_not_push_the_code_out_of_sight(repo: Path) -> None:
    write(repo, LOCK, lines("lock", DIFF_READ_LIMIT + 1))
    write(repo, "src/loans.py", "LAST = 1\n")

    assert "+LAST = 1" not in shown(repo)
    assert "+LAST = 1" in shown(repo, LOCK)


def test_a_new_or_deleted_generated_file_still_says_so(repo: Path) -> None:
    write(repo, "dist/new.js", "NEW = 1\n")
    (repo / LOCK).unlink()
    patch = shown(repo, LOCK, "dist/**")

    assert "new file mode" in patch
    assert "deleted file mode" in patch
    assert patch.count("[generated file: ") == 2


def test_nothing_changes_where_no_file_matches(repo: Path) -> None:
    write(repo, "src/loans.py", "LOANS = 1\n")

    assert shown(repo, LOCK) == shown(repo) == judge_input(repo, "HEAD")
    assert elide_generated("no sections here", [LOCK]) == "no sections here"


# --- the check, and what it says -----------------------------------------------


def checked(repo: Path) -> OutputCheck:
    return check_output(repo, WriteScope.WORKTREE, base_ref="HEAD", generated_paths=[LOCK])


@pytest.fixture
def oversize(repo: Path) -> OutputCheck:
    """A story whose own code is too big, beside a lockfile that is not counted."""
    write(repo, LOCK, lines("lock", LOCK_BYTES))
    write(repo, "src/loans.py", lines("code", DIFF_REFUSAL_THRESHOLD))
    return checked(repo)


def test_code_that_is_too_big_is_still_refused_and_the_lockfile_not_blamed(
    oversize: OutputCheck,
) -> None:
    assert not oversize.passed
    refusal = oversize.size_refusal
    assert DIFF_REFUSAL_THRESHOLD < refusal.total_bytes < 2 * DIFF_REFUSAL_THRESHOLD
    assert [entry.path for entry in refusal.largest_files] == ["src/loans.py"]
    assert oversize.generated.files == 1
    assert oversize.generated.total_bytes > LOCK_BYTES
    assert [entry.path for entry in oversize.generated.largest_files] == [LOCK]


def test_every_account_of_a_refusal_says_what_was_not_counted(oversize: OutputCheck) -> None:
    left_out = f"{oversize.generated.total_bytes} bytes"

    line = output_check_line(oversize)
    assert "not counting 1 generated file(s)" in line and left_out in line and LOCK in line
    assert line in "\n".join(_why_attempt_lines(stored_result(oversize)))
    told = _output_check_block(oversize)
    assert f"not counted: {left_out} in 1 generated file(s), largest:\n  {LOCK}: {left_out}" in told


def test_an_operator_is_told_what_the_judge_was_not_shown(repo: Path) -> None:
    write(repo, LOCK, lines("lock", LOCK_BYTES))
    write(repo, "src/loans.py", "LOANS = 1\n")
    result = checked(repo)
    expected = f"1 generated file(s), {result.generated.total_bytes} bytes: {LOCK}"

    assert result.passed
    assert f"without {expected}" in _judge_input_token(result)
    assert f"not shown to the judge: {expected}" in "\n".join(
        _why_attempt_lines(stored_result(result))
    )


def test_a_conflict_left_in_a_generated_file_is_still_refused(repo: Path) -> None:
    """Far into it, because that is where a lockfile's conflicts are."""
    write(repo, LOCK, lines("lock", DIFF_READ_LIMIT) +
          "<<<<<<< HEAD\nlock a\n=======\nlock b\n>>>>>>> trunk\n")
    result = checked(repo)

    assert not result.passed
    assert [violation.path for violation in result.hygiene_violations] == [LOCK]
    assert result.size_refusal is None


def test_the_record_survives_the_store_and_an_older_row_left_nothing_out(
    oversize: OutputCheck,
) -> None:
    row = json.loads(json.dumps(_output_check_to_dict(oversize)))
    assert _output_check_from_dict(row) == oversize

    del row["generated"]
    assert _output_check_from_dict(row) == replace(oversize, generated=None)


def test_the_judge_is_told_what_the_mark_means() -> None:
    rules = " ".join(SYSTEM_PROMPT.split())

    assert 'a file marked "generated" in the list of changed files' in rules
    assert "a scenario that only they could show does not pass" in rules


def test_a_builder_is_told_which_files_cost_nothing() -> None:
    plain = OutputCeiling("a" * 40, "worktree", DIFF_REFUSAL_THRESHOLD)
    told = build_prompt_for_node(output_ceiling=replace(plain, generated_paths=(LOCK, "dist/**")))

    assert f"- `{LOCK}`\n- `dist/**`" in told
    assert "generated by a tool" in told
    assert "generated by a tool" not in build_prompt_for_node(output_ceiling=plain)


@pytest.mark.parametrize("recovery", [False, True], ids=["node", "recovery"])
async def test_a_dispatched_attempt_carries_the_landing_branchs_list(
    cell, monkeypatch: pytest.MonkeyPatch, recovery: bool,
) -> None:
    monkeypatch.setattr(worktree_module, "PreparedWorktree",
                        partial(PreparedWorktree, generated_paths=(LOCK,)))

    prompt, _ = await dispatched_prompt(
        cell, monkeypatch,
        wm.EpicInput(cell.graph, "", builder_requirements={"diff_bound": DIFF_REFUSAL_THRESHOLD}),
        recovery=recovery, patches={"attempt-output-ceiling-v1"},
    )

    assert f"- `{LOCK}`" in prompt


def test_a_grant_for_a_complete_review_leaves_nothing_out() -> None:
    """An operator paid for the judge to read everything (D-066)."""
    prepared = PreparedWorktree("/w", "b", "a" * 40, generated_paths=(LOCK,))

    assert wm._generated_paths(SimpleNamespace(complete_input=None), prepared) == (LOCK,)
    assert wm._generated_paths(SimpleNamespace(complete_input=object()), prepared) == ()


# --- the manifest key ----------------------------------------------------------


@pytest.mark.parametrize("declared, expected", [
    ("", ()),
    ("generated_paths: []\n", ()),
    (f"generated_paths: [{LOCK}, 'dist/**', '**/*.snap']\n", (LOCK, "dist/**", "**/*.snap")),
])
def test_the_key_is_optional_and_empty_by_default(declared: str, expected: tuple) -> None:
    assert parse_factory_config(MANIFEST + declared).generated_paths == expected


@pytest.mark.parametrize("value", [
    LOCK, "{a: b}", "null", "[1]", "['']", "['a b.lock']",
    "[/deps.lock]", "[./deps.lock]", "[../deps.lock]", "[dist/]", "[dist//app.js]",
    "['*']", "['**']", "['**/*']", "['*.*']", "['dist/**.js']", "['**.lock']",
])
def test_an_entry_that_matches_nothing_or_everything_is_refused(value: str) -> None:
    with pytest.raises(FactoryConfigError) as refused:
        parse_factory_config(MANIFEST + f"generated_paths: {value}\n")

    assert refused.value.rule == "generated_paths"


def test_the_first_manifest_version_does_not_know_the_key() -> None:
    with pytest.raises(FactoryConfigError, match="generated_paths"):
        parse_factory_config(DECLARED.replace("version: 2", "version: 1"))
