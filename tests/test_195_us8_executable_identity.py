from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from factory.activities.agent_activities import (
    BUILDER_READINESS_REFUSAL,
    run_agent_attempt,
)
from factory.supervision import worker_readiness
from factory.supervision.readiness_checks import local_executable_identity
from factory.usage.models import Termination
from factory.workgraph.models import AdapterResult
from tests.test_195_us4_builder_boundary import (
    _boot,
    _checked,
    _context,
    _qualify_target,
)
from tests.test_195_us7_activity_execution import (
    _activity_environment,
    _sdk_info,
)


IDENTITY_FIELDS = {"name", "resolved_path", "size", "mtime_ns"}


def _write_tool(
    directory: Path,
    content: bytes = b"#!/bin/sh\n",
    name: str = "tool-under-test",
) -> Path:
    tool = directory / name
    tool.write_bytes(content)
    tool.chmod(0o700)
    return tool


def _requirements(
    tools: tuple[str, ...] = ("tool-under-test",), runners: dict[str, str] | None = None
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "policy_version": "builder-readiness-v1",
        "config_fingerprint": "a" * 64,
        "standards_fingerprint": "b" * 64,
        "standards": "",
        "required_tools": tools,
        "runners": runners or {},
        "diff_bound": 100,
    }


def _frozen_requirements(tmp_path: Path) -> tuple[dict[str, Any], Path]:
    target, _specs_root, _spec_dir, graph, _ = _checked(tmp_path)
    _qualify_target(target)
    return (
        worker_readiness.freeze_builder_requirements(
            graph, diff_refusal_bytes=100
        ),
        target,
    )


def test_observed_builder_host_projects_concrete_path_exactly_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tool = _write_tool(tmp_path)
    requirements, target = _frozen_requirements(tmp_path)
    requirements["required_tools"] = (
        "tool-under-test",
        *requirements["required_tools"],
    )
    probes: list[tuple[str, str | None]] = []

    def observe(tool: str, *, path: str | None = None):
        probes.append((tool, path))
        return local_executable_identity(tool, path=str(tmp_path))

    monkeypatch.setattr(worker_readiness, "local_executable_identity", observe)
    observed = worker_readiness.observed_builder_host(
        requirements, target_repo=str(target)
    )
    payload = json.loads(observed.executable_identities["tool-under-test"])

    assert [probed_tool for probed_tool, _path in probes] == [
        "tool-under-test",
        "codex",
    ]
    assert all(path is None for _tool, path in probes)
    assert set(payload) == IDENTITY_FIELDS
    assert payload["name"] == "tool-under-test"
    assert Path(payload["resolved_path"]) == tool.resolve()
    assert payload["size"] == tool.stat().st_size
    assert payload["mtime_ns"] == tool.stat().st_mtime_ns
    assert all(isinstance(value, (str, int)) for value in payload.values())


def test_observed_builder_host_probes_the_installed_codex_tool(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write_tool(tmp_path, name="codex")
    requirements = _requirements(("codex",))
    probes: list[str] = []

    def observe(tool: str, *, path: str | None = None):
        probes.append(tool)
        return local_executable_identity(tool, path=str(tmp_path))

    monkeypatch.setattr(worker_readiness, "local_executable_identity", observe)
    observed = worker_readiness.observed_builder_host(
        requirements, target_repo="unused"
    )
    payload = json.loads(observed.executable_identities["codex"])

    assert probes == ["codex"]
    assert set(payload) == IDENTITY_FIELDS
    assert payload["name"] == "codex"
    assert payload["resolved_path"]
    assert isinstance(payload["size"], int)
    assert isinstance(payload["mtime_ns"], int)


def test_observed_builder_host_preserves_a_replaced_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tool = _write_tool(tmp_path, b"first")
    requirements = _requirements()
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])

    first = worker_readiness.observed_builder_host(
        requirements, target_repo=str(tmp_path)
    )
    tool.write_bytes(b"second-and-longer")
    second = worker_readiness.observed_builder_host(
        requirements, target_repo=str(tmp_path)
    )

    assert json.loads(first.executable_identities["tool-under-test"])["size"] == len(
        b"first"
    )
    assert json.loads(second.executable_identities["tool-under-test"])[
        "size"
    ] == len(b"second-and-longer")


def test_observed_builder_host_marks_a_tool_absent_after_one_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    probes: list[str] = []

    def observe(tool: str, *, path: str | None = None):
        probes.append(tool)
        return None

    monkeypatch.setattr(worker_readiness, "local_executable_identity", observe)
    observed = worker_readiness.observed_builder_host(
        _requirements(("tool",)), target_repo=str(tmp_path)
    )

    assert probes == ["tool"]
    assert observed.executable_identities == {}


