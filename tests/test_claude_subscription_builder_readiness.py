"""A Claude subscription builder has no credential owner to admit.

Builder readiness checks the attempt's credential owner before the adapter runs
(195-US4). A durable owner exists for one runner only: a Codex subscription
attempt holds the worker's owner lease, carries its admission in the launch
context, and hands the rotated credential back to the owner when it ends
(180, 252-US4). A Claude subscription attempt has no lease. It authenticates
with the worker's long-lived `CLAUDE_CODE_OAUTH_TOKEN`, or with the per-node
copy of the host login when no token is set (125). So the workflow never
attaches an owner admission to it, production installs no owner provider, and
readiness used to record the missing owner as `unavailable`. That refused every
claude-code/subscription builder (including `opus-closer`) as a non-retryable
BUILDER_READINESS_REFUSAL before its agent started. Of 276 readiness receipts on
the live host, none was claude-code/subscription.

The fix gives that case the answer gateway already gets: no durable owner, so
the check is not applicable. These tests pin the Claude case alongside the
Codex case, which must still refuse when its owner is missing, and the gateway
case, which is unchanged.

Readiness also looked on `PATH` for an executable named after the runner, and no
binary is called `claude-code`: the adapter starts `claude`. Every Claude builder
on a host without a hand-made `claude-code` link was refused before launch. The
last tests here hold the frozen requirement to the name the adapter starts.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from temporalio.exceptions import ApplicationError

from factory.activities import agent_activities
from factory.supervision import worker_readiness
from factory.supervision.units import CODEX_BOOTSTRAP_SOURCE_ENV, CODEX_OWNER_PATH_ENV
from factory.workgraph.adapter import _ADAPTERS, DEFAULT_EXECUTABLE

#: The two paths a worker declares for its Codex builders (161, D-137).
_DECLARATION = (CODEX_OWNER_PATH_ENV, CODEX_BOOTSTRAP_SOURCE_ENV)


def _requirements(runner: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "policy_version": "builder-readiness-v1",
        "config_fingerprint": "a" * 64,
        "standards_fingerprint": "b" * 64,
        "standards": "",
        "required_tools": (runner,),
        "runners": {"us1": runner},
        "diff_bound": 100,
    }


def _context(agent: str, route: str, requirements: dict[str, Any]) -> SimpleNamespace:
    return SimpleNamespace(
        epic_id="epic",
        node_id="us1",
        attempt=1,
        prompt="prompt",
        worktree_path="/tmp/worktree",
        home_path="/tmp/home",
        proxy_url="http://proxy",
        virtual_key="sk-virtual",
        model_alias="model",
        session_id="session",
        timeout_s=1,
        target_repo="",
        agent=agent,
        route=route,
        invocation_id="invocation",
        readiness_requirements=requirements,
        # The workflow attaches an owner admission to Codex attempts only.
        owner_admission=None,
    )


def _boot() -> SimpleNamespace:
    return SimpleNamespace(
        observed_host_id="host-a",
        boot_identity="boot-a",
        deployment_identity="deploy-host-a",
    )


def _receipt(agent: str, route: str):
    requirements = _requirements(agent)
    return worker_readiness.check_builder_requirements(
        requirements,
        _context(agent, route, requirements),
        boot=_boot(),
        observed=worker_readiness.ObservedBuilderHost(
            config_fingerprint=requirements["config_fingerprint"],
            executable_identities={agent: "present"},
        ),
        owner_state=None,
        delivery_id="delivery-1",
    )


def _owner_check(receipt):
    [check] = [c for c in receipt.checks if c.check_id == "owner-admission"]
    return check


def test_a_claude_subscription_builder_has_no_owner_to_admit(monkeypatch) -> None:
    monkeypatch.setattr(worker_readiness, "builder_owner_provider", None)

    receipt = _receipt("claude-code", "subscription")

    check = _owner_check(receipt)
    assert check.status == "not_applicable", check
    assert "no durable owner" in check.reason, check.reason
    assert worker_readiness.builder_readiness_refusal(receipt) is None
    assert all(
        c.status in {"satisfied", "not_applicable"} for c in receipt.checks
    ), receipt.checks


@pytest.mark.parametrize("declared", [(), (CODEX_OWNER_PATH_ENV,), _DECLARATION])
async def test_a_codex_subscription_builder_without_its_owner_still_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, declared: tuple[str, ...]
) -> None:
    """Through the activity a dispatch runs. What it raises is all an operator is
    shown, and the reason used to be withheld as credential-bearing (D-137)."""
    monkeypatch.setattr(worker_readiness, "builder_owner_provider", None)
    monkeypatch.setattr(worker_readiness, "worker_boot_provider", _boot)
    monkeypatch.setattr(agent_activities, "factory_root", lambda: tmp_path)
    for name in _DECLARATION:
        monkeypatch.delenv(name, raising=False)
    for name in declared:
        monkeypatch.setenv(name, str(tmp_path / name))
    _host_with(tmp_path, monkeypatch, "codex")
    requirements = _requirements("codex")

    with pytest.raises(ApplicationError) as refused:
        await agent_activities.run_agent_attempt(_context("codex", "subscription", requirements))

    refusal = str(refused.value)
    assert "owner-admission=" in refusal, refusal
    assert "credential-bearing reason is unavailable" not in refusal
    if declared == _DECLARATION:
        assert "was not admitted to the codex login its worker declares" in refusal
    else:
        assert all(name in refusal for name in _DECLARATION), refusal
        assert f"declares {'only one of them' if declared else 'neither'}" in refusal
        assert "No builder uses the operator's own Codex login" in refusal


def test_a_gateway_builder_is_unchanged(monkeypatch) -> None:
    monkeypatch.setattr(worker_readiness, "builder_owner_provider", None)

    for agent in ("claude-code", "codex"):
        receipt = _receipt(agent, "gateway")
        check = _owner_check(receipt)
        assert check.status == "not_applicable", (agent, check)
        assert check.reason == "gateway route has no durable owner"
        assert worker_readiness.builder_readiness_refusal(receipt) is None


# --- the executable the adapter starts, not the runner's name --------------------


def _freeze(tmp_path: Path, agent: str) -> dict[str, Any]:
    target = tmp_path / "target"
    target.mkdir()
    (target / "ergane.yaml").write_text(
        "version: 1\nruntime: python\ncompleteness: opt_out\ngates:\n  lint: ruff check\n",
        encoding="utf-8",
    )
    return worker_readiness.freeze_builder_requirements(
        SimpleNamespace(
            target_repo=str(target),
            nodes=[SimpleNamespace(id="us1", persona="implementer")],
        ),
        registry={"implementer": SimpleNamespace(agent=agent)},
        rung_personas=(),
    )


def _host_with(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    """A `PATH` holding exactly these executables."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in names:
        tool = bin_dir / name
        tool.write_text("#!/bin/sh\n", encoding="utf-8")
        tool.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir))


