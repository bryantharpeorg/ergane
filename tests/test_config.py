"""Persona registry loading and validation.

Covers data-model.md § Persona and research R8: the shipped `personas.yaml`
parses, the verifier persona is keyless, `write_scope` is a closed enum, and the
agent/model consistency rules are enforced.

Amended by 005 (research R8): an optional `timeout` field — the attempt
wall-clock default an agent-backed persona resolves, so no timeout is ever
hardcoded (FR-010). It mirrors the model rule in both directions: required of
nothing, forbidden on deterministic personas.

Written before `factory/config.py` exists (T006 precedes T009): until the loader
lands, every test here fails at import.
"""

from __future__ import annotations

import asyncio
import dataclasses
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from factory.config import ConfigError, Persona, WriteScope, load_personas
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

REPO_ROOT = Path(__file__).resolve().parents[1]
SHIPPED_REGISTRY = REPO_ROOT / "personas.yaml"

EXPECTED_PERSONAS = {
    "architect",
    "implementer",
    "verifier",
    "judge",
    "debugger",
    "researcher",
    # Added 2026-08-13 (operator): the opt-in Opus rung for a story that has
    # already proved stubborn. This set is a membership assertion, not a dial —
    # the shipped registry is the operator's to extend, and pinning its *size*
    # is what `ci/test-suite-pins-the-operator-dial` is about (037 hit the same
    # class on `implementer.context_window`). Adding a persona should be a
    # one-line edit here, never a red trunk.
    "closer",
    # Added 2026-08-20 (operator): the subscription-routed Opus rung. Same
    # model as `closer`, different route — `agent: subscription`, so it mints
    # no virtual key. The edit this set asks for was not made when the registry
    # gained it, which is what left the trunk red; see
    # `tests/test_controlplane_verify_us1.py` for the other half of that miss.
    "opus-closer",
    "canary-implementer",
}

# Fields removed by D-021; budget enforcement returns with spec 004.
DEFERRED_FIELDS = ("budget_usd", "breach_policy")


def _entry(**overrides: object) -> dict[str, object]:
    """A minimal valid LLM-persona entry, overridable per test."""
    entry: dict[str, object] = {
        "agent": "claude-code",
        "model": "anthropic/CHANGEME",
        "fallback": None,
        "skills": [],
        "write_scope": "worktree",
        "needs_worktree": True,
    }
    entry.update(overrides)
    return entry


def _write_registry(tmp_path: Path, personas: dict[str, object]) -> Path:
    path = tmp_path / "personas.yaml"
    path.write_text(yaml.safe_dump(personas), encoding="utf-8")
    return path


# --- shipped registry ------------------------------------------------------


def test_shipped_registry_ships_every_expected_persona() -> None:
    registry = load_personas(SHIPPED_REGISTRY)

    assert set(registry) == EXPECTED_PERSONAS
    assert all(isinstance(persona, Persona) for persona in registry.values())
    assert all(name == persona.name for name, persona in registry.items())


def test_load_personas_defaults_to_shipped_registry() -> None:
    assert set(load_personas()) == EXPECTED_PERSONAS


def test_verifier_is_deterministic_and_keyless() -> None:
    verifier = load_personas(SHIPPED_REGISTRY)["verifier"]

    assert verifier.agent == "none"
    assert verifier.model is None
    assert verifier.fallback is None
    assert verifier.is_llm is False


def test_llm_personas_resolve_a_model() -> None:
    registry = load_personas(SHIPPED_REGISTRY)

    llm_personas = [p for p in registry.values() if p.name != "verifier"]
    assert llm_personas, "shipped registry should contain LLM personas"
    for persona in llm_personas:
        assert persona.is_llm is True
        assert persona.agent != "none"
        assert isinstance(persona.model, str) and persona.model


def test_shipped_write_scopes_are_enum_members() -> None:
    registry = load_personas(SHIPPED_REGISTRY)

    for persona in registry.values():
        assert isinstance(persona.write_scope, WriteScope)
    assert {s.value for s in WriteScope} == {"worktree", "docs", "read"}
    assert registry["implementer"].write_scope is WriteScope.WORKTREE
    assert registry["architect"].write_scope is WriteScope.DOCS
    assert registry["verifier"].write_scope is WriteScope.READ


def test_skills_are_an_immutable_tuple() -> None:
    registry = load_personas(SHIPPED_REGISTRY)

    assert registry["verifier"].skills == ()
    assert isinstance(registry["implementer"].skills, tuple)
    assert all(isinstance(skill, str) for skill in registry["implementer"].skills)


