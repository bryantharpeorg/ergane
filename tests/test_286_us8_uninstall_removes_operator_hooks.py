"""US8: `ergane uninstall` removes the operator hooks install wrote.

Installs are made with US6's `Box` and its patched executable/editability
seams, so this runs against exactly the settings and manifest install writes.
Teardown is driven through `run_teardown` with the tests' isolated layout,
runner and open-epic seams; no test touches live state.
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest

from factory.cli import operator_hooks
from factory.cli.errors import EXIT_OK, EXIT_USER, OperatorError
from factory.cli.uninstall import (
    ACCOUNT_FOR_REFS,
    CLEAR_STATE,
    FORGET_REPOSITORIES,
    OPERATOR_HOOK_TEARDOWN,
    PAUSE_DISPATCH,
    SKILL_TEARDOWN,
    STEPS,
    STOP_AND_REMOVE_UNITS,
    STOP_ENGINE_CONTAINER,
    Step,
    StepSurvey,
    TeardownRequest,
    run_teardown,
)
from factory.supervision.units import CommandResult, resolve_layout
from tests.test_286_us6_ergane_operator_installs_a_repository import Box

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def isolated_host(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, folder in (
        ("HOME", "home"),
        ("ERGANE_OPS_DIR", "ops"),
        ("ERGANE_STATE_HOME", "state"),
        ("XDG_STATE_HOME", "xdg-state"),
        ("XDG_RUNTIME_DIR", "runtime"),
        ("XDG_CONFIG_HOME", "xdg-config"),
    ):
        path = tmp_path / folder
        path.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(name, str(path))
    empty = tmp_path / "empty-gitconfig"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", str(empty))
    for name, value in (
        ("GIT_AUTHOR_NAME", "Fixture"),
        ("GIT_AUTHOR_EMAIL", "fixture@example.invalid"),
        ("GIT_COMMITTER_NAME", "Fixture"),
        ("GIT_COMMITTER_EMAIL", "fixture@example.invalid"),
    ):
        monkeypatch.setenv(name, value)
    for name in (
        "ERGANE_TURN_DIR",
        "ERGANE_OPERATOR_REPO",
        "ERGANE_OPERATOR_EXE",
        "FACTORY_STATE_HOME",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Box:
    return Box(tmp_path, monkeypatch)


class Run:
    def __init__(self, code: int, stdout: str, stderr: str) -> None:
        self.code = code
        self.stdout = stdout
        self.stderr = stderr


def drive(request: TeardownRequest, steps=None) -> Run:
    """Run teardown directly, rendering an `OperatorError` as the CLI does."""
    output = io.StringIO()
    old_stdout = sys.stdout
    try:
        sys.stdout = output
        code = run_teardown(request, steps=steps)
    except OperatorError as refusal:
        sys.stdout = old_stdout
        return Run(refusal.code, output.getvalue(), f"ergane: {refusal}\n")
    finally:
        sys.stdout = old_stdout
    return Run(code, output.getvalue(), "")


def layout_for(box: Box):
    return resolve_layout(
        home=box.home,
        generated_dir=box.state / "supervision",
        temporal_mode="external",
    )


def request_for(box: Box, **overrides) -> TeardownRequest:
    base = TeardownRequest(
        layout=layout_for(box),
        run=lambda argv: CommandResult(0, ""),
        open_epics=lambda: (),
    )
    if not overrides:
        return base
    from dataclasses import replace

    return replace(base, **overrides)


def install_pair(box: Box, *, existing_settings: bool = False) -> None:
    """Install `ergane` and `plate-solver`, then empty the registry.

    The manifest is host teardown's business; leaving the registry empty keeps
    the earlier pause/forget steps away from Temporal.
    """
    if existing_settings:
        for root in (box.e, box.p):
            box.make_settings(
                {"permissions": {"allow": ["Bash(echo keep)"]}},
                mode=0o640,
                root=root,
            )
    box.ergane_row(box.e)
    box.install_ok(box.p)
    box.write_registry({})


def operator_step() -> Step:
    return next(step for step in STEPS if step.name == OPERATOR_HOOK_TEARDOWN)


def edit_stop(box: Box) -> Path:
    settings = box.settings_path()
    document = json.loads(settings.read_text(encoding="utf-8"))
    document["hooks"]["Stop"][0]["hooks"][0]["command"] += " # hand-edited"
    settings.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return settings


def test_the_step_table_holds_eight_steps_with_operator_hook_teardown_before_skills() -> None:
    """US8-S1: the operator hook step is directly before skill teardown."""
    names = [step.name for step in STEPS]
    assert len(names) == 8
    assert names == [
        PAUSE_DISPATCH,
        FORGET_REPOSITORIES,
        STOP_ENGINE_CONTAINER,
        STOP_AND_REMOVE_UNITS,
        OPERATOR_HOOK_TEARDOWN,
        SKILL_TEARDOWN,
        CLEAR_STATE,
        ACCOUNT_FOR_REFS,
    ]


def test_teardown_removes_unchanged_entries_keeps_the_edit_and_names_operator_db(
    box: Box, monkeypatch: pytest.MonkeyPatch
) -> None:
    """US8-S2: two installed repositories, one hand-edited entry."""
    install_pair(box, existing_settings=True)
    settings = edit_stop(box)

    def no_rows(*args, **kwargs):
        raise AssertionError("operator hook teardown ran rows.py")

    monkeypatch.setattr(operator_hooks, "run_script", no_rows)
    result = drive(request_for(box))

    assert result.code == EXIT_OK, result.stderr
    assert f"5/8 {OPERATOR_HOOK_TEARDOWN}:" in result.stdout
    assert f"removed: {box.e} SessionStart part head" in result.stdout
    assert f"removed: {box.p} UserPromptSubmit" in result.stdout
    assert f"kept: {box.p} Stop (edited since install; manifest evidence retained)" in result.stdout
    assert f"kept: {box.ops / 'operator' / 'operator.db'}" in result.stdout
    assert "operator.db" in result.stdout

    ergane = json.loads(box.settings_path(box.e).read_text(encoding="utf-8"))
    assert ergane == {"permissions": {"allow": ["Bash(echo keep)"]}}

    kept = json.loads(settings.read_text(encoding="utf-8"))
    assert kept["permissions"] == {"allow": ["Bash(echo keep)"]}
    assert list(kept["hooks"]) == ["Stop"]
    assert kept["hooks"]["Stop"][0]["hooks"][0]["command"].endswith(
        "# hand-edited"
    )
    assert settings.stat().st_mode & 0o7777 == 0o640

    manifest = box.manifest()
    assert str(box.e) not in manifest["repos"]
    assert [
        (entry["event"], entry["part"])
        for entry in manifest["repos"][str(box.p)]["entries"]
    ] == [("Stop", None)]


def test_check_lists_the_entries_it_would_remove_and_changes_nothing(box: Box) -> None:
    """US8-S2: `--check` names every current entry and writes nothing."""
    install_pair(box, existing_settings=True)
    edit_stop(box)
    before_state = box.snapshot()
    manifest_before = box.manifest_path().read_bytes()
    settings_before = {
        root: box.settings_path(root).read_bytes() for root in (box.e, box.p)
    }

    result = drive(request_for(box, check=True))

    assert result.code == EXIT_OK, result.stderr
    assert f"5/8 {OPERATOR_HOOK_TEARDOWN}:" in result.stdout
    for label in (
        "SessionStart part head",
        "SessionStart part rows",
        "SessionStart part summaries",
        "UserPromptSubmit",
        "SessionEnd",
    ):
        assert f"would remove: {box.e} {label}" in result.stdout
    assert f"would remove: {box.p} SessionStart part head" in result.stdout
    assert f"kept: {box.p} Stop" in result.stdout
    assert box.snapshot() == before_state
    assert box.manifest_path().read_bytes() == manifest_before
    assert {
        root: box.settings_path(root).read_bytes() for root in (box.e, box.p)
    } == settings_before


@pytest.mark.parametrize("kind", ["manifest", "symlink", "not-object"])
def test_an_unreadable_manifest_or_settings_refuses_and_no_later_step_acts(
    box: Box, tmp_path: Path, kind: str
) -> None:
    """US8-S3: the step refuses, names the file, and no later step acts."""
    install_pair(box, existing_settings=True)
    if kind == "manifest":
        target = box.manifest_path()
        target.write_text("{not json", encoding="utf-8")
    elif kind == "symlink":
        target = box.settings_path()
        elsewhere = tmp_path / "elsewhere.json"
        elsewhere.write_text("{}\n", encoding="utf-8")
        target.unlink()
        target.symlink_to(elsewhere)
    else:
        target = box.settings_path()
        target.write_text("[]\n", encoding="utf-8")
    acted: list[str] = []

    def perform(_request, _survey):
        acted.append("later")
        return ()

    later = Step(
        name="later step",
        survey=lambda _request: StepSurvey(plan="would act"),
        perform=perform,
    )
    result = drive(request_for(box), steps=(operator_step(), later))

    assert result.code == EXIT_USER
    assert str(target) in result.stderr
    assert OPERATOR_HOOK_TEARDOWN in result.stderr
    assert acted == []
    assert target.exists() or target.is_symlink()


def test_no_manifest_says_nothing_to_do(box: Box) -> None:
    """US8-S3: with no manifest the step names its path and does nothing."""
    box.write_registry({})
    result = drive(request_for(box))

    assert result.code == EXIT_OK, result.stderr
    assert (
        f"5/8 {OPERATOR_HOOK_TEARDOWN}: nothing to do: no operator hook manifest "
        f"at {operator_hooks.install_manifest_path()}" in result.stdout
    )


def test_purge_keeps_the_operator_manifest_that_records_the_kept_entry(
    box: Box,
) -> None:
    """US8-S4: `--purge` keeps the ownership record of an edited entry."""
    install_pair(box, existing_settings=True)
    edit_stop(box)

    result = drive(request_for(box, purge=True))

    assert result.code == EXIT_OK, result.stderr
    assert box.manifest_path().is_file()
    manifest = box.manifest()
    assert set(manifest["repos"]) == {str(box.p)}
    assert [
        (entry["event"], entry["part"])
        for entry in manifest["repos"][str(box.p)]["entries"]
    ] == [("Stop", None)]
    assert (
        f"kept: {box.manifest_path()} (modified operator hook entries remain; "
        "this is the retained ownership evidence)" in result.stdout
    )
    assert not (box.state / "ergane" / "repos.json").exists()
    assert box.db.is_file()


def test_docs_list_eight_steps_in_order_and_the_kept_manifest() -> None:
    """US8-S5: the command page lists the eight steps and the kept record."""
    text = (REPO / "docs" / "cli" / "uninstall.md").read_text(encoding="utf-8")
    names = [
        "pause dispatch",
        "forget repositories",
        "stop the engine container",
        "stop and remove units",
        "operator hook teardown",
        "skill teardown",
        "clear state",
        "account for the git refs",
    ]
    positions = [text.index(f"{index}. {name}") for index, name in enumerate(names, 1)]
    assert positions == sorted(positions)
    assert "modified operator hook entries remain" in text
    assert "hooks.json" in text