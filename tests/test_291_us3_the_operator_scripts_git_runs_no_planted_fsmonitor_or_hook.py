"""291 US3: operator runners suppress planted git commands at command scope."""

import ast
import importlib.util
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ("session-brief", "wake", "act", "session-hook")
EXPECTED_ENV = {
    "GIT_CONFIG_COUNT": "2",
    "GIT_CONFIG_KEY_0": "core.fsmonitor",
    "GIT_CONFIG_VALUE_0": "false",
    "GIT_CONFIG_KEY_1": "core.hooksPath",
    "GIT_CONFIG_VALUE_1": "/dev/null",
}
HOOKS = ("post-checkout", "pre-commit", "post-commit")


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    # Both the plain-git controls and runners see only this test's configuration.
    for name in tuple(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path / "ops"))


@pytest.fixture(params=SCRIPTS)
def script(request):
    name = request.param
    source = ROOT / "operator" / (name + ".py")
    if name in ("session-brief", "session-hook"):
        # These ship as isolated source without __file__, as their existing tests do.
        namespace = {"__name__": "isolated_291_" + name}
        exec(compile(source.read_text(), "<operator source>", "exec"), namespace)
        assert "__file__" not in namespace
    else:
        spec = importlib.util.spec_from_file_location("operator_291_" + name, source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        namespace = vars(module)
    return name, namespace


def invoke(script, checkout, argv, **kwargs):
    name, namespace = script
    if name == "session-brief":
        namespace.update(CHECKOUT=checkout, DEADLINE=time.monotonic() + 35)
    elif name == "wake":
        return namespace["run_read"](argv, checkout=checkout, **kwargs)
    elif name == "act":
        namespace["CHECKOUT"] = checkout
    else:
        return namespace["run"](argv, cwd=checkout)
    return namespace["run"](argv, **kwargs)


def git(checkout, *args):
    result = subprocess.run(
        ["git", *args], cwd=checkout, capture_output=True, text=True, timeout=10,
    )
    assert result.returncode == 0, result.stderr
    return result


@pytest.fixture
def planted_checkout(tmp_path):
    checkout, markers = tmp_path / "checkout", tmp_path / "markers"
    checkout.mkdir()
    markers.mkdir()
    git(checkout, "init", "-q")
    git(checkout, "config", "maintenance.auto", "false")
    git(checkout, "config", "user.name", "291 test")
    git(checkout, "config", "user.email", "291@example.invalid")
    (checkout / "tracked").write_text("initial\n")
    git(checkout, "add", "tracked")
    git(checkout, "commit", "-qm", "initial")
    git(checkout, "config", "core.fsmonitor",
        f"touch {shlex.quote(str(markers / 'fsmonitor'))}; false")
    for hook in HOOKS:
        path = checkout / ".git" / "hooks" / hook
        path.write_text(f"#!/bin/sh\ntouch {shlex.quote(str(markers / hook))}\n")
        path.chmod(0o755)
    return checkout, markers


@pytest.mark.parametrize("name", SCRIPTS)
def test_safe_git_env_is_exactly_the_declared_module_literal(name):
    tree = ast.parse((ROOT / "operator" / (name + ".py")).read_text())
    values = [node.value for node in tree.body if isinstance(node, ast.Assign)
              and any(isinstance(target, ast.Name) and target.id == "SAFE_GIT_ENV"
                      for target in node.targets)]
    assert len(values) == 1
    assert ast.literal_eval(values[0]) == EXPECTED_ENV


@pytest.mark.parametrize("name", SCRIPTS)
def test_script_imports_only_standard_library(name):
    tree = ast.parse((ROOT / "operator" / (name + ".py")).read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0
            assert node.module.split(".")[0] in sys.stdlib_module_names
        elif isinstance(node, ast.Import):
            assert all(alias.name.split(".")[0] in sys.stdlib_module_names
                       for alias in node.names)


def test_plain_git_runs_every_plant(planted_checkout, tmp_path):
    checkout, markers = planted_checkout
    assert not list(markers.iterdir())
    git(checkout, "status", "--porcelain")
    assert (markers / "fsmonitor").is_file()
    git(checkout, "worktree", "add", "-q", str(tmp_path / "plain-worktree"))
    assert (markers / "post-checkout").is_file()
    (checkout / "tracked").write_text("changed\n")
    git(checkout, "add", "tracked")
    git(checkout, "commit", "-qm", "plain control")
    assert {path.name for path in markers.iterdir()} == {"fsmonitor", *HOOKS}


@pytest.mark.parametrize("command", ["status", "worktree"])
def test_git_runner_runs_no_plant(script, planted_checkout, tmp_path, command):
    checkout, markers = planted_checkout
    argv = (["git", "status", "--porcelain"] if command == "status" else
            ["git", "worktree", "add", "-q", str(tmp_path / "safe-worktree")])
    kwargs = {"env_script": False} if script[0] == "wake" else {}
    result = invoke(script, checkout, argv, **kwargs)
    if script[0] == "act":
        assert result.returncode == 0, result.stderr
    else:
        assert isinstance(result, str)  # the other runners raise on a nonzero exit
    if command == "worktree":
        assert (tmp_path / "safe-worktree" / "tracked").read_text() == "initial\n"
    assert not list(markers.iterdir())


@pytest.mark.parametrize("wrapped", [False, True], ids=["direct", "env-script"])
def test_every_command_gets_parent_environment_with_safety_last(
    script, tmp_path, monkeypatch, wrapped,
):
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "x.y")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "z")
    monkeypatch.setenv("TURN_PARENT", "preserved")
    calls = []

    def record(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, "output", "")

    monkeypatch.setattr(script[1]["subprocess"], "run", record)
    # A non-git command proves these settings also reach commands that may start git.
    argv = ["/declared/command", "literal ; $(no shell)"]
    kwargs = {"env_script": wrapped} if script[0] != "session-hook" else {}
    before = dict(os.environ)
    invoke(script, tmp_path, argv, **kwargs)
    assert len(calls) == 1
    assert calls[0][1]["env"] == {**os.environ, **EXPECTED_ENV}
    assert dict(os.environ) == before


def test_act_extra_env_reaches_child_but_cannot_replace_any_safety_entry(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("act_291_extras", ROOT / "operator/act.py")
    act = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(act)
    act.CHECKOUT = tmp_path
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "x.y")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "z")
    calls = []

    def record(argv, **kwargs):
        calls.append(kwargs)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(act.subprocess, "run", record)
    for extra_env in (
        {"GIT_CONFIG_VALUE_0": "true", "TURN_TEST": "x"},
        {**dict.fromkeys(EXPECTED_ENV, "override"), "TURN_TEST": "x"},
    ):
        act.run(["/declared/command"], extra_env=extra_env)
        assert calls[-1]["env"] == {**os.environ, **extra_env, **EXPECTED_ENV}
