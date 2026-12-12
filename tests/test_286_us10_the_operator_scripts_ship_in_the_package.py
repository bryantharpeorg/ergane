"""US10: the operator's session scripts ship in the package and run from it.

The wheel and the sdist carry ``operator/rows.py``, ``operator/session-brief.py``
and ``operator/session-hook.py`` as data under ``factory/operator-scripts/``;
``ergane operator run`` runs one of them as ``-I -c`` source under the CLI's own
interpreter, passing arguments, stdin, the environment and the exit status
through, and naming no other script. No ``operator/bounds.yaml`` travels.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest

import factory
from factory.cli import main as cli_main

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = ("rows", "session-brief", "session-hook")
PLAN_SENTENCE = (
    "`ergane operator run` runs the brief, the session hook or `rows.py` "
    "packaged with this ergane, so a host needs no Ergane checkout to run a "
    "repository's hooks."
)


class Recorder:
    """A subprocess.run stand-in that records the invocation it is given."""

    def __init__(self, status: int = 0) -> None:
        self.status = status
        self.calls: list[tuple[list[str], dict[str, object]]] = []

    def __call__(self, argv, **kwargs):
        self.calls.append((list(argv), dict(kwargs)))
        return subprocess.CompletedProcess(argv, self.status)


def _invoke(argv: list[str]) -> int:
    """Run the CLI in process, turning argparse's SystemExit into its status."""
    try:
        return int(cli_main.main(list(argv)))
    except SystemExit as exit_request:
        return 0 if exit_request.code is None else int(exit_request.code)


def _use_layout(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, installed: bool) -> Path:
    """Point `factory.__file__` at an installed layout or the source tree."""
    if not installed:
        monkeypatch.setattr(factory, "__file__", str(REPO / "factory" / "__init__.py"))
        return REPO / "operator"

    package = tmp_path / "site-packages" / "factory"
    scripts = package / "operator-scripts"
    scripts.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    for name in SCRIPTS:
        shutil.copy2(REPO / "operator" / f"{name}.py", scripts / f"{name}.py")
    monkeypatch.setattr(factory, "__file__", str(package / "__init__.py"))
    return scripts


def _fake_executable(tmp_path: Path) -> Path:
    executable = tmp_path / "bin" / "ergane"
    executable.parent.mkdir(parents=True, exist_ok=True)
    executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    executable.chmod(0o755)
    return executable


def _build_wheel(tmp_path: Path) -> Path:
    """Build the wheel the way tests/test_release_path.py does, from an index copy."""
    copy_root = tmp_path / "wheel-src"
    copy_root.mkdir()
    subprocess.run(
        ["git", "checkout-index", "-a", "-f", "--prefix", f"{copy_root}/"],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
    )
    # The edited build declaration is the point of the exercise.
    shutil.copy2(REPO / "pyproject.toml", copy_root / "pyproject.toml")
    env = os.environ.copy()
    env["PYTHONPATH"] = ""
    env.pop("VIRTUAL_ENV", None)
    uv = shutil.which("uv")
    assert uv, "uv must be on PATH to build the wheel"
    subprocess.run(
        [uv, "build", "--wheel", "--out-dir", "dist"],
        cwd=copy_root,
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    wheels = list((copy_root / "dist").glob("*.whl"))
    assert len(wheels) == 1, f"expected exactly one wheel, got {wheels}"
    return wheels[0]


# --- US10-S1: the wheel and the sdist carry the three scripts, not the bounds ---


def test_pyproject_declares_the_three_scripts_and_no_bounds() -> None:
    pyproject = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    targets = pyproject["tool"]["hatch"]["build"]["targets"]

    force_include = targets["wheel"]["force-include"]
    expected = {
        f"operator/{name}.py": f"factory/operator-scripts/{name}.py" for name in SCRIPTS
    }
    for source, destination in expected.items():
        assert force_include.get(source) == destination
    assert {key for key in force_include if key.startswith("operator/")} == set(expected)

    include = targets["sdist"]["include"]
    assert {entry for entry in include if entry.startswith("/operator/")} == {
        f"/operator/{name}.py" for name in SCRIPTS
    }
    assert not any("bounds" in entry for entry in include)


def test_one_built_wheel_holds_the_three_scripts_and_no_bounds(tmp_path: Path) -> None:
    wheel = _build_wheel(tmp_path)
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())

    for name in SCRIPTS:
        assert f"factory/operator-scripts/{name}.py" in names
    assert "factory/operator-scripts/bounds.yaml" not in names
    assert not any(name.endswith("bounds.yaml") for name in names)


