"""Tests for `ergane install --verify` (US2 of 033-ergane-install).

The evidence rule (constitution VIII) says runtime claims must be met by tool
output pasted verbatim into a comment block in the test file. After the first
run the suite output will be pasted below.

Suite output:

.. code-block:: text

    ........                                                                   [100%]
    8 passed in 0.77s


Follow-up: two defects in `TemporalProbe`
-----------------------------------------

An independent review found that the temporal probe asked Temporal about a
*workflow* (`ergane-install-verify`) and reported a `NOT_FOUND` on it as an
absent namespace, and that nothing bounded the call.  Both were reproduced
before either was fixed.

**Defect 1 — the namespace was never checked.**  On the host the factory runs
on, the namespace exists and the workflow does not:

.. code-block:: text

    $ temporal operator namespace describe -n factory
      NamespaceInfo.Name                    factory
      NamespaceInfo.Id                      d3e55ab2-5a0b-4735-9283-a66d4431ee5d
      NamespaceInfo.Description
      NamespaceInfo.OwnerEmail
      NamespaceInfo.State                   Registered

    $ temporal workflow describe --workflow-id ergane-install-verify --namespace factory
    Error: failed describing workflow: workflow not found for ID: ergane-install-verify

so `ergane install --verify` told the operator to create a namespace that was
already registered.  Reproduced against a live dev server that registers
`ergane-verify` and nothing else, using the probe as it then stood:

.. code-block:: text

    namespace registered on the server: ergane-verify
    [FAIL] temporal: Temporal at 127.0.0.1:41611 does not have namespace `ergane-verify`;
    create it with `temporal operator namespace create ergane-verify`

The landed test hid this by starting a workflow with that exact id before
running verify — it manufactured its own passing condition.  That arrangement
is deleted; `test_verify_all_subsystems_pass` now asserts the workflow is
*absent* and still expects the finding to pass.

**Defect 2 — the call was unbounded.**  `Client.connect` against an address
that accepts and never answers never returns; the old `elapsed >= timeout`
branch could only run after some exception surfaced, so nothing ever fired:

.. code-block:: text

    blackhole at 127.0.0.1:33319
    STILL HANGING after 12.00s -> unbounded

Both new tests, run against the probe before the fix (red):

.. code-block:: text

    E       assert 1 == 0
    E       Failed: TemporalProbe.gather did not return 12s into a 2s timeout
            against a black-holed address — it is unbounded
    =========================== short test summary info ============================
    FAILED tests/test_controlplane_verify.py::test_verify_all_subsystems_pass - a...
    FAILED tests/test_controlplane_verify.py::test_verify_temporal_bounds_a_blackholed_address
    2 failed, 8 passed in 27.80s

After the fix, the same two reproductions, unchanged except for the probe they
run against — the namespace that was reported missing is now found, and the
black-holed address returns inside its declared bound instead of never:

.. code-block:: text

    namespace registered on the server: ergane-verify
    [PASS] temporal: Temporal at 127.0.0.1:33215 has namespace `ergane-verify`

    blackhole at 127.0.0.1:37549 | declared timeout_s = 2
    gather returned after 2.04s
    [FAIL] temporal: timed out after 2s waiting for Temporal at 127.0.0.1:37549

.. code-block:: text

    $ uv run pytest tests/test_controlplane_verify.py -q
    ..........                                                               [100%]
    10 passed in 17.72s

    $ uv run pytest -q
    2448 passed, 44 skipped, 4 warnings in 269.32s (0:04:29)

"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any, AsyncIterator, Callable

import httpx
import pytest
from temporalio.testing import WorkflowEnvironment

import factory.controlplane.config as controlplane_config
import factory.controlplane.verify as verify_module
from factory.cli.main import main as ergane_main
from factory.config import Persona, WriteScope
from factory.controlplane.config import ControlPlaneConfig as Cfg
from factory.controlplane.config import (
    KNOWN_ESC_ADAPTERS,
    load_controlplane_config,
    parse_controlplane_config,
)
from factory.controlplane.failure import describe_failure
from factory.mergequeue.gh import FORGE_CAPABLE, ForgeCapability, GhClient
from factory.mergequeue.models import Finding, Severity
from factory.usage.litellm_client import LiteLLMClient


@pytest.fixture(autouse=True)
def _no_ambient_temporal(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bind the Temporal environment for every test in this file (048-US4).

    Until US4 `verify.py` read the config first, so every test below could
    inherit the operator's exports and not care. Under the one precedence the
    environment wins, and that is not only a red suite: with
    `scripts/ergane-env.sh` loaded, `test_verify_all_subsystems_pass` would
    point the probe at the operator's *live* Temporal instead of the ephemeral
    double it started, and `tests/conftest.py` does not cover these two
    variables. Autouse, so the next Temporal test here inherits the protection.
    """
    monkeypatch.delenv("TEMPORAL_ADDRESS", raising=False)
    monkeypatch.delenv("TEMPORAL_NAMESPACE", raising=False)
    if not os.environ.get("USER"):
        monkeypatch.setenv("USER", "ergane-test")


# ---------------------------------------------------------------------------
# Config builders
# ---------------------------------------------------------------------------


def _full_config_toml(
    *,
    llm_mode: str = "gateway",
    llm_base_url: str = "http://llm.local/v1",
    llm_master_key_env: str = "ERGANE_LLM_MASTER_KEY",
    memory_backend: str = "hindsight",
    memory_url: str = "http://hindsight.local:8888",
    memory_api_key_env: str = "ERGANE_HINDSIGHT_KEY",
    temporal_address: str = "temporal.local:7233",
    temporal_namespace: str = "ergane",
    temporal_timeout_s: int | None = None,
    telemetry_endpoint: str | None = "http://otel.local:4317",
    escalation_bot_token_env: str = "ERGANE_TELEGRAM_BOT_TOKEN",
    escalation_chat_id_env: str = "ERGANE_TELEGRAM_CHAT_ID",
) -> str:
    lines = [
        'version = 1',
        '',
        '[llm]',
        f'mode = "{llm_mode}"',
        f'base_url = "{llm_base_url}"',
        f'master_key_env = "{llm_master_key_env}"',
        '',
        '[memory]',
        f'backend = "{memory_backend}"',
        f'url = "{memory_url}"',
        f'api_key_env = "{memory_api_key_env}"',
        '',
        '[temporal]',
        'mode = "external"',
        f'address = "{temporal_address}"',
        f'namespace = "{temporal_namespace}"',
    ]
    if temporal_timeout_s is not None:
        lines.append(f'timeout_s = {temporal_timeout_s}')
    lines += [
        '',
        '[telemetry]',
    ]
    if telemetry_endpoint is not None:
        lines.append(f'otlp_endpoint = "{telemetry_endpoint}"')
    lines.extend([
        '',
        '[escalation]',
        'adapter = "telegram"',
        f'bot_token_env = "{escalation_bot_token_env}"',
        f'chat_id_env = "{escalation_chat_id_env}"',
    ])
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Live doubles
# ---------------------------------------------------------------------------


@asynccontextmanager
async def _loopback_otlp_listener() -> AsyncIterator[str]:
    """A TCP listener that accepts OTLP/HTTP export and answers 200.

    Returns the `http://127.0.0.1:<port>` endpoint.  Every accepted connection is
    drained and answered so the probe's POST returns cleanly.
    """
    server: asyncio.Server | None = None

    async def _handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            # Drain the request line + headers.
            headers = bytearray()
            while True:
                line = await reader.readline()
                if not line or line in (b"\r\n", b"\n"):
                    break
                headers.extend(line)
            content_length = 0
            for h in headers.split(b"\r\n"):
                if h.lower().startswith(b"content-length:"):
                    content_length = int(h.split(b":", 1)[1].strip())
            # Read the exact body so httpx can receive a complete response.
            if content_length:
                await reader.readexactly(content_length)
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
            await writer.drain()
            # Give the kernel a moment to flush before closing the socket.
            await asyncio.sleep(0.05)
        finally:
            writer.close()
            await writer.wait_closed()

    try:
        server = await asyncio.start_server(_handler, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]  # type: ignore[index]
        yield f"http://127.0.0.1:{port}"
        server.close()
        await server.wait_closed()
    finally:
        if server is not None:
            server.close()
            await server.wait_closed()


def _closed_port() -> str:
    """An address that is certain to refuse a connection: the loopback discard port."""
    return "127.0.0.1:1"


@asynccontextmanager
async def _blackhole_listener() -> AsyncIterator[str]:
    """A TCP listener that completes the handshake and then never answers.

    This is the target US2-S4 actually needs.  `127.0.0.1:1` *refuses*, which
    returns an error immediately and exercises the connection-refused path — it
    says nothing about whether a probe is bounded.  A socket that accepts and
    then goes silent is what makes an unbounded client wait forever, so it is
    the only shape that can tell a timeout from patience.

    Returns a `host:port` address (Temporal's form, no scheme).
    """
    stop = asyncio.Event()

    async def _handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            # Read nothing, write nothing: hold the connection open until teardown.
            await stop.wait()
        finally:
            writer.close()

    server = await asyncio.start_server(_handler, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]  # type: ignore[index]
    try:
        yield f"127.0.0.1:{port}"
    finally:
        stop.set()
        server.close()
        await server.wait_closed()


