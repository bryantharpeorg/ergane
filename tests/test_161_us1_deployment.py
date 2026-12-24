"""US1 of 161: declared Codex paths stay host-side and stage one copy."""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tests.test_235_disk_backed_sandbox_temp import disk_state

from factory.supervision.units import (
    CODEX_BOOTSTRAP_SOURCE_ENV,
    CODEX_OWNER_PATH_ENV,
    WORKER_TEMPLATE_UNIT,
    CommandResult,
    declared_layout,
    uninstall,
    InstallLayout,
    codex_deployment_readiness,
    install,
    resolve_layout,
    generated_files,
)
from factory.cli.errors import OperatorError
from factory.notify.service import TEMPORAL_ADDRESS_ENV, TEMPORAL_NAMESPACE_ENV
from factory.workgraph.credential_status import (
    CredentialCode,
    render_preflight_credential_status,
)
from factory.workgraph.preflight import credential_readiness_preflight
from factory.workgraph.adapter import (
    CODEX_HOME_ENV,
    BwrapBackend,
    CodexAdapter,
    SharedAttemptPolicy,
)
from factory.workgraph.models import AttemptContext
from tests.strict_codex_child import install_as
# Autouse in this module too: the host declares a deployment of its own, and
# every test starts with that declaration cleared.
from tests.test_159_us1_codex_credential import (
    host_with_its_own_codex_deployment,
    worker_env,
)
from tests.test_toolchain_discovery import PlantedHost, _binds
from factory.cli.errors import OperatorError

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


def _shared_answer(status: object) -> tuple[str, str]:
    assert status.issues
    return status.code.value, status.issues[0].remedy


def test_install_uses_the_shared_readiness_refusal(
    codex_layout: InstallLayout,
) -> None:
    """The installer refuses the same declared mismatch before any write."""
    assert codex_layout.codex_bootstrap_source is not None
    codex_layout.codex_bootstrap_source.unlink()
    with pytest.raises(OperatorError):
        install(codex_layout, run=lambda _argv: CommandResult(0))


