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
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from factory.supervision import worker_readiness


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


def test_a_codex_subscription_builder_without_its_owner_still_refuses(
    monkeypatch,
) -> None:
    monkeypatch.setattr(worker_readiness, "builder_owner_provider", None)

    receipt = _receipt("codex", "subscription")

    check = _owner_check(receipt)
    assert check.status == "unavailable", check
    refusal = worker_readiness.builder_readiness_refusal(receipt)
    assert refusal is not None
    # The refusal names the check; its reason is redacted as credential-bearing.
    assert refusal.startswith("builder readiness evidence unavailable"), refusal
    assert "owner-admission=" in refusal, refusal


def test_a_gateway_builder_is_unchanged(monkeypatch) -> None:
    monkeypatch.setattr(worker_readiness, "builder_owner_provider", None)

    for agent in ("claude-code", "codex"):
        receipt = _receipt(agent, "gateway")
        check = _owner_check(receipt)
        assert check.status == "not_applicable", (agent, check)
        assert check.reason == "gateway route has no durable owner"
        assert worker_readiness.builder_readiness_refusal(receipt) is None
