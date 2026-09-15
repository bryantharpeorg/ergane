"""US3: governance authorizes the exact private pilot without landing it."""

from __future__ import annotations

from pathlib import Path

from factory.mergequeue.governance import AccountExecutionDeclaration, TargetObservation, account_execution_finding
from factory.activities.merge_activities import onboard_target_repo
from factory.mergequeue.models import Finding
from factory.verify.factory_yaml import parse_factory_config
from factory.workgraph.governance import (
    account_execution_route_refusal,
    account_execution_run_refusal,
)
from factory.workgraph.workflow import _is_landing_only_check
from tests.fake_forge import FakeForge, RepositoryModel
from tests.target_repo import build_target_repo

DECISIONS = Path(__file__).resolve().parents[1] / "docs" / "decisions.md"
CONSTITUTION = (
    Path(__file__).resolve().parents[1] / ".specify" / "memory" / "constitution.md"
)


def test_d057_appends_after_d056_and_updates_the_constitution_minor() -> None:
    """The amendment is additive, version 2.9.0, and keeps the private cell closed."""
    decisions = DECISIONS.read_text(encoding="utf-8")
    constitution = CONSTITUTION.read_text(encoding="utf-8")

    assert decisions.index("## D-056 ·") < decisions.index("## D-057 ·")
    assert "the repair rollout.\n\n## D-057 · Governance separates account execution " \
        "from landing (decided)\n" in decisions
    assert "agent:` names the runner and `route:` names the credential route" in decisions
    assert "unknown, not zero" in decisions
    assert "independent gateway judge" in decisions
    assert "Claude/gateway rollback" in decisions
    assert "`bryantharpeorg/paperpelican`" in decisions
    assert "no landing eligibility" in decisions
    assert "D-007/D-049" in decisions

    assert "**Version**: 2.9.0 |" in constitution
    assert "### XI. Runner and route are separate; private execution does not land" in constitution
    assert "unknown, not zero" in constitution
    assert "independent gateway judge" in constitution
    assert "Claude/gateway rollback" in constitution


APPROVED = AccountExecutionDeclaration(
    target="bryantharpeorg/paperpelican",
    route="subscription",
    halt_after_pass=True,
)
OBSERVED = TargetObservation(
    address="bryantharpeorg/paperpelican",
    is_in_organization=True,
    visibility="PRIVATE",
)


def test_the_exact_private_halting_subscription_cell_is_the_only_positive() -> None:
    """One declared/observed fact at a time mutates the approved cell to a refusal."""
    positive = account_execution_finding(APPROVED, OBSERVED)
    assert positive.passed is True
    assert positive.check == "account_execution"
    assert "non-landing" in positive.detail

    mutations = [
        ("undeclared", None, OBSERVED),
        ("public", APPROVED, replace_observed(visibility="PUBLIC")),
        ("user-owned", APPROVED, replace_observed(is_in_organization=False)),
        ("mismatched", APPROVED, replace_observed(address="bryantharpeorg/other")),
        ("gateway route", replace_declaration(route="gateway"), OBSERVED),
        ("not halting", replace_declaration(halt_after_pass=False), OBSERVED),
        ("unknown owner", APPROVED, replace_observed(is_in_organization=None)),
        ("unknown visibility", APPROVED, replace_observed(visibility=None)),
        ("unknown target", APPROVED, replace_observed(address="")),
    ]
    for mutation_name, declaration, observation in mutations:
        finding = account_execution_finding(declaration, observation)
        assert finding.passed is False, mutation_name
        assert finding.check == "account_execution"
        assert finding.severity.name == "ERROR"
        assert "nothing may be executed or mutated" in finding.detail


def replace_observed(**changes: object) -> TargetObservation:
    from dataclasses import replace

    return replace(OBSERVED, **changes)


def replace_declaration(**changes: object) -> AccountExecutionDeclaration:
    from dataclasses import replace

    return replace(APPROVED, **changes)


ACCOUNT_MANIFEST = """
version: 2
runtime: bwrap
gates:
  test: "uv run pytest -q"
account_execution:
  target: bryantharpeorg/paperpelican
  route: subscription
  halt_after_pass: true
"""


def test_the_target_manifest_declares_the_private_nonlanding_cell() -> None:
    """Schema v2 carries target, route and halt without changing defaults."""
    config = parse_factory_config(ACCOUNT_MANIFEST)
    assert config.account_execution == APPROVED


def test_private_halt_onboarding_passes_but_local_readiness_still_refuses(
    tmp_path: Path,
) -> None:
    """Landing findings are ignorable only in the approved halting cell."""
    repo = build_target_repo(tmp_path / "target")
    (repo / "ergane.yaml").write_text(ACCOUNT_MANIFEST, encoding="utf-8")
    model = RepositoryModel(
        address=APPROVED.target,
        visibility="PRIVATE",
        is_in_organization=True,
        findings=(Finding("visibility", False, "repo is 'PRIVATE'"),),
    )
    profile = onboard_target_repo(FakeForge(model), str(repo))

    assert profile.passed is True
    assert profile.account_execution_allowed is True
    assert "account_execution" in {finding.check for finding in profile.findings}
    assert "visibility" not in {finding.check for finding in profile.findings}

    model.unreachable = "the forge cannot answer"
    failed = onboard_target_repo(FakeForge(model), str(repo))
    failing = {finding.check for finding in failed.findings if not finding.passed}
    assert "account_execution" in failing
    assert "repo_read" in failing
    assert not _is_landing_only_check("account_execution")
    assert not _is_landing_only_check("factory_yaml")


def test_private_account_execution_refuses_when_the_run_is_not_halting() -> None:
    """A runtime halt flag must agree with the frozen declaration."""
    assert account_execution_run_refusal(True, halt_after_pass=True) is None
    refusal = account_execution_run_refusal(True, halt_after_pass=False)
    assert refusal is not None
    assert "halt" in refusal
    assert "landing" in refusal
    assert account_execution_run_refusal(False, halt_after_pass=False) is None


def test_private_account_execution_requires_subscription_routes() -> None:
    """The node route, not an ambient remote or checkout, supplies authority."""
    assert account_execution_route_refusal({"us1": "subscription"}) is None
    refusal = account_execution_route_refusal({"us1": "gateway"})
    assert refusal is not None
    assert "gateway" in refusal
    assert "subscription" in refusal
