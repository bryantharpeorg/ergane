"""US3 of 155: a Codex node runs on a ChatGPT subscription.

A persona names `agent: codex` and `route: subscription`; the attempt runs
against the ChatGPT sign-in the worker declares, with no virtual key minted and
no metered spend. Like `test_155_us1_codex_gateway.py`, these tests launch a
real child — `tests/stub_codex.py` standing in for the CLI — and read back what
it recorded. Scenarios: US3-S1/FR-006 (no key minted; the node home seeded from
the declared `auth.json`); US3-S2 (the recorded `credential_source` is redacted
provenance, so a subscription run is distinguishable from a gateway run in the
evidence).

155 landed with a search for the operator's own login, and 252 kept it for a
worker that declares no owner. D-137 removed it: with no declaration the launch
is refused, whatever login the host has. The rotation hazard US3-S3 recorded
went with it, because no copy of the operator's login is made any more.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Callable

import pytest
from temporalio.testing import ActivityEnvironment

from factory.activities.usage_activities import (
    IssueKeyInput,
    issue_attempt_key,
    key_alias_for,
)
from factory.usage.models import Termination
from factory.supervision.units import (
    CODEX_BOOTSTRAP_SOURCE_ENV,
    CODEX_OWNER_PATH_ENV,
)
from factory.workgraph.adapter import (
    ATTEMPT_ARCHIVE_ENV,
    AdapterError,
    CODEX_GATEWAY_KEY,
    HostAgentBackend,
    home_path,
    transcript_dir,
)
from factory.workgraph.models import AttemptContext
from tests.conftest import FakeLiteLLM
from tests.stub_codex import (
    CODEX_HOME_ENV,
    RECORD_DIRNAME,
    codex_home,
    install_as,
    last_invocation,
    write_control,
)

EPIC = "155-codex-runs-as-a-second-runner"
NODE = "us3"

#: Not 1: the attempt number names the archive directory, and an off-by-one
#: that always wrote `attempt-1` would pass every test that ran one attempt.
ATTEMPT = 2

SESSION_ID = "7d3f6a91-2b4e-4c55-8a19-3e7c5d6b4a32"
PROXY_URL = "http://litellm.test:4000"
VIRTUAL_KEY = "sk-virtual-155-codex-runs-as-a-second-runner-us3-2"
MODEL_ALIAS = "ollama-cloud/glm-5.3-flash"
PROMPT = "You are the implementer persona.\n\n## Scope\n\nImplement US3.\n"
PERSONA = "codex-subscription-CHANGEME"
SPEC_REF = "155-codex-runs-as-a-second-runner/us3"

#: Long enough that no test races its deadline; the production value is the
#: persona registry's (FR-010).
GENEROUS_TIMEOUT_S = 60

FAKE_AUTH_JSON = {
    "auth_mode": "chatgpt",
    "OPENAI_API_KEY": None,
    "tokens": {
        "id_token": (
            "synthetic-id-token.eyJleHAiOjk5OTk5OTk5OTl9.synthetic-signature"
        ),
        "access_token": "synthetic-access-token",
        "refresh_token": "synthetic-refresh-token",
        "account_id": "synthetic-account-id",
    },
    "last_refresh": "2026-01-01T00:00:00+00:00",
}


# --- setup -------------------------------------------------------------------


@pytest.fixture
def codex_bin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """`tests/stub_codex.py` where `codex` would be found (R6); nothing
    configures the binary in production, so the tests do not either."""
    bin_dir = tmp_path / "bin"
    install_as(bin_dir, "codex")
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return bin_dir


@pytest.fixture
def worktree(tmp_path: Path) -> Path:
    """Where the agent runs. A directory, not a repository — the adapter's
    contract is "cwd is the path you were handed"."""
    path = tmp_path / "worktrees" / EPIC / NODE
    path.mkdir(parents=True)
    return path


@pytest.fixture
def factory_root(tmp_path: Path) -> Path:
    """The worker host's state directory."""
    return tmp_path / ".factory"


@pytest.fixture
def node_home(factory_root: Path) -> Path:
    """The per-node home — the parent of the seeded CODEX_HOME."""
    return home_path(factory_root, EPIC, NODE)


