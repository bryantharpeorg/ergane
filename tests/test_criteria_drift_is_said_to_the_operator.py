"""A spec that changed under a running node is said to have no effect on it.

The criteria a node is held to are snapshotted when it starts, on purpose. The
store recorded when spec.md had moved since, and nothing printed it, so an operator
landed a criteria fix, waited three attempts for it to arrive, and lost the node.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from factory.notify.messages import render_history
from tests.test_127_us3_build_why import store_result
from tests.test_an_output_refusal_names_its_cause import READERS

SNAPSHOT = "a05d45f4c3b2" + "0" * 52


@pytest.fixture(params=READERS.values(), ids=list(READERS))
def read(request: pytest.FixtureRequest, tmp_path: Any) -> Any:
    return lambda result: request.param(result, tmp_path)


def attempt(number: int = 1, *, drifted: bool = True) -> Any:
    return replace(
        store_result(attempt=number), criteria_drift=drifted, criteria_sha256=SNAPSHOT
    )


def test_a_drifted_attempt_names_the_snapshot_and_the_way_out(read: Any) -> None:
    lines = [line for line in read(attempt()).splitlines() if "criteria drift" in line]

    assert len(lines) == 1
    assert "a05d45f4c3b2" in lines[0] and SNAPSHOT not in lines[0]
    assert "reset and a new dispatch" in lines[0]
    # The flag covers the whole file and the node's own copy, so the line may not
    # claim that a criterion changed.
    assert "or the node edited its own copy" in lines[0]


def test_an_attempt_without_drift_says_nothing_new(read: Any) -> None:
    assert "criteria drift" not in read(attempt(drifted=False))


def test_a_page_says_it_once_however_many_attempts_drifted() -> None:
    """The page has 4096 characters, and every attempt shares one snapshot."""
    history = render_history([attempt(1, drifted=False), attempt(2), attempt(3)])

    assert history.count("criteria drift") == 1
