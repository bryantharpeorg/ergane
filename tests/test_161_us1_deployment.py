"""US1 of 161: declared Codex paths stay host-side and stage one copy."""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from factory.supervision.units import (
    CODEX_BOOTSTRAP_SOURCE_ENV,
    CODEX_OWNER_PATH_ENV,
    WORKER_TEMPLATE_UNIT,
    InstallLayout,
    resolve_layout,
    generated_files,
)
from factory.workgraph.adapter import CODEX_HOME_ENV, BwrapBackend, CodexAdapter
from factory.workgraph.models import AttemptContext
from tests.strict_codex_child import install_as
from tests.test_toolchain_discovery import PlantedHost, _binds

NOW = datetime(2026, 9, 15, 12, 0, 0, tzinfo=timezone.utc)
OWNER_ID = "factory-codex-owner"


def managed_payload() -> dict[str, object]:
    expires_at = int((NOW + timedelta(hours=1)).timestamp())
    payload = json.dumps({"exp": expires_at}).encode("utf-8")
    id_token = "synthetic-id." + base64.urlsafe_b64encode(payload).decode(
        "ascii"
    ).rstrip("=") + ".synthetic-signature"
    return {
        "auth_mode": "chatgpt",
        "OPENAI_API_KEY": None,
        "tokens": {
            "id_token": id_token,
            "access_token": "synthetic-access-token",
            "refresh_token": "synthetic-refresh-token",
            "account_id": "synthetic-account-id",
        },
        "last_refresh": (NOW - timedelta(days=1)).isoformat(),
    }


@pytest.fixture
def codex_layout(tmp_path: Path) -> InstallLayout:
    """A temporary layout declaring the narrow paths this deployment needs."""
    bootstrap = tmp_path / "bootstrap/auth.json"
    owner = tmp_path / "owner"
    bootstrap.parent.mkdir(parents=True)
    owner.mkdir(parents=True)
    bootstrap.write_text(json.dumps(managed_payload()), encoding="utf-8")
    bootstrap.chmod(0o600)
    owner.chmod(0o700)
    interpreter = tmp_path / "home/.venv/bin/python3"
    interpreter.parent.mkdir(parents=True)
    interpreter.touch()
    return InstallLayout(
        install_root=tmp_path / "ergane",
        interpreter=interpreter,
        unit_dir=tmp_path / "units",
        generated_dir=tmp_path / "generated",
        temporal_mode="external",
        codex_bootstrap_source=bootstrap,
        codex_owner_path=owner,
    )


def _worker_text(layout: InstallLayout) -> str:
    return {
        generated.name: generated.text
        for generated in generated_files(layout)
    }[WORKER_TEMPLATE_UNIT]


def _directive(text: str, key: str) -> list[str]:
    return [
        line.split("=", 1)[1].strip()
        for line in text.splitlines()
        if line.strip().startswith(f"{key}=")
    ]


def _sandbox_binds(backend: BwrapBackend) -> list[tuple[str, str, str]]:
    argv = backend._build_argv
    return _binds(argv)


def test_subscription_artifacts_declare_only_host_paths_and_stage_one_copy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    codex_layout: InstallLayout,
) -> None:
    """Host policy sees the declaration; the child sees only staged state."""
    worker = _worker_text(codex_layout)
    assert _directive(worker, "Environment") == [
        "ERGANE_WORKER_BUILD_ID=%i",
        f"{CODEX_BOOTSTRAP_SOURCE_ENV}={codex_layout.codex_bootstrap_source}",
        f"{CODEX_OWNER_PATH_ENV}={codex_layout.codex_owner_path}",
    ]
    assert "synthetic-access-token" not in worker
    assert "synthetic-refresh-token" not in worker

    host = PlantedHost(tmp_path / "host")
    for name in ("uv", "node", "git", "claude"):
        host.plant(name)
    codex_bin = tmp_path / "bin"
    install_as(codex_bin, "codex")
    host.activate(monkeypatch, host.bin_dir, codex_bin)
    worktree = tmp_path / "node-worktrees/161/us1"
    worktree.mkdir(parents=True)

    backend = BwrapBackend(executable="codex", owner_path=codex_layout.codex_owner_path)
    argv = backend._build_argv(_invocation(worktree, codex_bin))
    mounts = _binds(argv)
    assert not any(
        source == str(codex_layout.codex_bootstrap_source)
        or source == str(codex_layout.codex_owner_path)
        for source, _destination in mounts
    )
    owner_overlays = [
        argv[index + 1]
        for index, token in enumerate(argv)
        if token == "--tmpfs" and index + 1 < len(argv)
    ]
    assert str(codex_layout.codex_owner_path) in owner_overlays

    home = tmp_path / "node-home"
    home.mkdir(parents=True)
    context = _context(home, attempt=1)
    CodexAdapter()._seed_home(
        home,
        codex_layout.codex_bootstrap_source,
        context,
    )
    staged = home / ".codex/auth.json"
    assert staged.is_file()
    assert staged.stat().st_mode & 0o777 == 0o600
    assert staged.read_bytes() == codex_layout.codex_bootstrap_source.read_bytes()


def _invocation(worktree: Path, codex_bin: Path) -> object:
    """A Codex invocation carrying only the child-facing environment."""
    from factory.workgraph.adapter import AgentInvocation, InvocationOutputPolicy

    return AgentInvocation(
        argv=[str(codex_bin / "codex"), "exec", "-"],
        prompt="Implement US1.\n",
        worktree=worktree,
        env={
            "HOME": str(worktree.parent / "us1-home"),
            CODEX_HOME_ENV: str(worktree.parent / "us1-home/.codex"),
        },
        log=None,
        standards_path=None,
        model_alias="ollama-cloud/glm-5.3-flash",
        output_policy=InvocationOutputPolicy.SEPARATE,
        stderr_log=None,
    )


def _context(home: Path, *, attempt: int) -> AttemptContext:
    return AttemptContext(
        epic_id="161",
        node_id="us1",
        attempt=attempt,
        prompt="Implement US1.\n",
        worktree_path=str(home.parent / "worktree"),
        home_path=str(home),
        proxy_url="http://gateway.invalid",
        virtual_key="synthetic-virtual-key",
        model_alias="codex/gpt-5",
        session_id="synthetic-session",
        timeout_s=60,
        agent="codex",
        route="subscription",
    )


def test_gateway_and_claude_deployments_gain_no_codex_subscription_surface(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The existing non-Codex artifacts stay semantically unchanged."""
    layout = resolve_layout(
        home=tmp_path / "home",
        install_root=tmp_path / "ergane",
        unit_dir=tmp_path / "units",
        generated_dir=tmp_path / "generated",
        interpreter=tmp_path / "home/.venv/bin/python3",
        temporal_mode="external",
    )
    worker = _worker_text(layout)
    assert not any(
        value.startswith("ERGANE_CODEX_") for value in _directive(worker, "Environment")
    )
    assert "auth.json" not in worker

    host = PlantedHost(tmp_path / "host")
    for name in ("uv", "node", "git", "claude"):
        host.plant(name)
    codex_bin = tmp_path / "bin"
    install_as(codex_bin, "codex")
    host.activate(monkeypatch, host.bin_dir, codex_bin)
    worktree = tmp_path / "node-worktrees/161/us1"
    worktree.mkdir(parents=True)
    argv = BwrapBackend(executable="codex")._build_argv(
        _invocation(worktree, codex_bin)
    )
    assert not any(
        "auth.json" in source or "bootstrap" in source
        for source, _destination in _binds(argv)
    )
    assert not any(
        token.startswith("ERGANE_CODEX_") for token in argv
    )