@asynccontextmanager
async def _loopback_memory_listener(
    *, required_key: str | None = None, data_status: int = 200
) -> AsyncIterator[str]:
    """A tiny HTTP server for the memory probe: 200 on /health for anyone.

    With `required_key`, every other path answers 401 unless the request carries
    that key as a bearer token, which is how a tenant-keyed backend behaves.
    `data_status` is what an authorised read of those paths returns.
    """
    server: asyncio.Server | None = None

    async def _handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            headers = bytearray()
            while True:
                line = await reader.readline()
                if not line or line in (b"\r\n", b"\n"):
                    break
                headers.extend(line)
            content_length = 0
            for h in headers.split(b"\r\n"):
                if h.lower().startswith(b"content-length:"):
                    content_length = int(h.split(b":", 1)[1].strip())
            if content_length:
                await reader.readexactly(content_length)
            status = 200
            if not headers.startswith(b"GET /health "):
                authorised = required_key is None or any(
                    h.lower() == f"authorization: bearer {required_key}".lower().encode()
                    for h in headers.split(b"\r\n")
                )
                status = data_status if authorised else 401
            # One request per connection, so say so: a client that kept this one
            # open would find it closed under its next call.
            writer.write(
                f"HTTP/1.1 {status} Double\r\nConnection: close\r\n"
                f"Content-Length: 2\r\n\r\nok".encode()
            )
            await writer.drain()
            await asyncio.sleep(0.05)
        finally:
            writer.close()
            await writer.wait_closed()

    try:
        server = await asyncio.start_server(_handler, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]  # type: ignore[index]
        yield f"http://127.0.0.1:{port}"
        server.close()
        await server.wait_closed()
    finally:
        if server is not None:
            server.close()
            await server.wait_closed()


@dataclass(frozen=True)
class _SeenRequest:
    """One request a loopback double received, and the credential it carried."""

    path: str
    authorization: str | None


@asynccontextmanager
async def _loopback_llm_listener(
    *,
    seen: list[_SeenRequest] | None = None,
    responses: dict[str, tuple[int, bytes]] | None = None,
) -> AsyncIterator[str]:
    """A tiny HTTP server that answers the LLM probe's chat and admin endpoints.

    US1 extended the probe to mint a key, assert its model constraint, and
    revoke it, so the double now answers /key/generate, /key/info,
    /spend/logs/v2 and /key/delete as well as /chat/completions. `seen` records
    what arrived; `responses` replaces the answer for a path, by status and body.
    """
    server: asyncio.Server | None = None

    async def _handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        # httpx reuses connections, so handle every request on the socket until
        # the client closes it.
        try:
            while True:
                request_line = await reader.readline()
                if not request_line:
                    break
                parts = request_line.decode("ascii", errors="replace").split()
                if len(parts) < 2:
                    break
                raw_path = parts[1]
                path = raw_path.split("?", 1)[0]

                headers = bytearray()
                while True:
                    line = await reader.readline()
                    if not line or line in (b"\r\n", b"\n"):
                        break
                    headers.extend(line)
                content_length = 0
                for h in headers.split(b"\r\n"):
                    if h.lower().startswith(b"content-length:"):
                        content_length = int(h.split(b":", 1)[1].strip())
                if content_length:
                    await reader.readexactly(content_length)
                if seen is not None:
                    authorization = None
                    for h in headers.split(b"\r\n"):
                        if h.lower().startswith(b"authorization:"):
                            authorization = h.split(b":", 1)[1].strip().decode("latin-1")
                    seen.append(_SeenRequest(path=path, authorization=authorization))

                override = (responses or {}).get(path)
                if path == "/chat/completions":
                    body = b'{"choices":[{"message":{"content":"pong"}}]}'
                elif path == "/key/generate":
                    body = b'{"key":"sk-loopback-verify","key_alias":"verify","models":[],"metadata":{},"duration":"5m","max_budget":null}'
                elif path == "/key/info":
                    # Return every alias the shipped registry uses so the
                    # model-constraint assertion passes regardless of which persona
                    # the loopback double was asked about.
                    body = (
                        b'{"key":"sk-loopback-verify","info":{'
                        b'"key_alias":"verify",'
                        b'"models":['
                        b'"ollama-cloud/kimi-k2.7-code",'
                        b'"ollama-cloud/kimi-k3",'
                        b'"ollama-cloud/glm-5.3",'
                        b'"ollama-cloud/glm-5.3-flash",'
                        b'"ollama-cloud/deepseek-v4-flash",'
                        b'"ollama-cloud/glm-5.2",'
                        b'"anthropic/claude-opus-5",'
                        b'"local/qwen3.6-27b"'
                        b'],'
                        b'"metadata":{},'
                        b'"spend":0.0'
                        b'}}'
                    )
                elif path == "/spend/logs/v2":
                    body = b'{"data":[],"total_records":0,"current_page":1,"total_pages":1}'
                elif path == "/key/delete":
                    body = b'{"deleted_keys":["sk-loopback-verify"]}'
                else:
                    body = b'{"error":{"message":"not found"}}'

                status = b"200 OK" if path in (
                    "/chat/completions",
                    "/key/generate",
                    "/key/info",
                    "/spend/logs/v2",
                    "/key/delete",
                ) else b"404 Not Found"
                if override is not None:
                    status = f"{override[0]} Double".encode()
                    body = override[1]
                writer.write(
                    b"HTTP/1.1 " + status + b"\r\nContent-Type: application/json\r\nContent-Length: "
                    + str(len(body)).encode()
                    + b"\r\n\r\n"
                    + body
                )
                await writer.drain()
                await asyncio.sleep(0.05)
        finally:
            writer.close()
            await writer.wait_closed()

    try:
        server = await asyncio.start_server(_handler, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]  # type: ignore[index]
        yield f"http://127.0.0.1:{port}"
        server.close()
        await server.wait_closed()
    finally:
        if server is not None:
            server.close()
            await server.wait_closed()


@asynccontextmanager
async def _loopback_telegram_listener(
    token: str, *, methods: list[str] | None = None
) -> AsyncIterator[str]:
    """A tiny HTTP server that answers the Bot API methods the probe calls.

    `methods` records each method name as it arrives.
    """
    server: asyncio.Server | None = None

    async def _handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            headers = bytearray()
            while True:
                line = await reader.readline()
                if not line or line in (b"\r\n", b"\n"):
                    break
                headers.extend(line)
            content_length = 0
            for h in headers.split(b"\r\n"):
                if h.lower().startswith(b"content-length:"):
                    content_length = int(h.split(b":", 1)[1].strip())
            if content_length:
                await reader.readexactly(content_length)
            method = headers.split(b" ", 2)[1].decode("ascii").rsplit("/", 1)[-1]
            if methods is not None:
                methods.append(method)
            result = {
                "getMe": {
                    "id": 1, "is_bot": True, "first_name": "Ergane", "username": "ergane_bot",
                },
                "getChat": {
                    "id": -1, "type": "group", "title": "floor", "accent_color_id": 0,
                    "max_reaction_count": 1,
                    "accepted_gift_types": {
                        "unlimited_gifts": True, "limited_gifts": True,
                        "unique_gifts": True, "premium_subscription": True,
                        "gifts_from_channels": True,
                    },
                },
                "sendMessage": {
                    "message_id": 42, "chat": {"id": -1, "type": "group"}, "date": 1,
                    "text": "ergane install --verify test message",
                },
            }[method]
            body = json.dumps({"ok": True, "result": result}).encode()
            writer.write(
                b"HTTP/1.1 200 OK\r\nConnection: close\r\n"
                b"Content-Type: application/json\r\nContent-Length: "
                + str(len(body)).encode()
                + b"\r\n\r\n"
                + body
            )
            await writer.drain()
            await asyncio.sleep(0.05)
        finally:
            writer.close()
            await writer.wait_closed()

    try:
        server = await asyncio.start_server(_handler, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]  # type: ignore[index]
        yield f"http://127.0.0.1:{port}/bot{token}/"
        server.close()
        await server.wait_closed()
    finally:
        if server is not None:
            server.close()
            await server.wait_closed()


@dataclass(frozen=True)
class _LiveDoubles:
    otlp_endpoint: str
    memory_endpoint: str
    temporal_environment: WorkflowEnvironment


#: The namespace the live Temporal double registers.  Nothing else is created in
#: it — no workflow, no task queue — so a probe that passes here can only have
#: passed by asking the server about the namespace itself.
LIVE_NAMESPACE = "ergane-verify"

#: A namespace that is never registered on the live double.
ABSENT_NAMESPACE = "absent-namespace"


@pytest.fixture
async def live_doubles() -> AsyncIterator[_LiveDoubles]:
    """Provide live OTLP / memory listeners and a local Temporal dev server.

    `start_local` rather than `start_time_skipping`: the time-skipping test
    server auto-creates every namespace it is asked about, so a namespace check
    against it can never fail and `ABSENT_NAMESPACE` would answer "exists".
    Measured on temporalio 1.31.0 by describing three namespaces against each
    server -- `test_absent_namespace_is_absent_on_the_live_double` below is the
    committed, always-run form of the second half:

    .. code-block:: text

        # WorkflowEnvironment.start_time_skipping()
        target_host: 127.0.0.1:46623
        ergane-verify -> EXISTS ergane-verify 1
        absent-namespace -> EXISTS absent-namespace 1
        default -> EXISTS default 1

        # WorkflowEnvironment.start_local()
        target_host: 127.0.0.1:39469 ns: default
        default -> EXISTS default
        absent-namespace -> RPCError 5 Namespace absent-namespace is not found.

    Follows trap 10: the Temporal server is shut down in a `finally` block so a
    bare signal cannot orphan it.
    """
    async with _loopback_otlp_listener() as otlp_endpoint:
        async with _loopback_memory_listener() as memory_endpoint:
            environment = await WorkflowEnvironment.start_local(namespace=LIVE_NAMESPACE)
            try:
                yield _LiveDoubles(
                    otlp_endpoint=otlp_endpoint,
                    memory_endpoint=memory_endpoint,
                    temporal_environment=environment,
                )
            finally:
                await environment.shutdown()


