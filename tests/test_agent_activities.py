"""The activity surface of dispatch: resolve, prepare, run, salvage, remove.

`factory/workgraph/` is a library — a validator, a git wrapper, an adapter; this
module is where those become things a workflow can call, which means it owns
exactly what the library deliberately does not: reading the world at a known
moment, and turning a library exception into an error the interpreter can branch
on without reading prose. These tests are about that seam, so they run the real
activities in `ActivityEnvironment` against a real git repository and a real
child process, and assert what an activity leaves behind.

Five properties are what this file defends:

- **The registry is read once, per epic, and snapshotted onto the nodes**
  (data-model.md § ResolvedNode). `resolve_graph` is the only place
  `personas.yaml` is consulted, so an operator editing it mid-epic changes the
  *next* epic — the same discipline 002 applies to criteria. Every expectation
  below is computed from the shipped registry rather than written as a literal:
  the timeouts in that file are the operator's dial (FR-010), and a test that
  hardcoded 14400 would turn tuning it into a broken suite.

- **A graph that must not dispatch fails here, before anything is issued**
  (FR-002). An unknown persona, a persona resolving no timeout, a dangling
  dependency — all of them are `GRAPH_INVALID` and all of them are
  non-retryable, because re-running the same graph against the same registry
  reproduces the failure exactly. The message names the node, which is the
  whole diagnosis when an operator is holding a ten-node epic.

- **A dispatch with no standards to obey is a config error, not an attempt**
  (research R11). `prepare_worktree` is the one activity holding the worktree
  before the agent does, so it is where a declared-but-absent standards
  document is caught — before a key is issued, before a prompt tells an agent to
  read a file that is not there.

- **A killed attempt still ends with evidence and a classification** (FR-007,
  constitution VI). Cancellation is the workflow's kill path: the agent's
  process group dies, `stdout.log` and whatever transcript existed are archived,
  and the KILLED classification travels back *with* the cancellation rather than
  being inferred by the caller. Temporal still records the activity as
  cancelled, which is what makes the kill visible in the epic's history.

- **Terminal paths are re-runnable.** Temporal runs an activity at least once,
  so `prepare_worktree`, `salvage_worktree` and `remove_worktree` are each
  exercised twice in a row: the second run must be a no-op that returns the
  first run's answer, never a second salvage marker on the branch or an error
  over a worktree that is already gone.

Three deliberate choices in the setup:

- **The agent is the stub, shimmed onto `PATH` as `claude`.** Nothing configures
  the binary in production (R6), so the tests do not configure it either — they
  put `tests/stub_agent.py` where `claude` would be found. The shim is autouse
  precisely so a worker host with a real `claude` installed cannot have this
  suite launch it.

- **The worktree the agent runs in is a plain directory.** The adapter's
  contract is "cwd is the path you were handed"; the git half belongs to
  `prepare_worktree`, which has its own repository fixture here.

- **Credentials are planted in the worker environment for every test.** The
  allowlist's promise is that no launch anywhere carries them (US2-S1), and a
  fixture that only appeared in the leak test would leave every other path
  unwatched.

Written before `factory/activities/agent_activities.py` exists (T014 precedes
T015): until the module lands, every test here fails at import.
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import json
import os
import sqlite3
import time
import uuid
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable

import factory
import pytest
import yaml
from temporalio import activity
from temporalio.exceptions import ApplicationError, CancelledError
from temporalio.testing import ActivityEnvironment

from factory.activities import agent_activities
from factory.activities.agent_activities import (
    AGENT_LAUNCH_FAILED,
    ERGANE_ROOT_ENV,
    FACTORY_ROOT_ENV,
    GRAPH_INVALID,
    PROMPT_SOURCE_MISSING,
    STANDARDS_MISSING,
    WORKTREE_FAILED,
    LoadPromptSourcesInput,
    PrepareWorktreeInput,
    ReadWorktreeDiffInput,
    RemoveWorktreeInput,
    ResolvePersonaInput,
    SalvageWorktreeInput,
    _resolve_node,
    derive_session_id,
    load_prompt_sources,
    prepare_worktree,
    read_worktree_diff,
    remove_worktree,
    resolve_graph,
    resolve_persona,
    run_agent_attempt,
    salvage_worktree,
)
from factory.activities.notify_activities import ferry_send_question
from factory.activities.verify_activities import (
    ERGANE_VERIFICATION_DB_PATH_ENV,
    VERIFICATION_DB_PATH_ENV,
)
from factory.config import Persona, WriteScope, load_personas
from factory.usage.models import Termination
from factory.workgraph.adapter import (
    SESSION_ID_REFUSAL_MARKER,
    STDOUT_LOG_NAME,
    home_path,
    pid_file,
    transcript_dir,
)
from factory.workgraph.models import (
    AdapterResult,
    AttemptContext,
    ResolvedNode,
    ResolvedPersona,
    WorkGraph,
    WorkNode,
)
from factory.workgraph.worktree import (
    DEFAULT_FACTORY_ROOT,
    DEFAULT_RUNTIME_ROOT,
    PreparedWorktree,
    branch_name,
)
from tests.stub_agent import TRANSCRIPT_START, install_as, last_invocation, session_transcript_path, write_control
from tests.target_repo import git, ref_exists

EPIC = "003-merge-queue"
NODE = "us1"
FEATURE = "003-merge-queue"
BRANCH = branch_name(EPIC, NODE)

#: Not 1: the attempt number names the archive directory, and an off-by-one that
#: always wrote `attempt-1` would pass every test that ran a single attempt.
ATTEMPT = 2

#: Generated by the workflow with `workflow.uuid4()` (R6); the adapter passes it
#: through and finds the session transcript by it.
SESSION_ID = "0f2c9a71-5d48-4c3b-8a6e-2b7c1d0e9f43"

#: A LiteLLM alias as `personas.yaml` writes them — travels from the registry to
#: argv untouched; no code here names a model (constitution VII).
MODEL_ALIAS = "anthropic/CHANGEME"

PROXY_URL = "http://litellm.test:4000"
VIRTUAL_KEY = "sk-virtual-003-merge-queue-us1-2"

#: Planted in the worker environment by `worker_host`, and absent from every
#: child this file launches. Distinctive strings so a leak is greppable.
MASTER_KEY = "sk-master-must-never-reach-an-agent"
BOT_TOKEN = "1234567:telegram-bot-token-must-never-reach-an-agent"

PROMPT = "You are the implementer persona.\n\n## Scope\n\nImplement US1.\n"

#: The context's own bound. Long enough that no test races its deadline; the
#: production value is the persona registry's (FR-010).
TIMEOUT_S = 60

#: A per-story override, deliberately unlike anything an operator would set in
#: the registry, so "the override won" is not a coincidence.
OVERRIDE_TIMEOUT_S = 917

#: `resolve_graph` reads the registry and nothing else — no filesystem, no git —
#: so the graph's target repo is a path that does not exist on this host.
UNTOUCHED_TARGET_REPO = "/srv/factory/targets/ergane"

#: A document the fixture repo really commits, and one it does not: the two
#: halves of R11's existence check.
PRESENT_STANDARDS = "docs/notes.md"
ABSENT_STANDARDS = "docs/STANDARDS.md"

#: A tracked file in the fixture repo, and an untracked one — the normal shape
#: of agent output, which salvage must pick up.
TRACKED_FILE = "src/calc.py"
NEW_FILE = "src/added_by_agent.py"

#: Ceiling for "the activity is not wedged" assertions.
PATIENCE_S = 20.0

#: The epic's authored text, as `load_prompt_sources` finds it under
#: `<specs_root>/<feature>/`. Deliberately awkward — trailing whitespace, a
#: fenced block, no final newline on one of them — because "verbatim" is the
#: whole contract and a reader that stripped or normalised would pass against
#: tidy fixtures.
SOURCE_TEXTS = {
    "spec.md": "# Spec\n\n## User Story 1 - Do the thing (Priority: P1)\n\nBody.  \n",
    "plan.md": "# Plan\n\n```yaml\nruntime: python\n```\n",
    "tasks.md": "# Tasks\n\n## Phase 3: User Story 1\n\n- [ ] T001 Do it",
}


# --- setup -------------------------------------------------------------------


@pytest.fixture
def env() -> ActivityEnvironment:
    return ActivityEnvironment()


@pytest.fixture
def factory_root(tmp_path: Path) -> Path:
    """The worker host's state directory: worktrees, transcripts, pid files."""
    return tmp_path / ".ergane"