def test_persona_is_frozen() -> None:
    persona = load_personas(SHIPPED_REGISTRY)["implementer"]

    with pytest.raises(dataclasses.FrozenInstanceError):
        persona.model = "anthropic/other"  # type: ignore[misc]


def test_persona_carries_no_deferred_budget_fields() -> None:
    persona = load_personas(SHIPPED_REGISTRY)["implementer"]

    for field in DEFERRED_FIELDS:
        assert not hasattr(persona, field), f"{field} is deferred to spec 004 (D-021)"


# --- validation ------------------------------------------------------------


@pytest.mark.parametrize("missing", ["agent", "write_scope", "needs_worktree"])
def test_missing_required_field_is_rejected(tmp_path: Path, missing: str) -> None:
    entry = _entry()
    del entry[missing]

    with pytest.raises(ConfigError) as excinfo:
        load_personas(_write_registry(tmp_path, {"implementer": entry}))

    assert missing in str(excinfo.value)
    assert "implementer" in str(excinfo.value)


def test_optional_fields_may_be_omitted(tmp_path: Path) -> None:
    entry = _entry()
    del entry["fallback"]
    del entry["skills"]

    persona = load_personas(_write_registry(tmp_path, {"implementer": entry}))["implementer"]

    assert persona.fallback is None
    assert persona.skills == ()


def test_unknown_write_scope_is_rejected(tmp_path: Path) -> None:
    registry = {"implementer": _entry(write_scope="everything")}

    with pytest.raises(ConfigError) as excinfo:
        load_personas(_write_registry(tmp_path, registry))

    assert "write_scope" in str(excinfo.value)
    assert "everything" in str(excinfo.value)


def test_llm_persona_without_a_model_is_rejected(tmp_path: Path) -> None:
    registry = {"implementer": _entry(model=None)}

    with pytest.raises(ConfigError) as excinfo:
        load_personas(_write_registry(tmp_path, registry))

    assert "model" in str(excinfo.value)


def test_llm_persona_with_model_key_absent_is_rejected(tmp_path: Path) -> None:
    entry = _entry()
    del entry["model"]

    with pytest.raises(ConfigError):
        load_personas(_write_registry(tmp_path, {"implementer": entry}))


def test_deterministic_persona_with_a_model_is_rejected(tmp_path: Path) -> None:
    registry = {
        "verifier": _entry(
            agent="none",
            model="anthropic/CHANGEME",
            write_scope="read",
        )
    }

    with pytest.raises(ConfigError) as excinfo:
        load_personas(_write_registry(tmp_path, registry))

    assert "model" in str(excinfo.value)
    assert "verifier" in str(excinfo.value)


def test_deterministic_persona_with_a_fallback_is_rejected(tmp_path: Path) -> None:
    registry = {
        "verifier": _entry(
            agent="none",
            model=None,
            fallback="local/CHANGEME",
            write_scope="read",
        )
    }

    with pytest.raises(ConfigError) as excinfo:
        load_personas(_write_registry(tmp_path, registry))

    assert "fallback" in str(excinfo.value)


# --- timeout (research R8) -------------------------------------------------


def test_shipped_agent_backed_personas_declare_a_timeout() -> None:
    """R8: the registry is where an attempt's wall-clock default lives, so
    every persona that can run an agent resolves one — and the deterministic
    persona resolves none.
    """
    registry = load_personas(SHIPPED_REGISTRY)

    for persona in registry.values():
        if persona.is_llm:
            assert isinstance(persona.timeout_s, int), f"{persona.name} declares no timeout"
            assert not isinstance(persona.timeout_s, bool)
            assert persona.timeout_s > 0
        else:
            assert persona.timeout_s is None


def test_timeout_loads_as_seconds(tmp_path: Path) -> None:
    persona = load_personas(_write_registry(tmp_path, {"implementer": _entry(timeout=3600)}))[
        "implementer"
    ]

    assert persona.timeout_s == 3600


def test_timeout_may_be_omitted(tmp_path: Path) -> None:
    persona = load_personas(_write_registry(tmp_path, {"implementer": _entry()}))["implementer"]

    assert persona.timeout_s is None


def test_explicit_null_timeout_reads_as_absent(tmp_path: Path) -> None:
    """`timeout: null` is how an operator spells "not applicable", exactly as
    `fallback: null` already does.
    """
    registry = {"implementer": _entry(timeout=None)}

    persona = load_personas(_write_registry(tmp_path, registry))["implementer"]

    assert persona.timeout_s is None