def test_observed_builder_host_uses_the_disappearing_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tool = _write_tool(tmp_path)
    probes: list[str] = []

    def observe(tool: str, *, path: str | None = None):
        probes.append(tool)
        found = local_executable_identity(tool, path=str(tmp_path))
        executable = tmp_path / tool
        executable.unlink()
        return found

    monkeypatch.setattr(worker_readiness, "local_executable_identity", observe)
    observed = worker_readiness.observed_builder_host(
        _requirements(), target_repo=str(tmp_path)
    )

    assert probes == ["tool-under-test"]
    assert "tool-under-test" in observed.executable_identities
    assert tool.exists() is False


def test_observed_builder_host_refuses_an_unsupported_identity_type(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def observe(tool: str, *, path: str | None = None):
        return SimpleNamespace(tool=tool)

    monkeypatch.setattr(worker_readiness, "local_executable_identity", observe)

    with pytest.raises(ValueError, match="unsupported executable identity"):
        worker_readiness.observed_builder_host(
            _requirements(("tool",)), target_repo=str(tmp_path)
        )


class _RecordingAdapter:
    def __init__(self) -> None:
        self.calls = 0

    async def run_attempt(self, context, **_kwargs):
        self.calls += 1
        return AdapterResult(
            termination=Termination.COMPLETED,
            transcript_path=str(context.worktree_path),
        )


def _patch_activity(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    adapter: Any,
    receipts: list[Any],
) -> None:
    monkeypatch.setattr(worker_readiness, "worker_boot_provider", lambda: _boot())
    monkeypatch.setattr(
        "factory.activities.agent_activities.factory_root", lambda: tmp_path
    )
    monkeypatch.setattr(
        worker_readiness,
        "persist_builder_receipt",
        lambda _root, receipt: receipts.append(receipt),
    )
    monkeypatch.setattr(
        "factory.activities.agent_activities.adapter_for", lambda _agent: adapter
    )


def _observe_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])


def test_activity_crosses_concrete_identity_to_adapter_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_tool(tmp_path)
    _write_tool(tmp_path, name="codex")
    requirements, target = _frozen_requirements(tmp_path)
    requirements["required_tools"] = (
        "tool-under-test",
        *requirements["required_tools"],
    )
    adapter = _RecordingAdapter()
    receipts: list[Any] = []
    provider_calls: list[Any] = []
    _patch_activity(monkeypatch, tmp_path, adapter, receipts)
    _observe_path(tmp_path, monkeypatch)
    monkeypatch.setattr(
        worker_readiness,
        "local_executable_identity",
        lambda tool, *, path=None: local_executable_identity(
            tool, path=str(tmp_path)
        ),
    )

    def refuse_usage_client(*args: Any, **kwargs: Any):
        provider_calls.append((args, kwargs))
        raise AssertionError("regression made a provider/model call")

    monkeypatch.setattr(
        "factory.activities.agent_activities.open_client",
        refuse_usage_client,
    )
    _activity_environment(_sdk_info(), monkeypatch)
    context = _context(requirements)
    context.target_repo = str(target)

    result = asyncio.run(run_agent_attempt(context))

    assert adapter.calls == 1
    assert result.termination is Termination.COMPLETED
    assert len(receipts) == 1
    assert all(check.status == "satisfied" for check in receipts[0].checks)
    assert receipts[0].execution.run_id == "run-123"
    assert provider_calls == []


def test_raw_path_encoding_fails_before_the_adapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    requirements, target = _frozen_requirements(tmp_path)
    _write_tool(tmp_path, name="codex")
    adapter = _RecordingAdapter()
    receipts: list[Any] = []
    _patch_activity(monkeypatch, tmp_path, adapter, receipts)
    monkeypatch.setattr(
        worker_readiness,
        "local_executable_identity",
        lambda _tool, *, path=None: local_executable_identity(
            "codex", path=str(tmp_path)
        ),
    )
    monkeypatch.setattr(
        worker_readiness,
        "_serialize_executable_identity",
        lambda _tool, observed: json.dumps(observed, sort_keys=True),
    )
    _activity_environment(_sdk_info(), monkeypatch)
    context = _context(requirements)
    context.target_repo = str(target)

    with pytest.raises(Exception, match="Path is not JSON serializable") as raised:
        asyncio.run(run_agent_attempt(context))

    assert getattr(raised.value, "type", "") == BUILDER_READINESS_REFUSAL
    assert adapter.calls == 0
    assert receipts == []