@pytest.fixture(autouse=True)
def worker_host(
    tmp_path: Path, factory_root: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """A worker host: a scratch factory root, a fake home, and credentials.

    Autouse, because each half protects something a per-test fixture would leave
    exposed. The fake `HOME` is the *worker's* home — a recognizable operator
    path the child must not receive. The stub's control file and session
    transcript are written under the *factory's* per-node home (the attempt
    context's `home_path`). The credentials are planted everywhere so no launch
    in this file can quietly carry them.
    """
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    for name in (
        "GIT_AUTHOR_NAME",
        "GIT_AUTHOR_EMAIL",
        "GIT_COMMITTER_NAME",
        "GIT_COMMITTER_EMAIL",
    ):
        monkeypatch.delenv(name, raising=False)

    monkeypatch.setenv(ERGANE_ROOT_ENV, str(factory_root))
    monkeypatch.delenv(FACTORY_ROOT_ENV, raising=False)
    monkeypatch.setenv("LITELLM_MASTER_KEY", MASTER_KEY)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    monkeypatch.setenv("TERM", "dumb")
    # Not a credential, and still not the agent's business: the allowlist is
    # closed, so an ordinary variable is dropped exactly like a secret.
    monkeypatch.setenv("EDITOR", "vim")
    return home


@pytest.fixture(autouse=True)
def agent_on_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """`tests/stub_agent.py` where `claude` would be found (R6).

    Nothing configures the agent binary in production — the persona registry's
    `agent` field selects a *class*, and that class runs `claude` off the
    passed-through `PATH` — so the tests do not configure it either. Autouse so
    a worker host with a real `claude` installed cannot have this suite launch
    it against a real proxy.
    """
    bin_dir = tmp_path / "bin"
    install_as(bin_dir, "claude")
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return bin_dir


@pytest.fixture
def repo(target_repo: Callable[..., Path]) -> Path:
    """A real target repo with one commit on `main` (tests/target_repo.py)."""
    return target_repo("passing")


@pytest.fixture
def worktree(tmp_path: Path) -> Path:
    """Where the agent runs: a directory, not a repository — see the docstring."""
    path = tmp_path / "agent-worktree"
    path.mkdir()
    return path


@pytest.fixture
def context(
    worktree: Path, factory_root: Path, repo: Path
) -> Callable[..., AttemptContext]:
    """Build the attempt's context; `context(attempt=3)` overrides one field."""

    def build(**overrides: Any) -> AttemptContext:
        fields: dict[str, Any] = {
            "epic_id": EPIC,
            "node_id": NODE,
            "attempt": ATTEMPT,
            "prompt": PROMPT,
            "worktree_path": str(worktree),
            "home_path": str(home_path(factory_root, EPIC, NODE)),
            "proxy_url": PROXY_URL,
            "virtual_key": VIRTUAL_KEY,
            "model_alias": MODEL_ALIAS,
            "session_id": SESSION_ID,
            "timeout_s": TIMEOUT_S,
            "target_repo": str(repo),
            # 154-US3: the persona's agent, as the workflow freezes it onto the
            # context at dispatch. The dispatch seam reads this field — an
            # attempt without one refuses at the seam (constitution IX) rather
            # than falling back to an adapter nobody chose.
            "agent": "claude-code",
        }
        return AttemptContext(**(fields | overrides))

    return build


def _write_registry(tmp_path: Path, personas: dict[str, object]) -> Path:
    path = tmp_path / "personas.yaml"
    path.write_text(yaml.safe_dump(personas), encoding="utf-8")
    return path




#: The shipped registry text with the implementer ``context_window`` set to
#: 262144 (kimi's card window). Built from the real file so scenario 2 proves
#: the *shipped* file plus the dial stays green.
_SHIPPED_REGISTRY_TEXT = Path("personas.yaml").read_text(encoding="utf-8")
_WINDOW_SETTER = "context_window: 262144\n"


def load_personas_text_with_window() -> str:
    """Return shipped ``personas.yaml`` text plus the implementer window dial.

    Inserts ``context_window: 262144`` immediately after the implementer's
    ``timeout: 14400`` line, before the parking comment block, so YAML still
    maps it under ``implementer``.
    """
    lines = _SHIPPED_REGISTRY_TEXT.splitlines(keepends=True)
    result: list[str] = []
    in_implementer = False
    inserted = False
    for line in lines:
        if line.startswith("architect:") or line.startswith("verifier:"):
            in_implementer = False
        if line.startswith("implementer:"):
            in_implementer = True
        result.append(line)
        if (
            in_implementer
            and not inserted
            and line.strip() == "timeout: 14400"
        ):
            result.append("  " + _WINDOW_SETTER)
            inserted = True
    assert inserted, "implementer timeout line not found; registry shape changed"
    return "".join(result)


# --- helpers -----------------------------------------------------------------


def work_node(**overrides: Any) -> WorkNode:
    """One compiled story node; override only what a test is about."""
    fields: dict[str, Any] = {
        "id": NODE,
        "story_key": "US1",
        "persona": "implementer",
        "spec_ref": f"{FEATURE}:US1",
        "requirement_keys": ["US1", "FR-001"],
        "depends_on": [],
    }
    return WorkNode(**(fields | overrides))


def work_graph(*nodes: WorkNode, **overrides: Any) -> WorkGraph:
    """A graph of the given nodes, in declaration order (R10)."""
    fields: dict[str, Any] = {
        "epic_id": EPIC,
        "feature": FEATURE,
        "specs_root": "specs",
        "target_repo": UNTOUCHED_TARGET_REPO,
        "nodes": list(nodes) or [work_node()],
    }
    return WorkGraph(**(fields | overrides))


async def prepare(
    env: ActivityEnvironment, repo: Path, **overrides: Any
) -> PreparedWorktree:
    """Prepare the standard node's worktree against `repo`."""
    fields: dict[str, Any] = {
        "epic_id": EPIC,
        "node_id": NODE,
        "target_repo": str(repo),
        "standards": None,
    }
    return await env.run(prepare_worktree, PrepareWorktreeInput(**(fields | overrides)))


async def wait_until(
    predicate: Callable[[], bool], *, what: str, timeout_s: float = PATIENCE_S
) -> None:
    """Poll `predicate` until it holds, or fail naming what never happened."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"timed out after {timeout_s}s waiting for {what}")


def transcript_has_started(factory_root: Path, worktree: Path) -> bool:
    """Whether a launched stub has put its first transcript record on disk, whole.

    That is the last thing the stub writes before it sleeps: by then its own
    record of the launch is complete and its scripted output has been printed.
    """
    path = session_transcript_path(home_path(factory_root, EPIC, NODE), worktree, SESSION_ID)
    return path.is_file() and path.read_bytes().endswith(b"\n")


def pid_alive(pid: int) -> bool:
    """Whether signal 0 still finds `pid` (a zombie counts — it exists)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def archive_dir(factory_root: Path, attempt: int = ATTEMPT) -> Path:
    return transcript_dir(factory_root, EPIC, NODE, attempt)


def stdout_log(factory_root: Path, attempt: int = ATTEMPT) -> str:
    return (archive_dir(factory_root, attempt) / STDOUT_LOG_NAME).read_text(
        encoding="utf-8"
    )


def archived_transcript_events(factory_root: Path, attempt: int = ATTEMPT) -> list[str]:
    """The `event` field of each record in the archived session transcript.

    `["start"]` alone is a run killed between the two writes — the partial
    evidence FR-007 exists to keep.
    """
    path = archive_dir(factory_root, attempt) / f"{SESSION_ID}.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line)["event"] for line in lines if line.strip()]


def head(path: Path, ref: str = "HEAD") -> str:
    return git(path, "rev-parse", ref).strip()


def subject(path: Path, ref: str = "HEAD") -> str:
    return git(path, "log", "-1", "--format=%s", ref).strip()


def commit_count(path: Path, ref: str = "HEAD") -> int:
    return int(git(path, "rev-list", "--count", ref).strip())


def dirty(worktree: Path) -> None:
    """Leave the shape of an agent's work: one edit, one new file."""
    (worktree / TRACKED_FILE).write_text("# edited by the agent\n", encoding="utf-8")
    (worktree / NEW_FILE).write_text("VALUE = 1\n", encoding="utf-8")


# --- registration -------------------------------------------------------------


def test_the_activities_are_registered_under_their_contract_names() -> None:
    """A worker can only register decorated callables, and the names are what
    contracts/adapter.md tells the workflow side to call — a rename here is a
    workflow that dispatches into nothing."""
    for fn, name in (
        (resolve_graph, "resolve_graph"),
        (resolve_persona, "resolve_persona"),
        (prepare_worktree, "prepare_worktree"),
        (run_agent_attempt, "run_agent_attempt"),
        (read_worktree_diff, "read_worktree_diff"),
        (salvage_worktree, "salvage_worktree"),
        (remove_worktree, "remove_worktree"),
    ):
        definition = activity._Definition.from_callable(fn)
        assert definition is not None, f"{name} must carry @activity.defn"
        assert definition.name == name


# --- resolve_graph (the registry snapshot) ------------------------------------


async def test_resolve_graph_snapshots_the_registry_onto_every_node(
    env: ActivityEnvironment,
) -> None:
    """Model alias, models list, write scope and timeout, per node, in order.

    Expectations come from the shipped registry rather than from literals: those
    values are the operator's to edit (FR-010, constitution VII), and what this
    asserts is that the activity *reads* them — not that they hold particular
    numbers today.
    """
    registry = load_personas()
    nodes = (work_node(id="us1"), work_node(id="us2", persona="architect"))

    resolved = await env.run(resolve_graph, work_graph(*nodes))

    assert [item.node.id for item in resolved] == ["us1", "us2"]
    assert all(isinstance(item, ResolvedNode) for item in resolved)
    # The node travels through untouched: what was validated is what dispatches.
    assert [item.node for item in resolved] == list(nodes)

    for item, node in zip(resolved, nodes):
        persona = registry[node.persona]
        assert item.model_alias == persona.model
        # The issued key's constraint list (001): primary first, fallback after,
        # and nothing invented for a persona that declares none.
        assert item.models == [
            alias for alias in (persona.model, persona.fallback) if alias
        ]
        assert item.write_scope == persona.write_scope.value
        assert item.timeout_s == persona.timeout_s
        assert item.context_window == persona.context_window


async def test_a_per_story_timeout_override_wins_over_the_registry(
    env: ActivityEnvironment,
) -> None:
    """R8: the `## Work Graph` override is the per-story dial, the registry the
    default — a node that declares one is bounded by it and by nothing else."""
    registry_default = load_personas()["implementer"].timeout_s
    assert OVERRIDE_TIMEOUT_S != registry_default

    resolved = await env.run(
        resolve_graph, work_graph(work_node(timeout_override_s=OVERRIDE_TIMEOUT_S))
    )

    assert resolved[0].timeout_s == OVERRIDE_TIMEOUT_S


async def test_context_window_is_resolved_onto_the_node_from_any_registry(
    env: ActivityEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FR-009/FR-010/US1: the per-persona context window rides onto the node,
    and a declaration is carried verbatim. The suite must stay green when the
    operator sets the dial on any persona.

    Scenario 2: a copy of the shipped registry with the implementer window set
    still resolves the declared value; the assertions never demand a literal in
    the shipped file.
    """
    registry_path = tmp_path / "personas-with-window.yaml"
    registry_path.write_text(load_personas_text_with_window(), encoding="utf-8")

    # `resolve_graph` reads the shipped registry internally; point its loader at
    # the fixture copy for this test only, without changing the production API.
    monkeypatch.setattr(factory.config, "DEFAULT_REGISTRY_PATH", registry_path)
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(registry_path))

    registry = load_personas()
    nodes = (
        work_node(id="us1", persona="implementer"),
        work_node(id="us2", persona="architect"),
    )

    resolved = await env.run(resolve_graph, work_graph(*nodes))

    for item, node in zip(resolved, nodes):
        persona = registry[node.persona]
        assert item.context_window == persona.context_window


async def test_context_window_is_none_when_omitted(
    env: ActivityEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US1-S3: a fixture registry whose personas omit ``context_window`` resolves
    every node with ``None``. Proven without the shipped file, so setting the dial
    there cannot break this invariant.

    Two personas show the result is per-persona, not a global default.
    """
    registry_path = _write_registry(
        tmp_path,
        {
            "implementer": {
                "agent": "claude-code",
                "model": "anthropic/CHANGEME",
                "fallback": None,
                "skills": [],
                "write_scope": "worktree",
                "needs_worktree": True,
                "timeout": 14400,
                # context_window deliberately omitted
            },
            "architect": {
                "agent": "claude-code",
                "model": "anthropic/CHANGEME",
                "fallback": None,
                "skills": [],
                "write_scope": "docs",
                "needs_worktree": True,
                "timeout": 7200,
                # context_window deliberately omitted
            },
        },
    )

    monkeypatch.setattr(factory.config, "DEFAULT_REGISTRY_PATH", registry_path)
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(registry_path))

    registry = load_personas()
    nodes = (
        work_node(id="us1", persona="implementer"),
        work_node(id="us2", persona="architect"),
    )

    resolved = await env.run(resolve_graph, work_graph(*nodes))

    for item, node in zip(resolved, nodes):
        assert item.context_window == registry[node.persona].context_window
        assert item.context_window is None


async def test_context_window_declared_rides_verbatim_onto_the_node(
    env: ActivityEnvironment,
) -> None:
    """US1-S4: a declared window is carried verbatim through the resolver.

    ``resolve_graph`` reads the shipped registry internally, so exercise
    ``_resolve_node`` directly with a Persona whose window is set — the
    resolution is persona-first with no node override, and no alias-to-window
    table is involved.
    """
    declared_persona = Persona(
        name="implementer",
        agent="claude-code",
        model="anthropic/CHANGEME",
        fallback=None,
        skills=(),
        write_scope=WriteScope.WORKTREE,
        needs_worktree=True,
        timeout_s=14400,
        context_window=128000,
    )
    resolved_declared = _resolve_node(work_node(id="us1", persona="implementer"), declared_persona)
    assert resolved_declared.context_window == 128000


async def test_resolve_graph_reads_the_registry_and_nothing_else(
    env: ActivityEnvironment, factory_root: Path
) -> None:
    """Read-only and idempotent (contracts/adapter.md): Temporal may run it
    twice, and both runs must agree without having touched the host."""
    first = await env.run(resolve_graph, work_graph())
    second = await env.run(resolve_graph, work_graph())

    assert first == second
    assert not factory_root.exists()
    assert not Path(UNTOUCHED_TARGET_REPO).exists()


async def test_an_unknown_persona_fails_the_graph_naming_the_node(
    env: ActivityEnvironment,
) -> None:
    """A node routed to a persona the registry does not carry can never
    dispatch: no model, no key, no timeout. It fails here, at epic start, with
    the node named — an operator holding a ten-node epic needs the offender, not
    "invalid workgraph"."""
    graph = work_graph(work_node(id="us1"), work_node(id="us2", persona="scribe"))

    with pytest.raises(ApplicationError) as raised:
        await env.run(resolve_graph, graph)

    assert raised.value.type == GRAPH_INVALID
    assert "us2" in str(raised.value)
    assert "scribe" in str(raised.value)
    # The registry is config an operator edits; re-reading it a second later
    # produces the same answer, so the retry budget must not be spent on it.
    assert raised.value.non_retryable is True


async def test_a_persona_that_resolves_no_timeout_fails_the_graph(
    env: ActivityEnvironment,
) -> None:
    """FR-010: an attempt the factory cannot bound is not dispatched.

    `verifier` is the shipped deterministic persona — it runs no agent and
    therefore declares no timeout (R8) — so routing a producing node to it is
    exactly the mistake this rule catches, before a key is issued rather than at
    the moment the adapter needs a deadline it does not have.
    """
    graph = work_graph(work_node(id="us3", persona="verifier"))

    with pytest.raises(ApplicationError) as raised:
        await env.run(resolve_graph, graph)

    assert raised.value.type == GRAPH_INVALID
    assert "us3" in str(raised.value)
    assert raised.value.non_retryable is True


async def test_a_structural_defect_is_caught_again_at_epic_start(
    env: ActivityEnvironment,
) -> None:
    """FR-002: `workgraph.json` is a compiled artifact *and* a file on disk
    between two commands, so the graph is re-validated against the registry it
    will actually dispatch from — an edit made in between is irrelevant."""
    graph = work_graph(work_node(id="us1", depends_on=["us9"]))

    with pytest.raises(ApplicationError) as raised:
        await env.run(resolve_graph, graph)

    assert raised.value.type == GRAPH_INVALID
    assert "us9" in str(raised.value)
    assert raised.value.non_retryable is True


# --- resolve_persona (the roles no node names) --------------------------------


async def test_resolve_persona_snapshots_the_entry_for_a_role_no_node_names(
    env: ActivityEnvironment,
) -> None:
    """The judge is the whole reason this exists (002's flow invariant 6).

    Every graph node carries a persona `resolve_graph` resolves; the judge
    carries none, because no node is routed to it — it scores the node another
    persona produced, on its own key, under its own alias. So its registry entry
    is read the same way and at the same moment: once, at epic start, from the
    shipped registry rather than from a literal here.
    """
    persona = load_personas()["judge"]

    resolved = await env.run(resolve_persona, ResolvePersonaInput(persona="judge"))

    assert resolved == ResolvedPersona(
        persona="judge",
        model_alias=persona.model,
        # The issued key's constraint list (001): the judge may call the judge's
        # aliases and nothing else.
        models=[alias for alias in (persona.model, persona.fallback) if alias],
        # 075-US1: the entry carries the agent beside the alias, so whatever is
        # routed by it — the judge here, a rung elsewhere — cannot end up running
        # one persona's agent under another persona's model (FR-002).
            agent=persona.agent,
            route=persona.route,
            reasoning_effort=persona.reasoning_effort,
            timeout_s=persona.timeout_s,
        )


async def test_resolve_persona_is_read_only_and_repeatable(
    env: ActivityEnvironment, factory_root: Path
) -> None:
    """Temporal may run it twice; both runs agree and neither touched the host."""
    first = await env.run(resolve_persona, ResolvePersonaInput(persona="judge"))
    second = await env.run(resolve_persona, ResolvePersonaInput(persona="judge"))

    assert first == second
    assert not factory_root.exists()


async def test_a_persona_the_registry_lacks_fails_before_the_epic_starts(
    env: ActivityEnvironment,
) -> None:
    """An epic that cannot score anything fails at its first step, named.

    Same error type and same finality as an unroutable node: the registry is a
    file, reading it again a second later gives the same answer, and discovering
    four attempts in that there is nobody to judge the work is exactly what
    resolving everything up front exists to prevent.
    """
    with pytest.raises(ApplicationError) as raised:
        await env.run(resolve_persona, ResolvePersonaInput(persona="adjudicator"))

    assert raised.value.type == GRAPH_INVALID
    assert "adjudicator" in str(raised.value)
    assert raised.value.non_retryable is True


async def test_a_persona_that_names_no_model_cannot_be_dispatched_to(
    env: ActivityEnvironment,
) -> None:
    """`verifier` runs no agent and names no model (R8), so nothing can call it —
    the same rule that refuses a producing node routed there (constitution VII)."""
    with pytest.raises(ApplicationError) as raised:
        await env.run(resolve_persona, ResolvePersonaInput(persona="verifier"))

    assert raised.value.type == GRAPH_INVALID
    assert "verifier" in str(raised.value)
    assert raised.value.non_retryable is True


# --- prepare_worktree (FR-013, R11) -------------------------------------------


async def test_prepare_worktree_creates_the_nodes_one_worktree(
    env: ActivityEnvironment, repo: Path, factory_root: Path
) -> None:
    """`.factory/worktrees/<epic>/<node>` on `factory/<epic>/<node>`, branched
    from the target repo's head at first dispatch (R5)."""
    prepared = await prepare(env, repo)

    assert isinstance(prepared, PreparedWorktree)
    assert Path(prepared.path) == factory_root / "worktrees" / EPIC / NODE
    assert prepared.branch == BRANCH
    assert prepared.base_ref == head(repo)

    worktree = Path(prepared.path)
    assert (worktree / TRACKED_FILE).is_file()
    assert git(worktree, "rev-parse", "--abbrev-ref", "HEAD").strip() == BRANCH
    # Factory state under the target clone would read as agent work in 002's
    # diff check, and salvage would commit it.
    assert not worktree.resolve().is_relative_to(repo.resolve())


async def test_prepare_worktree_is_idempotent_across_re_runs(
    env: ActivityEnvironment, repo: Path
) -> None:
    """Temporal runs an activity at least once, and every attempt of a node
    calls this again (FR-013's one worktree). The second call returns the first
    call's answer and leaves what the last attempt left — 002's retry semantics,
    and the debugger persona in particular, are written against that
    continuity."""
    first = await prepare(env, repo)
    worktree = Path(first.path)
    dirty(worktree)
    before = head(worktree)

    second = await prepare(env, repo)

    assert second == first
    assert head(worktree) == before
    assert (worktree / NEW_FILE).read_text(encoding="utf-8") == "VALUE = 1\n"


def _in_run(run_id: str) -> ActivityEnvironment:
    """An activity environment inside the workflow run a dispatch started."""
    env = ActivityEnvironment()
    env.info = replace(env.info, workflow_run_id=run_id)
    return env


def _leave_attempt(factory_root: Path, text: str, attempt: int = 1) -> None:
    """What an attempt and its landing leave under their attempt number."""
    archive = transcript_dir(factory_root, EPIC, NODE, attempt)
    archive.mkdir(parents=True, exist_ok=True)
    (archive / STDOUT_LOG_NAME).write_text(text, encoding="utf-8")
    body = factory_root / "landing" / EPIC / NODE / f"attempt-{attempt}.md"
    body.parent.mkdir(parents=True, exist_ok=True)
    body.write_text(text, encoding="utf-8")


def _left_by_attempts(factory_root: Path) -> dict[str, str]:
    """Every per-attempt file under the two trees, by path."""
    return {
        str(path.relative_to(factory_root)): path.read_text(encoding="utf-8")
        for tree in ("transcripts", "landing")
        for path in (factory_root / tree / EPIC / NODE).rglob("*")
        if path.is_file() and not path.name.startswith(".")
    }


async def test_a_new_dispatch_keeps_the_last_ones_transcripts_and_landing_bodies(
    repo: Path, factory_root: Path
) -> None:
    """Attempts are numbered from 1 again after a reset, and attempt 1's
    transcript used to be written over the killed dispatch's."""
    await prepare(_in_run("run-a"), repo)
    _leave_attempt(factory_root, "first dispatch")
    _leave_attempt(factory_root, "first dispatch, again", attempt=2)

    await prepare(_in_run("run-b"), repo)
    _leave_attempt(factory_root, "second dispatch")

    transcripts, landing = f"transcripts/{EPIC}/{NODE}", f"landing/{EPIC}/{NODE}"
    assert _left_by_attempts(factory_root) == {
        f"{transcripts}/dispatch-run-a/attempt-1/{STDOUT_LOG_NAME}": "first dispatch",
        f"{transcripts}/dispatch-run-a/attempt-2/{STDOUT_LOG_NAME}": (
            "first dispatch, again"
        ),
        f"{transcripts}/attempt-1/{STDOUT_LOG_NAME}": "second dispatch",
        f"{landing}/dispatch-run-a/attempt-1.md": "first dispatch",
        f"{landing}/dispatch-run-a/attempt-2.md": "first dispatch, again",
        f"{landing}/attempt-1.md": "second dispatch",
    }


async def test_preparing_again_within_one_dispatch_moves_nothing(
    repo: Path, factory_root: Path
) -> None:
    """The control: a retried or repeated preparation is not a new dispatch."""
    await prepare(_in_run("run-a"), repo)
    _leave_attempt(factory_root, "this dispatch")
    before = _left_by_attempts(factory_root)

    await prepare(_in_run("run-a"), repo)

    assert _left_by_attempts(factory_root) == before


async def test_attempts_of_an_unrecorded_dispatch_are_set_aside_too(
    repo: Path, factory_root: Path
) -> None:
    """What is on a host from before any of this has no record of its dispatch."""
    _leave_attempt(factory_root, "who knows")

    await prepare(_in_run("run-b"), repo)

    left = _left_by_attempts(factory_root)
    assert list(left.values()) == ["who knows", "who knows"]
    assert all("/dispatch-unknown-" in path for path in left), left


async def test_a_move_that_stopped_halfway_is_finished_without_overwriting(
    repo: Path, factory_root: Path
) -> None:
    await prepare(_in_run("run-a"), repo)
    _leave_attempt(factory_root, "left behind")
    moved = factory_root / "landing" / EPIC / NODE / "dispatch-run-a" / "attempt-1.md"
    moved.parent.mkdir()
    moved.write_text("moved before", encoding="utf-8")

    await prepare(_in_run("run-b"), repo)

    left = _left_by_attempts(factory_root)
    assert sorted(left.values()) == ["left behind", "left behind", "moved before"]
    assert all("/dispatch-run-a" in path for path in left), left


async def test_transcripts_that_cannot_be_moved_do_not_stop_a_dispatch(
    repo: Path, factory_root: Path
) -> None:
    """A story is worth more than an older attempt's log."""
    blocked = factory_root / "transcripts" / EPIC / NODE
    blocked.parent.mkdir(parents=True)
    blocked.write_text("a file where the directory belongs", encoding="utf-8")

    prepared = await prepare(_in_run("run-b"), repo)

    assert Path(prepared.path).is_dir()


async def test_a_declared_standards_document_is_verified_in_the_worktree(
    env: ActivityEnvironment, repo: Path
) -> None:
    """R11: when `factory.yaml` declares `standards`, the file the prompt will
    point the agent at has to be there — checked in the worktree the agent will
    actually see, not in the clone it was branched from."""
    prepared = await prepare(env, repo, standards=PRESENT_STANDARDS)

    assert (Path(prepared.path) / PRESENT_STANDARDS).is_file()


async def test_a_missing_standards_document_fails_the_dispatch_loudly(
    env: ActivityEnvironment, repo: Path
) -> None:
    """A declared standards file that is absent is a config error, not a hint an
    agent can work around: no attempt runs, the ladder applies as it would to
    any dispatch failure, and the message names the path and the node so the
    operator knows which of the two is wrong."""
    with pytest.raises(ApplicationError) as raised:
        await prepare(env, repo, standards=ABSENT_STANDARDS)

    assert raised.value.type == STANDARDS_MISSING
    assert ABSENT_STANDARDS in str(raised.value)
    assert NODE in str(raised.value)
    # The manifest is committed to the target repo; a re-run reads the same
    # bytes and finds the same absence. Retrying only delays the diagnosis.
    assert raised.value.non_retryable is True


async def test_a_repo_that_declares_no_standards_is_not_asked_for_one(
    env: ActivityEnvironment, repo: Path
) -> None:
    """Most target repos declare nothing (R11): absent means "nothing to obey",
    never "check for a file called None"."""
    prepared = await prepare(env, repo, standards=None)

    assert Path(prepared.path).is_dir()


# --- run_agent_attempt (the one place an agent runs) --------------------------


async def test_a_nodes_home_is_made_under_the_runtime_root_the_worker_uses(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The workflow sends `.ergane/homes/<epic>/<node>`, whatever root the worker
    was given, and that was made in the directory the worker was started in: the
    installed package's own, for a worker a wheel install supervises."""
    started_in = tmp_path / "started-in"
    started_in.mkdir()
    monkeypatch.chdir(started_in)
    home = home_path(factory_root, EPIC, NODE)
    write_control(home, stdout="done")

    result = await env.run(
        run_agent_attempt,
        context(home_path=str(home_path(DEFAULT_FACTORY_ROOT, EPIC, NODE))),
    )

    assert result.termination is Termination.COMPLETED
    assert last_invocation(worktree).env["HOME"] == str(home)
    assert list(started_in.iterdir()) == []


async def test_run_agent_attempt_returns_the_termination_and_the_archive(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    worker_host: Path,
) -> None:
    """D-018's narrow output, and the evidence beside it (FR-007).

    Nothing else crosses back: no diff, no usage, nothing the agent said. The
    archive is keyed by the same `(epic, node, attempt)` identity as the virtual
    key and the ledger row, so an attempt is attributable without a lookup.
    """
    write_control(home_path(factory_root, EPIC, NODE), stdout="I have completed the task.")

    result = await env.run(run_agent_attempt, context())

    assert result == AdapterResult(
        termination=Termination.COMPLETED,
        transcript_path=str(archive_dir(factory_root)),
    )
    assert "I have completed the task." in stdout_log(factory_root)
    assert (archive_dir(factory_root) / f"{SESSION_ID}.jsonl").is_file()
    # Production runs `claude` off the passed-through PATH; nothing configures
    # the binary, which is the only reason passing PATH through matters at all.
    assert Path(last_invocation(worktree).argv[0]).name == "claude"


async def test_no_worker_credential_reaches_the_agent_the_activity_launched(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    worktree: Path,
    worker_host: Path,
    factory_root: Path,
) -> None:
    """US2-S1 through the activity, which is what production actually calls.

    The child environment is *built*, not filtered: the master key and the bot
    token are absent because nothing put them there, as is every other variable
    the worker happens to carry. The per-attempt virtual key is the one
    credential allowed through (constitution V). `ATTEMPT_ARCHIVE` is the one
    constructed path var (008-US3): the agent's ferry files live in the archive
    directory, never the worktree, and it is built — not passed through — so it
    carries no worker path the agent did not earn.
    """
    write_control(home_path(factory_root, EPIC, NODE))

    await env.run(run_agent_attempt, context())

    child_env = last_invocation(worktree).env
    assert set(child_env) == {
        "ANTHROPIC_BASE_URL",
        "ANTHROPIC_AUTH_TOKEN",
        "PATH",
        "HOME",
        "LANG",
        "TERM",
        "ATTEMPT_ARCHIVE",
    }
    assert child_env["ANTHROPIC_AUTH_TOKEN"] == VIRTUAL_KEY
    assert child_env["ATTEMPT_ARCHIVE"] == str(archive_dir(factory_root))
    assert MASTER_KEY not in child_env.values()
    assert BOT_TOKEN not in child_env.values()


async def test_run_agent_attempt_beats_while_the_agent_works(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    worker_host: Path,
    factory_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An attempt may run for hours (FR-010), so the activity has to say it is
    alive: the beat is what makes a cancellation land within one interval
    instead of at the deadline, and a dead worker detectable in minutes (R2).
    The interval is module scope so a test can shrink it without waiting out a
    production-sized one."""
    beats: list[tuple[Any, ...]] = []
    env.on_heartbeat = lambda *args: beats.append(args)
    monkeypatch.setattr(agent_activities, "HEARTBEAT_INTERVAL_S", 0.05)
    write_control(home_path(factory_root, EPIC, NODE), sleep_s=1.0)

    result = await env.run(run_agent_attempt, context())

    assert result.termination == Termination.COMPLETED
    assert len(beats) >= 3, f"expected repeated beats over a 1s attempt, got {len(beats)}"


async def test_a_cancelled_attempt_dies_keeps_its_evidence_and_reports_killed(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    worker_host: Path,
) -> None:
    """The kill path (US3-S3), end to end through the activity.

    Cancellation is how `kill_epic` reaches a running agent, and three things
    have to be true when it lands. The agent is gone — a process left holding
    the worktree would corrupt the salvage the workflow does next. The evidence
    survives: `stdout.log` and whatever the agent had written to its session
    transcript by the moment it died, which on this path is the only account of
    what it was doing (FR-007). And the KILLED classification travels back
    *with* the cancellation, so the workflow's kill sequence records what the
    adapter observed rather than inferring it — while Temporal still sees a
    cancelled activity, which is what makes the kill visible in the history.
    """
    # The command keeps the agent busy between launching and writing its
    # transcript. An agent that is merely up has no evidence to keep yet, so the
    # cancel has to wait for the transcript and not for the launch.
    write_control(
        home_path(factory_root, EPIC, NODE),
        sleep_s=300.0,
        stdout="working on it",
        commands="sleep 0.3",
    )

    running = asyncio.create_task(env.run(run_agent_attempt, context()))
    await wait_until(
        lambda: transcript_has_started(factory_root, worktree),
        what="the agent to start its transcript",
    )
    agent = last_invocation(worktree)

    env.cancel()
    with pytest.raises(CancelledError) as raised:
        await running

    killed = [detail for detail in raised.value.details if isinstance(detail, AdapterResult)]
    assert killed, f"the cancellation carried no AdapterResult: {raised.value.details!r}"
    assert killed[0].termination == Termination.KILLED
    assert Path(killed[0].transcript_path) == archive_dir(factory_root)

    await wait_until(lambda: not pid_alive(agent.pid), what="the agent to die")
    assert "working on it" in stdout_log(factory_root)
    # The stub writes `start` before sleeping and `end` after: `start` alone is
    # proof that what existed at the moment of death was kept, rather than a
    # tidy run being copied afterwards.
    assert archived_transcript_events(factory_root) == [TRANSCRIPT_START]
    # A stale pid is a reap of somebody else on the next attempt (R4).
    assert not pid_file(factory_root, EPIC, NODE).exists()


#: Asks through the ferry, then waits until the test has seen the question's row.
_ASK_IN_FLIGHT = """
echo 'Which key?' > "$ATTEMPT_ARCHIVE/ferry/question.tmp"
mv "$ATTEMPT_ARCHIVE/ferry/question.tmp" "$ATTEMPT_ARCHIVE/ferry/question"
timeout 60 sh -c 'until [ -e "$ATTEMPT_ARCHIVE/ferry/go" ]; do sleep 0.05; done'
"""
_END_ON_IT = "printf '## OPERATOR QUESTION\\nWhich key?\\n'"


@pytest.fixture
def questions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[[], list[tuple[str, str | None]]]:
    """Every recorded question and how it was settled, from a store of this test's."""
    path = tmp_path / "verification.db"
    monkeypatch.setenv(ERGANE_VERIFICATION_DB_PATH_ENV, str(path))
    monkeypatch.delenv(VERIFICATION_DB_PATH_ENV, raising=False)
    monkeypatch.setattr(agent_activities, "HEARTBEAT_INTERVAL_S", 0.05)

    def read() -> list[tuple[str, str | None]]:
        if not path.exists():
            return []
        with contextlib.closing(sqlite3.connect(path)) as conn:
            return conn.execute(
                "SELECT question_text, resolution FROM questions ORDER BY rowid"
            ).fetchall()

    return read


@pytest.mark.parametrize("ending", ["on-the-question", "without-it", "cancelled"])
async def test_a_question_asked_in_flight_ends_with_its_attempt_unless_it_is_handed_on(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    factory_root: Path,
    questions: Callable[[], list[tuple[str, str | None]]],
    ending: str,
) -> None:
    """Only the running agent reads the answer. After any ending but the marker the
    row stayed open for ever, and took an answer that nobody read."""
    commands = _ASK_IN_FLIGHT + (_END_ON_IT if ending == "on-the-question" else "")
    write_control(home_path(factory_root, EPIC, NODE), commands=commands)

    running = asyncio.create_task(env.run(run_agent_attempt, context()))
    await wait_until(lambda: bool(questions()), what="the question to be recorded")
    if ending == "cancelled":
        env.cancel()
        with pytest.raises(CancelledError):
            await running
    else:
        (archive_dir(factory_root) / "ferry/go").touch()
        assert (await running).termination == Termination.COMPLETED

    assert questions() == [
        ("Which key?\n", None if ending == "on-the-question" else "EXPIRED")
    ]


async def test_a_new_execution_closes_what_a_dead_one_asked(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    factory_root: Path,
    questions: Callable[[], list[tuple[str, str | None]]],
) -> None:
    """Its worker died, and the agent with it. The row of another attempt, which may
    still be running, is left alone."""
    for attempt in (ATTEMPT, ATTEMPT + 1):
        await ferry_send_question("epic-of-it", EPIC, NODE, attempt, "Which key?")
    write_control(home_path(factory_root, EPIC, NODE), commands=_END_ON_IT)

    await env.run(run_agent_attempt, context())

    assert questions() == [("Which key?", "EXPIRED"), ("Which key?", None)]


async def test_the_factory_root_defaults_to_the_documented_location(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    worker_host: Path,
    factory_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Everything that reads this state — the operator, the sweep, the next
    worker — has to agree with the writer about where the runtime root is, so the
    default is the documented one and the env var is the only override.

    040/US2 renames the default from `.factory/` to `.ergane/`; the constant name
    is kept for compatibility with older callers.
    """
    monkeypatch.delenv(FACTORY_ROOT_ENV, raising=False)
    monkeypatch.delenv(ERGANE_ROOT_ENV, raising=False)
    monkeypatch.chdir(tmp_path)
    write_control(home_path(factory_root, EPIC, NODE))

    result = await env.run(run_agent_attempt, context())

    assert str(DEFAULT_FACTORY_ROOT) == str(DEFAULT_RUNTIME_ROOT)
    assert str(DEFAULT_RUNTIME_ROOT) == ".ergane"
    # Absolute: a reader with another working directory resolves the same path.
    expected = (
        tmp_path.resolve() / DEFAULT_RUNTIME_ROOT / "transcripts" / EPIC / NODE
        / f"attempt-{ATTEMPT}"
    )
    assert result.transcript_path == str(expected)
    assert (tmp_path / expected / STDOUT_LOG_NAME).is_file()


# --- read_worktree_diff (what the judge scores) -------------------------------


async def test_read_worktree_diff_returns_the_attempts_patch(
    env: ActivityEnvironment, repo: Path
) -> None:
    """The judge's input, read on this side of the activity boundary (FR-001).

    Workflow code makes decisions and touches nothing, so the one place a
    worktree's patch is read is here — and it reports what the attempt left,
    new files included, without disturbing the tree the salvage after it will
    commit.
    """
    prepared = await prepare(env, repo)
    worktree = Path(prepared.path)
    dirty(worktree)

    patch = await env.run(
        read_worktree_diff,
        ReadWorktreeDiffInput(
            worktree_path=prepared.path, base_ref=prepared.base_ref
        ),
    )

    assert f"b/{TRACKED_FILE}" in patch
    assert f"b/{NEW_FILE}" in patch
    assert "+VALUE = 1" in patch
    assert git(worktree, "diff", "--cached", "--name-only").strip() == ""


async def test_read_worktree_diff_names_a_worktree_it_cannot_read(
    env: ActivityEnvironment, tmp_path: Path
) -> None:
    """A worktree git refuses is infrastructure, and stays retryable.

    Reporting the empty diff an absent directory resembles would hand the judge
    "the agent produced nothing" over what is really a lost mount — the same
    line `check_output` draws (002's `WORKTREE_MISSING`), on this component's
    own error type.
    """
    absent = tmp_path / "worktrees" / EPIC / NODE

    with pytest.raises(ApplicationError) as raised:
        await env.run(
            read_worktree_diff,
            ReadWorktreeDiffInput(worktree_path=str(absent), base_ref="HEAD"),
        )

    assert raised.value.type == WORKTREE_FAILED
    assert str(absent) in str(raised.value)
    assert raised.value.non_retryable is False


# --- salvage_worktree / remove_worktree (constitution VI) ---------------------


async def test_salvage_worktree_commits_the_attempt_and_re_running_adds_nothing(
    env: ActivityEnvironment, repo: Path
) -> None:
    """SC-004: every terminal attempt is observable from the ref alone — and
    exactly once. Temporal re-running a terminal path after an unrecorded
    success must land on the same commit, or the branch stops being a readable
    account of what happened."""
    prepared = await prepare(env, repo)
    worktree = Path(prepared.path)
    dirty(worktree)
    before = commit_count(worktree)
    request = SalvageWorktreeInput(
        epic_id=EPIC, node_id=NODE, termination=Termination.AGENT_ERROR, attempt=ATTEMPT
    )

    sha = await env.run(salvage_worktree, request)
    again = await env.run(salvage_worktree, request)

    assert sha == head(worktree)
    assert again == sha
    assert commit_count(worktree) == before + 1
    assert subject(worktree) == f"salvage({EPIC}/{NODE}): agent_error attempt {ATTEMPT}"
    # Untracked work is work: `git add -A`, not `git commit -a`.
    assert (worktree / NEW_FILE).is_file()
    assert git(worktree, "status", "--porcelain", "--untracked-files=all") == ""


@pytest.fixture
def origin_repo(repo: Path, tmp_path: Path) -> tuple[Path, Path]:
    """A target clone with a bare `origin` inside `tmp_path` (047 plan trap 3).

    A filesystem path, so nothing here needs a network or a credential — and no
    test in this suite can reach a real remote by accident.
    """
    bare = tmp_path / "origin.git"
    git(repo, "init", "--bare", str(bare))
    git(repo, "remote", "add", "origin", str(bare))
    git(repo, "push", "--quiet", "-u", "origin", "main")
    return repo, bare


async def test_salvage_worktree_mirrors_the_branch_to_the_targets_remote(
    env: ActivityEnvironment, origin_repo: tuple[Path, Path]
) -> None:
    """047 US1-S1 and US1-S7 in one run: the branch leaves the machine, and the
    activity's payload is still a plain `str`.

    Until 047 the only push in the tree belonged to `open_landing_pr`, so a node
    that never reached a PR left its salvage on one disk. The activity is where
    the mirror is composed with the commit, which is why the wiring is asserted
    here and not only against the helper.
    """
    repo, bare = origin_repo
    prepared = await prepare(env, repo)
    worktree = Path(prepared.path)
    dirty(worktree)

    sha = await env.run(
        salvage_worktree,
        SalvageWorktreeInput(
            epic_id=EPIC,
            node_id=NODE,
            termination=Termination.KILLED,
            attempt=ATTEMPT,
        ),
    )

    # FR-005: the workflow's payload contract is untouched — not a dataclass,
    # not a str subclass, the same plain string three call sites already ignore.
    assert type(sha) is str
    assert sha == head(worktree)
    assert ref_exists(bare, f"refs/heads/{BRANCH}")
    assert head(bare, f"refs/heads/{BRANCH}") == sha


async def test_salvage_worktree_mirrors_on_the_retry_after_a_mirror_that_failed(
    env: ActivityEnvironment, repo: Path, tmp_path: Path
) -> None:
    """047 US1-S4 / plan trap 5: the short-circuit must not skip the mirror.

    `salvage` returns early when this attempt's marker already heads a clean
    tree — the activity-retry path, and the very path a retry after a failed
    push takes. So the first run here has nowhere to mirror to, and the second
    is the retry that must still get the work off the machine. A mirror reached
    only through `salvage`'s commit branch never runs on this path.
    """
    prepared = await prepare(env, repo)
    worktree = Path(prepared.path)
    dirty(worktree)
    request = SalvageWorktreeInput(
        epic_id=EPIC, node_id=NODE, termination=Termination.KILLED, attempt=ATTEMPT
    )
    assert git(repo, "remote").strip() == "", "the first salvage must have nowhere to go"

    sha = await env.run(salvage_worktree, request)
    after_first = commit_count(worktree)

    bare = tmp_path / "origin.git"
    git(repo, "init", "--bare", str(bare))
    git(repo, "remote", "add", "origin", str(bare))
    git(repo, "push", "--quiet", "-u", "origin", "main")

    again = await env.run(salvage_worktree, request)

    # The salvage itself short-circuited: same sha, no second marker.
    assert again == sha
    assert commit_count(worktree) == after_first
    # And the mirror ran anyway.
    assert ref_exists(bare, f"refs/heads/{BRANCH}")
    assert head(bare, f"refs/heads/{BRANCH}") == sha


def salvage_refs(repo: Path) -> dict[str, str]:
    """Every `refs/salvage/**` ref in `repo`, mapped to the sha it names."""
    out = git(repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/salvage")
    return dict(line.split(" ", 1) for line in out.splitlines() if line)


async def test_salvage_worktree_records_the_per_attempt_ref(
    env: ActivityEnvironment, repo: Path
) -> None:
    """047 US2-S1 / FR-006: the activity is where the record is composed.

    The sha this activity answers with is the one three call sites in
    `EpicWorkflow` write into history and discard; until 047 the commit it named
    was reachable only from the branch tip, so a later rewrite orphaned it and
    `git gc` eventually collected it. The ref is what `gc` reads, and the wiring
    is asserted here because a helper nothing calls saves nothing.
    """
    prepared = await prepare(env, repo)
    worktree = Path(prepared.path)
    dirty(worktree)

    sha = await env.run(
        salvage_worktree,
        SalvageWorktreeInput(
            epic_id=EPIC, node_id=NODE, termination=Termination.KILLED, attempt=ATTEMPT
        ),
    )

    assert sha == head(worktree)
    assert salvage_refs(repo) == {
        f"refs/salvage/{EPIC}/{NODE}/attempt-{ATTEMPT}-{sha[:12]}": sha
    }


async def test_salvage_worktree_records_the_ref_again_on_the_retry_path(
    env: ActivityEnvironment, repo: Path
) -> None:
    """047 US2 / plan trap 5: the short-circuit must not skip the record either.

    `salvage` returns before the commit when this attempt's marker already heads
    a clean tree — the activity-retry path Temporal takes after an unrecorded
    success. A ref written inside that commit branch would be silently skipped
    exactly when the record is being re-made, so the ref is deleted here and the
    retry has to put it back.
    """
    prepared = await prepare(env, repo)
    worktree = Path(prepared.path)
    dirty(worktree)
    request = SalvageWorktreeInput(
        epic_id=EPIC, node_id=NODE, termination=Termination.KILLED, attempt=ATTEMPT
    )

    sha = await env.run(salvage_worktree, request)
    ref = f"refs/salvage/{EPIC}/{NODE}/attempt-{ATTEMPT}-{sha[:12]}"
    git(repo, "update-ref", "-d", ref)
    assert salvage_refs(repo) == {}
    after_first = commit_count(worktree)

    again = await env.run(salvage_worktree, request)

    # The salvage itself short-circuited: same sha, no second marker.
    assert again == sha
    assert commit_count(worktree) == after_first
    # And the record was written anyway.
    assert salvage_refs(repo) == {ref: sha}


async def test_salvage_worktree_survives_a_remote_it_cannot_reach(
    env: ActivityEnvironment, repo: Path, tmp_path: Path
) -> None:
    """047 US1-S3 / FR-002, plan trap 8: a mirror failure is reported, not raised.

    `_git` raises `WorktreeError` on any non-zero exit and this activity turns
    that into `ApplicationError(WORKTREE_FAILED)`. If the mirror's failure
    reached that conversion, an unreachable remote would turn a successful
    salvage into a failed terminal activity — the exact inversion of
    constitution VI, which says salvage happens on every termination path.
    """
    prepared = await prepare(env, repo)
    worktree = Path(prepared.path)
    dirty(worktree)
    git(repo, "remote", "add", "origin", str(tmp_path / "gone.git"))

    sha = await env.run(
        salvage_worktree,
        SalvageWorktreeInput(
            epic_id=EPIC,
            node_id=NODE,
            termination=Termination.KILLED,
            attempt=ATTEMPT,
        ),
    )

    assert sha == head(worktree)
    assert head(repo, BRANCH) == sha
    assert subject(worktree) == f"salvage({EPIC}/{NODE}): killed attempt {ATTEMPT}"


async def test_remove_worktree_is_idempotent_and_leaves_the_salvaged_branch(
    env: ActivityEnvironment, repo: Path
) -> None:
    """Removal is cleanup, never deletion of the record: once `.factory/` is
    swept the branch and its salvage commits are the only thing left of the
    attempt. Already-removed is success, because terminal paths re-run."""
    prepared = await prepare(env, repo)
    worktree = Path(prepared.path)
    dirty(worktree)
    sha = await env.run(
        salvage_worktree,
        SalvageWorktreeInput(
            epic_id=EPIC,
            node_id=NODE,
            termination=Termination.KILLED,
            attempt=ATTEMPT,
        ),
    )
    request = RemoveWorktreeInput(epic_id=EPIC, node_id=NODE, target_repo=str(repo))

    await env.run(remove_worktree, request)
    await env.run(remove_worktree, request)

    assert not worktree.exists()
    assert ref_exists(repo, f"refs/heads/{BRANCH}")
    assert head(repo, BRANCH) == sha


@pytest.mark.parametrize("merged", [True, False], ids=["merged", "not-merged"])
async def test_a_merged_nodes_branch_leaves_the_remote_with_its_worktree(
    env: ActivityEnvironment, origin_repo: tuple[Path, Path], merged: bool
) -> None:
    """Every landed story used to leave its `factory/...` branch on origin."""
    repo, bare = origin_repo
    dirty(Path((await prepare(env, repo)).path))
    sha = await env.run(
        salvage_worktree,
        SalvageWorktreeInput(
            epic_id=EPIC, node_id=NODE, termination=Termination.COMPLETED, attempt=1
        ),
    )
    assert head(bare, f"refs/heads/{BRANCH}") == sha
    fields: dict[str, Any] = {"epic_id": EPIC, "node_id": NODE, "target_repo": str(repo)}
    if merged:
        fields["retire_branch"] = True
    request = RemoveWorktreeInput(**fields)

    await env.run(remove_worktree, request)
    await env.run(remove_worktree, request)

    archived = f"refs/heads/archive/{BRANCH}/{sha[:12]}"
    assert ref_exists(bare, f"refs/heads/{BRANCH}") is not merged
    assert ref_exists(bare, archived) is merged
    if merged:
        assert head(bare, archived) == sha


async def test_what_a_merged_tree_still_held_stays_in_this_clone(
    env: ActivityEnvironment, origin_repo: tuple[Path, Path]
) -> None:
    """Nobody reviewed it, and the remote is wherever the target publishes to."""
    repo, bare = origin_repo
    worktree = Path((await prepare(env, repo)).path)
    dirty(worktree)
    merged = await env.run(
        salvage_worktree,
        SalvageWorktreeInput(
            epic_id=EPIC, node_id=NODE, termination=Termination.COMPLETED, attempt=1
        ),
    )
    (worktree / "written-by-a-gate.txt").write_text("late\n", encoding="utf-8")

    await env.run(
        remove_worktree,
        RemoveWorktreeInput(
            epic_id=EPIC, node_id=NODE, target_repo=str(repo), retire_branch=True
        ),
    )

    namespace = f"refs/heads/archive/{BRANCH}/"
    [published] = git(
        bare, "for-each-ref", "--format=%(objectname)", namespace
    ).splitlines()
    assert published == merged
    assert not ref_exists(bare, f"refs/heads/{BRANCH}")
    [kept] = git(repo, "for-each-ref", "--format=%(objectname)", namespace).splitlines()
    assert git(repo, "show", f"{kept}:written-by-a-gate.txt") == "late\n"
    assert git(repo, "rev-parse", f"{kept}^").strip() == merged


async def test_a_remote_that_cannot_be_reached_does_not_fail_a_merged_removal(
    env: ActivityEnvironment, origin_repo: tuple[Path, Path], tmp_path: Path
) -> None:
    """The merge is confirmed by then, and tidying a name may not undo it."""
    repo, _bare = origin_repo
    worktree = Path((await prepare(env, repo)).path)
    git(repo, "remote", "set-url", "origin", str(tmp_path / "gone.git"))

    await env.run(
        remove_worktree,
        RemoveWorktreeInput(
            epic_id=EPIC, node_id=NODE, target_repo=str(repo), retire_branch=True
        ),
    )

    assert not worktree.exists()


async def test_removing_a_worktree_that_was_never_prepared_is_success(
    env: ActivityEnvironment, repo: Path, factory_root: Path
) -> None:
    """A node killed before it ever dispatched still runs the terminal cleanup
    sequence, and an activity that raised there would fail an epic over a
    directory that was correctly never created."""
    await env.run(
        remove_worktree,
        RemoveWorktreeInput(epic_id=EPIC, node_id=NODE, target_repo=str(repo)),
    )

    assert not (factory_root / "worktrees" / EPIC / NODE).exists()


# --- load_prompt_sources (contracts/prompt-assembly.md) -----------------------


def write_feature(specs_root: Path, feature: str = FEATURE) -> Path:
    """An epic's authored text on disk: the three documents a prompt is built from."""
    directory = specs_root / feature
    directory.mkdir(parents=True)
    for name, text in SOURCE_TEXTS.items():
        (directory / name).write_text(text, encoding="utf-8")
    return directory


async def test_load_prompt_sources_reads_the_epics_text_verbatim(
    env: ActivityEnvironment, repo: Path, tmp_path: Path
) -> None:
    """The read half of FR-006, so assembly itself can be pure (R9).

    Whole files, byte for byte: the story sections and the task slice are cut out
    of these by pure functions, and an activity that trimmed or normalised
    anything would put a silent transform underneath a prompt SC-001 requires to
    be reproducible.
    """
    specs_root = tmp_path / "specs"
    write_feature(specs_root)

    sources = await env.run(
        load_prompt_sources,
        LoadPromptSourcesInput(
            specs_root=str(specs_root), feature=FEATURE, target_repo=str(repo)
        ),
    )

    assert sources.spec_text == SOURCE_TEXTS["spec.md"]
    assert sources.plan_text == SOURCE_TEXTS["plan.md"]
    assert sources.tasks_text == SOURCE_TEXTS["tasks.md"]


async def test_load_prompt_sources_carries_the_repos_declared_standards_path(
    env: ActivityEnvironment, repo: Path, tmp_path: Path
) -> None:
    """R11: the path, not the document — the prompt points the agent at it and
    the agent reads it in its own worktree, where `prepare_worktree` has already
    confirmed it exists. Absent from the manifest means nothing to obey, which is
    what most target repos declare."""
    specs_root = tmp_path / "specs"
    write_feature(specs_root)
    request = LoadPromptSourcesInput(
        specs_root=str(specs_root), feature=FEATURE, target_repo=str(repo)
    )

    assert (await env.run(load_prompt_sources, request)).standards is None

    from tests.target_repo import MANIFEST_NAME as TARGET_MANIFEST_NAME

    manifest = repo / TARGET_MANIFEST_NAME
    manifest.write_text(
        f"{manifest.read_text(encoding='utf-8')}\nstandards: {PRESENT_STANDARDS}\n",
        encoding="utf-8",
    )

    assert (await env.run(load_prompt_sources, request)).standards == PRESENT_STANDARDS


async def test_an_absent_prompt_source_fails_the_dispatch_naming_the_path(
    env: ActivityEnvironment, repo: Path, tmp_path: Path
) -> None:
    """The assembler never invents context (contracts/prompt-assembly.md): an
    epic missing its plan is a dispatch that fails loudly here, before a key is
    issued, rather than an agent handed a prompt with a section quietly gone."""
    specs_root = tmp_path / "specs"
    (write_feature(specs_root) / "plan.md").unlink()

    with pytest.raises(ApplicationError) as raised:
        await env.run(
            load_prompt_sources,
            LoadPromptSourcesInput(
                specs_root=str(specs_root), feature=FEATURE, target_repo=str(repo)
            ),
        )

    assert raised.value.type == PROMPT_SOURCE_MISSING
    assert "plan.md" in str(raised.value)
    # An epic's documents are committed files; a re-run finds the same absence.
    assert raised.value.non_retryable is True


# --- the dispatch path must honour the manifest's runtime ---------------------


def test_run_agent_attempt_does_not_override_the_resolved_backend() -> None:
    """The production dispatch path may not pin a launch backend (regression).

    `011-agent-sandbox` landed five green stories building and proving a
    bubblewrap boundary, and not one real attempt ran inside it: this activity
    assigned `adapter._backend = HostAgentBackend(...)` immediately before
    calling `run_attempt`, so the manifest resolution the other four stories
    were written against never decided anything in production. Verified on
    2026-08-15 against a live agent whose mount and PID namespaces were
    identical to the operator shell's, with no `bwrap` process on the host.

    A gate cannot observe a namespace, which is why this asserts on the source
    of the dispatch path instead: nothing between resolving the adapter and
    running the attempt may write to `_backend`. The companion fact — that the
    resolution returns the manifest's backend — is
    `test_adapter.py`'s; the fact this test owns is that production lets it.
    """
    source = inspect.getsource(run_agent_attempt)
    assert "_backend" not in source, (
        "run_agent_attempt assigns a launch backend, bypassing the manifest "
        "resolution in factory/workgraph/adapter.py:_resolve_backend. Tests "
        "that need the host launch declare `runtime: host` in their fixture "
        "manifest resolution; substitute the backend in a test fixture instead "
        "(see the `host_launch` fixture in this file)."
    )


# --- US5: one agent execution, one session id --------------------------------


def test_derive_session_id_attempt_one_returns_issued_id_unchanged() -> None:
    """US5-S1/FR-012: attempt 1 returns the issued id unchanged, so every
    existing archive name, transcript path and status reading is untouched for
    the runs that never retry."""
    assert derive_session_id(SESSION_ID, 1) == SESSION_ID


def test_derive_session_id_attempt_two_is_distinct_valid_and_deterministic() -> None:
    """US5-S2/FR-012: attempt 2 returns a different, syntactically valid UUID,
    deterministically derived from the issued id and the attempt number. The
    runner rejects a malformed id before it rejects a duplicate one, so UUID
    validity is asserted explicitly (plan R8)."""
    derived = derive_session_id(SESSION_ID, 2)
    assert derived != SESSION_ID
    # Raises ValueError if `derived` is not a syntactically valid UUID.
    uuid.UUID(derived)
    # The same inputs always return the same output.
    assert derive_session_id(SESSION_ID, 2) == derived
    assert derive_session_id(SESSION_ID, 3) != derived


async def test_attempt_two_derives_a_distinct_id_that_argv_and_archive_share(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    worker_host: Path,
) -> None:
    """US5-S3/FR-012 seam capture: on activity attempt 2 the invocation's
    session argument and the archived transcript filename name the same derived
    id — the launch key and the archive key are one string and must move
    together (plan R9)."""
    env.info = replace(env.info, attempt=2)
    write_control(home_path(factory_root, EPIC, NODE))

    await env.run(run_agent_attempt, context())

    derived = derive_session_id(SESSION_ID, 2)
    assert derived != SESSION_ID
    assert last_invocation(worktree).flag("--session-id") == derived
    assert (archive_dir(factory_root) / f"{derived}.jsonl").is_file()


async def test_previous_stdout_log_is_preserved_not_destroyed(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    worker_host: Path,
) -> None:
    """US5-S4/FR-013: an attempt archive already holding a non-empty stdout log
    keeps it under a name stating which execution wrote it, and the file the
    detector reads keeps its name and its meaning."""
    archive = archive_dir(factory_root)
    archive.mkdir(parents=True, exist_ok=True)
    (archive / STDOUT_LOG_NAME).write_text(
        "earlier execution evidence\n", encoding="utf-8"
    )
    write_control(home_path(factory_root, EPIC, NODE))

    await env.run(run_agent_attempt, context())

    # The live file keeps its name and meaning.
    assert (archive / STDOUT_LOG_NAME).is_file()
    # The earlier log survives under a name stating which execution wrote it.
    preserved = archive / f"stdout-{SESSION_ID}.log"
    assert preserved.is_file()
    assert "earlier execution evidence" in preserved.read_text(encoding="utf-8")


async def test_runner_refusal_is_a_named_launch_failure_not_a_missing_transcript(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    worker_host: Path,
) -> None:
    """US5-S5/FR-014: a stdout log carrying the runner's already-in-use refusal
    is reported as a named launch refusal — the existing non-retryable
    launch-failure error type, quoting the runner's own line — never as a
    missing transcript, and the `Termination` enum gains no member. Asserts the
    behaviour, never the 74-byte length (trap 11)."""
    refusal = f"Error: Session ID {SESSION_ID} is already in use."
    write_control(home_path(factory_root, EPIC, NODE), exit_code=1, stdout=refusal)

    with pytest.raises(ApplicationError) as raised:
        await env.run(run_agent_attempt, context())

    assert raised.value.type == AGENT_LAUNCH_FAILED
    assert raised.value.non_retryable is True
    assert SESSION_ID_REFUSAL_MARKER in str(raised.value)
    assert "already in use" in str(raised.value)


def attempt_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    """What the engine's log says about this file's one attempt."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == agent_activities.__name__ and record.levelname == "INFO"
    ]


@pytest.mark.parametrize(
    ("control", "ending"),
    [
        ({"stdout": "SAID-BY-THE-AGENT"}, Termination.COMPLETED.value),
        ({"stdout": "SAID-BY-THE-AGENT", "exit_code": 1}, Termination.AGENT_ERROR.value),
        (
            {"stdout": f"SAID-BY-THE-AGENT {SESSION_ID_REFUSAL_MARKER}", "exit_code": 1},
            AGENT_LAUNCH_FAILED,
        ),
    ],
)
async def test_the_log_names_an_attempt_when_it_starts_and_when_it_ends(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    factory_root: Path,
    caplog: pytest.LogCaptureFixture,
    control: dict[str, Any],
    ending: str,
) -> None:
    """A container's operator has the log and nothing else.

    It named no node, attempt, agent or model, and never said where the
    transcript was. It says so now, and nothing the agent said, was told or was
    given is in it.
    """
    caplog.set_level("INFO")
    write_control(home_path(factory_root, EPIC, NODE), **control)

    try:
        await env.run(run_agent_attempt, context())
    except ApplicationError as refused:
        assert refused.type == ending

    started, ended = attempt_lines(caplog)
    for line in (started, ended):
        assert f"{EPIC}/{NODE} attempt {ATTEMPT}" in line
        assert str(archive_dir(factory_root)) in line
    for fact in ("claude-code", "gateway", MODEL_ALIAS):
        assert fact in started
    assert ending in ended
    for private in (PROMPT, VIRTUAL_KEY, "SAID-BY-THE-AGENT"):
        assert private not in caplog.text


async def test_the_log_says_a_cancelled_attempt_was_killed(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level("INFO")
    write_control(home_path(factory_root, EPIC, NODE), sleep_s=300.0)

    running = asyncio.create_task(env.run(run_agent_attempt, context()))
    await wait_until(
        lambda: transcript_has_started(factory_root, worktree),
        what="the agent to start its transcript",
    )
    env.cancel()
    with pytest.raises(CancelledError):
        await running

    assert Termination.KILLED.value in attempt_lines(caplog)[-1]


async def test_the_log_ends_an_attempt_that_never_launched(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Refused before there was an agent: nothing started, and the log says why it ended."""
    caplog.set_level("INFO")

    with pytest.raises(ApplicationError):
        await env.run(run_agent_attempt, context(agent="no-such-agent"))

    (ended,) = attempt_lines(caplog)
    assert f"{EPIC}/{NODE} attempt {ATTEMPT}" in ended and AGENT_LAUNCH_FAILED in ended


async def test_ordinary_nonzero_exit_without_marker_is_still_an_agent_error(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    worker_host: Path,
) -> None:
    """US5-S6/FR-014: an ordinary non-zero exit whose stdout carries no refusal
    marker is still an ordinary agent error and still ordinary ladder input — a
    classifier that raised on every non-zero exit would convert the whole ladder
    into launch failures and stop the node ever being graded."""
    write_control(
        home_path(factory_root, EPIC, NODE),
        exit_code=1,
        stdout="some unrelated failure",
    )

    result = await env.run(run_agent_attempt, context())

    assert result.termination == Termination.AGENT_ERROR


async def test_second_execution_preserves_first_stdout_log_seam_capture(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    worker_host: Path,
) -> None:
    """US5-S2/SC-005 seam capture: after a second execution the archive holds
    both logs — the first execution's preserved under a name stating which
    execution wrote it, and the live file the detector reads."""
    # First execution: attempt 1, issued id unchanged.
    write_control(home_path(factory_root, EPIC, NODE), stdout="first execution")
    await env.run(run_agent_attempt, context())
    assert (archive_dir(factory_root) / STDOUT_LOG_NAME).is_file()

    # Second execution: attempt 2, derived id.
    env.info = replace(env.info, attempt=2)
    write_control(home_path(factory_root, EPIC, NODE), stdout="second execution")
    await env.run(run_agent_attempt, context())

    derived = derive_session_id(SESSION_ID, 2)
    archive = archive_dir(factory_root)
    # The first execution's log survives under a name stating which execution
    # wrote it (the execution that preserved it).
    preserved = archive / f"stdout-{derived}.log"
    assert preserved.is_file()
    assert "first execution" in preserved.read_text(encoding="utf-8")
    # The live file keeps its name and meaning, and now holds the second run.
    assert (archive / STDOUT_LOG_NAME).is_file()
    assert "second execution" in (archive / STDOUT_LOG_NAME).read_text(
        encoding="utf-8"
    )
    # Both logs present in the archive directory listing.
    names = {p.name for p in archive.iterdir()}
    assert STDOUT_LOG_NAME in names
    assert f"stdout-{derived}.log" in names


# --- 154-US3: dispatch selects the adapter the persona named ------------------


async def test_the_adapter_the_persona_names_is_the_adapter_dispatch_runs(
    env: ActivityEnvironment,
    context: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    worker_host: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US3-S1/S2/S3, control-and-mutation in one test (FR-005).

    The defect this story closes: the one dispatch call site passed a constant,
    so every persona — whatever its registry entry named — minted a key and ran
    Claude Code. A green suite that never varies the persona proves the constant
    still works, not that selection does, so both halves run here, in one test,
    and are compared (US3-S3):

    - **Control** (US3-S2): an attempt whose context carries the persona's
      `claude-code` runs `ClaudeCodeAdapter` — proven by the launch the stub
      `claude` recorded, the same evidence shape the mutation half reads.
    - **Mutation** (US3-S1): the same attempt, differing *only* in the persona's
      `agent` value, runs the second adapter — a real class registered in the
      real `_ADAPTERS` registry (trap 6), whose `run_attempt` records its
      invocation for the test to read. Selection is proven by what the stub
      recorded, not by a suite that stayed green.

    A diff that hardcodes either adapter — the constant under either of its
    names — fails exactly one half.
    """
    from factory.activities import agent_activities
    from factory.usage.models import Termination
    from factory.workgraph.adapter import _ADAPTERS, transcript_dir

    # The second adapter: a real class in the real registry, whose run_attempt
    # is the record the test reads. It registers the invocation and ends the
    # attempt the way any adapter would — an archive path, a termination.
    codex_invocations: list[AttemptContext] = []

    class CodexAdapter:
        name = "codex"
        #: The `host_launch` autouse fixture sets `_backend` from this attribute
        #: on whatever `adapter_for` returns; the mutation half runs on the host
        #: like the control half does, and never launches anything.
        executable = "claude"

        async def run_attempt(
            self, attempt_context: AttemptContext, **kwargs: Any
        ) -> Any:
            codex_invocations.append(attempt_context)
            return AdapterResult(
                termination=Termination.COMPLETED,
                transcript_path=str(
                    transcript_dir(
                        factory_root,
                        attempt_context.epic_id,
                        attempt_context.node_id,
                        attempt_context.attempt,
                    )
                ),
            )

    monkeypatch.setitem(_ADAPTERS, CodexAdapter.name, CodexAdapter)

    # Control: the persona named `claude-code`. Runs the real adapter against
    # the stub `claude` on PATH, and the launch it records is the evidence.
    write_control(home_path(factory_root, EPIC, NODE), stdout="the control ran")
    control_context = context(agent="claude-code", route="gateway")
    control_result = await env.run(run_agent_attempt, control_context)
    assert control_result.termination == Termination.COMPLETED
    control_launch = last_invocation(worktree)
    assert Path(control_launch.argv[0]).name == "claude"
    assert not codex_invocations, (
        "the control half reached the second adapter: selection is not by "
        "the persona's value"
    )

    # Mutation: the same attempt, differing only in the agent the persona named.
    write_control(home_path(factory_root, EPIC, NODE), stdout="the mutation ran")
    mutation_context = context(agent="codex", route="gateway")
    mutation_result = await env.run(run_agent_attempt, mutation_context)
    assert mutation_result.termination == Termination.COMPLETED

    # US3-S1, by the record and not by a passing suite: the second adapter ran,
    # and the attempt context it was handed is the one dispatch was given.
    assert len(codex_invocations) == 1
    assert codex_invocations[0] == mutation_context

    # US3-S3: the two recorded invocations — the stub `claude`'s launch and the
    # second adapter's — were produced by dispatches identical except for the
    # adapter the persona named. Asserted over the contexts, the one thing the
    # call site may read selection from; a dispatch that hardcoded either
    # adapter fails one of the two halves above.
    differing = {
        field
        for field in AttemptContext.__dataclass_fields__
        if getattr(control_context, field) != getattr(mutation_context, field)
    }
    assert differing == {"agent"}, (
        f"the two dispatches differ in {sorted(differing)}, not only in the "
        "agent the persona named"
    )

    # The control half launched exactly one `claude`; the mutation half
    # launched no CLI at all — the second adapter's record is the only record
    # of it.
    from tests.stub_agent import invocations as all_invocations

    assert len(all_invocations(worktree)) == 1


def test_the_dispatch_constant_is_gone_from_the_source() -> None:
    """US3-S4 / FR-005: the call site passes the persona's `agent`, and the
    stale comment that justified the constant is gone.

    Read from the source rather than from a behaviour the constant could
    masquerade in: `adapter_for` is called with the attempt context's `agent`
    field (models.py:320 — the value the workflow froze from the persona at
    dispatch), `DEFAULT_AGENT` names nothing in the module any more, and the
    comment block that claimed `AttemptContext` carries no `agent` field — the
    false claim that kept the sever invisible — is gone with it.
    """
    import inspect

    from factory.activities import agent_activities

    source = inspect.getsource(agent_activities.run_agent_attempt)
    assert "adapter_for(context.agent)" in source, (
        "the dispatch call site does not pass the persona's agent: "
        "adapter_for must be called with the attempt context's agent field"
    )
    assert "DEFAULT_AGENT" not in source
    assert not hasattr(agent_activities, "DEFAULT_AGENT"), (
        "DEFAULT_AGENT still exists: the constant and the false comment above "
        "it must leave the module with the change to the call site, or the "
        "next reader inherits the claim that hid the defect"
    )
    module_source = inspect.getsource(agent_activities)
    assert "carries no `agent` field" not in module_source
