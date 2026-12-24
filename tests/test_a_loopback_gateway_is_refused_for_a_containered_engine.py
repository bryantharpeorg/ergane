"""An address only the host can reach is refused before a container is handed it.

The gateway's address is resolved on the host and used by the worker. A host
loopback address can never work from inside the engine container, and it was
found out by the judge, after a full build and a full gate run.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import pytest

import factory.workgraph.cli as workgraph_cli
from factory.supervision.engine_identity import cli_version, identity_path
from factory.usage.litellm_client import PROXY_URL_ENV
from tests.test_156_us1_build_start_refuses_skewed_worker import (  # noqa: F401
    RecordingClient,
    _write_graph,
    fake_lite_llm_and_preflight,
    run,
    start_env,
)
from tests.test_declared_control_plane import DECLARED_BASE_URL, _write_config
from tests.test_ergane_init_schedule import bare_repo, floor, init  # noqa: F401
from tests.test_engine_skew_preflight import _write_identity, isolated_state_home  # noqa: F401

LOOPBACK = "http://localhost:4000"


@pytest.fixture
def client(
    isolated_state_home: Path, start_env: Any, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> RecordingClient:
    """A dispatch that would succeed, with the gateway at the host's loopback."""
    recorder = start_env()
    monkeypatch.setenv(PROXY_URL_ENV, LOOPBACK)

    async def connect(*args: Any, **kwargs: Any) -> RecordingClient:
        return recorder

    monkeypatch.setattr("temporalio.client.Client.connect", connect)
    return recorder


@pytest.fixture
def engine(isolated_state_home: Path) -> Path:  # noqa: F811
    """The record a running engine container keeps, at this CLI's own version."""
    _write_identity(isolated_state_home, cli_version())
    return identity_path(isolated_state_home)


@pytest.mark.parametrize(
    "url",
    [LOOPBACK, "http://127.0.0.1:4000/v1", "http://127.8.8.8:4000", "http://[::1]:4000",
     "localhost:4000", "http://localhost.:4000", "http://0.0.0.0:4000", "http://[::]:4000"],
)
def test_build_start_refuses_a_loopback_gateway(
    client: RecordingClient, engine: Path, run: Any, tmp_path: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch, url: str,
) -> None:
    monkeypatch.setenv(PROXY_URL_ENV, url)

    result = run("build", "start", str(_write_graph(tmp_path)))

    assert result.code == 1, result.stderr
    assert client.started == []
    assert url in result.stderr and PROXY_URL_ENV in result.stderr
    # A killed container leaves its record behind, so the refusal names the file.
    assert str(engine) in result.stderr


def test_a_declared_loopback_gateway_is_refused_naming_the_file(
    client: RecordingClient, engine: Path, run: Any, tmp_path: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _write_config(tmp_path)
    config.write_text(
        config.read_text(encoding="utf-8").replace(DECLARED_BASE_URL, LOOPBACK),
        encoding="utf-8",
    )
    monkeypatch.setenv("ERGANE_CONFIG_PATH", str(config))
    monkeypatch.delenv(PROXY_URL_ENV)

    result = run("build", "start", str(_write_graph(tmp_path)))

    assert result.code == 1, result.stderr
    assert client.started == []
    assert str(config) in result.stderr
    assert LOOPBACK in result.stderr


def test_a_loopback_gateway_is_fine_for_an_engine_on_this_host(
    client: RecordingClient, run: Any, tmp_path: Path  # noqa: F811
) -> None:
    """No record, no container: the address means the same thing to both."""
    result = run("build", "start", str(_write_graph(tmp_path)))

    assert result.code == 0, result.stderr
    assert len(client.started) == 1


def test_an_address_both_can_reach_is_fine_for_a_container(
    client: RecordingClient, engine: Path, run: Any, tmp_path: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(PROXY_URL_ENV, "http://172.17.0.1:4000")

    result = run("build", "start", str(_write_graph(tmp_path)))

    assert result.code == 0, result.stderr
    assert len(client.started) == 1


def test_the_older_start_refuses_it_too(
    client: RecordingClient, engine: Path, tmp_path: Path
) -> None:
    arguments = argparse.Namespace(
        graph=str(_write_graph(tmp_path)), max_concurrent_nodes=1
    )

    with pytest.raises(workgraph_cli._OperatorError, match=PROXY_URL_ENV):
        workgraph_cli.start_command(arguments)


@pytest.mark.parametrize(
    "flags, source", [((), PROXY_URL_ENV), (("--proxy-url", LOOPBACK), "--proxy-url")]
)
def test_roadmap_start_refuses_it_wherever_it_came_from(
    client: RecordingClient, engine: Path, run: Any, tmp_path: Path,  # noqa: F811
    flags: tuple[str, ...], source: str,
) -> None:
    specs = tmp_path / "specs"
    specs.mkdir()

    result = run("roadmap", "start", str(specs), "--target-repo", str(tmp_path), *flags)

    assert result.code == 1, result.stderr
    assert client.started == []
    assert LOOPBACK in result.stderr and f"(from {source})" in result.stderr


def test_a_schedule_is_still_created_and_says_so(
    client: RecordingClient, engine: Path, tmp_path: Path, floor: Any, init: Any  # noqa: F811
) -> None:
    """Joining a repository is not refused over a gateway (FR-017), only told."""
    result = init(bare_repo(tmp_path))

    assert result.code == 0, result.stderr
    assert len(floor.schedules) == 1
    assert LOOPBACK in result.stdout and str(engine) in result.stdout


def test_a_schedule_on_a_host_without_a_container_says_nothing(
    client: RecordingClient, tmp_path: Path, floor: Any, init: Any  # noqa: F811
) -> None:
    result = init(bare_repo(tmp_path))

    assert result.code == 0, result.stderr
    assert "gateway" not in result.stdout


def test_a_re_run_that_brings_in_a_loopback_gateway_says_so(
    client: RecordingClient, engine: Path, tmp_path: Path, floor: Any, init: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The declared address wins on a re-run, so this can replace one that worked.

    And the run after that changes nothing, which does not make the address good.
    """
    repo = bare_repo(tmp_path)
    monkeypatch.setenv(PROXY_URL_ENV, "http://172.17.0.1:4000")
    first = init(repo)
    assert first.code == 0, first.stderr
    assert str(engine) not in first.stdout

    monkeypatch.setenv(PROXY_URL_ENV, LOOPBACK)
    moved, same = init(repo), init(repo)

    assert "schedule: updated" in moved.stdout and str(engine) in moved.stdout
    assert "schedule: unchanged" in same.stdout and str(engine) in same.stdout
