from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from temporalio import activity
from temporalio.common import WorkerDeploymentVersion

from factory import worker as worker_module
from factory.activities.agent_activities import (
    BUILDER_READINESS_REFUSAL,
    run_agent_attempt,
)
from factory.supervision import worker_readiness
from factory.supervision.readiness_receipt import deserialize_receipt
from factory.usage.models import Termination
from factory.versioning import resolve_deployment_version
from tests.test_195_us4_builder_boundary import _FakeAdapter, _context
from tests.test_195_us7_activity_execution import (
    _activity_environment,
    _sdk_info,
)
from tests.test_195_us8_executable_identity import (
    _frozen_requirements,
    _observe_path,
    _write_tool,
)
from tests.test_195_us8_executable_identity import local_executable_identity


def test_worker_boot_projects_an_actual_version_to_canonical_string() -> None:
    version = resolve_deployment_version(
        revision="275c3fd1", requested="275c3fd1"
    )

    assert isinstance(version, WorkerDeploymentVersion)
    assert worker_module._worker_deployment_identity(version) == (
        version.to_canonical_string()
    ) == "ergane-worker.275c3fd1"


def test_versioned_worker_boot_captures_scalar_identity_once() -> None:
    revision = worker_module._WORKER_REVISION
    script = (
        "import json, os, sys\n"
        "os.environ['ERGANE_WORKER_BUILD_ID'] = sys.argv[1]\n"
        "from factory import worker\n"
        "from temporalio.common import WorkerDeploymentVersion\n"
        "print(json.dumps({'type': type(worker._WORKER_DEPLOYMENT_VERSION).__name__, "
        "'boot': worker._WORKER_BOOT_IDENTITY.deployment_identity}))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script, revision],
        check=True,
        capture_output=True,
        cwd=Path(worker_module.__file__).resolve().parent.parent,
        env={
            **os.environ,
            "PYTHONPATH": str(Path(worker_module.__file__).resolve().parent.parent),
        },
        text=True,
    )

    assert json.loads(result.stdout) == {
        "type": WorkerDeploymentVersion.__name__,
        "boot": f"ergane-worker.{revision}",
    }


def test_unversioned_boot_remains_explicitly_unavailable() -> None:
    assert worker_module._WORKER_DEPLOYMENT_VERSION is None
    assert worker_module._WORKER_BOOT_IDENTITY.deployment_identity is None
    assert worker_module._worker_deployment_identity(None) is None


@pytest.mark.parametrize(
    ("malformed", "unsupported"),
    [
        (
            WorkerDeploymentVersion(deployment_name="", build_id=""),
            SimpleNamespace(to_canonical_string=lambda: "ergane-worker.275c3fd1"),
        ),
    ],
)
def test_malformed_and_unsupported_identity_refuses(
    malformed: Any, unsupported: Any
) -> None:
    with pytest.raises(ValueError, match="malformed deployment identity"):
        worker_module._worker_deployment_identity(malformed)
    with pytest.raises(ValueError, match="unsupported deployment identity"):
        worker_module._worker_deployment_identity(unsupported)


def test_activity_persists_valid_versioned_receipt_and_reaches_adapter_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_tool(tmp_path)
    _write_tool(tmp_path, name="codex")
    requirements, target = _frozen_requirements(tmp_path)
    requirements["required_tools"] = (
        "tool-under-test",
        *requirements["required_tools"],
    )
    adapter = _FakeAdapter()
    version = resolve_deployment_version(
        revision="275c3fd1", requested="275c3fd1"
    )
    monkeypatch.setattr(worker_readiness, "worker_boot_provider", lambda: replace(
        worker_module._WORKER_BOOT_IDENTITY,
        boot_identity="275c3fd1",
        deployment_identity=worker_module._worker_deployment_identity(version),
    ))
    monkeypatch.setattr(
        "factory.activities.agent_activities.factory_root", lambda: tmp_path
    )
    monkeypatch.setattr(
        "factory.activities.agent_activities.adapter_for", lambda _agent: adapter
    )
    monkeypatch.setattr(
        "factory.activities.agent_activities.open_client",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("regression made a provider/model call")
        ),
    )
    _observe_path(tmp_path, monkeypatch)
    monkeypatch.setattr(
        worker_readiness,
        "local_executable_identity",
        lambda tool, *, path=None: local_executable_identity(
            tool, path=str(tmp_path)
        ),
    )
    _activity_environment(_sdk_info(), monkeypatch)
    context = _context(requirements)
    context.target_repo = str(target)

    result = asyncio.run(run_agent_attempt(context))

    receipts = list((tmp_path / "readiness-receipts").glob("*.json"))
    assert adapter.calls == 1
    assert result.termination is Termination.COMPLETED
    assert len(receipts) == 1
    receipt = deserialize_receipt(json.loads(receipts[0].read_text(encoding="utf-8")))
    assert receipt.host.deployment_identity.value == version.to_canonical_string()
    assert receipt.host.deployment_identity.source == "observed worker"
    assert all(check.status == "satisfied" for check in receipt.checks)
    assert receipt.execution.run_id == "run-123"


def test_raw_version_object_refuses_before_adapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    requirements, target = _frozen_requirements(tmp_path)
    _write_tool(tmp_path, name="codex")
    adapter = _FakeAdapter()
    version = resolve_deployment_version(
        revision="275c3fd1", requested="275c3fd1"
    )
    monkeypatch.setattr(
        worker_readiness,
        "worker_boot_provider",
        lambda: replace(
            worker_module._WORKER_BOOT_IDENTITY,
            boot_identity="275c3fd1",
            deployment_identity=version,
        ),
    )
    monkeypatch.setattr(
        "factory.activities.agent_activities.factory_root", lambda: tmp_path
    )
    monkeypatch.setattr(
        "factory.activities.agent_activities.adapter_for", lambda _agent: adapter
    )
    _observe_path(tmp_path, monkeypatch)
    monkeypatch.setattr(
        worker_readiness,
        "local_executable_identity",
        lambda _tool, *, path=None: local_executable_identity(
            "codex", path=str(tmp_path)
        ),
    )
    _activity_environment(_sdk_info(), monkeypatch)
    context = _context(requirements)
    context.target_repo = str(target)

    with pytest.raises(Exception, match="builder readiness receipt is invalid") as raised:
        asyncio.run(run_agent_attempt(context))

    assert getattr(raised.value, "type", "") == BUILDER_READINESS_REFUSAL
    assert adapter.calls == 0
    assert not (tmp_path / "readiness-receipts").exists()