@pytest.mark.parametrize("bad", [0, -1, -3600, 1.5, "3600", True, [3600], {}])
def test_non_positive_integer_timeout_is_rejected(tmp_path: Path, bad: object) -> None:
    """Seconds, and a real count of them: zero and negatives are unrunnable,
    and a bool or a stringified number is a typo the loader must not coerce.
    """
    registry = {"implementer": _entry(timeout=bad)}

    with pytest.raises(ConfigError) as excinfo:
        load_personas(_write_registry(tmp_path, registry))

    assert "timeout" in str(excinfo.value)
    assert "implementer" in str(excinfo.value)


def test_deterministic_persona_with_a_timeout_is_rejected(tmp_path: Path) -> None:
    """Mirrors the model rule: a persona that runs no agent has no attempt to
    bound, so a timeout on it is a registry mistake, not a harmless extra.
    """
    registry = {
        "verifier": _entry(
            agent="none",
            model=None,
            timeout=3600,
            write_scope="read",
        )
    }

    with pytest.raises(ConfigError) as excinfo:
        load_personas(_write_registry(tmp_path, registry))

    assert "timeout" in str(excinfo.value)
    assert "verifier" in str(excinfo.value)


# --- context window (US4, FR-009..011) ----------------------------------------


def test_context_window_loads_as_positive_integer(tmp_path: Path) -> None:
    persona = load_personas(_write_registry(tmp_path, {"implementer": _entry(context_window=128000)}))[
        "implementer"
    ]

    assert persona.context_window == 128000


def test_context_window_may_be_omitted(tmp_path: Path) -> None:
    persona = load_personas(_write_registry(tmp_path, {"implementer": _entry()}))["implementer"]

    assert persona.context_window is None


def test_explicit_null_context_window_reads_as_absent(tmp_path: Path) -> None:
    """`context_window: null` spells "not applicable", exactly as
    `fallback: null` already does.
    """
    registry = {"implementer": _entry(context_window=None)}

    persona = load_personas(_write_registry(tmp_path, registry))["implementer"]

    assert persona.context_window is None


@pytest.mark.parametrize("bad", [0, -1, -128000, 1.5, "128000", True, [128000], {}])
def test_non_positive_integer_context_window_is_rejected(tmp_path: Path, bad: object) -> None:
    registry = {"implementer": _entry(context_window=bad)}

    with pytest.raises(ConfigError) as excinfo:
        load_personas(_write_registry(tmp_path, registry))

    assert "context_window" in str(excinfo.value)
    assert "implementer" in str(excinfo.value)


def test_deterministic_persona_with_a_context_window_is_rejected(tmp_path: Path) -> None:
    """Mirrors the timeout rule: a persona that runs no agent has no
    environment to put the variable in.
    """
    registry = {
        "verifier": _entry(
            agent="none",
            model=None,
            context_window=128000,
            write_scope="read",
        )
    }

    with pytest.raises(ConfigError) as excinfo:
        load_personas(_write_registry(tmp_path, registry))

    assert "context_window" in str(excinfo.value)
    assert "verifier" in str(excinfo.value)


def test_context_window_s_in_yaml_is_rejected_as_an_unknown_field(tmp_path: Path) -> None:
    """The YAML key is `context_window`; `context_window_s` would be the
    loaded attribute's name. Unknown-field rejection keeps the two from
    silently diverging.
    """
    registry = {"implementer": _entry(context_window_s=128000)}

    with pytest.raises(ConfigError) as excinfo:
        load_personas(_write_registry(tmp_path, registry))

    assert "context_window_s" in str(excinfo.value)
    assert "unknown" in str(excinfo.value)
    assert "implementer" in str(excinfo.value)


# --- output tokens -------------------------------------------------------------


@pytest.mark.parametrize("declared, loaded", [({"max_output_tokens": 64000}, 64000),
                                              ({"max_output_tokens": None}, None), ({}, None)])
def test_max_output_tokens_is_an_optional_persona_field(
    tmp_path: Path, declared: dict, loaded: int | None
) -> None:
    """The registry names the model, so it is where a model's reply is sized."""
    registry = {"implementer": _entry(**declared)}

    persona = load_personas(_write_registry(tmp_path, registry))["implementer"]

    assert persona.max_output_tokens == loaded