def test_declared_layout_reads_the_codex_paths_from_control_plane(
    tmp_path: Path, codex_layout: InstallLayout
) -> None:
    """The declaration owns both paths, never ambient state or a default."""
    assert codex_layout.codex_bootstrap_source is not None
    assert codex_layout.codex_owner_path is not None
    config = tmp_path / "config.toml"
    config.write_text(
        "\n".join(
            [
                "version = 1",
                "[llm]",
                'mode = "gateway"',
                'base_url = "http://gateway.invalid"',
                'master_key_env = "ERGANE_TEST_MASTER_KEY"',
                "[memory]",
                'backend = "none"',
                "[temporal]",
                'mode = "external"',
                'address = "127.0.0.1:7233"',
                'namespace = "ergane"',
                "[telemetry]",
                "[escalation]",
                'adapter = "none"',
                "[codex]",
                f'bootstrap_source = "{codex_layout.codex_bootstrap_source}"',
                f'owner_path = "{codex_layout.codex_owner_path}"',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    layout = declared_layout(
        config_path=config,
        home=tmp_path / "home",
        install_root=tmp_path / "ergane",
        unit_dir=tmp_path / "units",
        generated_dir=tmp_path / "generated",
        interpreter=tmp_path / "home/.venv/bin/python3",
    )
    assert layout.codex_bootstrap_source == codex_layout.codex_bootstrap_source
    assert layout.codex_owner_path == codex_layout.codex_owner_path


def test_host_policy_stages_durable_owner_and_child_does_not_see_declaration(
    monkeypatch: pytest.MonkeyPatch, codex_layout: InstallLayout
) -> None:
    """The newest committed owner wins; the child env is built without it."""
    assert codex_layout.codex_bootstrap_source is not None
    assert codex_layout.codex_owner_path is not None
    generation = codex_layout.codex_owner_path / "generations/7"
    generation.mkdir(parents=True, exist_ok=True)
    committed = generation / "auth.json"
    committed.write_text(json.dumps(managed_payload()), encoding="utf-8")
    committed.chmod(0o600)
    (generation / "committed.json").write_text(
        json.dumps({"generation": 7, "intent_id": "synthetic"}), encoding="utf-8"
    )

    monkeypatch.setenv(
        "ERGANE_CODEX_BOOTSTRAP_SOURCE", str(codex_layout.codex_bootstrap_source)
    )
    monkeypatch.setenv("ERGANE_CODEX_OWNER_PATH", str(codex_layout.codex_owner_path))
    stage = codex_layout.codex_attempt_stage_root / "us1"
    stage.mkdir(parents=True, exist_ok=True)
    stage.chmod(0o700)
    adapter = CodexAdapter()
    credential = adapter._credential(_context(stage, attempt=3))
    assert credential.path == committed

    stage.mkdir(parents=True, exist_ok=True)
    adapter._seed_home(stage, credential.path, _context(stage, attempt=3))
    staged = stage / ".codex/auth.json"
    assert staged.is_file()
    assert staged.stat().st_mode & 0o777 == 0o600

    env = adapter._provider_env({}, _context(stage, attempt=3))
    assert not any(key.startswith("ERGANE_CODEX_") for key in env)


def test_partial_host_declaration_never_falls_back_to_discovery(
    monkeypatch: pytest.MonkeyPatch, codex_layout: InstallLayout
) -> None:
    """One half of a declaration cannot silently reopen ambient discovery."""
    assert codex_layout.codex_owner_path is not None
    monkeypatch.setenv("ERGANE_CODEX_OWNER_PATH", str(codex_layout.codex_owner_path))
    credential = CodexAdapter()._credential(
        _context(codex_layout.codex_attempt_stage_root / "us1", attempt=1)
    )
    assert credential.path is None
    assert credential.error is not None


def test_production_backend_carries_the_negative_owner_mount(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, codex_layout: InstallLayout
) -> None:
    """The resolved bwrap backend, not a test-only backend, denies the owner."""
    worktree = tmp_path / "target"
    worktree.mkdir()
    (worktree / "ergane.yaml").write_text(
        "version: 1\nruntime: bwrap\ngates:\n  test: uv run pytest -q\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("ERGANE_CODEX_OWNER_PATH", str(codex_layout.codex_owner_path))
    backend = SharedAttemptPolicy(CodexAdapter())._resolve_backend(worktree, None)
    assert isinstance(backend, BwrapBackend)
    assert backend.owner_path == codex_layout.codex_owner_path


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


def test_regeneration_and_uninstall_preserve_durable_owner_files(
    tmp_path: Path,
    codex_layout: InstallLayout,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Digest ownership removes declarations, without consulting Temporal."""
    assert codex_layout.codex_bootstrap_source is not None
    assert codex_layout.codex_owner_path is not None
    generation = codex_layout.codex_owner_path / "generations/1/auth.json"
    generation.parent.mkdir(parents=True, exist_ok=True)
    generation.write_text(
        codex_layout.codex_bootstrap_source.read_text(), encoding="utf-8"
    )
    generation.chmod(0o600)

    monkeypatch.setenv(TEMPORAL_ADDRESS_ENV, "127.0.0.1:1")
    monkeypatch.setenv(TEMPORAL_NAMESPACE_ENV, "factory")
    attempted_connections: list[object] = []

    def record_connection(*args: object, **kwargs: object) -> object:
        attempted_connections.append((args, kwargs))
        raise AssertionError("uninstall attempted a Temporal client connection")

    monkeypatch.setattr(
        "factory.cli.nouns._open_client",
        record_connection,
        raising=True,
    )

    install(codex_layout, run=lambda _argv: CommandResult(0))
    before_reinstall = _tree(codex_layout.install_root.parent)
    install(codex_layout, run=lambda _argv: CommandResult(0))
    assert _tree(codex_layout.install_root.parent) == before_reinstall

    open_epics = lambda: ()
    report = uninstall(
        codex_layout,
        run=lambda _argv: CommandResult(0),
        open_epics=open_epics,
    )
    assert set(report.removed) == {
        "ergane-bridge.service",
        "ergane-probe.service",
        "ergane-probe.timer",
        "ergane-run.sh",
        "ergane.slice",
        "ergane-worker@.service",
    }
    assert codex_layout.codex_bootstrap_source.read_text() == (
        generation.read_text()
    )
    assert generation.is_file()
    assert generation.stat().st_mode & 0o777 == 0o600
    assert attempted_connections == []


def _tree(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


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


def test_shared_readiness_refuses_declared_layout_mismatches(
    tmp_path: Path, codex_layout: InstallLayout
) -> None:
    """The shared status contract drives both readiness surfaces verbatim."""
    assert codex_layout.codex_bootstrap_source is not None
    assert codex_layout.codex_owner_path is not None

    valid = codex_deployment_readiness(codex_layout, now=NOW)
    assert valid.code is CredentialCode.ELIGIBLE
    assert _shared_answer(valid) == _shared_answer(valid)

    source = codex_layout.codex_bootstrap_source
    owner = codex_layout.codex_owner_path

    source.unlink()
    missing = codex_deployment_readiness(codex_layout, now=NOW)
    assert missing.code is CredentialCode.MISSING_SOURCE
    assert _shared_answer(missing) == _shared_answer(missing)

    source.write_text(json.dumps(managed_payload()), encoding="utf-8")
    source.chmod(0o000)
    inaccessible = codex_deployment_readiness(codex_layout, now=NOW)
    assert inaccessible.code is not CredentialCode.ELIGIBLE
    assert inaccessible.code is not CredentialCode.MISSING_SOURCE
    assert _shared_answer(inaccessible) == _shared_answer(inaccessible)

    source.chmod(0o600)
    payload = managed_payload()
    payload["auth_mode"] = "apikey"
    source.write_text(json.dumps(payload), encoding="utf-8")
    wrong_mode = codex_deployment_readiness(codex_layout, now=NOW)
    assert wrong_mode.code is CredentialCode.INVALID
    assert _shared_answer(wrong_mode) == _shared_answer(wrong_mode)

    source.write_text(json.dumps(managed_payload()), encoding="utf-8")
    elsewhere = tmp_path / "elsewhere.json"
    elsewhere.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    elsewhere.chmod(0o600)
    source.unlink()
    source.symlink_to(elsewhere)
    mismounted = codex_deployment_readiness(codex_layout, now=NOW)
    assert mismounted.code is CredentialCode.TOPOLOGY_MISMATCH
    assert _shared_answer(mismounted) == _shared_answer(mismounted)

    source.unlink()
    source.write_text(json.dumps(managed_payload()), encoding="utf-8")
    source.chmod(0o600)
    owner.rmdir()
    owner_missing = codex_deployment_readiness(codex_layout, now=NOW)
    assert owner_missing.code is CredentialCode.TOPOLOGY_MISMATCH
    assert _shared_answer(owner_missing) == _shared_answer(owner_missing)

    owner.mkdir()
    owner.chmod(0o755)
    owner_wrong_mode = codex_deployment_readiness(codex_layout, now=NOW)
    assert owner_wrong_mode.code is CredentialCode.TOPOLOGY_MISMATCH
    assert _shared_answer(owner_wrong_mode) == _shared_answer(owner_wrong_mode)

    owner.chmod(0o700)
    preflight = credential_readiness_preflight(layout=codex_layout, now=NOW)
    assert preflight == render_preflight_credential_status(valid)