@pytest.fixture
def operator_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A writable stand-in for the operator's real home directory, wired the
    way the discovery tests drive it — no test here touches the host's real
    home (constitution II)."""
    home = tmp_path / "operator-home"
    home.mkdir()
    monkeypatch.setattr("factory.workgraph.adapter._operator_home", lambda: home)
    return home


@pytest.fixture
def attempt(worktree: Path, node_home: Path) -> Callable[..., AttemptContext]:
    """A subscription-routed Codex attempt; `attempt(route="gateway")`
    overrides one field."""

    def build(**overrides: Any) -> AttemptContext:
        fields: dict[str, Any] = {
            "epic_id": EPIC,
            "node_id": NODE,
            "attempt": ATTEMPT,
            "prompt": PROMPT,
            "worktree_path": str(worktree),
            "home_path": str(node_home),
            "proxy_url": PROXY_URL,
            "virtual_key": VIRTUAL_KEY,
            "model_alias": MODEL_ALIAS,
            "session_id": SESSION_ID,
            "timeout_s": GENEROUS_TIMEOUT_S,
            "agent": "codex",
            "route": "subscription",
        }
        return AttemptContext(**(fields | overrides))

    return build


@pytest.fixture
def adapter(codex_bin: Path, node_home: Path) -> Any:
    """The Codex adapter; the shim is `tests/stub_codex.py` where `codex`
    would be found (R6) — the class names no path, production resolves
    `codex` off the child's `PATH`."""
    from factory.workgraph.adapter import CodexAdapter

    return CodexAdapter(
        executable="codex",
        grace_s=0.4,
        backend=HostAgentBackend(executable="codex"),
    )


@pytest.fixture(autouse=True)
def worker_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """A worker host's environment: credentials planted for every test — the
    allowlist's promise is that no launch anywhere can carry them. Claude's
    long-lived token is planted too: a worker that runs Claude subscription
    personas carries it, and a Codex child must receive none of it."""
    monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-master-must-never-reach-an-agent")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "1234567:telegram-bot-token-must-never-reach-an-agent")
    monkeypatch.setenv(
        "CLAUDE_CODE_OAUTH_TOKEN", "sk-ant-claude-token-must-never-reach-a-codex-child"
    )
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    monkeypatch.setenv("TERM", "dumb")
    # This suite plants its own credential under `operator_home`. A Codex app
    # session may export a real relocated home or managed-owner deployment;
    # neither may outrank the synthetic fixture and enter test evidence.
    for name in (
        CODEX_HOME_ENV,
        CODEX_BOOTSTRAP_SOURCE_ENV,
        CODEX_OWNER_PATH_ENV,
    ):
        monkeypatch.delenv(name, raising=False)


def _write_auth_json(operator_home: Path) -> Path:
    """Write a synthetic login where `codex login` keeps one under `operator_home`."""
    path = operator_home / ".codex" / "auth.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(FAKE_AUTH_JSON, indent=2), encoding="utf-8")
    path.chmod(0o600)
    return path


