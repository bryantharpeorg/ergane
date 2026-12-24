"""`build start` compares the CLI with the version a new epic will run on.

After a rolling deploy the running epics stay pinned to the draining version, so
one of them answers `epic_status` with the old revision until it finishes. The
guard took that answer for the worker's and refused every new epic, although
Temporal routes a new one to the deployment's current version.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any, Awaitable, Callable

import pytest
from temporalio.api.workflowservice.v1 import DescribeWorkerDeploymentResponse
from temporalio.service import RPCError, RPCStatusCode

import factory.cli.nouns as nouns_package
from factory.cli.nouns import build as build_module
from factory.versioning import DEPLOYMENT_NAME
from tests.test_156_us1_build_start_refuses_skewed_worker import (
    CLI_REVISION,
    RESTART_REMEDY,
    WORKER_REVISION_B,
    RecordingClient,
    Run,
    _open_epics,
    _write_graph,
    fake_lite_llm_and_preflight,
    run_async,
    start_env,
)

DRAINING = WORKER_REVISION_B
OTHER_CURRENT = "d15ea5e"


class DeployedClient(RecordingClient):
    """A client whose server also answers for the worker deployment."""

    namespace = "factory-test"

    def __init__(self, answer: str | None | Exception, *, open_epic: str | None = DRAINING):
        super().__init__(open_epics=_open_epics(open_epic) if open_epic else None)
        self.asked: list[tuple[str, str]] = []
        self.service_client = SimpleNamespace(
            workflow_service=SimpleNamespace(describe_worker_deployment=self._describe)
        )
        self._answer = answer

    async def _describe(self, request: Any) -> DescribeWorkerDeploymentResponse:
        self.asked.append((request.namespace, request.deployment_name))
        if isinstance(self._answer, Exception):
            raise self._answer
        response = DescribeWorkerDeploymentResponse()
        if self._answer is not None:
            routing = response.worker_deployment_info.routing_config
            routing.current_deployment_version.deployment_name = DEPLOYMENT_NAME
            routing.current_deployment_version.build_id = self._answer
        return response


@pytest.fixture
def start(
    run_async: Callable[..., Awaitable[Run]],
    start_env: Callable[..., RecordingClient],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[[RecordingClient], Awaitable[Run]]:
    start_env()

    async def invoke(client: RecordingClient) -> Run:
        async def _open_client() -> RecordingClient:
            return client

        monkeypatch.setattr(nouns_package, "_open_client", _open_client)
        return await run_async("build", "start", str(_write_graph(tmp_path)))

    return invoke


async def test_a_draining_epic_does_not_hold_back_a_new_one(start) -> None:
    client = DeployedClient(CLI_REVISION)

    result = await start(client)

    assert result.code == 0, result.stderr
    assert len(client.started) == 1
    assert client.asked == [("factory-test", DEPLOYMENT_NAME)]


async def test_a_longer_abbreviation_of_the_same_commit_is_the_same_revision(start) -> None:
    """`git rev-parse --short` lengthens with the clone, so two clones differ."""
    client = DeployedClient(CLI_REVISION + "0a1")

    result = await start(client)

    assert result.code == 0, result.stderr
    assert len(client.started) == 1


async def test_a_different_current_version_is_refused_with_the_deploy_remedy(start) -> None:
    client = DeployedClient(OTHER_CURRENT)

    result = await start(client)

    assert result.code == 1
    assert client.started == []
    assert OTHER_CURRENT in result.stderr and CLI_REVISION in result.stderr
    assert f"ergane worker deploy {CLI_REVISION}" in result.stderr
    assert DRAINING not in result.stderr
    assert RESTART_REMEDY not in result.stderr


@pytest.mark.parametrize(
    "answer",
    [
        None,
        RPCError("no such deployment", RPCStatusCode.NOT_FOUND, b""),
        RPCError("unknown method", RPCStatusCode.UNIMPLEMENTED, b""),
    ],
    ids=["no-current-version", "no-deployment", "older-server"],
)
async def test_without_a_current_version_the_open_epic_still_answers(start, answer) -> None:
    client = DeployedClient(answer)

    result = await start(client)

    assert result.code == 1
    assert client.started == []
    assert DRAINING in result.stderr
    assert RESTART_REMEDY in result.stderr


async def test_an_empty_floor_dispatches_whatever_the_current_version_is(start) -> None:
    """The check activates on an open epic, as before: a checkout ahead of the
    deployed commit by a docs change must still be able to start work."""
    client = DeployedClient(OTHER_CURRENT, open_epic=None)

    result = await start(client)

    assert result.code == 0, result.stderr
    assert len(client.started) == 1


def test_revisions_match_by_prefix_only_when_both_are_abbreviated_commits() -> None:
    same = build_module._same_revision
    assert same("b6233ee", "b6233ee0a1")
    assert same("b6233ee0a1", "b6233ee")
    assert not same("b6233ee", "b6233ef0a1")
    assert not same("0.9.1", "0.9.10")
