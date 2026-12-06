"""275-US1: a persona can name the Antigravity runner.

An Antigravity persona declares `agent: antigravity`, `route: subscription`, a
Gemini model and an optional effort. The registry admits exactly that and
refuses everything else by name; `adapter_for` resolves the runner; and the
launch — argv, environment and home — is built without any `agy`, bus or
keyring being present (plan trap 14). A stand-in child stands where `agy`
would, so the real adapter and the shared policy build everything the story
asks for.

Scenarios: US1-S1 to US1-S4 (the registry), US1-S5 (`adapter_for`), US1-S6
(argv), US1-S7 (environment), US1-S8 (home).
"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import pytest
import yaml

from factory.config import ConfigError, load_personas
from factory.usage.models import Termination
from factory.workgraph.adapter import (
    ATTEMPT_ARCHIVE_ENV,
    PASSTHROUGH_ENV,
    AdapterError,
    CLAUDE_CODE_OAUTH_TOKEN,
    _ADAPTERS,
    adapter_for,
    attempt_env,
)
from factory.workgraph.models import AttemptContext

AGENT = "antigravity"
MODEL = "gemini-4-neon"
EFFORT = "high"
EPIC = "275-an-antigravity-builder-runs-one-story-at-a-time"
NODE = "us1"
OAUTH_TOKEN = "sk-ant-oat-must-stay-with-claude-code"

#: The launch, exactly as US1-S6 writes it. `--effort <level>` goes straight
#: after the model when the persona declares one, and nowhere else.
ARGV_WITHOUT_EFFORT = [
    "agy",
    "-p=",
    "--input-format",
    "stream-json",
    "--output-format",
    "stream-json",
    "--model",
    MODEL,
    "--dangerously-skip-permissions",
    "--disable-slash-commands",
    "--print-timeout",
    "0s",
]
ARGV_WITH_EFFORT = ARGV_WITHOUT_EFFORT[:8] + ["--effort", EFFORT] + ARGV_WITHOUT_EFFORT[8:]

#: A worker host carrying every secret the launch must not forward.
WORKER_ENV = {
    CLAUDE_CODE_OAUTH_TOKEN: OAUTH_TOKEN,
    "LITELLM_MASTER_KEY": "sk-master-must-never-reach-an-agent",
    "TELEGRAM_BOT_TOKEN": "1234567:telegram-token-must-never-reach-an-agent",
    "CODEX_HOME": "/operator/codex-home",
}


def persona_entry(**overrides: Any) -> dict[str, Any]:
    """The registry entry US1-S1 names; `persona_entry(route="gateway")` changes one field."""
    fields: dict[str, Any] = {
        "agent": AGENT,
        "route": "subscription",
        "model": MODEL,
        "reasoning_effort": EFFORT,
        "write_scope": "worktree",
        "needs_worktree": True,
        "timeout": 14400,
    }
    return fields | overrides


def load(tmp_path: Path, entry: dict[str, Any]) -> Any:
    path = tmp_path / "personas.yaml"
    path.write_text(yaml.safe_dump({"antigravity-implementer": entry}), encoding="utf-8")
    return load_personas(path)["antigravity-implementer"]


def refusal(tmp_path: Path, entry: dict[str, Any]) -> str:
    with pytest.raises(ConfigError) as caught:
        load(tmp_path, entry)
    return str(caught.value)


# --- the registry (FR-001) ----------------------------------------------------


def test_an_antigravity_persona_loads_on_the_subscription_route(tmp_path: Path) -> None:
    """US1-S1: the persona loads, and its effective route is `subscription`."""
    persona = load(tmp_path, persona_entry())

    assert persona.agent == AGENT
    assert persona.model == MODEL
    assert persona.reasoning_effort == EFFORT
    assert persona.route == "subscription"


@pytest.mark.parametrize("fields", [{"route": "gateway"}, {"route": None}])
def test_an_antigravity_persona_on_any_other_route_is_refused(
    tmp_path: Path, fields: dict[str, Any]
) -> None:
    """US1-S2: `route: gateway`, and no `route` at all (which derives to the
    gateway), are each refused naming the runner and the one route it takes."""
    entry = persona_entry(**fields)
    if fields["route"] is None:
        del entry["route"]

    message = refusal(tmp_path, entry)

    assert "antigravity" in message
    assert "subscription" in message
    assert "agent 'antigravity' runs only on route 'subscription'" in message


@pytest.mark.parametrize("model", ["gpt-5", "claude-sonnet-5-5", "gemini", "Gemini-4-neon"])
def test_an_antigravity_persona_whose_model_is_not_gemini_is_refused(
    tmp_path: Path, model: str
) -> None:
    """US1-S3: the model must start with `gemini-`, and the refusal names the model."""
    message = refusal(tmp_path, persona_entry(model=model))

    assert model in message
    assert "gemini-" in message


def test_an_antigravity_persona_with_a_fallback_is_refused(tmp_path: Path) -> None:
    """FR-001: the runner has no fallback model."""
    message = refusal(tmp_path, persona_entry(fallback="gemini-4-other"))

    assert "fallback" in message


@pytest.mark.parametrize("effort", ["low", "medium", "high", "xhigh", "max"])
def test_every_listed_effort_loads_and_no_effort_loads_too(
    tmp_path: Path, effort: str | None
) -> None:
    assert load(tmp_path, persona_entry(reasoning_effort=effort)).reasoning_effort == effort

    entry = persona_entry()
    del entry["reasoning_effort"]

    assert load(tmp_path, entry).reasoning_effort is None


@pytest.mark.parametrize("effort", ["none", "minimal", "ultra", "", True, 1])
def test_an_unlisted_effort_is_refused(tmp_path: Path, effort: Any) -> None:
    """US1-S4: an effort outside the five levels is refused at load."""
    assert "reasoning_effort" in refusal(tmp_path, persona_entry(reasoning_effort=effort))


# --- the adapter (FR-002) -----------------------------------------------------


def test_adapter_for_returns_the_antigravity_adapter() -> None:
    """US1-S5: resolved by its own name, `name` is `antigravity`, the executable is `agy`."""
    resolved = adapter_for(AGENT)

    assert type(resolved).__name__ == "AntigravityAdapter"
    assert resolved.name == "antigravity"
    assert resolved.executable == "agy"
    assert _ADAPTERS["antigravity"] is type(resolved)


def attempt(worktree: Path, home: Path, **overrides: Any) -> AttemptContext:
    fields: dict[str, Any] = {
        "epic_id": EPIC,
        "node_id": NODE,
        "attempt": 1,
        "prompt": "Implement US1.\n",
        "worktree_path": str(worktree),
        "home_path": str(home),
        "proxy_url": "http://litellm.test:4000",
        "virtual_key": "sk-virtual-275-us1",
        "model_alias": MODEL,
        "session_id": "9b1f5d4e-3a2c-4f80-9c1a-7e6d5b4a3c99",
        "timeout_s": 60,
        "agent": AGENT,
        "route": "subscription",
        "reasoning_effort": EFFORT,
    }
    return AttemptContext(**(fields | overrides))


def test_the_argv_is_the_exact_launch_with_the_effort_after_the_model(tmp_path: Path) -> None:
    """US1-S6: the exact list, `--effort <level>` straight after the model, and
    the prompt in none of it."""
    context = attempt(tmp_path, tmp_path)

    argv = adapter_for(AGENT)._argv(context)

    assert argv == ARGV_WITH_EFFORT
    assert argv[argv.index("--model") + 1] == MODEL
    assert argv[argv.index("--model") + 2] == "--effort"
    assert context.prompt not in argv
    assert context.prompt not in " ".join(argv)
    assert context.session_id not in " ".join(argv)


def test_the_argv_carries_no_effort_flag_when_none_is_declared(tmp_path: Path) -> None:
    context = attempt(tmp_path, tmp_path, reasoning_effort=None)

    assert adapter_for(AGENT)._argv(context) == ARGV_WITHOUT_EFFORT


@pytest.mark.parametrize("change", [{"reasoning_effort": "minimal"}, {"route": "gateway"}])
def test_an_effort_the_runner_does_not_take_refuses_before_a_child_exists(
    tmp_path: Path, change: dict[str, Any]
) -> None:
    """An effort outside the five levels, or one on another route, is an
    `AdapterError`: the registry refuses both already, and the launch does not
    second-guess it by passing the value through."""
    with pytest.raises(AdapterError, match="effort"):
        adapter_for(AGENT)._argv(attempt(tmp_path, tmp_path, **change))


# --- environment and home, built by the real adapter and policy (FR-003, FR-004)


@dataclass
class StandInBackend:
    """Records the invocation and starts a child that only drains stdin.

    No `agy` is installed and none runs; the child is the test interpreter.
    """

    name: str = "stand-in"
    invocations: list[Any] = field(default_factory=list)

    async def launch(self, invocation: Any) -> asyncio.subprocess.Process:
        self.invocations.append(invocation)
        return await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            "import sys; sys.stdin.buffer.read()",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            cwd=str(invocation.worktree),
            env=invocation.env,
        )


async def run_stand_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **overrides: Any
) -> tuple[Any, StandInBackend]:
    """One attempt through the real adapter and policy, on a worker host that
    carries every secret in `WORKER_ENV`."""
    for name, value in WORKER_ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("PATH", "/stand-in/bin")
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    home = tmp_path / "homes" / EPIC / NODE
    backend = StandInBackend()

    from factory.workgraph.adapter import AntigravityAdapter

    result = await AntigravityAdapter(backend=backend).run_attempt(
        attempt(worktree, home, **overrides), factory_root=tmp_path / ".factory"
    )

    return result, backend


async def test_the_child_environment_is_the_home_and_the_passthrough_and_nothing_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """US1-S7 / FR-003: `HOME`, the pass-through variables and the archive
    directory. No Claude token, no Anthropic variable, no gateway key, no
    `CODEX_HOME` — although the worker carries each of them — and no secret
    value under any name."""
    result, backend = await run_stand_in(tmp_path, monkeypatch, context_window=200000)

    assert result.termination == Termination.COMPLETED
    env = backend.invocations[0].env
    assert env["HOME"] == str(tmp_path / "homes" / EPIC / NODE)
    # `TERM` is absent: the worker does not carry it, and passthrough is
    # passthrough, not invention.
    assert {name: env[name] for name in PASSTHROUGH_ENV if name in env} == {
        "PATH": "/stand-in/bin",
        "LANG": "en_US.UTF-8",
    }
    assert set(env) == {"HOME", "PATH", "LANG", ATTEMPT_ARCHIVE_ENV}
    for name in (
        CLAUDE_CODE_OAUTH_TOKEN,
        "CLAUDE_CODE_MAX_CONTEXT_TOKENS",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_BASE_URL",
        "ANTHROPIC_API_KEY",
        "CODEX_HOME",
        "CODEX_GATEWAY_KEY",
    ):
        assert name not in env
    dumped = str(env)
    for secret in WORKER_ENV.values():
        assert secret not in dumped
    assert "sk-virtual-275-us1" not in dumped
    assert "litellm.test" not in dumped


def test_a_claude_code_subscription_attempt_still_receives_the_token(tmp_path: Path) -> None:
    """US1-S7 / FR-003: the token is Claude Code's, and a Claude Code
    subscription attempt gets it exactly as before — the same worker
    environment an Antigravity attempt gets nothing from."""
    context = attempt(tmp_path, tmp_path, agent="claude-code")

    env = attempt_env(context, environ=WORKER_ENV, routes_through_gateway=False)

    assert env[CLAUDE_CODE_OAUTH_TOKEN] == OAUTH_TOKEN


def test_a_keyring_stage_needs_no_credential_path(tmp_path: Path) -> None:
    """FR-003: the runner's credential is the desktop keyring, which Ergane
    never reads, so its stage carries no path and the policy does not refuse."""
    stage = adapter_for(AGENT)._credential(attempt(tmp_path, tmp_path))

    assert stage.gateway is False
    assert stage.keyring is True
    assert stage.path is None


async def test_the_seeded_home_holds_the_git_identity_and_no_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """US1-S8 / FR-004: `.gitconfig` carries the salvage identity, and it is
    the only file the attempt put in the home — no credential file of any
    runner (constitution II: the difference, not the directory listing)."""
    home = tmp_path / "homes" / EPIC / NODE
    before = set(tmp_path.rglob("*"))

    await run_stand_in(tmp_path, monkeypatch)

    added = set(tmp_path.rglob("*")) - before
    assert {path.relative_to(home) for path in added if home in path.parents} == {
        Path(".gitconfig")
    }
    config = (home / ".gitconfig").read_text(encoding="utf-8")
    assert "Ergane Factory" in config
    assert "factory@ergane.invalid" in config
