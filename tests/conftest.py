"""Shared test fixtures: a fake LiteLLM admin API, and real fixture git repos.

`FakeLiteLLM` serves the four proxy endpoints this component touches, over an
`httpx.MockTransport` (plan.md § Testing). It is deliberately strict where the
spec's invariants live, so a violation fails at the seam rather than in an
assertion someone forgot to write:

- `POST /key/generate` rejects `max_budget`/`soft_budget` — budget enforcement is
  deferred (D-021, FR-004) and no code in this component may send a cap.
- Every route requires the master key as `Authorization: Bearer …`; a wrong or
  missing credential is a 401 whose body never echoes the offered key (FR-009,
  SC-004).
- `POST /key/delete` keeps the key's spend-log rows: rows outlive the key, which
  is what makes R3's delete-last ordering observable.

State is per-instance and every request is recorded in `calls`, so tests can
assert *ordering* (R3) as well as payload shape.

The fake is the contract-under-test for `factory/usage/litellm_client.py`; the
real-proxy smoke test (T025) is what proves the contract matches production.

The `target_repo` / `node_worktree` fixtures at the bottom go the other way: no
fake at all. Gates run real subprocesses and the diff check reads real `git`
output, so those tests get a real repository built from
`tests/fixtures/target_repo/` (see `tests/target_repo.py`) under `tmp_path`.

Last in the file is `pytest_terminal_summary` (114-US3): the report that tells
the reader which live tiers this run did *not* exercise, and what would have
exercised them. It describes and never decides — see its own docstring.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import inspect
import json
import math
import os
import re
import shutil
import signal
import sys
import tempfile
import threading
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any, Callable, Iterator

import httpx
import pytest
from temporalio.testing import WorkflowEnvironment

from factory.activities.agent_activities import (
    ERGANE_ROOT_ENV,
    FACTORY_ROOT_ENV,
)
from factory.activities.notify_activities import (
    TELEGRAM_BOT_TOKEN_ENV,
    TELEGRAM_CHAT_ID_ENV,
)
from factory.activities.usage_activities import (
    ERGANE_LEDGER_PATH_ENV,
    LEDGER_PATH_ENV,
)
from factory.activities.verify_activities import (
    ERGANE_VERIFICATION_DB_PATH_ENV,
    VERIFICATION_DB_PATH_ENV,
)
from factory.config import (
    DEFAULT_REGISTRY_PATH,
    ERGANE_PERSONAS_PATH_ENV,
    FACTORY_PERSONAS_PATH_ENV,
)
from factory.controlplane.config import resolve_config_path
from factory.env import (
    ERGANE_CONFIG_PATH_ENV,
    ERGANE_STATE_HOME_ENV,
    FACTORY_CONFIG_PATH_ENV,
    FACTORY_STATE_HOME_ENV,
)
from factory.usage.litellm_client import MASTER_KEY_ENV, PROXY_URL_ENV
from factory.verify import gates as gates_module
from tests.target_repo import add_worktree, build_target_repo

#: How many times a Temporal test server start is tried before its failure is
#: the test's.
TEST_SERVER_START_ATTEMPTS = 3

#: Seconds one try may take before it is given up. Not much lower: a first start
#: downloads up to 41 MB, and a busy hosted runner is slow. Not much higher:
#: every try has to end inside `ASYNC_PHASE_LIMIT_S`, with room for the rest of
#: the test's setup.
TEST_SERVER_START_LIMIT_S = 60.0

#: The SDK's own words when its Java time-skipping server never came up.
TEST_SERVER_START_FAILED = "Failed starting test server"

#: The SDK's own words when the Temporal CLI's dev server never came up.
DEV_SERVER_START_FAILED = "Failed starting Temporal dev server"


def _unfinished_downloads(folder: Path) -> set[Path]:
    """The servers in `folder` that the SDK has not finished downloading."""
    return set(folder.glob("temporal-*.downloading"))


def _retrying_start(start: Callable[..., Any], name: str, failed: str) -> classmethod:
    """`start`, tried again when it hangs or fails with the SDK's `failed` words.

    A try that has not returned after `TEST_SERVER_START_LIMIT_S` is given up.
    When a try ends without an environment, for any reason, the processes it
    began are killed and the unfinished downloads it added are deleted. Any
    other failure, and the last try's own, is raised unchanged. When the last
    try is given up, a `TimeoutError` names the start by `name`.
    """

    async def retrying(cls: type, *args: Any, **kwargs: Any) -> Any:
        # Not at the top: every pytest session loads this file, and the module
        # brings the gate's code with it.
        from scripts.ci_evidence.parallel_gate import process_table, signal_owned

        limit = TEST_SERVER_START_LIMIT_S
        for attempt in range(1, TEST_SERVER_START_ATTEMPTS + 1):
            # Not `tempfile.gettempdir()`, which remembers its first answer.
            folder = Path(
                kwargs.get("download_dest_dir") or os.environ.get("TMPDIR") or "/tmp"
            )
            processes, downloads = process_table(), _unfinished_downloads(folder)
            deadline = asyncio.timeout(limit)
            try:
                async with deadline:
                    return await start(cls, *args, **kwargs)
            # Not a `finally`: the try that succeeds has a new child too, its
            # server. Not `Exception`: a cancellation and `pytest.fail` are not.
            except BaseException as failure:
                # A new child is this try's, because one test runs at a time in
                # a process and no test starts two servers at once.
                began = {
                    pid: row
                    for pid, row in process_table().items()
                    if row["ppid"] == os.getpid()
                    and processes.get(pid, {}).get("start") != row["start"]
                }
                signal_owned(began, signal.SIGKILL)
                # An abandoned download goes on, and the next try would wait for it.
                for download in _unfinished_downloads(folder) - downloads:
                    download.unlink(missing_ok=True)

                given_up = deadline.expired() and isinstance(failure, TimeoutError)
                lost = isinstance(failure, RuntimeError) and failed in str(failure)
                last = attempt == TEST_SERVER_START_ATTEMPTS
                if given_up and last:
                    # Not a `RuntimeError`, which some tests turn into a skip.
                    raise TimeoutError(
                        f"{name} never answered: the last of its "
                        f"{TEST_SERVER_START_ATTEMPTS} tries was given up after "
                        f"{limit:g} s, the limit for each. The cause is the server "
                        "and not the test: a held port, or a download that is slow "
                        "or stopped."
                    ) from failure
                if last or not (given_up or lost):
                    raise
            await asyncio.sleep(0.05)
        raise AssertionError("unreachable")

    retrying.retries_lost_port_race = True  # type: ignore[attr-defined]
    return classmethod(retrying)


def retrying_start_time_skipping(start: Callable[..., Any]) -> classmethod:
    """`WorkflowEnvironment.start_time_skipping`, retried on a lost port race.

    With no port given, the SDK finds a free port and the Java test server binds
    it moments later. In that window another gate worker's server, or any
    outgoing connection, can take the port; the start then fails with
    "Failed starting test server" and "Address already in use". On 2026-10-14/15
    that failed whole factory gates for 256 and 137, with no fault in either
    story. Each retry asks for a fresh port. A start that never answers is
    retried too.
    """
    return _retrying_start(
        start, "WorkflowEnvironment.start_time_skipping", TEST_SERVER_START_FAILED
    )


def retrying_start_local(start: Callable[..., Any]) -> classmethod:
    """`WorkflowEnvironment.start_local`, retried on a slow, lost or hung start.

    The SDK gives the dev server five seconds to answer. A busy hosted runner
    has missed that on a commit that changed one line of markdown, which made
    the landing branch red. Each retry starts a new server with five seconds of
    its own. The SDK wraps a failed download of the server in the same words, so
    that is tried again too, which costs time and hides nothing.
    """
    return _retrying_start(
        start, "WorkflowEnvironment.start_local", DEV_SERVER_START_FAILED
    )


if not getattr(WorkflowEnvironment.start_time_skipping, "retries_lost_port_race", False):
    WorkflowEnvironment.start_time_skipping = retrying_start_time_skipping(  # type: ignore[method-assign]
        WorkflowEnvironment.start_time_skipping.__func__  # type: ignore[attr-defined]
    )
if not getattr(WorkflowEnvironment.start_local, "retries_lost_port_race", False):
    WorkflowEnvironment.start_local = retrying_start_local(  # type: ignore[method-assign]
        WorkflowEnvironment.start_local.__func__  # type: ignore[attr-defined]
    )

FAKE_PROXY_URL = "http://litellm.test"
FAKE_MASTER_KEY = "sk-fake-master-do-not-log"

DEFAULT_PAGE_SIZE = 100

#: What `/spend/logs/v2` accepts for `start_date`/`end_date` — the real proxy's
#: own error message spells these two shapes and rejects everything else.
_SPEND_LOG_DATE = re.compile(r"\d{4}-\d{2}-\d{2}( \d{2}:\d{2}:\d{2})?")
DEFAULT_MODEL = "fake-provider/CHANGEME"

# Cache detail lives only in the per-row metadata JSON (research R2).
CACHE_READ_FIELD = "cache_read_input_tokens"
CACHE_WRITE_FIELD = "cache_creation_input_tokens"


@dataclass(frozen=True)
class RecordedCall:
    """One request the fake received, in arrival order."""

    method: str
    path: str
    params: dict[str, str]
    body: dict[str, Any] | None

    @property
    def route(self) -> str:
        return f"{self.method} {self.path}"


class FakeLiteLLM:
    """Stateful in-memory stand-in for the LiteLLM proxy's admin API."""

    def __init__(
        self,
        *,
        base_url: str = FAKE_PROXY_URL,
        master_key: str = FAKE_MASTER_KEY,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.master_key = master_key

        # key -> mutable key record; dropped on delete.
        self.keys: dict[str, dict[str, Any]] = {}
        # key -> spend-log rows; retained after the key is deleted (R3).
        self.spend_rows: dict[str, list[dict[str, Any]]] = {}
        # key -> alias; retained after delete so alias filtering still resolves.
        self.aliases: dict[str, str] = {}

        # The aliases `/v1/models` advertises (US2 preflight FR-004).
        self.served_models: set[str] = set()

        self.calls: list[RecordedCall] = []

        # Test levers.
        self.max_page_size: int | None = None
        self.enforce_alias_uniqueness = False
        # A transport that drops every request, for the unreachable-proxy path
        # (FR-005): set by `make_unreachable`.
        self._refuse_requests = False

        self._failures: dict[str, list[tuple[int, str]]] = {}
        self._issued = 0

        self.transport = httpx.MockTransport(self._handle)

    # --- test-facing helpers ------------------------------------------------

    def client(self, **kwargs: Any) -> httpx.AsyncClient:
        """An `AsyncClient` wired to this fake — no credentials attached."""
        kwargs.setdefault("base_url", self.base_url)
        return httpx.AsyncClient(transport=self.transport, **kwargs)

    def add_spend_row(
        self,
        key: str,
        *,
        prompt_tokens: int,
        completion_tokens: int,
        spend: float,
        cache_read_tokens: int | None = None,
        cache_write_tokens: int | None = None,
        model: str = DEFAULT_MODEL,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        """Record one request against `key`, as `/spend/logs/v2` would report it.

        Cache counters are omitted from the row's metadata when left as None —
        that is the "metric absent from the backend" case aggregation must map
        to NULL rather than 0 (FR-004).
        """
        rows = self.spend_rows.setdefault(key, [])
        additional: dict[str, int] = {}
        if cache_read_tokens is not None:
            additional[CACHE_READ_FIELD] = cache_read_tokens
        if cache_write_tokens is not None:
            additional[CACHE_WRITE_FIELD] = cache_write_tokens

        metadata: dict[str, Any] = {"user_api_key_alias": self.aliases.get(key)}
        if additional:
            metadata["additional_usage_values"] = additional

        row = {
            "request_id": request_id or f"req-{key}-{len(rows) + 1}",
            "call_type": "acompletion",
            # The store's convention, not the credential: the real proxy keys
            # spend rows by the token's sha256 and a row never carries the raw
            # key (probed live 2026-08-05).
            "api_key": hashlib.sha256(key.encode()).hexdigest(),
            "model": model,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "spend": spend,
            "metadata": metadata,
        }
        rows.append(row)

        record = self.keys.get(key)
        if record is not None:
            record["spend"] = round(record["spend"] + spend, 10)
        return row

    def set_spend(self, key: str, spend: float) -> None:
        """Force the `/key/info` spend, independent of any recorded rows."""
        self.keys[key]["spend"] = spend

    def fail_next(self, path: str, *, status: int = 500, times: int = 1) -> None:
        """Queue `times` failures for `path`, consumed one per request."""
        queue = self._failures.setdefault(path, [])
        queue.extend([(status, f"injected {status} for {path}")] * times)

    def make_unreachable(self) -> None:
        """Drop every request, as if the address were dead (US2 FR-005)."""
        self._refuse_requests = True

    def key_for_alias(self, alias: str) -> str | None:
        for key, key_alias in self.aliases.items():
            if key_alias == alias:
                return key
        return None

    def rows_for(self, key: str) -> list[dict[str, Any]]:
        return list(self.spend_rows.get(key, []))

    @property
    def routes(self) -> list[str]:
        """`["POST /key/generate", "GET /key/info", …]` in arrival order (R3)."""
        return [call.route for call in self.calls]

    def calls_to(self, path: str) -> list[RecordedCall]:
        return [call for call in self.calls if call.path == path]

    # --- request handling ---------------------------------------------------

    def _handle(self, request: httpx.Request) -> httpx.Response:
        if self._refuse_requests:
            # The connection-refused shape: an httpx.HTTPError the client maps
            # to a credential-free error with status None (FR-005).
            raise httpx.ConnectError("connection refused", request=request)

        body = self._json_body(request)
        path = request.url.path
        self.calls.append(
            RecordedCall(
                method=request.method,
                path=path,
                params=dict(request.url.params),
                body=body,
            )
        )

        if request.headers.get("Authorization") != f"Bearer {self.master_key}":
            # Never echo the offered credential (FR-009).
            return self._error(401, "Authentication Error: invalid admin credential")

        injected = self._pop_failure(path)
        if injected is not None:
            return injected

        route = (request.method, path)
        if route == ("POST", "/key/generate"):
            return self._key_generate(body)
        if route == ("GET", "/key/info"):
            return self._key_info(dict(request.url.params))
        if route == ("POST", "/key/delete"):
            return self._key_delete(body)
        if route == ("GET", "/spend/logs/v2"):
            return self._spend_logs(dict(request.url.params))
        if route == ("GET", "/v1/models"):
            return self._models()
        if route == ("GET", "/key/list"):
            return self._key_list(dict(request.url.params))
        if route == ("POST", "/chat/completions"):
            return self._chat_completion(body or {})
        return self._error(404, f"unknown route {request.method} {path}")

    def _models(self) -> httpx.Response:
        """`GET /v1/models`: the aliases the proxy says it can route (FR-004)."""
        return httpx.Response(
            200,
            json={
                "data": [{"id": alias} for alias in sorted(self.served_models)]
            },
        )

    def _chat_completion(self, body: dict[str, Any]) -> httpx.Response:
        """`POST /chat/completions`: an advertised alias answers, and no other."""
        if body.get("model") not in self.served_models:
            return self._error(400, f"Invalid model name passed in model={body.get('model')}")
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": "."}, "finish_reason": "length"}
                ]
            },
        )

    def _key_list(self, params: dict[str, Any]) -> httpx.Response:
        """`GET /key/list`: every *live* key's alias (US2 FR-006 preflight).

        Live only: a deleted key is gone from `/key/list` the way it is on the
        real proxy, so an orphaned alias that would collide with an epic's first
        attempt is exactly one that is still live (a dead worker that never ran
        teardown) — never a key that already tore down.

        Shape hardened to the live proxy 2026-08-07: entries ride a `keys`
        array with pagination metadata, and they are full objects only when
        `return_full_object=true` — without it the proxy answers bare token
        hashes, which is exactly the response that hid the first preflight's
        parse bug. The fake enforces that contract behaviorally.
        """
        entries: list[Any]
        if str(params.get("return_full_object", "")).lower() == "true":
            # The fake returns `hash-<raw_key>` as the token, matching the
            # spend-log convention so tests can assert deletion by token. Real
            # LiteLLM returns the sha256 hex; both are accepted by the proxy.
            entries = [
                {"key_alias": self.aliases[key], "token": f"hash-{key}"}
                for key in self.keys
            ]
        else:
            entries = [f"hash-{key}" for key in self.keys]
        size = max(1, int(params.get("size", 100)))
        page = max(1, int(params.get("page", 1)))
        total_pages = max(1, -(-len(entries) // size))
        start = (page - 1) * size
        return httpx.Response(
            200,
            json={
                "keys": entries[start : start + size],
                "total_count": len(entries),
                "current_page": page,
                "total_pages": total_pages,
            },
        )

    def _key_generate(self, body: dict[str, Any] | None) -> httpx.Response:
        body = body or {}
        caps = [field for field in ("max_budget", "soft_budget") if field in body]
        if caps:
            return self._error(
                400,
                f"budget caps are deferred to spec 004 (D-021); unexpected: {caps}",
            )

        alias = body.get("key_alias")
        if not alias:
            return self._error(400, "key_alias is required — spend must be attributable")
        if self.enforce_alias_uniqueness and self.key_for_alias(alias) is not None:
            return self._error(400, f"key_alias {alias!r} already exists")

        self._issued += 1
        key = f"sk-fake-{self._issued}"
        self.keys[key] = {
            "key": key,
            "key_alias": alias,
            "models": list(body.get("models") or []),
            "metadata": dict(body.get("metadata") or {}),
            "duration": body.get("duration"),
            "spend": 0.0,
            "max_budget": None,
        }
        self.aliases[key] = alias
        self.spend_rows.setdefault(key, [])

        return httpx.Response(
            200,
            json={
                "key": key,
                "key_alias": alias,
                "models": self.keys[key]["models"],
                "metadata": self.keys[key]["metadata"],
                "duration": self.keys[key]["duration"],
                "max_budget": None,
                "spend": 0.0,
                "expires": None,
            },
        )

    def _key_info(self, params: dict[str, str]) -> httpx.Response:
        key = params.get("key")
        if not key:
            return self._error(400, "key query parameter is required")
        # Accept either the raw key or the fake's hashed-token form.
        record = self.keys.get(key)
        if record is None and key.startswith("hash-"):
            record = self.keys.get(key[len("hash-"):])
        if record is None:
            return self._error(404, "key not found")

        return httpx.Response(
            200,
            json={
                "key": key,
                "info": {
                    "key_alias": record["key_alias"],
                    "spend": record["spend"],
                    "models": record["models"],
                    "metadata": record["metadata"],
                    "max_budget": None,
                    "expires": None,
                },
            },
        )

    def _key_delete(self, body: dict[str, Any] | None) -> httpx.Response:
        body = body or {}
        keys = body.get("keys")
        if not isinstance(keys, list) or not keys:
            return self._error(400, "keys must be a non-empty list")

        keys_to_delete: list[str] = []
        for token_or_key in keys:
            # Accept either the raw key (used by teardown) or the hashed token
            # returned by /key/list (used by US3 recovery).
            raw = token_or_key
            if raw.startswith("hash-"):
                raw = raw[len("hash-"):]
            if raw in self.keys:
                keys_to_delete.append(raw)

        if not keys_to_delete:
            return self._error(404, "no matching keys found")

        for key in keys_to_delete:
            # Spend rows survive deletion (R3); the alias mapping does too, so
            # tests can still resolve spend rows by alias after the key is gone.
            # A new key with the same alias may be issued, so this entry is
            # removed to keep the alias-to-key lookup truthful.
            self.aliases.pop(key, None)
            del self.keys[key]
        return httpx.Response(200, json={"deleted_keys": list(keys_to_delete)})

    def _spend_logs(self, params: dict[str, str]) -> httpx.Response:
        # The real proxy REQUIRES the window (probed live 2026-08-05,
        # `main-stable`): absent dates are an error, not "all time", and the
        # accepted formats are exactly these two. The fake does not filter by
        # the window — its rows carry no timestamps and `api_key` is the true
        # selector — but a client that stopped sending the dates would fail
        # here the way it fails in production.
        start_date = params.get("start_date")
        end_date = params.get("end_date")
        if not start_date or not end_date:
            return self._error(400, "Start date and end date are required")
        for value in (start_date, end_date):
            if not _SPEND_LOG_DATE.fullmatch(value):
                return self._error(
                    400,
                    f"Invalid date format: {value}. Expected: 'YYYY-MM-DD' "
                    "or 'YYYY-MM-DD HH:MM:SS'",
                )

        api_key = params.get("api_key")
        alias = params.get("key_alias")
        if not api_key and not alias:
            return self._error(400, "api_key or key_alias filter is required")

        if api_key:
            # Hash-only matching, like the real proxy: a raw `sk-` filter
            # resolves no rows, so a client that forgot to hash reads an empty
            # log here exactly as it would in production.
            match = next(
                (
                    key
                    for key in self.spend_rows
                    if hashlib.sha256(key.encode()).hexdigest() == api_key
                ),
                None,
            )
            rows = list(self.spend_rows.get(match, [])) if match else []
        else:
            key = self.key_for_alias(alias or "")
            rows = list(self.spend_rows.get(key, [])) if key else []

        try:
            page = int(params.get("page", 1))
            page_size = int(params.get("page_size", DEFAULT_PAGE_SIZE))
        except ValueError:
            return self._error(400, "page and page_size must be integers")
        if page < 1 or page_size < 1:
            return self._error(400, "page and page_size must be >= 1")
        if page_size > 100:
            # The real proxy 422s above 100 (probed live 2026-08-05); a fake
            # that honored a bigger page would let a caller drift past it.
            return self._error(422, "Input should be less than or equal to 100")
        if self.max_page_size is not None:
            page_size = min(page_size, self.max_page_size)

        total = len(rows)
        total_pages = max(1, math.ceil(total / page_size))
        start = (page - 1) * page_size

        return httpx.Response(
            200,
            json={
                "data": rows[start : start + page_size],
                "total_records": total,
                "current_page": page,
                "total_pages": total_pages,
            },
        )

    # --- plumbing -----------------------------------------------------------

    def _pop_failure(self, path: str) -> httpx.Response | None:
        queue = self._failures.get(path)
        if not queue:
            return None
        status, message = queue.pop(0)
        return self._error(status, message)

    @staticmethod
    def _json_body(request: httpx.Request) -> dict[str, Any] | None:
        if not request.content:
            return None
        try:
            body = json.loads(request.content)
        except json.JSONDecodeError:
            return None
        return body if isinstance(body, dict) else None

    @staticmethod
    def _error(status: int, message: str) -> httpx.Response:
        return httpx.Response(
            status,
            json={"error": {"message": message, "code": str(status)}},
        )


# --- suite-wide store isolation ---------------------------------------------


@dataclass(frozen=True)
class TelegramCredentials:
    """Values the session fixture captured from the shell before deleting them.

    Tests that need real credentials must request this fixture explicitly.
    """

    token: str | None
    chat_id: str | None


# Module-level stash populated by `_isolated_test_store` before it deletes the
# env vars.  It is the only place the original values survive.
_telegram_credential_stash: dict[str, str | None] = {"token": None, "chat_id": None}

# The same for the config file this host's factory reads, which every test after
# the redirect sees as a file that does not exist.
_operator_config_stash: dict[str, Path] = {}


@pytest.fixture(scope="session", autouse=True)
def _isolated_test_store(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[None]:
    """Redirect all state-locating env variables into pytest's tmp base.

    Runs before any test body so the operator's exports cannot reach a test.
    Overwrites, never ``setdefault`` — the shell must lose.
    """
    # Capture first, delete second: the live smoke reads the stash to opt in.
    _telegram_credential_stash["token"] = os.environ.get(TELEGRAM_BOT_TOKEN_ENV)
    _telegram_credential_stash["chat_id"] = os.environ.get(TELEGRAM_CHAT_ID_ENV)
    _operator_config_stash["path"] = resolve_config_path()

    base = tmp_path_factory.getbasetemp()
    patch = pytest.MonkeyPatch()

    # Absolute by construction; worktree.py hands this to `git -C ... worktree add`.
    # Both ERGANE_* and FACTORY_* names are set to the SAME path so a partially
    # migrated tree cannot leak, and a per-test override of either name wins
    # cleanly (US3, trap 5).
    root = str(base / "session-factory-root")
    patch.setenv(ERGANE_ROOT_ENV, root)
    patch.setenv(FACTORY_ROOT_ENV, root)
    db = str(base / "session-verification.db")
    patch.setenv(ERGANE_VERIFICATION_DB_PATH_ENV, db)
    patch.setenv(VERIFICATION_DB_PATH_ENV, db)
    ledger = str(base / "session-ledger.db")
    patch.setenv(ERGANE_LEDGER_PATH_ENV, ledger)
    patch.setenv(LEDGER_PATH_ENV, ledger)
    config = str(base / "session-ergane-config.toml")
    patch.setenv(ERGANE_CONFIG_PATH_ENV, config)
    patch.setenv(FACTORY_CONFIG_PATH_ENV, config)
    # 034/US2: the repo registry lives under the engine's state home, which is
    # outside every repo and therefore outside everything the other redirects
    # cover.  Without this a test that registers a repo writes a pointer into
    # the operator's real registry (034 plan, trap 8).
    state_home = str(base / "session-state-home")
    patch.setenv(ERGANE_STATE_HOME_ENV, state_home)
    patch.setenv(FACTORY_STATE_HOME_ENV, state_home)
    patch.delenv(TELEGRAM_BOT_TOKEN_ENV, raising=False)
    patch.delenv(TELEGRAM_CHAT_ID_ENV, raising=False)
    # With no name set, the resolver reads the host's `~/.config/ergane`, so an
    # allowance armed there failed every scripted epic. This one is a default
    # rather than an overwrite: tests of the suite itself hand a child session a
    # changed registry through these names.
    if not {ERGANE_PERSONAS_PATH_ENV, FACTORY_PERSONAS_PATH_ENV} & os.environ.keys():
        patch.setenv(ERGANE_PERSONAS_PATH_ENV, str(DEFAULT_REGISTRY_PATH))

    try:
        yield
    finally:
        patch.undo()


@pytest.fixture(scope="module", autouse=True)
def _no_ambient_llm_gateway(request: pytest.FixtureRequest) -> Iterator[None]:
    """Hide the operator's LLM gateway from every module that is not a live tier.

    The environment outranks the config file wherever a gateway is resolved, so
    with these two exported, which is how an operator's shell is set up, a test
    that declares its own dead endpoint reached the real gateway instead: it
    failed, and it spent model tokens doing it. A test that wants a gateway sets
    both itself.

    A module marked with a live tier keeps them, because having them exported is
    what its registration says turns it on. Module scope is what lets those
    modules' own fixtures read them.
    """
    if any(
        mark.name.startswith(LIVE_MARKER_PREFIX) for mark in request.node.iter_markers()
    ):
        yield
        return
    with pytest.MonkeyPatch.context() as patch:
        patch.delenv(PROXY_URL_ENV, raising=False)
        patch.delenv(MASTER_KEY_ENV, raising=False)
        yield


@pytest.fixture(scope="module")
def operator_persona_registry() -> Iterator[None]:
    """The registry this host really uses, for a live smoke whose subject it is.

    Undoes the session's default for one module. A registry named by hand stays.
    """
    with pytest.MonkeyPatch.context() as patch:
        if os.environ.get(ERGANE_PERSONAS_PATH_ENV) == str(DEFAULT_REGISTRY_PATH):
            patch.delenv(ERGANE_PERSONAS_PATH_ENV)
        yield


@pytest.fixture(autouse=True)
def _isolated_registry(
    request: pytest.FixtureRequest,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Give every test its own repo registry, on top of the session redirect.

    The session fixture keeps tests out of the operator's registry; this one
    keeps them out of *each other's*.  Slugs are unique across a registry
    (034 FR-007), so two tests registering `myapp` against two different
    `tmp_path` repos would collide through a shared cache and fail for a reason
    that has nothing to do with either test.

    The slot is a path, not a directory: nothing is created unless a test
    actually writes a registry, so this costs an env var per test and no I/O.
    """
    slot = (
        tmp_path_factory.getbasetemp()
        / "registries"
        / hashlib.sha1(request.node.nodeid.encode("utf-8")).hexdigest()[:16]
    )
    monkeypatch.setenv(ERGANE_STATE_HOME_ENV, str(slot))
    monkeypatch.setenv(FACTORY_STATE_HOME_ENV, str(slot))


@pytest.fixture(scope="session")
def telegram_credentials() -> TelegramCredentials:
    """The Telegram credentials the session fixture removed from env.

    Request this explicitly to consume real credentials deliberately; tests that
    do not request it see an env with no Telegram credentials.
    """
    return TelegramCredentials(
        token=_telegram_credential_stash.get("token"),
        chat_id=_telegram_credential_stash.get("chat_id"),
    )


@pytest.fixture(scope="session")
def operator_config_path(_isolated_test_store: None) -> Path:
    """The control-plane config this host's factory reads; it need not exist.

    For a live tier that has to know what is production so that it can refuse
    it. Read it, never write it.
    """
    return _operator_config_stash["path"]


# --- fixtures --------------------------------------------------------------


@pytest.fixture
def fake_litellm() -> Iterator[FakeLiteLLM]:
    """A fresh fake proxy; assert against `fake.calls` / `fake.routes`."""
    yield FakeLiteLLM()


@pytest.fixture
def litellm_env(
    fake_litellm: FakeLiteLLM, monkeypatch: pytest.MonkeyPatch
) -> FakeLiteLLM:
    """Point the activities' env credentials at the fake (contracts/activities.md).

    The fake publishes a spend row the moment it is added, so a teardown has no
    batch to wait for: its re-reads happen, without the waits between them.
    """
    monkeypatch.setenv("LITELLM_PROXY_URL", fake_litellm.base_url)
    monkeypatch.setenv("LITELLM_MASTER_KEY", fake_litellm.master_key)
    monkeypatch.setattr("factory.activities.usage_activities.FINAL_READ_DELAYS", (0, 0))
    return fake_litellm


@pytest.fixture
def target_repo(tmp_path: Path) -> Callable[..., Path]:
    """Build a fixture target repo: `target_repo("failing-gate")` → repo path.

    A factory rather than a plain path because several tests need two variants
    side by side, and because the variant name reads better at the call site than
    in the fixture list.
    """

    def build(variant: str = "passing", name: str | None = None) -> Path:
        return build_target_repo(tmp_path / (name or variant), variant=variant)

    return build


@pytest.fixture
def node_worktree(
    target_repo: Callable[..., Path], tmp_path: Path
) -> Callable[..., Path]:
    """Build a repo variant and attach a node worktree to it, returning the worktree.

    This is the topology the factory actually runs against — gates and diffs see a
    worktree, never the repo's own checkout — so it is the default a test should
    reach for.
    """

    def build(variant: str = "passing", branch: str = "node/work") -> Path:
        repo = target_repo(variant)
        return add_worktree(repo, tmp_path / f"{repo.name}-worktree", branch=branch)

    return build


@pytest.fixture
def host_visible_tmp() -> Iterator[Callable[[str], Path]]:
    """Make folders outside `tmp_path`, and remove exactly those afterwards.

    The sandbox tests need a path the host can see and the boundary cannot. The
    boundary binds the worktree's parent, and those worktrees live under
    `tmp_path`, so such a folder has to sit elsewhere: `tmp_path` is the wrong
    answer here, and a bare `tempfile.mkdtemp` leaves one behind per run.
    """
    made: list[Path] = []

    def make(prefix: str) -> Path:
        made.append(Path(tempfile.mkdtemp(prefix=prefix)))
        return made[-1]

    try:
        yield make
    finally:
        for path in made:
            shutil.rmtree(path, ignore_errors=True)


# --- every activity-driven agent runs on the host, not in a real sandbox ------


@pytest.fixture(autouse=True)
def host_launch(monkeypatch: pytest.MonkeyPatch) -> None:
    """Substitute the host launch wherever a test drives `run_agent_attempt`.

    Fixture manifests declare `runtime: bwrap` — the only value the schema
    admits — so the adapter would otherwise resolve the real sandbox for every
    activity-level test, which the suite must not require: a host without
    bubblewrap still has to run green (011 FR-010).

    The substitution belongs here, on the module attribute the activity looks
    up, and **not** inside `run_agent_attempt`. An unconditional
    `adapter._backend = HostAgentBackend(...)` on that path is exactly what
    pinned every production attempt of `011-agent-sandbox` to the host while
    US3-US5 built and proved a boundary no dispatch could reach; the guard
    against its return is
    `test_agent_activities.py::test_run_agent_attempt_does_not_override_the_resolved_backend`.

    Tests that mean to exercise the real boundary (`tests/test_us3_boundary.py`)
    construct `ClaudeCodeAdapter` themselves and are untouched by this.
    """
    from factory.activities import agent_activities
    from factory.workgraph.adapter import (
        ClaudeCodeAdapter,
        HostAgentBackend,
        adapter_for,
    )

    def _host_adapter(agent: str, **options: object) -> ClaudeCodeAdapter:
        adapter = adapter_for(agent, **options)
        adapter._backend = HostAgentBackend(executable=adapter.executable)
        return adapter

    monkeypatch.setattr(agent_activities, "adapter_for", _host_adapter)


#: The resolver production uses, taken before the fixture below can replace it.
_REAL_GATE_RESOLVER = gates_module._resolve_gate_executor


@pytest.fixture(autouse=True)
def host_gates_without_bwrap(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run a gate on the host where this machine has no bubblewrap to run it in.

    Production refuses there: a declared boundary is provided or it is refused
    (011 FR-009). The suite must still run green on such a host (011 FR-010), and
    this seam is where that belongs, for the reason `host_launch` above gives for
    the agent half.

    The binary is read at call time and off the module, because a test may plant
    one or take it away. A test of the refusal itself asks for
    `production_gate_resolver`, or this would hide what it is testing.
    """

    def resolve(executor: Any, boundary: Any) -> Any:
        if executor is None and not gates_module.BWRAP_BACKEND_BINARY.is_file():
            return gates_module.SubprocessGateExecutor()
        return _REAL_GATE_RESOLVER(executor, boundary)

    monkeypatch.setattr(gates_module, "_resolve_gate_executor", resolve)


@pytest.fixture
def production_gate_resolver(
    host_gates_without_bwrap: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Undo `host_gates_without_bwrap`: the resolver a worker really runs."""
    monkeypatch.setattr(gates_module, "_resolve_gate_executor", _REAL_GATE_RESOLVER)


@pytest.fixture(autouse=True)
def _systemd_user_session_available_in_tests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """088-US4: the worker systemd verbs see a session in the test suite.

    The gate in `factory.cli.nouns.worker` reuses
    `factory.cli.install._systemd_user_session_available`. The gate must be
    transparent to the existing `worker install`/`deploy`/`migrate` tests,
    which were written to prove unchanged behaviour on a host that has a
    systemd user session (US4-S2).  Stubbing the predicate in each test would
    modify those tests; an autouse fixture keeps them unmodified while still
    letting a test force the absent-session path explicitly.
    """
    monkeypatch.setattr(
        "factory.cli.install._systemd_user_session_available", lambda: True
    )


@pytest.fixture(autouse=True)
def _docker_daemon_unavailable_in_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    """104-US1: no test contacts a Docker daemon, on any host (plan trap 11).

    `ergane install` now probes for a Docker daemon and asks where the engine
    runs when one answers.  Left unpinned, that probe would shell out to
    `docker info` from every install test and — on a developer's own machine,
    which for this epic is a machine with Docker running — would put an extra
    question into interviews whose scripted answer lists have exactly as many
    answers as they have questions.  The suite would then pass or fail
    depending on whether the person running it had started Docker that morning.

    Pinned to "absent", which is both the hermetic answer and the one that
    leaves every pre-104 install test looking at exactly the interview it was
    written against.  A test that means to exercise the container path stubs the
    same predicate the other way (`tests/test_install_engine_question.py`).

    Same shape and same reasoning as `_systemd_user_session_available_in_tests`
    above, which 088-US4 added for the other capability predicate in that file.
    """
    monkeypatch.setattr(
        "factory.cli.install._docker_daemon_available", lambda *_a, **_k: False
    )


# --- what this run did not exercise, said out loud (114-US3) ------------------

#: Every live tier's marker name starts with this, and the registered `markers`
#: list in `pyproject.toml` is the only place any of them is declared. Selecting
#: by prefix rather than by an enumerated list is the point: a seventh tier
#: registered tomorrow is reported the day it is registered, with no second list
#: here to remember to update.
LIVE_MARKER_PREFIX = "live_"


#: What a session's own temp base is called under the system temp directory.
SESSION_BASE_PREFIX = "pytest-ergane-"

#: Set to `1` to keep that base after the session, for looking into a failure.
KEEP_SESSION_BASE_ENV = "ERGANE_KEEP_PYTEST_TMP"


def pytest_configure(config: pytest.Config) -> None:
    """Give each pytest session its own temp base outside pytest's numbered root.

    Some tests run nested pytest sessions.  A child otherwise deletes enough of
    the numbered `pytest-of-...` history to remove its parent's base while that
    parent is still using it.  A uniquely prefixed base keeps the nested cleanup
    away from the live session without moving state outside the system tmp tree.

    The session that made the base removes it on the way out.  pytest never
    does: to it the base looks like one the caller named.  A base the caller
    really named with `--basetemp` is theirs, and nothing here touches it.
    """
    if config.option.basetemp is None:
        base = tempfile.mkdtemp(prefix=SESSION_BASE_PREFIX)
        config.option.basetemp = base
        config.add_cleanup(partial(_remove_session_base, Path(base), os.getpid()))


def _remove_session_base(base: Path, owner_pid: int) -> None:
    """Remove one session's own temp base, and report rather than raise.

    Bases that outlived their sessions filled the operator host's temp
    filesystem five times between 2026-10-14 and 2026-12-05.  A forked child
    inherits this callback along with the config, so only the process that made
    the base acts on it.  A session that a signal ends still leaves its base
    behind, and `timeout` sends one; Ctrl-C does not.  Nothing here handles
    SIGTERM, because Python runs a handler only between bytecodes, so a session
    stuck in native code would then outlive the `timeout` meant to stop it.
    Nothing sweeps up after another session either.
    """
    if os.getpid() != owner_pid:
        return
    if os.environ.get(KEEP_SESSION_BASE_ENV) == "1":
        print(f"{KEEP_SESSION_BASE_ENV}=1: kept {base}", file=sys.stderr)
        return
    shutil.rmtree(base, ignore_errors=True)
    if not base.exists():
        return
    # What is left is usually a directory a test made read-only. Walking from
    # the top restores each directory's own bits before it is read; a symlink
    # is never followed, because its target is not this session's.
    with contextlib.suppress(OSError):
        base.chmod(0o700)
    for folder, names, _files in os.walk(base):
        for name in names:
            path = os.path.join(folder, name)
            if not os.path.islink(path):
                with contextlib.suppress(OSError):
                    os.chmod(path, 0o700)
    shutil.rmtree(base, ignore_errors=True)
    if base.exists():
        print(f"could not remove all of this session's temp base: {base}", file=sys.stderr)


#: The phrase each live registration uses to introduce its own precondition —
#: `"live_epic: runs a live one-node epic; auto-skips unless Tier 1 env is set"`.
#: What follows it is the condition the report quotes. A registration that omits
#: the phrase falls back to its whole description, which is still the marker's
#: own words rather than a copy kept here.
_AUTO_SKIP_PHRASE = "auto-skips unless "

#: The report's section heading; `tests/test_114_us3_live_tier_summary.py` finds
#: the block by it.
LIVE_TIER_REPORT_TITLE = "live tiers"


def _registered_live_tiers(config: pytest.Config) -> dict[str, str]:
    """`{marker: the condition that would run it}`, from the registrations.

    Both halves are parsed out of the `markers` ini entry at the
    `<name>: <description>` boundary, so the name the report prints and the
    condition it names have exactly one source (114 FR-008). Markers other
    plugins register — `asyncio`, `parametrize`, `skipif` — are filtered out by
    the prefix.
    """
    tiers: dict[str, str] = {}
    for registration in config.getini("markers"):
        name, _, description = str(registration).partition(":")
        name = name.strip()
        if not name.startswith(LIVE_MARKER_PREFIX):
            continue
        _, phrase, condition = description.partition(_AUTO_SKIP_PHRASE)
        tiers[name] = (condition if phrase else description).strip()
    return tiers


def _live_tiers_that_ran(terminalreporter: Any) -> dict[str, int]:
    """`{marker: how many of its tests executed}`, from the session's own reports.

    "Executed" means a call-phase report that is not a skip: a tier whose tests
    were collected and then auto-skipped for a missing credential did not run,
    and that is precisely the case this report exists to make visible. Reading
    it off the reports rather than off the environment means the answer is what
    the session did, not what the session intended to do.
    """
    ran: dict[str, int] = {}
    for reports in terminalreporter.stats.values():
        for report in reports:
            if getattr(report, "when", None) != "call":
                continue
            if getattr(report, "outcome", None) == "skipped":
                continue
            for keyword in getattr(report, "keywords", ()):
                if str(keyword).startswith(LIVE_MARKER_PREFIX):
                    ran[str(keyword)] = ran.get(str(keyword), 0) + 1
    return ran


def pytest_terminal_summary(
    terminalreporter: Any, exitstatus: int, config: pytest.Config
) -> None:
    """Name every live tier, and for the ones that did not run, what would run them.

    `5069 passed, 57 skipped` is a line that reads as *everything is fine* and
    means *everything that ran is fine*. Between 2026-08-15 and 2026-08-27 the
    live-epic smoke could not have started at all, and twelve days of that line
    said nothing, because the six live tiers in `pyproject.toml:81-88` skip
    silently without credentials. This is the sentence those runs were missing.

    It is a describer and not a gate (114 FR-009). It reads `exitstatus`,
    changes nothing, sets nothing, raises nothing, and is emitted on green runs
    and red ones alike — a notice that appeared only on failure would be a
    notice nobody reads on the day it matters, and one that could fail a run
    would turn every developer's `uv run pytest -q` red for lacking production
    credentials, which is a hook that gets deleted within the week.
    """
    tiers = _registered_live_tiers(config)
    if not tiers:
        return

    ran = _live_tiers_that_ran(terminalreporter)
    width = max(len(name) for name in tiers)

    terminalreporter.section(LIVE_TIER_REPORT_TITLE)
    for name, condition in sorted(tiers.items()):
        count = ran.get(name, 0)
        if count:
            state = f"ran ({count} test{'' if count == 1 else 's'})"
        else:
            state = f"did not run — runs when {condition}"
        terminalreporter.write_line(f"{name:<{width}}   {state}")


# --- a hung test fails by name ------------------------------------------------

#: Seconds one phase of an async test may take: its setup, its call or its
#: teardown. The slowest whole module of async tests takes 97 s on a hosted
#: runner, so a phase that gets here is not slow, it is stuck.
ASYNC_PHASE_LIMIT_S = 300.0

#: The same for a synchronous test. The slowest takes 619 s on a hosted runner,
#: and a whole gate usually takes less than this. It has to stay well under the
#: 2,400 s a hosted worker gets, or that limit ends the partition first.
SYNC_PHASE_LIMIT_S = 1500.0

#: Replaces both limits: a child session proves them without the wait, and `0`
#: turns them off for a debugger.
PHASE_LIMIT_ENV = "ERGANE_TEST_PHASE_LIMIT_S"

#: How often the alarm goes off again after the first. An alarm that lands in an
#: event loop callback is logged and dropped by asyncio, and a phase can get
#: stuck again on its way out, so one alarm is not enough to end it.
PHASE_REPEAT_S = 10.0


def _is_async_item(item: pytest.Item) -> bool:
    """Whether the test, or any fixture it uses, is an async function."""
    fixtures = getattr(getattr(item, "_fixtureinfo", None), "name2fixturedefs", {})
    functions = [getattr(item, "function", None)]
    functions += [definition.func for named in fixtures.values() for definition in named]
    return any(
        inspect.iscoroutinefunction(function) or inspect.isasyncgenfunction(function)
        for function in functions
    )


@contextlib.contextmanager
def _phase_limit(item: pytest.Item, phase: str) -> Iterator[None]:
    """Fail `item` if this phase of it never ends.

    A worker whose Temporal test server has died does not raise. It retries its
    poll against the dead port forever, a test waiting on that worker waits with
    it, and so does the whole CI partition: on 2026-08-26 that took a pull
    request out of the merge queue with nothing reported as failed. Every phase
    needs the limit. A call that is cut short leaves its coroutine behind, and
    pytest-asyncio cancels and awaits that coroutine in the teardown, where
    leaving an `async with` can get stuck again.

    A synchronous test gets longer, because the slowest one takes ten minutes on
    purpose. One that hung held a hosted partition for 42 minutes on 2026-11-20.
    `faulthandler_timeout` in `pyproject.toml` prints where it is stuck first.
    Live tiers wait on real services, so the suite puts no limit on them.
    """
    live = any(marker.name.startswith(LIVE_MARKER_PREFIX) for marker in item.iter_markers())
    on_main_thread = threading.current_thread() is threading.main_thread()
    if live or not on_main_thread:
        yield
        return

    is_async = _is_async_item(item)
    limit = float(
        os.environ.get(PHASE_LIMIT_ENV)
        or (ASYNC_PHASE_LIMIT_S if is_async else SYNC_PHASE_LIMIT_S)
    )
    likely = (
        " A worker whose Temporal test server has died retries its polls "
        "forever instead of failing; look for refused connections in the output."
        if is_async
        else ""
    )

    def give_up(signum: int, frame: Any) -> None:
        pytest.fail(f"{item.nodeid}: its {phase} was still running after {limit:g} s.{likely}")

    previous = signal.signal(signal.SIGALRM, give_up)
    timer = signal.setitimer(signal.ITIMER_REAL, limit, min(limit, PHASE_REPEAT_S))
    try:
        try:
            yield
        finally:
            signal.setitimer(signal.ITIMER_REAL, *timer)
    finally:
        # Again, for an alarm that arrived just as the phase ended: it raises
        # out of the line above, and the next one must not land in pytest.
        signal.setitimer(signal.ITIMER_REAL, *timer)
        signal.signal(signal.SIGALRM, previous)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_setup(item: pytest.Item) -> Iterator[None]:
    with _phase_limit(item, "setup"):
        return (yield)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_call(item: pytest.Item) -> Iterator[None]:
    with _phase_limit(item, "call"):
        return (yield)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_teardown(item: pytest.Item) -> Iterator[None]:
    with _phase_limit(item, "teardown"):
        return (yield)
