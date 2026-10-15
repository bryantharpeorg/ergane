"""The suite's time-skipping test server start survives a lost port race.

`tests/conftest.py` wraps `WorkflowEnvironment.start_time_skipping` so that the
SDK's "Failed starting test server" (a free port taken before the Java server
bound it) is retried with a fresh port, and every other failure is not.
"""

from __future__ import annotations

from typing import Any

import pytest
from temporalio.testing import WorkflowEnvironment

from tests.conftest import (
    TEST_SERVER_START_ATTEMPTS,
    TEST_SERVER_START_FAILED,
    retrying_start_time_skipping,
)

LOST_RACE = (
    f"{TEST_SERVER_START_FAILED}: Failed connecting to test server after 5 seconds"
    " (bind(..) failed: Address already in use)"
)


class _Scripted:
    """A start that fails with the given errors in order, then succeeds."""

    def __init__(self, *failures: BaseException) -> None:
        self.failures = list(failures)
        self.calls = 0

    async def __call__(self, cls: type, *args: Any, **kwargs: Any) -> str:
        self.calls += 1
        if self.failures:
            raise self.failures.pop(0)
        return "environment"


def _wrapped(start: _Scripted) -> Any:
    return retrying_start_time_skipping(start).__get__(None, WorkflowEnvironment)


def test_the_suite_installs_the_retry_on_the_sdk_class() -> None:
    assert getattr(WorkflowEnvironment.start_time_skipping, "retries_lost_port_race", False)


@pytest.mark.asyncio
async def test_a_lost_port_race_is_retried_with_a_fresh_start() -> None:
    start = _Scripted(RuntimeError(LOST_RACE), RuntimeError(LOST_RACE))
    assert await _wrapped(start)() == "environment"
    assert start.calls == 3


@pytest.mark.asyncio
async def test_the_last_lost_race_is_the_tests_failure() -> None:
    start = _Scripted(*[RuntimeError(LOST_RACE)] * TEST_SERVER_START_ATTEMPTS)
    with pytest.raises(RuntimeError, match=TEST_SERVER_START_FAILED):
        await _wrapped(start)()
    assert start.calls == TEST_SERVER_START_ATTEMPTS


@pytest.mark.asyncio
async def test_any_other_failure_is_raised_at_once() -> None:
    start = _Scripted(RuntimeError("the binary could not be downloaded"))
    with pytest.raises(RuntimeError, match="could not be downloaded"):
        await _wrapped(start)()
    assert start.calls == 1


@pytest.mark.asyncio
async def test_a_real_test_server_still_starts_and_stops() -> None:
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        assert environment.client is not None
    finally:
        await environment.shutdown()
