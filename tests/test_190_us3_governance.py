"""US3: governance authorizes the exact private pilot without landing it."""

from __future__ import annotations

from pathlib import Path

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
