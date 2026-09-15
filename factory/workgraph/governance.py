"""D-057 runtime binding between a declared pilot and the dispatched run."""

from __future__ import annotations

from collections.abc import Mapping

from factory.config import ROUTE_SUBSCRIPTION


def account_execution_run_refusal(
    account_execution_allowed: bool,
    *,
    halt_after_pass: bool,
) -> str | None:
    """The runtime mismatch, or `None` when the run may proceed."""
    if not account_execution_allowed:
        return None
    if halt_after_pass is not True:
        return (
            "the approved account-backed target declares `halt_after_pass: true`, "
            "but this run is not halting; landing mutations remain ineligible and "
            "nothing may dispatch"
        )
    return None


def account_execution_route_refusal(
    persona_routes: Mapping[str, str],
) -> str | None:
    """Refuse if any node persona does not name the account credential route."""
    wrong = {
        node_id: route
        for node_id, route in persona_routes.items()
        if route != ROUTE_SUBSCRIPTION
    }
    if not wrong:
        return None
    named = ", ".join(f"{node_id}={route!r}" for node_id, route in sorted(wrong.items()))
    return (
        f"the approved account-backed target requires route "
        f"{ROUTE_SUBSCRIPTION!r}, got {named}; nothing may dispatch"
    )