def _tools_check(requirements: dict[str, Any]):
    receipt = worker_readiness.check_builder_requirements(
        requirements,
        _context("claude-code", "subscription", requirements),
        boot=_boot(),
        observed=worker_readiness.observed_builder_host(
            requirements, target_repo=requirements["target"]
        ),
        owner_state=None,
        delivery_id="delivery-1",
    )
    [check] = [c for c in receipt.checks if c.check_id == "required-tools"]
    return check


@pytest.mark.parametrize("found", [True, False], ids=["claude", "no-claude"])
def test_a_claude_builder_requires_the_executable_its_adapter_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, found: bool
) -> None:
    monkeypatch.setattr(worker_readiness, "builder_owner_provider", None)
    requirements = _freeze(tmp_path, "claude-code")
    assert requirements["required_tools"] == [DEFAULT_EXECUTABLE]
    _host_with(tmp_path, monkeypatch, *([DEFAULT_EXECUTABLE] if found else []))

    check = _tools_check({**requirements, "target": str(tmp_path / "target")})

    if found:
        assert check.status == "satisfied", check
    else:
        assert check.status == "mismatch", check
        assert check.reason.endswith(f": {DEFAULT_EXECUTABLE}"), check


def test_a_node_that_runs_no_agent_requires_no_executable(tmp_path: Path) -> None:
    assert _freeze(tmp_path, "none")["required_tools"] == []


def test_a_runner_the_table_does_not_know_requires_its_own_name(tmp_path: Path) -> None:
    assert _freeze(tmp_path, "a-new-runner")["required_tools"] == ["a-new-runner"]


def test_every_adapter_names_the_executables_it_starts() -> None:
    """A fourth runner that forgets this table would be looked up by its own name."""
    assert set(_ADAPTERS) <= set(worker_readiness.RUNNER_EXECUTABLES)
