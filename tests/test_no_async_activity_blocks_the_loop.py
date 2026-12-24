"""An activity never holds the worker's event loop while something else runs.

Every activity of a worker shares one loop with the heartbeats of the agents that
are working. A git, forge or CLI call made on it stops them all: on 2026-08-26 one
stalled `git fetch` held the loop for five minutes, and Temporal killed an agent
that was working correctly, because its heartbeat may be late by two.

The first test reads the source of every registered activity, so one written later
is held to it without being listed anywhere. It follows plain function calls and
finds what reaches a subprocess; it cannot follow a method of an object, or judge
a slow read of a file. The others drive the activities that do those.
"""

from __future__ import annotations

import ast
import asyncio
import functools
import importlib
import inspect
import subprocess
import textwrap
import time
from pathlib import Path
from types import FunctionType, ModuleType
from typing import Any, Callable, Iterator

import pytest
from temporalio.testing import ActivityEnvironment

from factory.activities import (
    attestation_activities as attestation,
    observability_activities as observability,
    roadmap_activities as roadmap,
    verify_activities as verify,
)
from factory.locking import exclusive_lock
from factory.observability.bundle import BundleInput
from factory.verify import toolchain
from factory.worker import ACTIVITIES
from factory.workgraph.adapter import CodexAdapter
from factory.workgraph.models import AttemptContext

#: What stops the thread that calls it until something outside answers.
BLOCKING: tuple[object, ...] = (
    subprocess.run,
    subprocess.call,
    subprocess.check_call,
    subprocess.check_output,
    subprocess.Popen,
    time.sleep,
)


def _own_nodes(function: ast.AST) -> Iterator[ast.AST]:
    """The nodes a function runs itself: not the body of one it only defines."""
    pending = list(ast.iter_child_nodes(function))
    while pending:
        node = pending.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            pending.extend(ast.iter_child_nodes(node))


def _imported_inside(function: ast.AST) -> dict[str, Any]:
    """The names a function imports for itself, resolved."""
    found: dict[str, Any] = {}
    for node in _own_nodes(function):
        if isinstance(node, ast.ImportFrom) and node.module and not node.level:
            module = importlib.import_module(node.module)
            for alias in node.names:
                found[alias.asname or alias.name] = getattr(module, alias.name, None)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                module = importlib.import_module(alias.name)
                name = alias.asname or alias.name.partition(".")[0]
                found[name] = module if alias.asname else importlib.import_module(name)
    return found


def _resolve(expression: ast.expr, names: dict[str, Any]) -> Any:
    """What `name` or `module.name` refers to, or None for anything else."""
    if isinstance(expression, ast.Name):
        return names.get(expression.id)
    if isinstance(expression, ast.Attribute):
        owner = _resolve(expression.value, names)
        if isinstance(owner, ModuleType):
            return getattr(owner, expression.attr, None)
    return None


@functools.cache
def _blocking_route(function: FunctionType) -> tuple[str, ...]:
    """The calls that lead from `function` to one that blocks, or empty."""
    return _route(function, frozenset())


def _route(function: FunctionType, seen: frozenset[FunctionType]) -> tuple[str, ...]:
    # A decorated function's names are looked up where it was written, not where
    # its wrapper was: `getsource` gives the first, `__globals__` the second.
    function = inspect.unwrap(function)
    try:
        source = textwrap.dedent(inspect.getsource(function))
        tree = ast.parse(source).body[0]
    except (OSError, TypeError, SyntaxError, IndexError):
        return ()
    names = {**function.__globals__, **_imported_inside(tree)}
    for node in _own_nodes(tree):
        if not isinstance(node, ast.Call):
            continue
        called = _resolve(node.func, names)
        if any(called is one for one in BLOCKING):
            return (function.__name__, ast.unparse(node.func))
        called = inspect.unwrap(called)
        if (
            isinstance(called, FunctionType)
            and called not in seen
            and called.__module__.partition(".")[0] in ("factory", "tests")
        ):
            route = _route(called, seen | {function})
            if route:
                return (function.__name__, *route)
    return ()


@pytest.mark.parametrize("registered", ACTIVITIES, ids=lambda one: one.__name__)
def test_no_activity_waits_for_a_subprocess_on_the_loop(
    registered: Callable[..., Any],
) -> None:
    """Read from the source, so an activity written later is held to it too."""
    route = _blocking_route(registered)  # type: ignore[arg-type]

    assert not route, f"runs on the worker's event loop: {' -> '.join(route)}"


def _fetches() -> None:
    subprocess.run(["true"], check=True)


async def _on_the_loop() -> None:
    _fetches()


async def _on_a_thread() -> None:
    await asyncio.to_thread(_fetches)


async def _through_a_decorated_helper() -> None:
    with exclusive_lock("/srv/state"):
        pass


def test_the_reading_can_tell_a_call_from_a_reference() -> None:
    """Without this, a reader that found nothing anywhere would pass for ever."""
    assert _blocking_route(_on_the_loop) == ("_on_the_loop", "_fetches", "subprocess.run")
    assert _blocking_route(_on_a_thread) == ()
    assert _blocking_route(roadmap._refresh_to_default)
    # A decorator does not hide what it wraps.
    assert _blocking_route(_through_a_decorated_helper) == (
        "_through_a_decorated_helper", "exclusive_lock", "time.sleep",
    )


