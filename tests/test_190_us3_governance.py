"""US3: governance authorizes the exact private pilot without landing it."""

from __future__ import annotations

from pathlib import Path

from factory.mergequeue.governance import AccountExecutionDeclaration, TargetObservation, account_execution_finding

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