# --- US10-S2: the root, the runner, and the verb ------------------------------


def test_operator_scripts_root_finds_the_installed_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from factory.cli import operator_run

    scripts = _use_layout(monkeypatch, tmp_path, installed=True)
    assert operator_run.SCRIPTS == SCRIPTS
    assert operator_run.operator_scripts_root() == scripts


def test_operator_scripts_root_falls_back_to_the_source_operator(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from factory.cli import operator_run

    assert _use_layout(monkeypatch, tmp_path, installed=False) == REPO / "operator"
    assert operator_run.operator_scripts_root() == REPO / "operator"


def test_operator_scripts_root_names_both_folders_when_neither_exists(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from factory.cli import operator_run

    package = tmp_path / "empty" / "factory"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(factory, "__file__", str(package / "__init__.py"))

    with pytest.raises(Exception) as caught:
        operator_run.operator_scripts_root()
    message = str(caught.value)
    assert "this ergane carries no operator scripts at" in message
    assert str(package / "operator-scripts") in message
    assert str(package.parent / "operator") in message


def test_running_executable_is_the_absolute_sys_argv_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from factory.cli import operator_run

    monkeypatch.setattr(sys, "argv", ["bin/ergane"])
    assert operator_run.running_executable() == Path("bin/ergane").absolute()


def test_stdin_passes_a_real_descriptor_and_falls_back_when_there_is_none(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import io

    from factory.cli import operator_run

    with (tmp_path / "stdin.bin").open("w+b") as stream:
        monkeypatch.setattr(sys, "stdin", stream)
        assert operator_run._child_stdin() is stream
    monkeypatch.setattr(sys, "stdin", io.StringIO("hook input"))
    assert operator_run._child_stdin() is None


def test_operator_run_uses_the_worktrees_editable_scripts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from factory.cli import operator_run

    _use_layout(monkeypatch, tmp_path, installed=False)
    recorder = Recorder(0)
    monkeypatch.setattr(subprocess, "run", recorder)
    monkeypatch.setattr(operator_run, "running_executable", lambda: _fake_executable(tmp_path))

    assert _invoke(["operator", "run", "session-hook"]) == 0
    argv, _ = recorder.calls[-1]
    assert argv[:3] == [sys.executable, "-I", "-c"]
    assert argv[3] == (REPO / "operator" / "session-hook.py").read_text(encoding="utf-8")
    assert argv[4:] == ["--rows-file", str(REPO / "operator" / "rows.py")]


def test_operator_run_rows_passes_source_args_stdin_and_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from factory.cli import main as main_module

    scripts = _use_layout(monkeypatch, tmp_path, installed=True)
    recorder = Recorder(0)
    monkeypatch.setattr(subprocess, "run", recorder)
    executable = _fake_executable(tmp_path)

    try:
        from factory.cli import operator_run
    except ImportError:  # the unchanged base has no operator noun: the control
        operator_run = None
    if operator_run is not None:
        monkeypatch.setattr(operator_run, "running_executable", lambda: executable)

    code = _invoke(["operator", "run", "rows", "ask", "--help"])
    assert code == 0

    assert len(recorder.calls) == 1, recorder.calls
    argv, kwargs = recorder.calls[0]
    assert argv == [
        sys.executable,
        "-I",
        "-c",
        (scripts / "rows.py").read_text(encoding="utf-8"),
        "ask",
        "--help",
    ]
    assert main_module is cli_main
    # stdin=None is the child's inherited descriptor, not a pipe:
    # pytest's sys.stdin is a pseudo-file with no fileno, so passing it
    # would break the real script runs install and uninstall make.
    assert kwargs["stdin"] is None
    env = kwargs["env"]
    assert isinstance(env, dict)
    assert env["ERGANE_OPERATOR_EXE"] == str(executable)
    assert env["PATH"] == os.environ["PATH"]
    assert not kwargs.get("capture_output", False)


def test_operator_run_exits_with_the_scripts_status(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from factory.cli import operator_run

    _use_layout(monkeypatch, tmp_path, installed=True)
    monkeypatch.setattr(subprocess, "run", Recorder(23))
    monkeypatch.setattr(operator_run, "running_executable", lambda: _fake_executable(tmp_path))

    assert _invoke(["operator", "run", "rows", "work", "work-1"]) == 23


def test_capture_is_off_unless_asked_for_and_returns_the_process(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from factory.cli import operator_run

    _use_layout(monkeypatch, tmp_path, installed=True)
    monkeypatch.setattr(operator_run, "running_executable", lambda: _fake_executable(tmp_path))

    class Capturing(Recorder):
        def __call__(self, argv, **kwargs):
            super().__call__(argv, **kwargs)
            return subprocess.CompletedProcess(argv, 0, stdout="out", stderr="err")

    recorder = Capturing()
    completed = operator_run.run_script("rows", ["--help"], runner=recorder, capture=True)
    assert (completed.returncode, completed.stdout, completed.stderr) == (0, "out", "err")
    _, kwargs = recorder.calls[-1]
    assert kwargs["capture_output"] is True
    assert kwargs["text"] is True

    recorder.calls.clear()
    operator_run.run_script("rows", ["--help"], runner=recorder)
    _, kwargs = recorder.calls[-1]
    assert "capture_output" not in kwargs


def test_an_unknown_script_exits_one_and_starts_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _use_layout(monkeypatch, tmp_path, installed=True)
    recorder = Recorder(0)
    monkeypatch.setattr(subprocess, "run", recorder)

    code = _invoke(["operator", "run", "bounds"])
    assert code == 1
    assert recorder.calls == []
    assert "bounds" in capsys.readouterr().err


def test_a_package_with_no_scripts_exits_one_naming_both_paths(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    package = tmp_path / "bare" / "factory"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(factory, "__file__", str(package / "__init__.py"))

    code = _invoke(["operator", "run", "rows"])
    assert code == 1
    error = capsys.readouterr().err
    assert "this ergane carries no operator scripts at" in error
    assert str(package / "operator-scripts") in error
    assert str(package.parent / "operator") in error


# --- US10-S3: session-hook gets the packaged rows.py only when none is given ---


def test_session_hook_gets_the_packaged_rows_file_only_when_none_is_given(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from factory.cli import operator_run

    scripts = _use_layout(monkeypatch, tmp_path, installed=True)
    recorder = Recorder(0)
    monkeypatch.setattr(subprocess, "run", recorder)
    monkeypatch.setattr(operator_run, "running_executable", lambda: _fake_executable(tmp_path))
    source = (scripts / "session-hook.py").read_text(encoding="utf-8")
    prefix = [sys.executable, "-I", "-c", source]

    assert _invoke(["operator", "run", "session-hook"]) == 0
    argv, _ = recorder.calls[-1]
    assert argv == [*prefix, "--rows-file", str(scripts / "rows.py")]

    recorder.calls.clear()
    given = tmp_path / "given-rows.py"
    assert _invoke(
        ["operator", "run", "session-hook", "--checkout", "/tmp/checkout", "--rows-file", str(given)]
    ) == 0
    argv, _ = recorder.calls[-1]
    assert argv == [*prefix, "--checkout", "/tmp/checkout", "--rows-file", str(given)]
    assert argv.count("--rows-file") == 1

    recorder.calls.clear()
    equals_given = tmp_path / "equals-rows.py"
    assert _invoke(
        [
            "operator",
            "run",
            "session-hook",
            "--checkout",
            "/tmp/checkout",
            f"--rows-file={equals_given}",
        ]
    ) == 0
    argv, _ = recorder.calls[-1]
    assert argv == [
        *prefix,
        "--checkout",
        "/tmp/checkout",
        f"--rows-file={equals_given}",
    ]
    assert argv.count("--rows-file") + sum(
        arg.startswith("--rows-file=") for arg in argv
    ) == 1
    assert str(scripts / "rows.py") not in argv


# --- US10-S4: the docs --------------------------------------------------------


def test_docs_document_operator_run_and_the_plan_sentence() -> None:
    page = (REPO / "docs" / "cli" / "operator.md").read_text(encoding="utf-8")
    assert PLAN_SENTENCE in page
    assert "ergane operator run" in page

    index = (REPO / "docs" / "cli" / "README.md").read_text(encoding="utf-8")
    assert "`ergane operator run`" in index
    assert "operator.md" in index


def test_the_bare_cli_lists_the_operator_noun(capsys: pytest.CaptureFixture[str]) -> None:
    assert _invoke([]) == 0
    assert "operator" in capsys.readouterr().out