#: How long a helper waits for a loop that is stuck inside it. Only a failing run
#: ever spends it.
GIVE_UP_S = 5


class _LoopAnswered(Exception):
    """The helper ran while the loop was free, which is all these tests ask."""


#: Each activity, a helper it calls that can take long, and its input.
SLOW_HELPERS: dict[str, tuple[Callable[..., Any], ModuleType, str, Any]] = {
    "clone": (
        roadmap.clone_target, roadmap, "_clone_runner",
        roadmap.CloneInput(target_repo="/srv/target", spec_dir="001-x"),
    ),
    "preflight-prompts": (
        roadmap.preflight_spec, roadmap, "prompt_assembly_preflight",
        roadmap.PreflightInput(graph=None, proxy_url="", spec_dir="001-x"),  # type: ignore[arg-type]
    ),
    "loop-config": (
        roadmap.read_loop_config, roadmap, "load_loop_config",
        roadmap.ReadLoopConfigInput(target_repo="/srv/target"),
    ),
    "attempt-evidence": (
        verify.capture_attempt_evidence, verify, "capture_git_evidence",
        verify.CaptureAttemptEvidenceInput(
            evidence_id="e", epic_id="001-x", node_id="us1", attempt=1, dispatch="d",
            worktree_path="/srv/worktree", base_ref="a", attempted_ref="b",
            verified_ref="c", gate_results=[],
        ),
    ),
    "packet-evidence": (
        attestation.collect_packet_evidence, attestation, "_record",
        attestation.CollectPacketEvidenceInput("p", "e", "acme/app", "001-x", "us1", 1, "PASSED"),
    ),
    "attempt-packet": (
        attestation.finalize_attempt_packet, attestation, "connect_readonly",
        attestation.FinalizeAttemptPacketInput("p", "e", "acme/app", "001-x", "us1", 1, "PASSED"),
    ),
    "epic-packet": (
        attestation.finalize_epic_packet, attestation, "_record",
        attestation.FinalizeEpicPacketInput("p", "acme/app", "001-x", "COMPLETED"),
    ),
    "observability-bundle": (
        observability.finalize_observability_bundle, observability, "_enrich_nodes",
        observability.FinalizeObservabilityInput(
            BundleInput("001-x", "run", "acme/app", "COMPLETED", "2026-12-24", "2026-12-24")
        ),
    ),
}


def _waits_for_this_loop() -> Callable[..., Any]:
    """A stand-in for a slow helper: it goes on once the loop has run something."""
    loop = asyncio.get_running_loop()

    def helper(*_args: Any, **_kwargs: Any) -> Any:
        asyncio.run_coroutine_threadsafe(asyncio.sleep(0), loop).result(GIVE_UP_S)
        raise _LoopAnswered

    return helper


@pytest.mark.parametrize("name", SLOW_HELPERS)
async def test_the_loop_runs_while_a_slow_helper_does(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    activity, module, helper, request = SLOW_HELPERS[name]
    # Other modules' fixtures delete this seam as they leave.
    monkeypatch.setattr(roadmap, "_read_loop_config_runner", None, raising=False)
    monkeypatch.setattr(module, helper, _waits_for_this_loop())

    with pytest.raises(_LoopAnswered):
        await ActivityEnvironment().run(activity, request)


async def test_the_loop_runs_while_a_declared_codex_reports_its_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every sandboxed attempt of a declared Codex asks it, for up to 30 seconds.

    The adapter asks through a method, which the reading above cannot follow. The
    sandbox itself is never started: the attempt ends at the question.
    """
    installed = tmp_path / "codex" / "bin"
    installed.mkdir(parents=True)
    for tool in ("codex", "uv", "node", "git"):
        (installed / tool).write_text("#!/bin/sh\n", encoding="utf-8")
        (installed / tool).chmod(0o755)
    monkeypatch.setenv("PATH", str(installed))
    monkeypatch.setenv(toolchain.CODEX_EXECUTABLE_ENV, str(installed / "codex"))
    monkeypatch.setenv(toolchain.CODEX_INSTALL_ROOT_ENV, str(installed.parent))
    monkeypatch.setenv(toolchain.CODEX_DECLARED_VERSION_ENV, "0.0.0")
    monkeypatch.setattr(toolchain, "_observe_codex_version", _waits_for_this_loop())
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    (worktree / "ergane.yaml").write_text(
        "version: 2\nruntime: bwrap\ngates:\n  test: make test\n", encoding="utf-8"
    )

    with pytest.raises(_LoopAnswered):
        await CodexAdapter().run_attempt(
            AttemptContext(
                epic_id="001-x", node_id="us1", attempt=1, prompt="Build it.",
                worktree_path=str(worktree), home_path=str(tmp_path / "home"),
                proxy_url="http://gateway.test", virtual_key="sk-test",
                model_alias="any-alias", session_id="9b1f5d4e-3a2c-4f80-9c1a-7e6d5b4a3c99",
                timeout_s=60, agent="codex", route="gateway",
            ),
            factory_root=tmp_path / "runtime",
        )