@pytest.mark.parametrize("bad", [0, -1, 1.5, "64000", True, [64000], {}])
def test_a_max_output_tokens_that_is_no_count_is_rejected(tmp_path: Path, bad: object) -> None:
    registry = {"implementer": _entry(max_output_tokens=bad)}

    with pytest.raises(ConfigError, match="'implementer'.*'max_output_tokens'"):
        load_personas(_write_registry(tmp_path, registry))


def test_deterministic_persona_with_max_output_tokens_is_rejected(tmp_path: Path) -> None:
    registry = {
        "verifier": _entry(agent="none", model=None, max_output_tokens=64000, write_scope="read")
    }

    with pytest.raises(ConfigError, match="'verifier'.*'max_output_tokens' must be null"):
        load_personas(_write_registry(tmp_path, registry))


def test_timeout_s_in_yaml_is_rejected_as_an_unknown_field(tmp_path: Path) -> None:
    """The YAML key is `timeout`; `timeout_s` is the loaded attribute's name.
    Unknown-field rejection is what keeps the two from silently diverging.
    """
    registry = {"implementer": _entry(timeout_s=3600)}

    with pytest.raises(ConfigError) as excinfo:
        load_personas(_write_registry(tmp_path, registry))

    assert "timeout_s" in str(excinfo.value)
    assert "unknown" in str(excinfo.value)
    assert "implementer" in str(excinfo.value)


# --- 275-US1: a persona can name the Antigravity runner ----------------------
#
# Everything above this line is the module as it was. Below are new functions
# only (the operator's answer of 2026-12-06): the plan's own new module had no
# hosted timing observation.

ANTIGRAVITY = "antigravity"
ANTIGRAVITY_MODEL = "gemini-4-neon"
ANTIGRAVITY_EPIC = "275-an-antigravity-builder-runs-one-story-at-a-time"
ANTIGRAVITY_HOME = f"homes/{ANTIGRAVITY_EPIC}/us1"
CLAUDE_TEST_TOKEN = "sk-ant-oat-must-stay-with-claude-code"

#: The launch, exactly as US1-S6 writes it. `--effort <level>` goes straight
#: after the model when the persona declares one, and nowhere else.
ANTIGRAVITY_ARGV = [
    "agy",
    "-p=",
    "--input-format",
    "stream-json",
    "--output-format",
    "stream-json",
    "--model",
    ANTIGRAVITY_MODEL,
    "--dangerously-skip-permissions",
    "--disable-slash-commands",
    "--print-timeout",
    "0s",
]

#: A worker host carrying every secret the launch must not forward.
ANTIGRAVITY_WORKER_ENV = {
    CLAUDE_CODE_OAUTH_TOKEN: CLAUDE_TEST_TOKEN,
    "LITELLM_MASTER_KEY": "sk-master-must-never-reach-an-agent",
    "TELEGRAM_BOT_TOKEN": "1234567:telegram-token-must-never-reach-an-agent",
    "CODEX_HOME": "/operator/codex-home",
}


def _antigravity_entry(**overrides: Any) -> dict[str, Any]:
    """The registry entry US1-S1 names; one field changes per override."""
    fields: dict[str, Any] = {
        "agent": ANTIGRAVITY,
        "route": "subscription",
        "model": ANTIGRAVITY_MODEL,
        "reasoning_effort": "high",
        "write_scope": "worktree",
        "needs_worktree": True,
        "timeout": 14400,
    }
    return fields | overrides


def _antigravity_refusal(tmp_path: Path, entry: dict[str, Any]) -> str:
    with pytest.raises(ConfigError) as caught:
        load_personas(_write_registry(tmp_path, {"antigravity-implementer": entry}))
    return str(caught.value)


def _antigravity_attempt(worktree: Path, home: Path, **overrides: Any) -> AttemptContext:
    fields: dict[str, Any] = {
        "epic_id": ANTIGRAVITY_EPIC,
        "node_id": "us1",
        "attempt": 1,
        "prompt": "Implement US1.\n",
        "worktree_path": str(worktree),
        "home_path": str(home),
        "proxy_url": "http://litellm.test:4000",
        "virtual_key": "sk-virtual-275-us1",
        "model_alias": ANTIGRAVITY_MODEL,
        "session_id": "9b1f5d4e-3a2c-4f80-9c1a-7e6d5b4a3c99",
        "timeout_s": 60,
        "agent": ANTIGRAVITY,
        "route": "subscription",
        "reasoning_effort": "high",
    }
    return AttemptContext(**(fields | overrides))