# ---------------------------------------------------------------------------
# Fake subsystems
# ---------------------------------------------------------------------------


class _FakeLiteLLMClient:
    """A stand-in for the LLM endpoint that returns a tiny completion."""

    def __init__(self, *, persona_model: str | None = None) -> None:
        self.persona_model = persona_model or "fake-model"
        self.completion_calls: list[dict[str, Any]] = []

    async def chat_completion(self, request: dict[str, Any]) -> dict[str, Any]:
        self.completion_calls.append(request)
        return {"choices": [{"message": {"content": "pong"}}]}

    async def issue_key(
        self,
        *,
        key_alias: str,
        models: list[str],
        metadata: dict[str, Any] | None = None,
        ttl: str | None = None,
    ) -> str:
        return "sk-fake-verify-key"

    async def get_key_info(self, key: str) -> dict[str, Any]:
        return {
            "key": key,
            "info": {
                "key_alias": "verify-probe",
                "models": [self.persona_model],
                "metadata": {},
                "spend": 0.0,
            },
        }

    async def fetch_spend_log_rows(self, key: str, *, issued_at: str) -> list[dict[str, Any]]:
        return []

    async def revoke_key_by_tokens(self, keys: list[str]) -> bool:
        return True

    async def aclose(self) -> None:
        pass


class _FakeLLMFactory:
    """Returns the same fake LiteLLM client for every gateway config."""

    def __init__(self, client: _FakeLiteLLMClient) -> None:
        self.client = client
        self.calls: list[Cfg.LLM] = []

    def __call__(self, config: Cfg.LLM) -> _FakeLiteLLMClient:
        self.calls.append(config)
        return self.client