@pytest.fixture
def declared_login(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The login this worker declares for the factory: a bootstrap file and an
    owner root with no committed generation yet, as a new deployment has."""
    source = _write_auth_json(tmp_path / "factory-login")
    monkeypatch.setenv(CODEX_BOOTSTRAP_SOURCE_ENV, str(source))
    monkeypatch.setenv(CODEX_OWNER_PATH_ENV, str(tmp_path / "codex-owner"))
    return source


# --- US3-S1: no virtual key is minted (the dispatch half) -----------------------


async def test_a_subscription_codex_dispatch_leases_no_virtual_key(
    litellm_env: FakeLiteLLM,
) -> None:
    """US3-S1, the dispatch half / FR-006: a persona declaring `agent: codex`
    and `route: subscription` mints no virtual key. The route logic 154 wired
    is generic and already answers this combination — this pins it for the
    agent it now names, because a mint here would be a live credential with
    nothing to use it and an attribution row that reads zero."""
    lease = await ActivityEnvironment().run(
        issue_attempt_key,
        IssueKeyInput(
            node_id=NODE,
            epic_id=EPIC,
            attempt=ATTEMPT,
            persona=PERSONA,
            spec_ref=SPEC_REF,
            models=[MODEL_ALIAS],
            agent="codex",
            route="subscription",
        ),
    )

    assert lease.key == ""
    assert "POST /key/generate" not in litellm_env.routes
    # The attempt still has an identity — a subscription attempt gets its
    # ledger row like any other (001 US2 FR-007).
    assert lease.key_alias == key_alias_for(EPIC, NODE, ATTEMPT, PERSONA)


# --- US3-S1: the node home is seeded from the declared auth.json ----------------


async def test_a_subscription_attempt_seeds_the_node_home_from_the_declared_auth_json(
    adapter: Any,
    attempt: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    node_home: Path,
    declared_login: Path,
) -> None:
    """US3-S1 / FR-006: the declared `auth.json` is copied into the per-node
    CODEX_HOME, whole and private — and no provider config is written, because
    the CLI's own default provider reads that file, while a gateway declaration
    whose `env_key` names a variable the subscription never sets would refuse
    the launch (measured, US2 evidence shape 2)."""
    write_control(node_home)

    result = await adapter.run_attempt(attempt(), factory_root=factory_root)

    assert result.termination == Termination.COMPLETED
    seeded = codex_home(node_home) / "auth.json"
    assert seeded.is_file(), "the declared credential never reached the node home"
    assert json.loads(seeded.read_text(encoding="utf-8")) == FAKE_AUTH_JSON
    assert seeded.stat().st_mode & 0o777 == 0o600
    assert not (codex_home(node_home) / "config.toml").exists()


async def test_a_subscription_child_env_carries_no_credential_at_all(
    adapter: Any,
    attempt: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    node_home: Path,
    declared_login: Path,
) -> None:
    """US3-S1, the env half: the subscription credential travels as the seeded
    file, never as an environment variable — no gateway key (none was minted),
    no Claude token (that credential is Claude's), and the allowlist stays
    closed to the worker's planted credentials by omission."""
    write_control(node_home)

    await adapter.run_attempt(attempt(), factory_root=factory_root)

    env = last_invocation(worktree)["env"]
    assert set(env) == {
        "HOME",
        "PATH",
        "LANG",
        "TERM",
        CODEX_HOME_ENV,
        ATTEMPT_ARCHIVE_ENV,
    }
    assert env[CODEX_HOME_ENV] == str(codex_home(node_home))
    assert env["HOME"] == str(node_home)
    # Named out of the set above because they are the two credentials a
    # mixed-worker host could leak here: the gateway key and Claude's token.
    assert CODEX_GATEWAY_KEY not in env
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in env


# --- US3-S2: credential_source names the file it came from ----------------------


async def test_the_recorded_credential_source_is_redacted_provenance(
    adapter: Any,
    attempt: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    node_home: Path,
    declared_login: Path,
) -> None:
    """US3-S2 / FR-006, narrowed by 159: the attempt records redacted
    provenance, so a subscription run is distinguishable from a gateway run
    without a host path in the workflow record."""
    write_control(node_home)

    result = await adapter.run_attempt(attempt(), factory_root=factory_root)

    assert result.termination == Termination.COMPLETED
    assert result.credential_source is not None
    provenance = json.loads(result.credential_source)
    assert provenance == {
        "credential_mode": "managed-chatgpt",
        "generation": 1,
        "owner_id": "codex-factory",
        "path_identity": provenance["path_identity"],
        "source_kind": "codex-file",
    }
    assert str(declared_login) not in result.credential_source


async def test_a_gateway_run_records_no_credential_source(
    adapter: Any,
    attempt: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    node_home: Path,
    operator_home: Path,
) -> None:
    """US3-S2, the control half: a gateway run's credential is the attempt's
    virtual key (constitution V) — there is no discovered file, and the record
    says so by carrying none. The absence is what makes the two routes
    distinguishable in the evidence."""
    write_control(node_home)

    result = await adapter.run_attempt(attempt(route="gateway"), factory_root=factory_root)

    assert result.termination == Termination.COMPLETED
    assert result.credential_source is None


# --- D-137: no builder uses the operator's own login ----------------------------


@pytest.mark.parametrize("declared", ["neither", "owner-only", "source-only"])
async def test_an_undeclared_owner_refuses_and_leaves_the_operators_login_alone(
    adapter: Any,
    attempt: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    node_home: Path,
    operator_home: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    declared: str,
) -> None:
    """Constitution XI says the operator login is never reused, and a worker that
    declared no owner used to copy it into the node's home. The host here has a
    valid login in both places the CLI keeps one, and the launch still refuses
    before a child starts, naming what to declare."""
    _write_auth_json(operator_home)
    relocated = _write_auth_json(tmp_path / "relocated")
    monkeypatch.setenv(CODEX_HOME_ENV, str(relocated.parent))
    if declared == "owner-only":
        monkeypatch.setenv(CODEX_OWNER_PATH_ENV, str(tmp_path / "codex-owner"))
    elif declared == "source-only":
        monkeypatch.setenv(CODEX_BOOTSTRAP_SOURCE_ENV, str(relocated))

    with pytest.raises(AdapterError) as refusal:
        await adapter.run_attempt(attempt(), factory_root=factory_root)

    message = str(refusal.value)
    assert CODEX_OWNER_PATH_ENV in message
    assert CODEX_BOOTSTRAP_SOURCE_ENV in message
    assert "No builder uses the operator's own Codex login" in message
    assert not (worktree / RECORD_DIRNAME).exists()
    assert not (codex_home(node_home) / "auth.json").exists()


async def test_a_declared_login_that_is_missing_refuses_beside_a_valid_operator_login(
    adapter: Any,
    attempt: Callable[..., AttemptContext],
    worktree: Path,
    factory_root: Path,
    node_home: Path,
    operator_home: Path,
    declared_login: Path,
) -> None:
    """A declared source that is not there stays missing. It is never replaced by
    the login the host happens to have."""
    _write_auth_json(operator_home)
    declared_login.unlink()

    with pytest.raises(AdapterError):
        await adapter.run_attempt(attempt(), factory_root=factory_root)

    assert not (worktree / RECORD_DIRNAME).exists()
    assert not (codex_home(node_home) / "auth.json").exists()