@dataclasses.dataclass
class _AntigravityStandIn:
    """A backend that records the invocation and starts a child that only drains stdin.

    No `agy` is installed and none runs: the child is the test interpreter.
    """

    name: str = "stand-in"
    invocations: list[Any] = dataclasses.field(default_factory=list)

    async def launch(self, invocation: Any) -> asyncio.subprocess.Process:
        self.invocations.append(invocation)
        return await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            "import os, sys; f = open(os.path.join(os.environ['ATTEMPT_ARCHIVE'], 'antigravity-events.jsonl'), 'w'); sys.stdin.buffer.read(); f.write('{\"type\":\"result\",\"result\":{\"status\":\"SUCCESS\"}}\\n'); f.close()",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            cwd=str(invocation.worktree),
            env=invocation.env,
        )


async def _run_antigravity_stand_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **overrides: Any
) -> tuple[Any, _AntigravityStandIn]:
    """One attempt through the real adapter and shared policy, on a worker host
    that carries every secret in `ANTIGRAVITY_WORKER_ENV`."""
    from factory.workgraph.adapter import AntigravityAdapter

    for name, value in ANTIGRAVITY_WORKER_ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("PATH", "/stand-in/bin")
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    backend = _AntigravityStandIn()

    result = await AntigravityAdapter(backend=backend).run_attempt(
        _antigravity_attempt(worktree, tmp_path / ANTIGRAVITY_HOME, **overrides),
        factory_root=tmp_path / ".factory",
    )

    return result, backend


def test_antigravity_persona_loads_on_the_subscription_route(tmp_path: Path) -> None:
    """US1-S1: the persona loads, and its effective route is `subscription`."""
    personas = load_personas(_write_registry(tmp_path, {"antigravity-implementer": _antigravity_entry()}))

    assert personas["antigravity-implementer"].route == "subscription"


@pytest.mark.parametrize("route", ["gateway", None])
def test_antigravity_persona_on_any_other_route_is_refused(tmp_path: Path, route: Any) -> None:
    """US1-S2: `route: gateway`, and no `route` at all (which derives to the
    gateway), are each refused naming the runner and the one route it takes."""
    entry = _antigravity_entry()
    if route is None:
        del entry["route"]
    else:
        entry["route"] = route

    assert "agent 'antigravity' runs only on route 'subscription'" in _antigravity_refusal(tmp_path, entry)


@pytest.mark.parametrize("model", ["gpt-5", "claude-sonnet-5-5", "gemini", "Gemini-4-neon"])
def test_antigravity_persona_whose_model_is_not_gemini_is_refused(
    tmp_path: Path, model: str
) -> None:
    """US1-S3: the model must start with `gemini-`, and the refusal names the model."""
    message = _antigravity_refusal(tmp_path, _antigravity_entry(model=model))

    assert model in message
    assert "gemini-" in message


def test_antigravity_persona_with_a_fallback_is_refused(tmp_path: Path) -> None:
    """FR-001: the runner has no fallback model."""
    assert "fallback" in _antigravity_refusal(tmp_path, _antigravity_entry(fallback="gemini-4-other"))


@pytest.mark.parametrize("effort", ["low", "medium", "high", "xhigh", "max"])
def test_antigravity_persona_accepts_each_listed_effort_and_no_effort(
    tmp_path: Path, effort: str
) -> None:
    registry = {"antigravity-implementer": _antigravity_entry(reasoning_effort=effort)}
    loaded = load_personas(_write_registry(tmp_path, registry))["antigravity-implementer"].reasoning_effort
    del registry["antigravity-implementer"]["reasoning_effort"]
    unlisted = load_personas(_write_registry(tmp_path, registry))["antigravity-implementer"]

    assert loaded == effort
    assert unlisted.reasoning_effort is None


@pytest.mark.parametrize("effort", ["none", "minimal", "ultra", "", True, 1])
def test_antigravity_persona_with_an_unlisted_effort_is_refused(tmp_path: Path, effort: Any) -> None:
    """US1-S4: an effort outside the five levels is refused at load."""
    assert "reasoning_effort" in _antigravity_refusal(tmp_path, _antigravity_entry(reasoning_effort=effort))


def test_adapter_for_antigravity_returns_the_antigravity_adapter() -> None:
    """US1-S5: `name` is `antigravity` and the executable is `agy`."""
    resolved = adapter_for(ANTIGRAVITY)

    assert _ADAPTERS["antigravity"] is type(resolved)
    assert type(resolved).__name__ == "AntigravityAdapter"
    assert resolved.name == "antigravity"
    assert resolved.executable == "agy"


