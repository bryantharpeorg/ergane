"""Observe the host profile and credential boundary from real gate commands."""

from __future__ import annotations

import shlex
import sys
from pathlib import Path
from typing import Callable

import pytest
import yaml

from factory.verify.gates import (
    SCRUBBED_ENV_ALLOWLIST,
    BwrapGateExecutor,
    SubprocessGateExecutor,
    run_gates,
    scrubbed_env,
)
from factory.verify.models import GateStatus
from tests.test_gates import FACTORY_CREDENTIALS, probe_values
from tests.test_us5_gates import BWRAP_PRESENT, _build_nested_worktree_repo


ROOT = Path(__file__).resolve().parents[1]
EXPECTED_ALLOWLIST = (
    "PATH",
    "HOME",
    "TMPDIR",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TZ",
    "TERM",
    "USER",
    "LOGNAME",
    "SHELL",
    "ERGANE_LOCAL_PROFILE",
)


def _profile_gate(node_worktree: Callable[..., Path]) -> Path:
    worktree = node_worktree("env-probe")
    code = (
        f"import os, sys; sys.path.insert(0, {str(ROOT)!r}); "
        "from scripts.ci_evidence.execution_profiles import local_profile; "
        "print('profile=[' + os.environ.get('ERGANE_LOCAL_PROFILE', '<unset>') + ']', flush=True); "
        "resolved = local_profile(usable_cpus=16); "
        "print(resolved['name'], resolved['workers'])"
    )
    (worktree / "ergane.yaml").write_text(
        yaml.safe_dump(
            {
                "version": 1,
                "runtime": "bwrap",
                "gates": {"test": shlex.join([sys.executable, "-c", code])},
                "timeouts": {"test": 30},
            }
        ),
        encoding="utf-8",
    )
    return worktree


def test_subprocess_gate_sees_host_profile_without_credentials(
    node_worktree: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    worktree = node_worktree("env-probe")
    monkeypatch.setenv("ERGANE_LOCAL_PROFILE", "local-8")
    monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-master-must-not-leak")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "42:bot-token-must-not-leak")
    monkeypatch.setenv("FACTORY_TEST_CANARY", "canary-must-not-leak")

    results = run_gates(worktree, executor=SubprocessGateExecutor())

    assert len(results) == 1
    probe = results[0]
    assert probe.status is GateStatus.PASS, probe.output_tail
    for leak in ("sk-master-must-not-leak", "42:bot-token-must-not-leak"):
        assert leak not in probe.output_tail
    assert "FACTORY_TEST_CANARY" not in probe.output_tail
    assert "canary-must-not-leak" not in probe.output_tail
    reported = probe_values(probe.output_tail)
    for name in FACTORY_CREDENTIALS:
        assert reported[name] in ("<unset>", ""), f"{name} reached the gate"
    assert reported["PATH"] not in ("<unset>", "")
    assert reported["HOME"] not in ("<unset>", "")
    assert Path(reported["PWD"]).resolve() == worktree.resolve()
    assert 'declare -x ERGANE_LOCAL_PROFILE="local-8"' in probe.output_tail, probe.output_tail


def test_gate_resolves_declared_local_12(
    node_worktree: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    worktree = _profile_gate(node_worktree)
    monkeypatch.setenv("ERGANE_LOCAL_PROFILE", "local-12")

    results = run_gates(worktree, executor=SubprocessGateExecutor())

    assert len(results) == 1
    gate = results[0]
    assert gate.status is GateStatus.PASS, gate.output_tail
    assert gate.output_tail.splitlines() == ["profile=[local-12]", "local-12 12"], gate.output_tail


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
def test_bwrap_gate_sees_host_profile_in_nested_worktree_without_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, worktree = _build_nested_worktree_repo(
        tmp_path,
        "echo profile=[${ERGANE_LOCAL_PROFILE-<unset>}] "
        "&& echo key=[${LITELLM_MASTER_KEY-<unset>}]",
    )
    monkeypatch.setenv("ERGANE_LOCAL_PROFILE", "local-8")
    monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-master-must-not-leak")

    results = run_gates(worktree, executor=BwrapGateExecutor())

    assert len(results) == 1
    gate = results[0]
    assert gate.status is GateStatus.PASS, gate.output_tail
    assert probe_values(gate.output_tail) == {"profile": "local-8", "key": "<unset>"}
    assert "sk-master-must-not-leak" not in gate.output_tail


@pytest.mark.parametrize("declaration", [None, ""], ids=["unset", "exported-empty"])
def test_gate_sees_no_empty_profile_and_resolves_local_4(
    node_worktree: Callable[..., Path], monkeypatch: pytest.MonkeyPatch,
    declaration: str | None,
) -> None:
    worktree = _profile_gate(node_worktree)
    if declaration is None:
        monkeypatch.delenv("ERGANE_LOCAL_PROFILE", raising=False)
    else:
        monkeypatch.setenv("ERGANE_LOCAL_PROFILE", declaration)

    results = run_gates(worktree, executor=SubprocessGateExecutor())

    assert len(results) == 1
    gate = results[0]
    assert gate.status is GateStatus.PASS, gate.output_tail
    assert gate.output_tail.splitlines() == ["profile=[<unset>]", "local-4 4"], gate.output_tail


def test_gate_refuses_unknown_profile_without_silent_fallback(
    node_worktree: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    worktree = _profile_gate(node_worktree)
    monkeypatch.setenv("ERGANE_LOCAL_PROFILE", "local-99")

    results = run_gates(worktree, executor=SubprocessGateExecutor())

    assert len(results) == 1
    gate = results[0]
    assert gate.status is GateStatus.FAIL, gate.output_tail
    assert gate.exit_code == 1
    assert probe_values(gate.output_tail)["profile"] == "local-99"
    assert "unapproved execution profile: 'local-99'" in gate.output_tail
    assert "local-4 4" not in gate.output_tail


def test_allowlist_adds_exactly_the_host_profile_and_scrubs_hostile_mapping() -> None:
    assert SCRUBBED_ENV_ALLOWLIST == EXPECTED_ALLOWLIST
    assert not set(FACTORY_CREDENTIALS).intersection(SCRUBBED_ENV_ALLOWLIST)
    allowed = {name: f"allowed-{name}" for name in EXPECTED_ALLOWLIST}
    allowed["ERGANE_LOCAL_PROFILE"] = "local-8"
    hostile = {
        **allowed,
        **dict.fromkeys(FACTORY_CREDENTIALS, "credential-must-not-leak"),
        "LITELLM_PROXY_URL": "http://worker.invalid",
        "AWS_SECRET_ACCESS_KEY": "aws-must-not-leak",
        "TOMORROWS_CREDENTIAL": "not-invented-yet",
        "ERGANE_UNLISTED_CANARY": "canary-must-not-leak",
    }

    assert scrubbed_env(hostile) == allowed