class _FakeTelegramBot:
    """A stand-in for the Telegram Bot that records its send_message calls.

    `failures` maps a method name to the exceptions its next calls raise, in
    order; a method with none left answers.
    """

    def __init__(self, failures: dict[str, list[Exception]] | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self.attempts: list[str] = []
        self.chats: list[Any] = []
        self._failures = failures or {}

    def _attempt(self, method: str) -> None:
        self.attempts.append(method)
        if self._failures.get(method):
            raise self._failures[method].pop(0)

    async def get_me(self) -> Any:
        self._attempt("get_me")
        return SimpleNamespace(username="ergane_bot")

    async def get_chat(self, chat_id: Any) -> Any:
        self._attempt("get_chat")
        self.chats.append(chat_id)
        return SimpleNamespace(id=chat_id)

    async def send_message(self, **kwargs: Any) -> Any:
        self._attempt("send_message")
        self.calls.append(kwargs)
        return SimpleNamespace(message_id=42)


class _FakeTelegramFactory:
    """Returns the same fake bot for every escalation config."""

    def __init__(self, bot: _FakeTelegramBot) -> None:
        self.bot = bot
        self.calls: list[Cfg.Escalation] = []

    def __call__(self, config: Cfg.Escalation, **kwargs: Any) -> _FakeTelegramBot:
        self.calls.append(config)
        return self.bot


def _fake_memory_client_factory(config: Cfg.Memory) -> httpx.AsyncClient:
    """A seam that points the memory probe at the live loopback listener."""
    assert config.url is not None
    return httpx.AsyncClient(base_url=config.url.rstrip("/"), timeout=config.timeout_s)


@pytest.fixture
def fake_subsystems(monkeypatch: pytest.MonkeyPatch) -> tuple[_FakeLLMFactory, _FakeTelegramFactory]:
    """Patch the LLM and Telegram seams with fakes; tests needing live doubles
    patch them back or use the module attributes directly."""
    llm_client = _FakeLiteLLMClient(persona_model="ollama-cloud/glm-5.3-flash")
    llm_factory = _FakeLLMFactory(llm_client)
    telegram_bot = _FakeTelegramBot()
    telegram_factory = _FakeTelegramFactory(telegram_bot)
    monkeypatch.setattr(verify_module, "_llm_client_factory", llm_factory)
    monkeypatch.setattr(verify_module, "_telegram_bot_factory", telegram_factory)
    return llm_factory, telegram_factory


# ---------------------------------------------------------------------------
# T011 [US2-S1] all findings pass
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_verify_all_subsystems_pass(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    live_doubles: _LiveDoubles,
    fake_subsystems: tuple[_FakeLLMFactory, _FakeTelegramFactory],
) -> None:
    """US2-S1: when every subsystem answers, every finding passes and exit is 0.

    Nothing is seeded into the namespace.  The earlier version of this test
    started a workflow whose id was the one the probe happened to describe,
    which meant the test manufactured the very condition it asserted; the
    control below proves that workflow does *not* exist while the finding
    still passes.
    """
    config_path = tmp_path / "config.toml"
    temporal_address = live_doubles.temporal_environment.client.service_client.config.target_host
    config_path.write_text(
        _full_config_toml(
            llm_base_url="http://llm.test/v1",
            memory_url=live_doubles.memory_endpoint,
            temporal_address=temporal_address,
            temporal_namespace=LIVE_NAMESPACE,
            telemetry_endpoint=live_doubles.otlp_endpoint,
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("ERGANE_CONFIG_PATH", str(config_path))
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")
    monkeypatch.setenv("ERGANE_HINDSIGHT_KEY", "sk-fake-hindsight")
    monkeypatch.setenv("ERGANE_TELEGRAM_BOT_TOKEN", "123456:AAAA")
    monkeypatch.setenv("ERGANE_TELEGRAM_CHAT_ID", "-1")

    # US2 host probe now runs before the subsystem probes. To keep this test
    # focused on the five existing probes, simulate a fully passing host through
    # the probe's injected seam — and, since 078-US2, a `gh` that can answer the
    # landing poller, so this test measures the subsystems and not the runner.
    monkeypatch.setattr(verify_module, "_host_seam_factory", _passing_host_seam)
    monkeypatch.setattr(
        verify_module, "_forge_capability_seam_factory", _capable_forge_seam
    )

    # Control: the registered namespace holds no workflow at all, and in
    # particular not the `ergane-install-verify` id the probe used to describe.
    # A probe that answers "namespace exists" from a workflow describe fails
    # here; a probe that asks about the namespace passes.
    from temporalio.client import Client
    from temporalio.service import RPCError, RPCStatusCode

    control_client = await Client.connect(temporal_address, namespace=LIVE_NAMESPACE)
    with pytest.raises(RPCError) as absent_workflow:
        await control_client.get_workflow_handle("ergane-install-verify").describe()
    assert absent_workflow.value.status is RPCStatusCode.NOT_FOUND

    findings, exit_code = await verify_module.verify_controlplane_async(str(config_path))

    assert exit_code == 0
    assert len(findings) == 8
    assert {f.check for f in findings} == {
        "host", "forge", "engine", "llm", "temporal", "memory", "telemetry", "escalation"
    }
    assert all(f.passed for f in findings)
    engine_finding = next(f for f in findings if f.check == "engine")
    assert "no engine identity record" in engine_finding.detail
    llm_finding = next(f for f in findings if f.check == "llm")
    assert "1-token" in llm_finding.detail
    assert "distinct alias" in llm_finding.detail
    temporal_finding = next(f for f in findings if f.check == "temporal")
    assert f"has namespace `{LIVE_NAMESPACE}`" in temporal_finding.detail
    telemetry_finding = next(f for f in findings if f.check == "telemetry")
    assert "exported a test trace span" in telemetry_finding.detail


# ---------------------------------------------------------------------------
# T012 [US2-S2] no masking: one failing subsystem does not hide the rest
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_verify_no_masking_temporal_namespace_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    live_doubles: _LiveDoubles,
    fake_subsystems: tuple[_FakeLLMFactory, _FakeTelegramFactory],
) -> None:
    """US2-S2: a missing Temporal namespace fails only that finding; the other four still render.

    The absence is real: the live double registered `LIVE_NAMESPACE` and
    nothing else, so `ABSENT_NAMESPACE` is unregistered on a server that is
    otherwise answering.
    """
    config_path = tmp_path / "config.toml"
    temporal_address = live_doubles.temporal_environment.client.service_client.config.target_host
    config_path.write_text(
        _full_config_toml(
            llm_base_url="http://llm.test/v1",
            memory_url=live_doubles.memory_endpoint,
            temporal_address=temporal_address,
            temporal_namespace=ABSENT_NAMESPACE,
            telemetry_endpoint=live_doubles.otlp_endpoint,
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("ERGANE_CONFIG_PATH", str(config_path))
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")
    monkeypatch.setenv("ERGANE_HINDSIGHT_KEY", "sk-fake-hindsight")
    monkeypatch.setenv("ERGANE_TELEGRAM_BOT_TOKEN", "123456:AAAA")
    monkeypatch.setenv("ERGANE_TELEGRAM_CHAT_ID", "-1")

    # Simulate a fully passing host and a capable forge CLI so the test measures
    # only the subsystem probes.
    monkeypatch.setattr(verify_module, "_host_seam_factory", _passing_host_seam)
    monkeypatch.setattr(
        verify_module, "_forge_capability_seam_factory", _capable_forge_seam
    )

    findings, exit_code = await verify_module.verify_controlplane_async(str(config_path))

    assert exit_code == 1
    checks = {f.check: f for f in findings}
    assert len(findings) == 8
    assert checks["temporal"].passed is False
    assert "absent-namespace" in checks["temporal"].detail
    assert "temporal operator namespace create absent-namespace" in checks["temporal"].detail
    for check in ("host", "forge", "engine", "llm", "memory", "telemetry", "escalation"):
        assert checks[check].passed is True


@pytest.mark.asyncio
async def test_absent_namespace_is_absent_on_the_live_double(
    live_doubles: _LiveDoubles,
) -> None:
    """The double used by US2-S1/S2 answers about namespaces, not about workflows.

    Without this, `test_verify_no_masking_temporal_namespace_missing` could pass
    against a server that auto-registers namespaces — the failure would come
    from an absent *workflow* and the test would still be green while the probe
    was wrong.  This asserts the server itself calls `ABSENT_NAMESPACE` absent
    and `LIVE_NAMESPACE` present, which is the property the probe is read
    against.
    """
    from temporalio.api.workflowservice.v1 import DescribeNamespaceRequest
    from temporalio.client import Client
    from temporalio.service import RPCError, RPCStatusCode

    address = live_doubles.temporal_environment.client.service_client.config.target_host
    client = await Client.connect(address, namespace=LIVE_NAMESPACE)
    service = client.service_client.workflow_service

    present = await service.describe_namespace(DescribeNamespaceRequest(namespace=LIVE_NAMESPACE))
    assert present.namespace_info.name == LIVE_NAMESPACE

    with pytest.raises(RPCError) as absent:
        await service.describe_namespace(DescribeNamespaceRequest(namespace=ABSENT_NAMESPACE))
    assert absent.value.status is RPCStatusCode.NOT_FOUND


# ---------------------------------------------------------------------------
# T013 [US2-S3] the escalation probe proves the channel, and delivers when asked
# ---------------------------------------------------------------------------


async def _escalation_finding(
    monkeypatch: pytest.MonkeyPatch,
    bot: _FakeTelegramBot,
    **verify_options: Any,
) -> tuple[Finding, int]:
    """One run of the battery with `bot` behind Telegram, and only that probe real."""
    monkeypatch.setattr(verify_module, "_telegram_bot_factory", _FakeTelegramFactory(bot))
    monkeypatch.setattr(verify_module, "REGISTRY", [verify_module.EscalationProbe()])
    monkeypatch.setenv("ERGANE_TELEGRAM_BOT_TOKEN", "123456:AAAA")
    monkeypatch.setenv("ERGANE_TELEGRAM_CHAT_ID", "-1")
    monkeypatch.setattr(
        controlplane_config,
        "load_controlplane_config",
        lambda path=None: parse_controlplane_config(_full_config_toml()),
    )
    findings, exit_code = await verify_module.verify_controlplane_async(**verify_options)
    (finding,) = findings
    return finding, exit_code


@pytest.mark.asyncio
async def test_repeated_checks_prove_the_channel_and_send_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Eight checks in thirteen minutes used to be eight messages on a phone."""
    bot = _FakeTelegramBot()

    for _ in range(2):
        finding, exit_code = await _escalation_finding(monkeypatch, bot)
        assert finding.passed is True, finding.detail
        assert exit_code == 0

    assert bot.calls == []
    assert bot.chats == ["-1", "-1"]
    assert "@ergane_bot" in finding.detail
    assert "no test message was sent" in finding.detail
    assert "--send-test-message" in finding.detail
    # The 033 deferral stands: seeing the chat proves neither delivery nor expiry.
    assert "deferred to epic 041" in finding.detail


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "named"),
    [("get_me", "ERGANE_TELEGRAM_BOT_TOKEN"), ("get_chat", "ERGANE_TELEGRAM_CHAT_ID")],
)
async def test_a_bot_or_chat_telegram_does_not_know_fails_naming_the_variable(
    monkeypatch: pytest.MonkeyPatch, method: str, named: str
) -> None:
    refusal = RuntimeError("refused https://api.telegram.org/bot123456:AAAA/ for you")
    bot = _FakeTelegramBot({method: [refusal]})

    finding, exit_code = await _escalation_finding(
        monkeypatch, bot, send_test_message=True
    )

    assert finding.passed is False
    assert exit_code == 1
    assert named in finding.detail
    assert "123456:AAAA" not in finding.detail
    # A channel that was not proven is not sent to, even when a send was asked for.
    assert bot.calls == []


@pytest.mark.asyncio
async def test_a_requested_test_message_is_sent_once_and_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot = _FakeTelegramBot()

    finding, exit_code = await _escalation_finding(
        monkeypatch, bot, send_test_message=True
    )

    assert finding.passed is True, finding.detail
    assert exit_code == 0
    assert [call["text"] for call in bot.calls] == ["ergane install --verify test message"]
    assert bot.calls[0]["chat_id"] == "-1"
    assert "telegram" in finding.detail
    assert "message_id=42" in finding.detail
    assert "deferred to epic 041" in finding.detail


@pytest.mark.asyncio
async def test_a_requested_test_message_that_does_not_arrive_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The bot can see the chat and may still not post there; only a send shows it."""
    bot = _FakeTelegramBot({"send_message": [RuntimeError("not enough rights")]})

    finding, exit_code = await _escalation_finding(
        monkeypatch, bot, send_test_message=True
    )

    assert finding.passed is False
    assert exit_code == 1
    assert "not enough rights" in finding.detail


def _network_error(cause: Exception) -> Exception:
    """What python-telegram-bot raises for an httpx failure, cause attached."""
    from telegram.error import NetworkError

    error = NetworkError(f"httpx.{type(cause).__name__}: {cause}")
    error.__cause__ = cause
    return error


@pytest.fixture
def no_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    """Retry without waiting: what is asserted is the count, not the clock."""
    monkeypatch.setattr(verify_module, "_TELEGRAM_RETRY_PAUSE_S", 0.0)


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["get_me", "get_chat", "send_message"])
async def test_one_failed_connection_does_not_fail_the_channel(
    monkeypatch: pytest.MonkeyPatch, no_pause: None, method: str
) -> None:
    """A connection that never opened carried no request, so asking again is safe."""
    bot = _FakeTelegramBot({method: [_network_error(httpx.ConnectError(""))]})

    finding, exit_code = await _escalation_finding(
        monkeypatch, bot, send_test_message=True
    )

    assert finding.passed is True, finding.detail
    assert exit_code == 0
    assert bot.attempts.count(method) == 2
    assert len(bot.calls) == 1


@pytest.mark.asyncio
async def test_a_channel_that_cannot_be_reached_fails_and_says_it_may_pass_later(
    monkeypatch: pytest.MonkeyPatch, no_pause: None
) -> None:
    """The report read `NetworkError: httpx.ConnectError:` and then nothing."""
    bot = _FakeTelegramBot(
        {"get_me": [_network_error(httpx.ConnectError("")) for _ in range(9)]}
    )

    finding, exit_code = await _escalation_finding(monkeypatch, bot)

    assert finding.passed is False
    assert exit_code == 1
    assert bot.attempts == ["get_me"] * 3
    assert "api.telegram.org" in finding.detail
    assert "3 attempts" in finding.detail
    assert "transient" in finding.detail
    assert "`ergane install --verify`" in finding.detail
    assert "ConnectError: no detail given" in finding.detail


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "cause",
    [httpx.ReadError(""), httpx.RemoteProtocolError("cut"), httpx.ReadTimeout("")],
    ids=lambda cause: type(cause).__name__,
)
async def test_a_message_that_may_have_been_delivered_is_not_sent_again(
    monkeypatch: pytest.MonkeyPatch, no_pause: None, cause: Exception
) -> None:
    """The connection was open: Telegram may have accepted it and lost the answer."""
    bot = _FakeTelegramBot({"send_message": [_network_error(cause)]})

    finding, _exit_code = await _escalation_finding(
        monkeypatch, bot, send_test_message=True
    )

    assert finding.passed is False
    assert bot.attempts.count("send_message") == 1


def _raised_from(error: Exception, cause: Exception | None) -> Exception:
    error.__cause__ = cause
    return error


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (RuntimeError("no route"), "RuntimeError: no route"),
        (
            _raised_from(RuntimeError(""), OSError("name not known")),
            "RuntimeError: name not known",
        ),
        (
            _raised_from(RuntimeError("httpx.ConnectError: "), OSError("refused")),
            "RuntimeError: httpx.ConnectError: refused",
        ),
        (AssertionError(), "AssertionError: no detail given"),
    ],
    ids=["own-message", "empty", "label-only", "nothing-anywhere"],
)
def test_describe_failure_never_ends_at_a_colon(error: Exception, expected: str) -> None:
    assert describe_failure(error) == expected


