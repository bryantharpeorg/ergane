"""The shared supervision reconciliation setting is declared and bounded."""

from __future__ import annotations

import pytest

from factory.verify.factory_yaml import FactoryConfigError, parse_factory_config


def _manifest(supervision: str = "") -> str:
    return "\n".join(
        (
            "version: 2",
            "runtime: bwrap",
            "gates:",
            '  test: "true"',
            supervision,
        )
    )


def test_omitted_supervision_stays_absent_and_readiness_preserved() -> None:
    config = parse_factory_config(_manifest("readiness: {}"))
    omitted = parse_factory_config(_manifest())

    assert config.supervision is None
    assert config.readiness is not None
    assert omitted.readiness is None


def test_default_reconciliation_interval_is_30() -> None:
    config = parse_factory_config(_manifest("supervision: {}"))

    assert config.supervision is not None
    assert config.supervision.reconciliation_interval_s == 30


def test_nondefault_reconciliation_interval_is_preserved() -> None:
    config = parse_factory_config(_manifest("supervision:\n  reconciliation_interval_s: 45"))

    assert config.supervision is not None
    assert config.supervision.reconciliation_interval_s == 45


@pytest.mark.parametrize(
    "value",
    [4, 301, 30.0, "30", True, False, -30],
)
def test_invalid_reconciliation_interval_refuses_manifest(value: object) -> None:
    with pytest.raises(FactoryConfigError) as raised:
        parse_factory_config(_manifest(f"supervision:\n  reconciliation_interval_s: {value!r}"))

    assert raised.value.rule == "reconciliation_interval_s"
