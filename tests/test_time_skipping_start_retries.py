"""The suite's Temporal server starts survive a lost port race or a slow bind.

`tests/conftest.py` wraps `WorkflowEnvironment.start_time_skipping` so that the
SDK's "Failed starting test server" (a free port taken before the Java server
bound it) is retried with a fresh port, and every other failure is not. It wraps
`WorkflowEnvironment.start_local` the same way for the SDK's "Failed starting
Temporal dev server", which a busy hosted runner produces by being slow to bind.
"""

from __future__ import annotations

from typing import Any

import pytest
from temporalio.testing import WorkflowEnvironment

from tests.conftest import (
    DEV_SERVER_START_FAILED,
    TEST_SERVER_START_ATTEMPTS,
    TEST_SERVER_START_FAILED,
    retrying_start_local,
    retrying_start_time_skipping,
)

LOST_RACE = (
    f"{TEST_SERVER_START_FAILED}: Failed connecting to test server after 5 seconds"
    " (bind(..) failed: Address already in use)"
)
SLOW_BIND = f"{DEV_SERVER_START_FAILED}: Failed connecting to test server after 5 seconds"

#: Each wrapped start: the SDK method, its wrapper, and the failure it retries.
STARTS = [
    pytest.param("start_time_skipping", retrying_start_time_skipping, LOST_RACE, id="time-skipping"),
    pytest.param("start_local", retrying_start_local, SLOW_BIND, id="local"),
]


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


def _wrapped(wrap: Any, start: _Scripted) -> Any:
    return wrap(start).__get__(None, WorkflowEnvironment)


@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
def test_the_suite_installs_the_retry_on_the_sdk_class(
    method: str, wrap: Any, failure: str
) -> None:
    assert getattr(getattr(WorkflowEnvironment, method), "retries_lost_port_race", False)


@pytest.mark.asyncio
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
async def test_a_failed_start_is_retried_with_a_fresh_start(
    method: str, wrap: Any, failure: str
) -> None:
    start = _Scripted(RuntimeError(failure), RuntimeError(failure))
    assert await _wrapped(wrap, start)() == "environment"
    assert start.calls == 3


@pytest.mark.asyncio
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
async def test_the_last_failed_start_is_the_tests_failure(
    method: str, wrap: Any, failure: str
) -> None:
    failures = [RuntimeError(failure) for _ in range(TEST_SERVER_START_ATTEMPTS)]
    start = _Scripted(*failures)
    with pytest.raises(RuntimeError) as raised:
        await _wrapped(wrap, start)()
    assert raised.value is failures[-1]
    assert start.calls == TEST_SERVER_START_ATTEMPTS


@pytest.mark.asyncio
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
async def test_any_other_failure_is_raised_at_once(
    method: str, wrap: Any, failure: str
) -> None:
    start = _Scripted(RuntimeError("the client could not connect"))
    with pytest.raises(RuntimeError, match="could not connect"):
        await _wrapped(wrap, start)()
    assert start.calls == 1


@pytest.mark.asyncio
async def test_a_real_test_server_still_starts_and_stops() -> None:
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        assert environment.client is not None
    finally:
        await environment.shutdown()
