"""The single seam between this component and the LiteLLM proxy.

Every proxy call in the factory goes through here, which is what makes the
component's credential and enforcement invariants checkable in one file:

- **The master key stops at this boundary.** It is read from the worker-host
  environment (`from_env`), out of whichever variable
  `factory.controlplane.resolve` names, lives only in this client's request
  headers, and is
  redacted out of anything a caller can observe — a failed call raises
  `LiteLLMError` carrying an HTTP status and a scrubbed proxy message, never the
  credential that authenticated it (FR-009, SC-004).
- **No cap is ever sent.** `issue_key` builds a `/key/generate` body of alias,
  model list, metadata and TTL. `max_budget` is absent by construction, not by
  configuration, because budget enforcement is deferred to spec 004 (D-021,
  FR-004).
- **Reads are complete; writes are tolerant.** `fetch_spend_log_rows` drains
  every page — a client that stopped at page one would silently under-report an
  attempt's usage, the exact fabrication FR-005 forbids — and `revoke_key`
  reports an already-absent key as `False` rather than raising, because Temporal
  runs teardown at least once (R2, R3, FR-002).

Rows come back exactly as the proxy sent them: interpreting them, including the
absent-versus-zero cache rule, belongs to `aggregate.py`. Retries belong to the
workflow's retry policy (R4), so nothing here loops on failure.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from types import TracebackType
from typing import Any, Iterable, Mapping

import httpx

#: R5: the backstop against teardown never running, not a run limit — long
#: enough that no legitimate attempt is truncated, short enough that a leaked
#: key dies within a day.
DEFAULT_KEY_TTL = "24h"

#: Rows requested per `/spend/logs/v2` page. Pagination is driven by the
#: response's `total_pages`, so the proxy is free to return fewer.
SPEND_LOG_PAGE_SIZE = 100

#: `/key/list` page size — the proxy caps pages at 100; the alias read pages
#: through `total_pages` so a fleet with more live keys than one page stays
#: fully visible to the preflight's collision check.
KEY_LIST_PAGE_SIZE = 100

#: Loop guard: a proxy that never reports a last page is a bug, and hanging on
#: it during teardown would be worse than failing loudly.
MAX_SPEND_LOG_PAGES = 1_000

DEFAULT_TIMEOUT_SECONDS = 30.0

PROXY_URL_ENV = "LITELLM_PROXY_URL"
MASTER_KEY_ENV = "LITELLM_MASTER_KEY"

#: Deleting a key the proxy no longer knows about. LiteLLM answers 404, older
#: builds 400; both mean the same thing to a teardown that ran twice.
_KEY_ALREADY_GONE = frozenset({400, 404})

_REDACTED = "<redacted>"


def redact_credential(text: str, credential: str | None) -> str:
    """`text` without `credential`, whichever way a library quoted it.

    A credential read from a file often keeps its line break. The error that
    refuses to send it then prints the value escaped, which the value itself does
    not match, so the escaped and the bare forms are removed too.
    """
    if not credential or not credential.strip():
        return text
    for form in (credential, credential.strip()):
        escaped = repr(form.encode("utf-8", "surrogateescape"))[2:-1]
        text = text.replace(form, _REDACTED).replace(escaped, _REDACTED)
    return text


def hashed_token(key: str) -> str:
    """A virtual key as LiteLLM's spend-log store spells it: sha256 hex.

    Public because the live smokes assert against the store through the same
    convention; the raw credential never needs to leave the caller for a row
    lookup, which is its own small win for FR-009.
    """
    return hashlib.sha256(key.encode()).hexdigest()


def _spend_log_window(issued_at: str) -> tuple[str, str]:
    """The `/spend/logs/v2` date window for a key minted at `issued_at`.

    Date-only strings (one of the two shapes the proxy accepts), one day of
    margin on each side. An unparseable `issued_at` widens the start to two
    days before now rather than raising: teardown is the caller, and a
    malformed timestamp must degrade to a wider read, never to a lost row.
    """
    now = datetime.now(timezone.utc)
    try:
        issued = datetime.fromisoformat(issued_at.replace("Z", "+00:00"))
    except ValueError:
        issued = now - timedelta(days=1)
    start = min(issued, now) - timedelta(days=1)
    end = now + timedelta(days=1)
    return start.date().isoformat(), end.date().isoformat()


class LiteLLMError(Exception):
    """A proxy call that did not succeed, described without the credential.

    `status` is the HTTP status when the proxy answered — teardown branches to
    its snapshot fallback on 404 (R3) — and `None` when the request never got
    that far (connection refused, timeout, unparseable body).
    """

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class ModelDeployment:
    """One server the gateway may send an alias to, as the gateway reports it.

    `None` is a field it did not report. A gateway may hold several of these for
    one alias and balance between them.
    """

    model: str | None
    api_base: str | None


class LiteLLMClient:
    """Async client for the proxy endpoints this component touches.

    Construct with an explicit `base_url`/`master_key` in tests, or with
    `from_env` in activities, where the credential must come from the worker
    host's environment rather than an activity input (contracts/activities.md).
    Use as an async context manager; the underlying connection pool is closed on
    exit.
    """

    def __init__(
        self,
        *,
        base_url: str,
        master_key: str,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        completion_timeout: float | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._master_key = master_key
        #: How long `chat_completion` waits; `None` means `timeout`. Apart from
        #: it because a local model can take minutes to load for its first
        #: token, and an admin call that takes minutes is a dead gateway.
        self._completion_timeout = completion_timeout
        self._timeout = timeout
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {master_key}"},
            transport=transport,
            timeout=timeout,
        )

    @classmethod
    def from_env(
        cls,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        completion_timeout: float | None = None,
    ) -> LiteLLMClient:
        """Build a client from what the host declared, environment first.

        The name is now slightly inaccurate and stays anyway: `from_env` has
        five production callers, renaming it would cost edits at each plus
        their tests for no behavioural gain, and diff size is a real constraint
        (048 plan, route choices).

        The precedence lives in `factory.controlplane.resolve`, not here. This
        module's contract is that it is the *proxy* seam; teaching it to read
        TOML out of `~` would make it two things, and would force
        `factory.usage` to import `factory.controlplane` — the wrong direction,
        since `controlplane/verify.py` already imports this way.

        Raises `LiteLLMError` naming the missing variable and the config path —
        names only; an environment value never enters an error message
        (FR-009, 048 FR-003). The error *type* is load-bearing:
        `issue_attempt_key` catches `LiteLLMError` and marks the failure
        permanent, so a new exception type escaping here would turn a
        misconfigured host into ten minutes of retries.
        """
        # Imported inside the method on purpose: `factory.controlplane.resolve`
        # imports this module at module scope, and a module-scope import here
        # would close that loop (048 plan, trap 11).
        from factory.controlplane.resolve import (
            ControlPlaneResolutionError,
            resolve_llm_gateway,
        )

        try:
            resolution = resolve_llm_gateway()
            master_key = resolution.credential.read()
        except ControlPlaneResolutionError as error:
            raise LiteLLMError(str(error)) from None

        return cls(
            base_url=resolution.base_url,
            master_key=master_key,
            transport=transport,
            timeout=timeout,
            completion_timeout=completion_timeout,
        )

    # --- lifecycle ----------------------------------------------------------

    async def __aenter__(self) -> LiteLLMClient:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    def __repr__(self) -> str:
        # Explicit, so a client rendered into a traceback frame cannot spill the
        # credential it holds.
        return f"{type(self).__name__}(base_url={self.base_url!r})"

    # --- proxy operations ---------------------------------------------------

    async def issue_key(
        self,
        *,
        key_alias: str,
        models: Iterable[str],
        metadata: Mapping[str, Any] | None = None,
        ttl: str = DEFAULT_KEY_TTL,
    ) -> str:
        """Mint the attempt's virtual key and return it (R1, FR-001).

        The body carries the attribution alias, the persona's allowed models,
        the dimension metadata and a TTL. It carries no `max_budget` and no
        `soft_budget`: this client has no way to express a cap (D-021).
        """
        body = await self._call(
            "POST",
            "/key/generate",
            payload={
                "key_alias": key_alias,
                "models": list(models),
                "metadata": dict(metadata or {}),
                "duration": ttl,
            },
        )

        key = body.get("key")
        if not isinstance(key, str) or not key:
            raise LiteLLMError("/key/generate succeeded but returned no key")
        return key

    async def get_key_info(self, key: str) -> dict[str, Any]:
        """Raw `/key/info` response for `key`.

        `key` may be the raw credential or its sha256 hash; the proxy accepts
        both. Exposed so recovery can read the `epic_id` stored as metadata on
        a key found through `/key/list` (US3 FR-007), where only the hashed
        token is available.
        """
        return await self._call("GET", "/key/info", params={"key": key})

    async def revoke_key(self, key: str) -> bool:
        """Delete the attempt's key; `True` if this call removed it.

        `False` means it was already gone — an expired TTL, or a teardown
        Temporal ran twice — which is a normal outcome of the last step of
        teardown, not a failure (R3, FR-002).
        """
        return await self.revoke_key_by_tokens([key])

    async def revoke_key_by_tokens(self, keys: Iterable[str]) -> bool:
        """Delete one or more keys by raw or hashed token (US3 FR-007)."""
        key_list = list(keys)
        if not key_list:
            return False
        try:
            await self._call("POST", "/key/delete", payload={"keys": key_list})
        except LiteLLMError as exc:
            if exc.status in _KEY_ALREADY_GONE:
                return False
            raise
        return True

    async def get_spend(self, key: str) -> float:
        """The proxy's computed spend for `key` (R9's heartbeat read, R3 step 1).

        A returned `0.0` is a measurement — an unpriced model spends nothing —
        so unknown usage is this method raising, never a zero it invented
        (FR-005). Raises with `status == 404` once the key has been revoked,
        which is the signal teardown falls back on.
        """
        body = await self._call("GET", "/key/info", params={"key": key})

        info = body.get("info")
        spend = info.get("spend") if isinstance(info, dict) else body.get("spend")
        if isinstance(spend, bool) or not isinstance(spend, (int, float)):
            raise LiteLLMError("/key/info returned no numeric spend for the attempt key")
        return float(spend)

    async def fetch_spend_log_rows(
        self, key: str, *, issued_at: str
    ) -> list[dict[str, Any]]:
        """Every per-request spend row recorded against `key`, verbatim (R2).

        Pages are drained to the last one the proxy reports; rows are passed
        through untouched, cache metadata and all, for `aggregate.py` to
        interpret.

        `issued_at` is the lease's ISO-UTC mint time, because the real proxy
        REQUIRES a `start_date`/`end_date` window on this endpoint (found live
        2026-08-05: absent dates are a 4xx, not "all time"). The window is a
        partition hint, not the selector — `api_key` does the selecting — so it
        is sent deliberately wide: a day before issuance to a day after now,
        date-only, which absorbs clock skew between worker and proxy and every
        midnight boundary an attempt can straddle.

        The `api_key` filter is the key's sha256 hex, not the raw credential:
        the proxy stores spend rows under the hashed token and matches nothing
        for the raw form (probed live, same date). `/key/info` still takes the
        raw key — the hashing is this endpoint's convention alone.
        """
        start_date, end_date = _spend_log_window(issued_at)
        rows: list[dict[str, Any]] = []

        for page in range(1, MAX_SPEND_LOG_PAGES + 1):
            body = await self._call(
                "GET",
                "/spend/logs/v2",
                params={
                    "api_key": hashed_token(key),
                    "start_date": start_date,
                    "end_date": end_date,
                    "page": page,
                    "page_size": SPEND_LOG_PAGE_SIZE,
                },
            )

            data = body.get("data")
            if not isinstance(data, list):
                raise LiteLLMError("/spend/logs/v2 returned no row array")
            rows.extend(row for row in data if isinstance(row, dict))

            total_pages = body.get("total_pages")
            if isinstance(total_pages, int) and not isinstance(total_pages, bool):
                if page >= total_pages:
                    return rows
            elif not data:
                # No page count to trust: an empty page is the end of the log.
                return rows

        raise LiteLLMError(
            f"/spend/logs/v2 did not report a last page within {MAX_SPEND_LOG_PAGES} pages"
        )

    # --- preflight reads (US2 FR-004/005/006) --------------------------------

    async def list_model_ids(self) -> set[str]:
        """Every alias the proxy advertises it can route, whole (`/v1/models`).

        US2 FR-004: `ergane build start` refuses before dispatching when a
        registry alias is not served. The answer is the whole `data` array —
        a caller that stopped at the first page would let an unserved alias
        through, and an epic that starts burns an attempt discovering it.

        Aliases only, never a credential: this is a preflight read under
        FR-009, so no key value can leave through it.
        """
        body = await self._call("GET", "/v1/models")

        data = body.get("data")
        if not isinstance(data, list):
            raise LiteLLMError("/v1/models returned no model array")
        return {
            entry["id"]
            for entry in data
            if isinstance(entry, dict) and isinstance(entry.get("id"), str)
        }

    async def list_key_aliases(self) -> set[str]:
        """Every live virtual key's alias (`/key/list`) — never its token.

        US2 FR-006: the epic's first attempts mint deterministic aliases
        (`<epic>:<node>:1:<persona>`), so a collision with a live key is
        knowable before dispatch. The alias is the key's identity here; the
        token is FR-009's business and stays off this path.

        Distinguishes "the proxy answered and says the list is this" from
        "nothing is listening": the latter surfaces as `LiteLLMError` with
        `status is None`, which FR-005 demands the preflight report as a
        distinct finding rather than as a served-alias verdict.
        """
        # The live proxy's shape (verified 2026-08-07): entries ride a `keys`
        # array with pagination metadata, and they are full objects carrying
        # `key_alias` only under `return_full_object=true` — without it the
        # proxy answers bare token hashes.
        aliases: set[str] = set()
        page = 1
        while True:
            body = await self._call(
                "GET",
                "/key/list",
                params={
                    "return_full_object": "true",
                    "size": KEY_LIST_PAGE_SIZE,
                    "page": page,
                },
            )
            keys = body.get("keys")
            if not isinstance(keys, list):
                raise LiteLLMError("/key/list returned no key array")
            aliases |= {
                entry["key_alias"]
                for entry in keys
                if isinstance(entry, dict)
                and isinstance(entry.get("key_alias"), str)
            }
            total_pages = body.get("total_pages")
            if not isinstance(total_pages, int) or page >= total_pages:
                return aliases
            page += 1

    # --- readiness probes ---------------------------------------------------

    async def model_deployments(self) -> dict[str, tuple[ModelDeployment, ...]]:
        """What each alias is mapped to (`/model/info`).

        The only place the gateway says it: `/v1/models` lists aliases, and a
        completion echoes the alias it was sent. Two shapes are in use, a `data`
        array with one entry per deployment and a mapping keyed by alias; an
        entry in neither is left out.
        """
        body = await self._call("GET", "/model/info")

        data = body.get("data")
        entries: list[tuple[Any, Any]] = (
            [(e.get("model_name"), e) for e in data if isinstance(e, dict)]
            if isinstance(data, list)
            else list(body.items())
        )
        found: dict[str, tuple[ModelDeployment, ...]] = {}
        for alias, entry in entries:
            params = entry.get("litellm_params") if isinstance(entry, dict) else None
            if not isinstance(alias, str) or not isinstance(params, dict):
                continue
            model, api_base = params.get("model"), params.get("api_base")
            deployment = ModelDeployment(
                model=model if isinstance(model, str) and model else None,
                api_base=api_base if isinstance(api_base, str) and api_base else None,
            )
            found[alias] = (*found.get(alias, ()), deployment)
        return found

    async def chat_completion(self, request: Mapping[str, Any]) -> dict[str, Any]:
        """One `/chat/completions` call, answered with the proxy's raw body.

        For the probes that prove an alias answers before anything is dispatched
        on it; no attempt completes through this client. A refusal raises
        `LiteLLMError` with the proxy's own message, like every call here, and a
        timeout keeps httpx's exception as its `__cause__`.
        """
        return await self._call(
            "POST",
            "/chat/completions",
            payload=request,
            timeout=self._completion_timeout,
        )

    # --- plumbing -----------------------------------------------------------

    async def _call(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        payload: Mapping[str, Any] | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """One request. Any failure becomes a credential-free error."""
        try:
            response = await self._client.request(
                method,
                path,
                params=params,
                json=payload,
                timeout=httpx.USE_CLIENT_DEFAULT if timeout is None else timeout,
            )
        except httpx.TimeoutException as exc:
            # httpx's own message is usually empty here.
            waited = self._timeout if timeout is None else timeout
            raise LiteLLMError(f"{method} {path} timed out after {waited:g}s") from exc
        except httpx.HTTPError as exc:
            raise LiteLLMError(
                f"{method} {path} failed: {self._scrub(str(exc))}"
            ) from exc

        if response.status_code >= 400:
            raise LiteLLMError(
                f"{method} {path} -> {response.status_code}: {self._proxy_message(response)}",
                status=response.status_code,
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise LiteLLMError(
                f"{method} {path} returned a non-JSON body", status=response.status_code
            ) from exc

        if not isinstance(body, dict):
            raise LiteLLMError(
                f"{method} {path} returned {type(body).__name__}, expected a JSON object",
                status=response.status_code,
            )
        return body

    def _proxy_message(self, response: httpx.Response) -> str:
        """The proxy's own explanation, scrubbed and bounded."""
        try:
            body: Any = response.json()
        except ValueError:
            body = None

        detail: Any = None
        if isinstance(body, dict):
            error = body.get("error")
            detail = error.get("message") if isinstance(error, dict) else error
            if detail is None:
                detail = body.get("detail")
        if detail is None:
            detail = response.text

        # One line: an HTML error page is mostly line breaks, and the reports
        # this lands in are one line per finding.
        return " ".join(self._scrub(str(detail)).split())[:500]

    def _scrub(self, text: str) -> str:
        """Remove the master key from text that is about to become an error.

        The fake proxy never echoes credentials and a well-behaved LiteLLM does
        not either, but an error path is the one place a credential must not
        reach by accident (SC-004), so the guarantee is enforced here rather
        than assumed of the server.
        """
        return redact_credential(text, self._master_key)
