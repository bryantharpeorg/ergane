"""D-057: the one account-backed execution cell, and no landing eligibility."""

from __future__ import annotations

from dataclasses import dataclass

from factory.mergequeue.models import Finding


APPROVED_TARGET = "bryantharpeorg/paperpelican"
APPROVED_ROUTE = "subscription"
APPROVED_VISIBILITY = "private"


@dataclass(frozen=True)
class AccountExecutionDeclaration:
    """The target's own declaration of an account-backed non-landing pilot."""

    target: str
    route: str
    halt_after_pass: bool


@dataclass(frozen=True)
class TargetObservation:
    """The forge's observed ownership and visibility facts, or unavailable values."""

    address: str
    is_in_organization: bool | None
    visibility: str | None


def account_execution_finding(
    declaration: AccountExecutionDeclaration | None,
    observation: TargetObservation,
) -> Finding:
    """Refuse unless every declared and observed fact names the approved cell.

    This function has no repository path, checkout, remote or environment input:
    it cannot infer identity or trust from ambient state (constitution IX).
    """
    problems: list[str] = []
    if declaration is None:
        problems.append("no approved account_execution declaration")
    else:
        if declaration.target != APPROVED_TARGET:
            problems.append(f"declared target {declaration.target!r} is not approved")
        if declaration.route != APPROVED_ROUTE:
            problems.append(f"declared route {declaration.route!r} is not approved")
        if declaration.halt_after_pass is not True:
            problems.append(
                "`halt_after_pass` must be frozen at `true`; landing remains ineligible"
            )

    if observation.address != APPROVED_TARGET:
        problems.append(f"observed target {observation.address!r} is not approved")
    if observation.is_in_organization is not True:
        problems.append(
            "organization ownership is unavailable" if observation.is_in_organization is None
            else "observed target is not organization-owned"
        )
    if observation.visibility is None or observation.visibility.strip().lower() != APPROVED_VISIBILITY:
        problems.append(
            "visibility is unavailable" if observation.visibility is None
            else f"observed visibility {observation.visibility!r} is not private"
        )

    if not problems:
        return Finding(
            "account_execution",
            True,
            "approved private non-landing account execution is allowed",
        )
    return Finding(
        "account_execution",
        False,
        "; ".join(problems) + "; nothing may be executed or mutated",
    )


def observation_from_reading(address: str, reading: object) -> TargetObservation:
    """Read a neutral forge report without spelling one forge's vocabulary."""
    return TargetObservation(
        address=address,
        is_in_organization=getattr(reading, "is_in_organization", None),
        visibility=getattr(reading, "visibility", None),
    )


def account_execution_evaluation_requested(
    declaration: AccountExecutionDeclaration | None,
    observation: TargetObservation,
) -> bool:
    """Whether governance has a question to answer for this observed target."""
    return declaration is not None or (
        observation.visibility is not None
        and observation.visibility.strip().lower() == APPROVED_VISIBILITY
    )


def execution_readings(findings: tuple[Finding, ...]) -> tuple[Finding, ...]:
    """The forge readings that still apply when the private run will not land."""
    return tuple(
        finding
        for finding in findings
        if finding.check != "visibility" or finding.passed
    )
