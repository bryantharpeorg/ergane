"""A Claude Code builder on the subscription route may declare its effort (D-085).

Before this, `reasoning_effort` was Codex-only: a Claude builder ran at whatever
the CLI defaulted to for its model, which for Claude Haiku 5.5 is `medium`, and
the registry refused any attempt to say otherwise. The persona now declares one
of Claude Code's own levels and the adapter passes it as `--effort <level>`.
Gateway Claude builders, the judge, and every Codex rule are unchanged, and a
persona that declares nothing launches with the same argv as before.
"""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

from factory.config import CLAUDE_CODE_EFFORTS, ConfigError, _build_persona
from factory.usage.models import Termination
from factory.workgraph.adapter import AdapterError, ClaudeCodeAdapter
from factory.workgraph.models import AttemptContext
from tests.stub_agent import last_invocation, write_control
from tests.test_subscription_routing import (  # noqa: F401  (pytest fixtures)
    CLI_ALIAS,
    SUBSCRIPTION,
    _attempt_context,
    _stub_operator_home,
    adapter,
    factory_root,
    stub_home,
    worktree,
)


def declaration(**changes):
    return dict(agent="claude-code", route="subscription", model="claude-haiku-5-5",
                fallback=None, timeout=14400, write_scope="worktree",
                needs_worktree=True, **changes)


@pytest.mark.parametrize("effort", sorted(CLAUDE_CODE_EFFORTS))
def test_a_claude_subscription_builder_may_declare_a_claude_effort(effort, tmp_path):
    persona = _build_persona(tmp_path / "personas.yaml", "haiku-implementer",
                             declaration(reasoning_effort=effort))
    assert persona.agent == "claude-code"
    assert persona.route == "subscription"
    assert persona.reasoning_effort == effort


def test_the_legacy_subscription_agent_spelling_may_declare_one_too(tmp_path):
    entry = declaration(reasoning_effort="xhigh")
    entry.update(agent="subscription")
    del entry["route"]
    persona = _build_persona(tmp_path / "personas.yaml", "implementer", entry)
    assert (persona.agent, persona.route, persona.reasoning_effort) == (
        "claude-code", "subscription", "xhigh")


@pytest.mark.parametrize("effort", ["none", "minimal", "extra high", "", True, 1, [], {}])
def test_a_level_claude_code_does_not_accept_refuses_at_the_registry(effort, tmp_path):
    # `none` and `minimal` are Codex levels; `claude --effort` rejects them.
    with pytest.raises(ConfigError, match="reasoning_effort"):
        _build_persona(tmp_path / "personas.yaml", "haiku-implementer",
                       declaration(reasoning_effort=effort))


def test_a_claude_gateway_builder_still_refuses_an_effort(tmp_path):
    entry = declaration(reasoning_effort="xhigh")
    entry.update(route="gateway")
    with pytest.raises(ConfigError, match="reasoning_effort"):
        _build_persona(tmp_path / "personas.yaml", "implementer", entry)


def test_a_persona_without_an_effort_is_unchanged(tmp_path):
    persona = _build_persona(tmp_path / "personas.yaml", "haiku-implementer", declaration())
    assert persona.reasoning_effort is None


def _context(factory_root: Path, **changes) -> AttemptContext:
    context = _attempt_context(factory_root=factory_root, persona=SUBSCRIPTION,
                               model_alias=CLI_ALIAS)
    return replace(context, **changes)


def test_argv_carries_the_declared_effort_beside_the_model(factory_root):
    argv = ClaudeCodeAdapter()._argv(_context(factory_root, reasoning_effort="xhigh"))
    assert argv.count("--effort") == 1
    assert argv[argv.index("--effort") + 1] == "xhigh"
    assert argv[argv.index("--model") + 1] == CLI_ALIAS
    assert "--session-id" in argv


def test_argv_without_an_effort_is_the_argv_it_always_was(factory_root):
    context = _context(factory_root)
    assert context.reasoning_effort is None
    assert ClaudeCodeAdapter()._argv(context) == [
        "claude", "-p", "--dangerously-skip-permissions",
        "--model", CLI_ALIAS, "--session-id", context.session_id,
    ]


@pytest.mark.parametrize("change", [
    {"agent": "claude-code", "route": "gateway"},
    {"reasoning_effort": "minimal"},
    {"reasoning_effort": "guess"},
    {"reasoning_effort": True},
])
def test_a_direct_attempt_cannot_bypass_the_registry(factory_root, change):
    context = _context(factory_root, reasoning_effort="xhigh")
    with pytest.raises(AdapterError, match="reasoning effort"):
        ClaudeCodeAdapter()._argv(replace(context, **change))


async def test_the_launched_child_receives_the_effort(
    adapter, factory_root, worktree, stub_home, tmp_path, monkeypatch,  # noqa: F811
):
    _stub_operator_home(tmp_path, monkeypatch)
    monkeypatch.setenv("PATH", os.environ["PATH"])
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    monkeypatch.setenv("TERM", "dumb")
    write_control(stub_home)

    result = await adapter.run_attempt(_context(factory_root, reasoning_effort="xhigh"),
                                       factory_root=factory_root)

    assert result.termination == Termination.COMPLETED
    invocation = last_invocation(worktree)
    assert invocation.flag("--effort") == "xhigh"
    assert invocation.flag("--model") == CLI_ALIAS
