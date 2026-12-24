"""The host's gate width crosses the credential boundary as one explicit fact."""

from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path
from typing import Callable

import pytest

from factory.verify.gates import (
    SCRUBBED_ENV_ALLOWLIST,
    BwrapGateExecutor,
    SubprocessGateExecutor,
    run_gates,
    scrubbed_env,
)
from factory.verify.models import GateResult, GateStatus
from tests.test_235_disk_backed_sandbox_temp import disk_state  # noqa: F401 - pytest fixture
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


def _profile_gate(node_worktree: Callable[..., Path]) -> GateResult:
    """Resolve the child's own environment, with CPU capacity fixed for CI."""
    worktree = node_worktree("env-probe")
    program = (
        f"import sys; sys.path.insert(0, {str(ROOT)!r}); "
        "from scripts.ci_evidence.execution_profiles import local_profile; "
        "allocation = local_profile(usable_cpus=16); "
        "print(allocation['name'], allocation['workers'])"
    )
    command = shlex.join([sys.executable, "-c", program])
    (worktree / "ergane.yaml").write_text(
        f"version: 1\nruntime: bwrap\ngates:\n  test: {json.dumps(command)}\n"
        "timeouts:\n  test: 30\n",
        encoding="utf-8",
    )
    results = run_gates(worktree, executor=SubprocessGateExecutor())
    assert len(results) == 1
    return results[0]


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
    assert 'declare -x ERGANE_LOCAL_PROFILE="local-8"' in probe.output_tail, (
        probe.output_tail
    )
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


def test_gate_resolves_declared_local_12(
    node_worktree: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ERGANE_LOCAL_PROFILE", "local-12")

    gate = _profile_gate(node_worktree)

    assert gate.status is GateStatus.PASS, gate.output_tail
    assert gate.output_tail.strip() == "local-12 12"


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed (/usr/bin/bwrap required)")
def test_bwrap_gate_sees_host_profile_without_key_in_nested_worktree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, disk_state: Path  # noqa: F811
) -> None:
    monkeypatch.setenv("ERGANE_LOCAL_PROFILE", "local-8")
    monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-master-must-not-leak")
    _, worktree = _build_nested_worktree_repo(
        tmp_path,
        "echo profile=[${ERGANE_LOCAL_PROFILE-<unset>}] && "
        "echo key=[${LITELLM_MASTER_KEY-<unset>}]",
    )

    results = run_gates(worktree, executor=BwrapGateExecutor())

    assert len(results) == 1
    probe = results[0]
    assert probe.status is GateStatus.PASS, probe.output_tail
    assert probe_values(probe.output_tail) == {"profile": "local-8", "key": "<unset>"}
    assert "sk-master-must-not-leak" not in probe.output_tail


@pytest.mark.parametrize("declaration", [None, ""], ids=["unset", "exported-empty"])
def test_gate_defaults_to_local_4_without_a_nonempty_declaration(
    node_worktree: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    declaration: str | None,
) -> None:
    if declaration is None:
        monkeypatch.delenv("ERGANE_LOCAL_PROFILE", raising=False)
    else:
        monkeypatch.setenv("ERGANE_LOCAL_PROFILE", declaration)

    gate = _profile_gate(node_worktree)

    assert gate.status is GateStatus.PASS, gate.output_tail
    assert gate.output_tail.strip() == "local-4 4"


def test_unknown_profile_reaches_gate_and_refuses_without_fallback(
    node_worktree: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ERGANE_LOCAL_PROFILE", "local-99")

    gate = _profile_gate(node_worktree)

    assert gate.status is GateStatus.FAIL, gate.output_tail
    assert gate.exit_code != 0
    assert "unapproved execution profile: 'local-99'" in gate.output_tail
    assert "local-4 4" not in gate.output_tail


def test_allowlist_gains_only_the_host_profile() -> None:
    assert SCRUBBED_ENV_ALLOWLIST == EXPECTED_ALLOWLIST
    assert not set(FACTORY_CREDENTIALS).intersection(SCRUBBED_ENV_ALLOWLIST)
    allowed = {name: f"allowed-{name}" for name in EXPECTED_ALLOWLIST}
    allowed["ERGANE_LOCAL_PROFILE"] = "local-8"
    hostile = {
        **allowed,
        **{name: f"secret-{name}" for name in FACTORY_CREDENTIALS},
        "AWS_SECRET_ACCESS_KEY": "aws-must-not-leak",
        "TOMORROWS_CREDENTIAL": "future-secret-must-not-leak",
        "ERGANE_OTHER_HOST_FACT": "unlisted-ergane-name-must-not-leak",
    }

    assert scrubbed_env(hostile) == allowed