def test_antigravity_argv_is_the_exact_launch_with_the_effort_after_the_model(tmp_path: Path) -> None:
    """US1-S6: the exact list, `--effort high` straight after the model, and
    the prompt in none of it."""
    context = _antigravity_attempt(tmp_path, tmp_path)

    argv = adapter_for(ANTIGRAVITY)._argv(context)

    assert argv == ANTIGRAVITY_ARGV[:8] + ["--effort", "high"] + ANTIGRAVITY_ARGV[8:]
    assert context.prompt not in argv
    assert context.prompt not in " ".join(argv)


def test_antigravity_argv_carries_no_effort_flag_when_none_is_declared(tmp_path: Path) -> None:
    context = _antigravity_attempt(tmp_path, tmp_path, reasoning_effort=None)

    assert adapter_for(ANTIGRAVITY)._argv(context) == ANTIGRAVITY_ARGV


def test_antigravity_argv_refuses_an_effort_the_runner_does_not_take(tmp_path: Path) -> None:
    """An effort outside the five levels is an `AdapterError` before a child
    exists; the registry refuses it already, and the launch does not pass it
    through."""
    context = _antigravity_attempt(tmp_path, tmp_path, reasoning_effort="minimal")

    with pytest.raises(AdapterError, match="effort"):
        adapter_for(ANTIGRAVITY)._argv(context)


async def test_antigravity_child_environment_is_the_home_and_passthrough_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """US1-S7 / FR-003: `HOME`, the pass-through variables and the archive
    directory. No Claude token, no Anthropic variable, no gateway key, no
    `CODEX_HOME` — although the worker carries each of them."""
    # Passed through too, and set or not by whichever shell runs the suite.
    monkeypatch.delenv("TERM", raising=False)
    result, backend = await _run_antigravity_stand_in(tmp_path, monkeypatch, context_window=200000)

    assert result.termination == Termination.COMPLETED
    env = backend.invocations[0].env
    assert env["HOME"] == str(tmp_path / ANTIGRAVITY_HOME)
    assert {name: env[name] for name in PASSTHROUGH_ENV if name in env} == {
        "PATH": "/stand-in/bin",
        "LANG": "en_US.UTF-8",
    }
    assert set(env) == {"HOME", "PATH", "LANG", ATTEMPT_ARCHIVE_ENV}
    for name in (
        CLAUDE_CODE_OAUTH_TOKEN,
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_BASE_URL",
        "ANTHROPIC_API_KEY",
        "CODEX_HOME",
    ):
        assert name not in env
    for secret in (*ANTIGRAVITY_WORKER_ENV.values(), "sk-virtual-275-us1"):
        assert secret not in str(env)


def test_claude_code_subscription_attempt_still_receives_the_token(tmp_path: Path) -> None:
    """US1-S7 / FR-003: the token is Claude Code's, and a Claude Code
    subscription attempt gets it exactly as before — from the same worker
    environment an Antigravity attempt gets nothing from."""
    context = _antigravity_attempt(tmp_path, tmp_path, agent="claude-code")

    env = attempt_env(context, environ=ANTIGRAVITY_WORKER_ENV, routes_through_gateway=False)

    assert env[CLAUDE_CODE_OAUTH_TOKEN] == CLAUDE_TEST_TOKEN


def test_antigravity_credential_stage_needs_no_credential_path(tmp_path: Path) -> None:
    """FR-003: the runner's credential is the desktop keyring, which Ergane
    never reads, so its stage carries no path."""
    stage = adapter_for(ANTIGRAVITY)._credential(_antigravity_attempt(tmp_path, tmp_path))

    assert stage.keyring is True
    assert stage.path is None


async def test_antigravity_seeded_home_holds_the_git_identity_and_no_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """US1-S8 / FR-004: `.gitconfig` carries the git identity, and it is the
    only file the attempt put in the home (constitution II: the difference,
    not the directory listing)."""
    before = set(tmp_path.rglob("*"))

    result, _ = await _run_antigravity_stand_in(tmp_path, monkeypatch)

    home = tmp_path / ANTIGRAVITY_HOME
    added = set(tmp_path.rglob("*")) - before
    assert result.termination == Termination.COMPLETED
    assert {path.relative_to(home) for path in added if home in path.parents} == {Path(".gitconfig")}
    config = (home / ".gitconfig").read_text(encoding="utf-8")
    assert "Ergane Factory" in config
    assert "factory@ergane.invalid" in config