@pytest.mark.asyncio
async def test_a_probe_failure_with_no_message_reports_its_cause(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same empty message, from the memory probe's own request."""

    def _refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("") from OSError("network is unreachable")

    monkeypatch.setattr(
        verify_module,
        "_memory_client_factory",
        lambda config: httpx.AsyncClient(
            base_url="http://memory.test", transport=httpx.MockTransport(_refuse)
        ),
    )
    probe = verify_module.MemoryProbe()

    finding = probe.evaluate(
        await probe.gather(parse_controlplane_config(_full_config_toml()))
    )

    assert finding.passed is False
    assert finding.detail.endswith("ConnectError: network is unreachable")


@pytest.mark.parametrize(
    ("argv", "sends"),
    [
        (["install", "--verify"], False),
        (["install", "--verify", "--send-test-message"], True),
    ],
)
def test_only_the_flag_asks_verify_for_a_message(
    monkeypatch: pytest.MonkeyPatch, argv: list[str], sends: bool
) -> None:
    """The CLI passes the request on, and the probe behind it is the one that acts."""
    bot = _FakeTelegramBot()
    monkeypatch.setattr(verify_module, "_telegram_bot_factory", _FakeTelegramFactory(bot))
    monkeypatch.setattr(verify_module, "REGISTRY", [verify_module.EscalationProbe()])
    monkeypatch.setenv("ERGANE_TELEGRAM_BOT_TOKEN", "123456:AAAA")
    monkeypatch.setenv("ERGANE_TELEGRAM_CHAT_ID", "-1")
    monkeypatch.setattr(
        controlplane_config,
        "load_controlplane_config",
        lambda path=None: parse_controlplane_config(_full_config_toml()),
    )

    assert ergane_main(argv) == 0
    assert bool(bot.calls) is sends


def test_send_test_message_without_verify_is_refused(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Otherwise it would start the interview, which is not what was asked for."""
    monkeypatch.setattr(
        verify_module, "_telegram_bot_factory", _raising_telegram_factory
    )

    assert ergane_main(["install", "--send-test-message"]) == 1
    assert "--verify" in capsys.readouterr().err


def _raising_temporal_factory(config: Cfg.Temporal) -> Any:
    """A seam that makes the temporal probe fail closed without a live server."""
    raise verify_module.ServiceNotAnswering("temporal", reason="not configured in this test")


async def _answering_temporal_namespace(config: Cfg.Temporal, namespace: str) -> str:
    """A seam that answers the probe's describe-namespace round trip.

    Needed by any test that asserts `exit_code == 0` while declaring managed
    Temporal. Until 119-US3 the probe returned a hardcoded pass for that mode, so
    a run with no server anywhere still exited 0; it dials now, in both modes, and
    a test whose subject is another check has to say so by standing the server in
    rather than by inheriting a check that could not fail.
    """
    return namespace


# ---------------------------------------------------------------------------
# A door may leave a probe un-run, and the report says it did
# ---------------------------------------------------------------------------


class _CountingProbe:
    """A probe that passes, and counts how often it was asked to look."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.gathered = 0

    async def gather(self, config: Cfg) -> None:
        self.gathered += 1

    def evaluate(self, snapshot: None) -> Finding:
        return Finding(check=self.name, passed=True, detail="answered")


@pytest.fixture
def two_probes(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[_CountingProbe, _CountingProbe]:
    probes = (_CountingProbe("temporal"), _CountingProbe("llm"))
    monkeypatch.setattr(verify_module, "REGISTRY", list(probes))
    monkeypatch.setattr(
        controlplane_config,
        "load_controlplane_config",
        lambda path=None: parse_controlplane_config(_full_config_toml()),
    )
    return probes


@pytest.mark.asyncio
async def test_a_skipped_probe_is_reported_and_does_not_fail_the_run(
    two_probes: tuple[_CountingProbe, _CountingProbe],
) -> None:
    findings, exit_code = await verify_module.verify_controlplane_async(
        skip=frozenset({"llm"})
    )

    temporal, llm = two_probes
    assert (temporal.gathered, llm.gathered) == (1, 0)
    assert exit_code == 0
    skipped = next(f for f in findings if f.check == "llm")
    assert skipped.passed is False
    assert skipped.severity is Severity.WARNING
    assert "`ergane install --verify`" in skipped.detail
    # A warning is not printed under the label of a failure, nor of a proof.
    assert verify_module.render_findings(findings).splitlines() == [
        "[PASS] temporal: answered",
        f"[WARN] llm: {skipped.detail}",
    ]


@pytest.mark.asyncio
async def test_nothing_is_skipped_unless_a_door_asks(
    two_probes: tuple[_CountingProbe, _CountingProbe],
) -> None:
    findings, exit_code = await verify_module.verify_controlplane_async()

    assert [probe.gathered for probe in two_probes] == [1, 1]
    assert exit_code == 0
    assert all(f.passed for f in findings)


@pytest.mark.asyncio
async def test_skipping_a_probe_that_does_not_exist_is_refused(
    two_probes: tuple[_CountingProbe, _CountingProbe],
) -> None:
    """A renamed probe must not quietly start running again behind a stale name."""
    with pytest.raises(ValueError, match="llmm"):
        await verify_module.verify_controlplane_async(skip=frozenset({"llmm"}))
    assert [probe.gathered for probe in two_probes] == [0, 0]


# ---------------------------------------------------------------------------
# T014 [US2-S4] timeout: a closed port fails within its bound
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_verify_timeout_on_closed_port(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US2-S4: pointing a probe at 127.0.0.1:1 fails within its timeout, naming it."""
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        _full_config_toml(
            llm_base_url="http://127.0.0.1:1/v1",
            temporal_address="127.0.0.1:1",
            telemetry_endpoint="http://127.0.0.1:1",
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("ERGANE_CONFIG_PATH", str(config_path))
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")
    monkeypatch.setenv("ERGANE_HINDSIGHT_KEY", "sk-fake-hindsight")
    # Keep escalation skipped by leaving the env vars unset.

    bounds = {
        "llm": 1,
        "temporal": 5,
        "telemetry": 5,
    }

    for check_name, bound_s in bounds.items():
        start = time.monotonic()
        if check_name == "llm":
            probe = verify_module.LLMProbe()
        elif check_name == "temporal":
            probe = verify_module.TemporalProbe()
        else:
            probe = verify_module.TelemetryProbe()

        from factory.controlplane.config import load_controlplane_config
        config = load_controlplane_config(str(config_path))
        snapshot = await probe.gather(config)
        elapsed = time.monotonic() - start

        finding = probe.evaluate(snapshot)
        assert finding.passed is False, f"{check_name} should have failed"
        assert elapsed < bound_s + 0.5, f"{check_name} took {elapsed}s, expected < {bound_s + 0.5}s"
        if check_name == "llm":
            assert "alias" in finding.detail or "127.0.0.1:1" in finding.detail
        else:
            assert finding.detail.startswith("timed out") or "127.0.0.1:1" in finding.detail


@pytest.mark.asyncio
async def test_verify_temporal_bounds_a_blackholed_address(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US2-S4: a Temporal address that accepts and never answers fails inside its timeout.

    "Hanging is a defect, not patience."  Measured against the unbounded probe,
    `Client.connect` to such an address never returns:

    .. code-block:: text

        blackhole at 127.0.0.1:33319
        STILL HANGING after 12.00s -> unbounded

    so the assertion below is not a formality — nothing in the SDK bounds this
    for us.  The gather is run under an outer `wait_for` well past the declared
    timeout so an unbounded probe fails this test instead of wedging the suite.
    """
    timeout_s = 2
    async with _blackhole_listener() as address:
        config_path = tmp_path / "config.toml"
        config_path.write_text(
            _full_config_toml(
                llm_base_url="http://127.0.0.1:1/v1",
                temporal_address=address,
                temporal_namespace="factory",
                temporal_timeout_s=timeout_s,
            ),
            encoding="utf-8",
        )
        monkeypatch.setenv("ERGANE_CONFIG_PATH", str(config_path))

        from factory.controlplane.config import load_controlplane_config

        config = load_controlplane_config(str(config_path))
        assert config.temporal.timeout_s == timeout_s

        probe = verify_module.TemporalProbe()
        start = time.monotonic()
        try:
            snapshot = await asyncio.wait_for(probe.gather(config), timeout_s + 10)
        except TimeoutError:
            pytest.fail(
                f"TemporalProbe.gather did not return {timeout_s + 10}s into a "
                f"{timeout_s}s timeout against a black-holed address — it is unbounded"
            )
        elapsed = time.monotonic() - start

    finding = probe.evaluate(snapshot)
    assert finding.passed is False
    assert elapsed < timeout_s + 1.5, f"gather took {elapsed:.2f}s for a {timeout_s}s timeout"
    assert f"timed out after {timeout_s}s" in finding.detail
    assert address in finding.detail


# ---------------------------------------------------------------------------
# T015 [US2-S5] skipped-by-declaration
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_verify_skipped_by_declaration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US2-S5: subsystems declared `none` render explicit skipped findings,
    distinguishable from a ServiceNotAnswering or a deferral."""
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        _full_config_toml(
            llm_base_url="http://llm.test/v1",
            memory_backend="none",
            telemetry_endpoint=None,
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("ERGANE_CONFIG_PATH", str(config_path))
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")

    monkeypatch.setattr(verify_module, "_temporal_client_factory", _raising_temporal_factory)
    monkeypatch.setattr(verify_module, "_llm_client_factory", _raising_llm_factory)
    monkeypatch.setattr(verify_module, "_telegram_bot_factory", _raising_telegram_factory)

    findings, exit_code = await verify_module.verify_controlplane_async(str(config_path))

    checks = {f.check: f for f in findings}
    assert checks["memory"].passed is True
    assert "skipped by declaration" in checks["memory"].detail
    assert checks["telemetry"].passed is True
    assert "skipped by declaration" in checks["telemetry"].detail

    # ServiceNotAnswering findings should look different from skipped.
    assert "skipped by declaration" not in checks["llm"].detail
    assert "not answering" in checks["llm"].detail or "did not answer" in checks["llm"].detail
    assert "skipped by declaration" not in checks["temporal"].detail
    assert "not answering" in checks["temporal"].detail or "did not answer" in checks["temporal"].detail


def _raising_llm_factory(config: Cfg.LLM) -> Any:
    raise verify_module.ServiceNotAnswering("llm", reason="no proxy in this test")


def _raising_telegram_factory(config: Cfg.Escalation, **kwargs: Any) -> Any:
    raise verify_module.ServiceNotAnswering("escalation", reason="no telegram in this test")


def _raising_memory_factory(config: Cfg.Memory) -> Any:
    raise verify_module.ServiceNotAnswering("memory", reason="no memory backend in this test")


class _FakeLiteLLMClient:
    """A stand-in for the LLM endpoint that returns a tiny completion."""

    def __init__(self, *, persona_model: str | None = None) -> None:
        self.persona_model = persona_model or "fake-model"
        self.completion_calls: list[dict[str, Any]] = []

    async def chat_completion(self, request: dict[str, Any]) -> dict[str, Any]:
        self.completion_calls.append(request)
        return {"choices": [{"message": {"content": "pong"}}]}

    async def issue_key(
        self,
        *,
        key_alias: str,
        models: list[str],
        metadata: dict[str, Any] | None = None,
        ttl: str | None = None,
    ) -> str:
        return "sk-fake-verify-key"

    async def get_key_info(self, key: str) -> dict[str, Any]:
        return {
            "key": key,
            "info": {
                "key_alias": "verify-probe",
                "models": [self.persona_model],
                "metadata": {},
                "spend": 0.0,
            },
        }

    async def fetch_spend_log_rows(self, key: str, *, issued_at: str) -> list[dict[str, Any]]:
        return []

    async def revoke_key_by_tokens(self, keys: list[str]) -> bool:
        return True

    async def aclose(self) -> None:
        pass


def _fake_llm_factory(config: Cfg.LLM) -> Any:
    return _FakeLiteLLMClient(persona_model="ollama-cloud/glm-5.3-flash")


def _passing_host_seam() -> dict[str, Any]:
    """Simulate a host with every prerequisite present and usable.

    The US2 host probe runs before subsystem probes. Existing subsystem tests
    must keep working without requiring a real, authenticated host, so this
    seam is patched in wherever the test's subject is a different probe.
    """
    return {
        "bwrap": {
            "present": True,
            "usable": True,
            "purpose": "sandboxing agent worktrees",
            "remedy": "install bubblewrap (bwrap)",
        },
        "git": {
            "present": True,
            "usable": True,
            "purpose": "version control for worktrees",
            "remedy": "install git",
        },
        "gh": {
            "present": True,
            "usable": True,
            "purpose": "GitHub CLI for repository operations",
            "absent_remedy": "install the GitHub CLI (gh)",
            "unauthenticated_remedy": "run `gh auth login`",
        },
    }


def test_the_login_check_sees_what_the_factorys_own_calls_see(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the whole environment it passed where every real call was logged out."""
    probed: list[tuple[tuple[str, ...], dict[str, str] | None]] = []

    def run(argv: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        probed.append((tuple(argv), kwargs.get("env")))
        return subprocess.CompletedProcess(argv, 0, stdout="[]", stderr="")

    monkeypatch.setattr(verify_module.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(verify_module.subprocess, "run", run)
    monkeypatch.setenv("GH_TOKEN", "a-token")
    monkeypatch.setenv("GH_HOST", "elsewhere.invalid")

    verify_module._inspect_host()
    GhClient(repo="/srv/target").find_existing_pr("factory/e/us1")

    environments = [env for argv, env in probed if argv[0] == "gh"]
    assert len(environments) == 2, probed
    assert environments[0] == environments[1]
    assert environments[0] is not None and environments[0]["GH_TOKEN"] == "a-token"


def _capable_forge_seam() -> ForgeCapability:
    """Simulate a `gh` that declares every `--json` field the poller sends.

    078-US2's capability probe asks the *installed* binary what it declares, so
    without this seam every test below would carry a verdict on whichever `gh`
    happens to be first on the runner's `PATH` — which is exactly the thing that
    probe exists to report and exactly the thing these tests are not about.
    Patched wherever the test's subject is a different probe, for the same
    reason `_passing_host_seam` is.
    """
    return ForgeCapability(
        condition=FORGE_CAPABLE,
        binary="/usr/bin/gh",
        version="gh version 9.9.9 (2026-01-01)",
        command=("pr", "view"),
        fields=("state",),
        undeclared=(),
        detail="simulated: this binary declares every field the poller sends",
    )


# ---------------------------------------------------------------------------
# T015a absent-client-library renders a failing finding naming the dependency
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_verify_absent_client_library_fails_naming_dependency(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US2 edge case: a probe whose library cannot be imported fails naming the missing package."""
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        _full_config_toml(
            llm_base_url="http://llm.test/v1",
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("ERGANE_CONFIG_PATH", str(config_path))
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")

    # Simulate an environment where the Telegram package is not installed by
    # making the factory raise ModuleNotFoundError.
    monkeypatch.setattr(
        verify_module,
        "_telegram_bot_factory",
        lambda config, **kwargs: (_ for _ in ()).throw(ModuleNotFoundError("No module named 'telegram'")),
    )
    monkeypatch.setattr(verify_module, "_temporal_client_factory", _raising_temporal_factory)
    monkeypatch.setattr(verify_module, "_llm_client_factory", _raising_llm_factory)

    findings, exit_code = await verify_module.verify_controlplane_async(str(config_path))

    escalation_finding = next(f for f in findings if f.check == "escalation")
    assert escalation_finding.passed is False
    assert "telegram" in escalation_finding.detail.lower() or "dependency" in escalation_finding.detail.lower()
    assert "ModuleNotFoundError" not in escalation_finding.detail or "missing dependency" in escalation_finding.detail.lower()


# ---------------------------------------------------------------------------
# T018 [US2-SC-006] live doubles: every gather executes against a real transport
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_verify_llm_gather_against_live_double(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SC-006/T018: the LLM probe's real gather runs against a loopback HTTP double.

    Nothing is faked between the probe and the socket: the real `LiteLLMClient`
    mints, completes and revokes against the double.
    """
    async with _loopback_llm_listener() as llm_endpoint:
        config_path = tmp_path / "config.toml"
        config_path.write_text(
            _full_config_toml(
                llm_base_url=llm_endpoint,
            ),
            encoding="utf-8",
        )
        monkeypatch.setenv("ERGANE_CONFIG_PATH", str(config_path))
        monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")
        # Point the real LiteLLM admin client at the loopback double.  US1's
        # probe uses issue_key / get_key_info / fetch_spend_log_rows / revoke,
        # so the double must answer those endpoints, not only /chat/completions.
        monkeypatch.setenv("LITELLM_PROXY_URL", llm_endpoint)
        monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-dummy")

        from factory.controlplane.config import load_controlplane_config

        config = load_controlplane_config(str(config_path))
        probe = verify_module.LLMProbe()
        snapshot = await probe.gather(config)

    finding = probe.evaluate(snapshot)
    assert finding.passed is True
    assert "1-token" in finding.detail
    assert "distinct alias" in finding.detail


def _one_gateway_persona(model: str = "gateway-alias") -> dict[str, Persona]:
    """A registry that needs exactly one gateway alias, so a double can serve it."""
    return {
        "implementer": Persona(
            name="implementer",
            agent="claude-code",
            model=model,
            fallback=None,
            skills=(),
            write_scope=WriteScope.WORKTREE,
            needs_worktree=True,
        )
    }


#: `/key/info` for a key constrained to the one alias `_one_gateway_persona` needs.
_KEY_INFO_FOR_ONE_ALIAS = (
    200,
    b'{"key":"sk-loopback-verify","info":{"models":["gateway-alias"]}}',
)


@pytest.mark.asyncio
@pytest.mark.parametrize("override", [True, False], ids=["environment-wins", "declared"])
async def test_llm_probe_uses_one_gateway_for_the_key_and_the_completion(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    override: bool,
) -> None:
    """The probe minted against `LITELLM_PROXY_URL` and completed against the
    config's `base_url`, so where they differed the verdict on key management
    described a gateway the report never named.
    """
    monkeypatch.setattr(
        verify_module, "_load_personas_for_probe", lambda: _one_gateway_persona()
    )
    seen_declared: list[_SeenRequest] = []
    seen_environment: list[_SeenRequest] = []
    answers = {"/key/info": _KEY_INFO_FOR_ONE_ALIAS}
    async with (
        _loopback_llm_listener(seen=seen_declared, responses=answers) as declared,
        _loopback_llm_listener(seen=seen_environment, responses=answers) as environment,
    ):
        config_path = tmp_path / "config.toml"
        config_path.write_text(_full_config_toml(llm_base_url=declared), encoding="utf-8")
        monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-declared")
        # The default config path names a file that does not exist: the probe was
        # handed one parsed config and may not go and read another.
        monkeypatch.setenv("ERGANE_CONFIG_PATH", str(tmp_path / "elsewhere.toml"))
        if override:
            monkeypatch.setenv("LITELLM_PROXY_URL", environment)
            monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-environment")
        else:
            monkeypatch.delenv("LITELLM_PROXY_URL", raising=False)
            monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)

        probe = verify_module.LLMProbe()
        finding = probe.evaluate(
            await probe.gather(load_controlplane_config(str(config_path)))
        )

    used, unused = (
        (seen_environment, seen_declared) if override else (seen_declared, seen_environment)
    )
    assert finding.passed is True, finding.detail
    assert {"/key/generate", "/key/delete", "/chat/completions"} <= {r.path for r in used}
    assert unused == []
    assert {r.authorization for r in used} == {
        "Bearer sk-environment" if override else "Bearer sk-declared"
    }
    # The report names the gateway that answered, and who chose it.
    assert (environment if override else declared) in finding.detail
    assert ("LITELLM_PROXY_URL" in finding.detail) is override
    assert "sk-" not in finding.detail


async def _llm_finding(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    responses: dict[str, tuple[int, bytes]],
) -> Finding:
    """The llm finding for a one-alias registry against a loopback gateway."""
    monkeypatch.setattr(
        verify_module, "_load_personas_for_probe", lambda: _one_gateway_persona()
    )
    monkeypatch.delenv("LITELLM_PROXY_URL", raising=False)
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-declared")
    async with _loopback_llm_listener(
        responses={"/key/info": _KEY_INFO_FOR_ONE_ALIAS, **responses}
    ) as endpoint:
        config_path = tmp_path / "config.toml"
        config_path.write_text(_full_config_toml(llm_base_url=endpoint), encoding="utf-8")
        probe = verify_module.LLMProbe()
        return probe.evaluate(
            await probe.gather(load_controlplane_config(str(config_path)))
        )


@pytest.mark.asyncio
async def test_a_failing_alias_reports_what_the_gateway_said(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The report carried the status line and dropped the body that named the cause."""
    finding = await _llm_finding(
        tmp_path,
        monkeypatch,
        {
            "/chat/completions": (
                500,
                b'{"error":{"message":"llama-server process has terminated: signal: killed"}}',
            )
        },
    )

    assert finding.passed is False
    assert "500" in finding.detail
    assert "llama-server process has terminated: signal: killed" in finding.detail
    assert "`gateway-alias`" in finding.detail and "implementer" in finding.detail


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "body",
    [
        b'{"error":{"message":"rejected the key sk-declared"}}',
        b'{"detail":"rejected the key sk-declared"}',
        b"<html>\n  <body>sk-declared</body>\n" + b"<p>filler</p>\n" * 5_000 + b"</html>",
    ],
    ids=["error-message", "detail", "large-html"],
)
async def test_a_gateway_error_body_is_scrubbed_and_bounded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    body: bytes,
) -> None:
    finding = await _llm_finding(tmp_path, monkeypatch, {"/chat/completions": (502, body)})

    assert finding.passed is False
    assert "502" in finding.detail
    assert "sk-declared" not in finding.detail
    assert "\n" not in finding.detail
    assert len(finding.detail) < 1_500


@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["sk-declared\n", "sk-declared\nsk-second"])
async def test_a_gateway_key_that_cannot_be_sent_is_not_printed(
    monkeypatch: pytest.MonkeyPatch, key: str
) -> None:
    """The HTTP library refuses such a key and quotes it, escaped, in the refusal."""
    monkeypatch.setattr(
        verify_module, "_load_personas_for_probe", lambda: _one_gateway_persona()
    )
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", key)
    async with _loopback_llm_listener() as endpoint:
        probe = verify_module.LLMProbe()
        finding = probe.evaluate(
            await probe.gather(
                parse_controlplane_config(_full_config_toml(llm_base_url=endpoint))
            )
        )

    assert finding.passed is False
    assert "/key/generate" in finding.detail
    assert "sk-" not in finding.detail


@pytest.mark.asyncio
async def test_a_completion_with_no_choices_is_not_reported_as_completed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    finding = await _llm_finding(
        tmp_path, monkeypatch, {"/chat/completions": (200, b'{"choices":[]}')}
    )

    assert finding.passed is False
    assert "returned no choices" in finding.detail
    assert "completed a 1-token completion" not in finding.detail


@pytest.mark.asyncio
async def test_a_completion_timeout_still_reads_as_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The client wraps httpx's timeout, so the probe has to look behind the wrapper."""
    monkeypatch.setattr(
        verify_module, "_load_personas_for_probe", lambda: _one_gateway_persona()
    )
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-declared")
    paths: list[str] = []

    def _answer(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == "/chat/completions":
            raise httpx.ReadTimeout("")
        return httpx.Response(
            200,
            json={
                "key": "sk-loopback-verify",
                "info": {"models": ["gateway-alias"]},
                "data": [],
                "total_pages": 1,
            },
        )

    monkeypatch.setattr(
        verify_module,
        "_llm_client_factory",
        lambda config: LiteLLMClient(
            base_url="http://gateway.test",
            master_key="sk-declared",
            transport=httpx.MockTransport(_answer),
        ),
    )
    config = parse_controlplane_config(
        _full_config_toml(llm_base_url="http://gateway.test")
    )

    probe = verify_module.LLMProbe()
    finding = probe.evaluate(await probe.gather(config))

    assert finding.passed is False
    assert f"timed out after {config.llm.timeout_s}s" in finding.detail
    # The key is revoked after the completions, not before them.
    assert paths.index("/chat/completions") < paths.index("/key/delete")


@pytest.mark.asyncio
async def test_llm_probe_names_the_credential_variable_that_applies(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The environment's key satisfies the probe without the declared variable,
    and with neither set the finding names the variable the config declares."""
    monkeypatch.setattr(
        verify_module, "_load_personas_for_probe", lambda: _one_gateway_persona()
    )
    monkeypatch.delenv("ERGANE_LLM_MASTER_KEY", raising=False)
    monkeypatch.delenv("LITELLM_PROXY_URL", raising=False)
    async with _loopback_llm_listener(
        responses={"/key/info": _KEY_INFO_FOR_ONE_ALIAS}
    ) as endpoint:
        config_path = tmp_path / "config.toml"
        config_path.write_text(_full_config_toml(llm_base_url=endpoint), encoding="utf-8")
        config = load_controlplane_config(str(config_path))
        probe = verify_module.LLMProbe()

        monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)
        absent = probe.evaluate(await probe.gather(config))

        monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-environment")
        present = probe.evaluate(await probe.gather(config))

    assert absent.passed is False
    assert absent.detail.startswith("ERGANE_LLM_MASTER_KEY is not set")
    assert present.passed is True, present.detail


@pytest.mark.asyncio
async def test_verify_escalation_gather_against_live_double(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SC-006/T018: the escalation probe's real gather runs against a loopback Telegram double.

    We patch the bot factory to point the production Bot at the local HTTP
    server via its base_url.  The real getMe and getChat calls execute, including
    the HTTPXRequest timeout wiring, and sendMessage only when it is asked for.
    """
    token = "123456:AAAA"
    methods: list[str] = []
    async with _loopback_telegram_listener(token, methods=methods) as telegram_base_url:
        config_path = tmp_path / "config.toml"
        config_path.write_text(
            _full_config_toml(
                llm_base_url="http://llm.test/v1",
                telemetry_endpoint=None,
            ),
            encoding="utf-8",
        )
        monkeypatch.setenv("ERGANE_CONFIG_PATH", str(config_path))
        monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")
        monkeypatch.setenv("ERGANE_TELEGRAM_BOT_TOKEN", token)
        monkeypatch.setenv("ERGANE_TELEGRAM_CHAT_ID", "-1")

        def _local_telegram_bot_factory(config: Cfg.Escalation, *, timeout_s: int | None = None) -> Any:
            from telegram import Bot
            from telegram.request import HTTPXRequest

            return Bot(
                token,
                base_url=telegram_base_url,
                request=HTTPXRequest(
                    connection_pool_size=1,
                    connect_timeout=timeout_s,
                    read_timeout=timeout_s,
                    write_timeout=timeout_s,
                ),
            )

        monkeypatch.setattr(verify_module, "_temporal_client_factory", _raising_temporal_factory)
        monkeypatch.setattr(verify_module, "_telegram_bot_factory", _local_telegram_bot_factory)

        from factory.controlplane.config import load_controlplane_config

        config = load_controlplane_config(str(config_path))
        silent = verify_module.EscalationProbe()
        silent_finding = silent.evaluate(await silent.gather(config))
        silent_methods = list(methods)
        sending = verify_module.EscalationProbe(send_test_message=True)
        finding = sending.evaluate(await sending.gather(config))

    assert silent_finding.passed is True, silent_finding.detail
    assert silent_methods == ["getMe", "getChat"]
    assert "@ergane_bot" in silent_finding.detail

    assert finding.passed is True, finding.detail
    assert methods == ["getMe", "getChat", "getMe", "getChat", "sendMessage"]
    assert "telegram" in finding.detail
    assert "message_id=42" in finding.detail
    assert "deferred to epic 041" in finding.detail



# ---------------------------------------------------------------------------
# T022-T026 [060-US3] escalation can be declared off, and says so
# ---------------------------------------------------------------------------


def _none_escalation_config_toml(**overrides: Any) -> str:
    """A config whose escalation block declares adapter = "none"."""
    base_overrides: dict[str, Any] = {
        "memory_backend": "none",
        "telemetry_endpoint": None,
        "escalation_bot_token_env": "ERGANE_TELEGRAM_BOT_TOKEN",
        "escalation_chat_id_env": "ERGANE_TELEGRAM_CHAT_ID",
    }
    base_overrides.update(overrides)
    return _full_config_toml(
        **base_overrides,
    ).replace(
        'adapter = "telegram"\n',
        'adapter = "none"\n',
    ).replace(
        'mode = "external"\n',
        'mode = "managed"\n',
    ).replace(
        'address = "temporal.local:7233"\n',
        '',
    ).replace(
        'namespace = "ergane"\n',
        '',
    )


@pytest.mark.asyncio
async def test_escalation_none_parses_and_is_known_to_registry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US3-S1 / T022 / T025: `escalation.adapter = "none"` parses.

    The conformance contract at factory/controlplane/config.py:48 requires the
    name to be known to the config roster and to factory.notify.adapter's
    registry in both directions.
    """
    from factory.notify.adapter import registered_adapters

    assert "none" in KNOWN_ESC_ADAPTERS
    assert "none" in registered_adapters()

    config_path = tmp_path / "config.toml"
    config_path.write_text(_none_escalation_config_toml(), encoding="utf-8")
    cfg = load_controlplane_config(str(config_path))
    assert cfg.escalation.adapter == "none"


@pytest.mark.asyncio
async def test_escalation_none_emits_a_non_failing_dropped_finding(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US3-S2 / T023: `--verify` emits a finding stating escalations will be dropped."""
    config_path = tmp_path / "config.toml"
    config_path.write_text(_none_escalation_config_toml(), encoding="utf-8")
    monkeypatch.setenv("ERGANE_CONFIG_PATH", str(config_path))
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")

    monkeypatch.setattr(verify_module, "_temporal_client_factory", _raising_temporal_factory)
    monkeypatch.setattr(verify_module, "_llm_client_factory", _raising_llm_factory)

    findings, exit_code = await verify_module.verify_controlplane_async(str(config_path))

    escalation_finding = next(f for f in findings if f.check == "escalation")
    assert "dropped" in escalation_finding.detail.lower()
    assert "fail" in escalation_finding.detail.lower() or "fails" in escalation_finding.detail.lower()


@pytest.mark.asyncio
async def test_escalation_none_does_not_fail_the_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US3-S3 / T024: the dropped-escalation finding must not fail the run."""
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        _none_escalation_config_toml(
            llm_base_url="http://llm.local/v1",
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("ERGANE_CONFIG_PATH", str(config_path))
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")

    monkeypatch.setattr(verify_module, "_llm_client_factory", _fake_llm_factory)
    monkeypatch.setattr(verify_module, "_host_seam_factory", _passing_host_seam)
    monkeypatch.setattr(
        verify_module, "_forge_capability_seam_factory", _capable_forge_seam
    )
    # This config declares managed Temporal — the template drops the address and
    # namespace lines that way — and since 119-US3 that mode is dialled like any
    # other. The subject here is the escalation finding's effect on the exit
    # code, so the server is stood in rather than the check being one that
    # cannot fail.
    monkeypatch.setattr(
        verify_module, "_describe_temporal_namespace", _answering_temporal_namespace
    )

    findings, exit_code = await verify_module.verify_controlplane_async(str(config_path))

    escalation_finding = next(f for f in findings if f.check == "escalation")
    assert escalation_finding.passed is True
    assert exit_code == 0


@pytest.mark.asyncio
async def test_escalation_none_is_not_upgraded_when_telegram_token_present(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US3 edge case / T026: an explicit "none" stays none even if Telegram env is present."""
    config_path = tmp_path / "config.toml"
    config_path.write_text(_none_escalation_config_toml(), encoding="utf-8")
    monkeypatch.setenv("ERGANE_CONFIG_PATH", str(config_path))
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")
    # Telegram credentials are in the environment, but the adapter is "none".
    monkeypatch.setenv("ERGANE_TELEGRAM_BOT_TOKEN", "123456:AAAA")
    monkeypatch.setenv("ERGANE_TELEGRAM_CHAT_ID", "-1")

    monkeypatch.setattr(verify_module, "_temporal_client_factory", _raising_temporal_factory)
    monkeypatch.setattr(verify_module, "_llm_client_factory", _raising_llm_factory)

    findings, exit_code = await verify_module.verify_controlplane_async(str(config_path))

    escalation_finding = next(f for f in findings if f.check == "escalation")
    assert escalation_finding.passed is True
    assert "dropped" in escalation_finding.detail.lower()
    assert "telegram" not in escalation_finding.detail.lower()


# Keep additional CLI integration tests for a later commit.


# ---------------------------------------------------------------------------
# The memory probe reads the data API, not only the health page
# ---------------------------------------------------------------------------


async def _memory_finding(
    monkeypatch: pytest.MonkeyPatch,
    *,
    declares_key: bool,
    key: str | None,
    data_status: int = 200,
) -> Finding:
    """The memory finding against a backend that demands `sk-tenant`."""
    if key is None:
        monkeypatch.delenv("ERGANE_HINDSIGHT_KEY", raising=False)
    else:
        monkeypatch.setenv("ERGANE_HINDSIGHT_KEY", key)
    async with _loopback_memory_listener(
        required_key="sk-tenant", data_status=data_status
    ) as endpoint:
        text = _full_config_toml(memory_url=endpoint)
        if not declares_key:
            text = text.replace('api_key_env = "ERGANE_HINDSIGHT_KEY"\n', "")
        probe = verify_module.MemoryProbe()
        return probe.evaluate(await probe.gather(parse_controlplane_config(text)))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("declares_key", "key", "expected"),
    [
        (False, None, "refuses data access (401); set memory.api_key_env"),
        (True, None, "memory.api_key_env names ERGANE_HINDSIGHT_KEY, which is not set"),
        (True, "sk-wrong", "refuses data access"),
        # A key read from a file with its line break: the HTTP library refuses to
        # send it, and quotes it in the refusal.
        (True, "sk-tenant\n", "could not reach hindsight"),
    ],
    ids=["no-key-declared", "declared-but-unset", "wrong-key", "unsendable-key"],
)
async def test_a_memory_backend_that_refuses_the_factory_fails(
    monkeypatch: pytest.MonkeyPatch,
    declares_key: bool,
    key: str | None,
    expected: str,
) -> None:
    """All of them passed on `/health` alone, for a backend that stores nothing for us."""
    finding = await _memory_finding(monkeypatch, declares_key=declares_key, key=key)

    assert finding.passed is False
    assert expected in finding.detail
    assert "sk-" not in finding.detail


@pytest.mark.asyncio
async def test_a_memory_backend_that_accepts_the_key_passes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    finding = await _memory_finding(monkeypatch, declares_key=True, key="sk-tenant")

    assert finding.passed is True, finding.detail
    # What was proven, in those words: a read-only probe has not proven a write.
    assert "read its bank list" in finding.detail
    assert "sk-" not in finding.detail


@pytest.mark.asyncio
async def test_a_memory_backend_whose_data_api_is_broken_fails_naming_the_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    finding = await _memory_finding(
        monkeypatch, declares_key=True, key="sk-tenant", data_status=503
    )

    assert finding.passed is False
    assert "503" in finding.detail


# ---------------------------------------------------------------------------
# `llm.mode = "direct"` reports what it is instead of raising
# ---------------------------------------------------------------------------


def _direct_config_toml() -> str:
    return (
        "version = 1\n\n"
        '[llm]\nmode = "direct"\nbase_url = "http://provider.test/v1"\n'
        'api_key_env = "ERGANE_DIRECT_LLM_KEY"\n\n'
        '[memory]\nbackend = "none"\n\n'
        '[temporal]\nmode = "managed"\n\n'
        "[telemetry]\n\n"
        '[escalation]\nadapter = "none"\n'
    )


@pytest.mark.asyncio
async def test_direct_mode_reports_a_named_finding_and_sends_nothing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A parser-accepted `direct` config used to reach `assert gateway is not
    None`, so the operator read `probe failed unexpectedly: AssertionError: `.
    """
    config_path = tmp_path / "config.toml"
    config_path.write_text(_direct_config_toml(), encoding="utf-8")
    monkeypatch.setenv("ERGANE_DIRECT_LLM_KEY", "sk-direct-not-for-reports")

    def _must_not_be_built(config: Cfg.LLM) -> Any:
        raise AssertionError("direct mode has no gateway to build a client for")

    def _must_not_be_read() -> dict[str, Any]:
        raise AssertionError("direct mode is decided before the registry is read")

    monkeypatch.setattr(verify_module, "_llm_client_factory", _must_not_be_built)
    monkeypatch.setattr(verify_module, "_load_personas_for_probe", _must_not_be_read)
    monkeypatch.setattr(verify_module, "_host_seam_factory", _passing_host_seam)
    monkeypatch.setattr(
        verify_module, "_forge_capability_seam_factory", _capable_forge_seam
    )
    monkeypatch.setattr(
        verify_module, "_describe_temporal_namespace", _answering_temporal_namespace
    )

    findings, exit_code = await verify_module.verify_controlplane_async(str(config_path))

    llm = next(f for f in findings if f.check == "llm")
    assert llm.passed is False
    assert exit_code == 1
    assert "`direct`" in llm.detail
    assert "http://provider.test/v1" in llm.detail
    assert "key" in llm.detail and "spend" in llm.detail
    assert "no request was sent" in llm.detail
    # Dispatch takes its address elsewhere, so this report may say what the
    # config declares and not where an attempt will go.
    assert "attempt" not in llm.detail
    assert "AssertionError" not in llm.detail
    assert "probe failed unexpectedly" not in llm.detail
    assert "sk-direct-not-for-reports" not in llm.detail
