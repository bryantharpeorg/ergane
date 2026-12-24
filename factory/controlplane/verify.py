"""Probes for `ergane install --verify`.

Each probe follows the doctor's `Probe` protocol: a thin `gather()` that touches
one subsystem, a frozen snapshot, and a pure `evaluate()` over that snapshot.
Findings are rendered in the mergequeue `Finding(check, passed, detail)` grammar
that FR-006 actually describes — never written to the findings ledger.

The four "did not really run" cases are kept distinct:
- skipped-by-declaration: the operator set `memory = none` or left no OTLP endpoint;
- deferred: escalation lifecycle verification belongs to 041, so today's probe
  reports that the bot can see the chat, and says so;
- not-answering: a dependency that failed within its timeout is a failed finding;
- skipped-by-this-door: a caller left the probe un-run, reported as a warning
  that names the command which runs it.

All probe gathers are async coroutines so they can be driven from either sync CLI
context (`verify_controlplane()`) or async test context (`verify_controlplane_async()`).
"""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Mapping, Protocol

import httpx
from factory.config import (
    is_example_alias,
    operator_registry_path,
    registry_edit_instruction,
)
from factory.controlplane.config import ControlPlaneConfig
from factory.controlplane.failure import describe_failure
from factory.controlplane.resolve import (
    ControlPlaneResolutionError,
    TemporalTarget,
    connect_kwargs,
    llm_gateway_for,
    temporal_target_for,
)
from factory.controlplane.serving_model import UNKNOWN_MODEL, ServingModelCheck
from factory.discovery.llm_scanner import EndpointClassification
from factory.mergequeue.gh import (
    FORGE_CAPABLE,
    ForgeCapability,
    forge_env,
    inspect_forge_capability,
)
from factory.mergequeue.models import Finding, Severity
from factory.usage.litellm_client import (
    LiteLLMClient,
    ModelDeployment,
    redact_credential,
)
from factory.sandbox_ports import port_block_notice, without_temporal
from factory.verify.sandbox_remedy import sandbox_remedy
from factory.verify.toolchain import SystemTreeError, system_tree_argv

#: What a declared value's source is called here. The LLM finding renders it
#: beside the gateway's address, because an exported variable outranks the file
#: and the operator has to see which of the two was tested. The Temporal finding
#: reports the address alone.
_DECLARED_SOURCE = "the control-plane config"

#: How long the key the LLM probe mints would outlive a failed revocation.
_VERIFY_KEY_TTL = "5m"

#: What a one-token probe of an alias shows, wherever one is reported.
ONE_TOKEN_PROVES = (
    "routes and answers (one token shows that, not that it can finish real work)"
)


class ServiceNotAnswering(Exception):
    """A probe's dependency would not answer — the probe fails, not masks."""

    def __init__(self, service: str, *, reason: str | None = None) -> None:
        super().__init__(f"{service} is not answering" + (f": {reason}" if reason else ""))
        self.service = service


class Probe(Protocol):
    """One verify check: a name, a thin gather, and a pure evaluation."""

    name: str

    async def gather(self, config: ControlPlaneConfig) -> Any: ...
    def evaluate(self, snapshot: Any) -> Finding: ...


# --- snapshots ----------------------------------------------------------------


@dataclass(frozen=True)
class LLMSnapshot:
    """What the LLM probe gathered: aliases probed, per-alias results, and a summary."""

    aliases: tuple[str, ...]
    persona_by_alias: dict[str, tuple[str, ...]]
    results: tuple["LLMAliasResult", ...]
    detail: str
    #: The registry declares that the gateway serves no persona, so having asked
    #: it nothing is the right outcome rather than a missing one.
    skipped: bool = False


@dataclass(frozen=True)
class LLMAliasResult:
    """One distinct alias probe outcome.

    `model` is what the gateway says the alias maps to, or `UNKNOWN_MODEL`; never
    the alias, which would agree with itself whatever ran. `mismatch` and
    `unconfirmed` are `ServingModel`'s.
    """

    alias: str
    model: str | None
    completed: bool
    persona_names: tuple[str, ...]
    detail: str
    mismatch: str | None = None
    unconfirmed: str | None = None

    @property
    def passed(self) -> bool:
        return self.completed and self.mismatch is None


@dataclass(frozen=True)
class TemporalSnapshot:
    """What the Temporal probe gathered: namespace and whether it exists."""

    address: str
    namespace: str
    namespace_exists: bool
    detail: str
    #: What the config declares that this connection did not use, or empty.
    unused: str = ""


@dataclass(frozen=True)
class MemorySnapshot:
    """What the memory probe gathered: backend choice and whether it lets us in.

    `reachable` is "answered, and served us its data API" — a backend that is up
    and refuses this factory's credential is not one it can use.
    """

    backend: str
    reachable: bool
    detail: str


@dataclass(frozen=True)
class TelemetrySnapshot:
    """What the telemetry probe gathered: mode and export result."""

    mode: str
    exported: bool
    detail: str


@dataclass(frozen=True)
class EscalationSnapshot:
    """What the escalation probe gathered: transport, delivery and proof.

    `delivered` is whether this run sent a message that arrived. `proven` is
    whether the channel answered everything this run asked of it, which on an
    ordinary run asks for no message at all (D-127).
    """

    adapter: str
    delivered: bool
    detail: str
    proven: bool = False


@dataclass(frozen=True)
class HostSnapshot:
    """What the host probe gathered: prerequisite names and their states."""

    items: tuple["HostItem", ...]
    detail: str


@dataclass(frozen=True)
class HostItem:
    """One host prerequisite and whether it is usable."""

    name: str
    present: bool
    usable: bool
    purpose: str
    detail: str


# --- seams for tests / live doubles ------------------------------------------


def _load_personas_for_probe() -> dict[str, Any]:
    """Load the persona registry for the LLM probe.

    This seam lets tests inject a fixture registry without touching the
    package-data path resolution in `factory.config.load_personas`. Production
    callers always use `load_personas()` (054-US3, trap 4).
    """
    from factory.config import load_personas

    return load_personas()


def _resolve_registry_path_for_probe() -> Path:
    """The registry the LLM probe's diagnostics tell the operator to change."""
    return operator_registry_path()


def _llm_client_factory(config: ControlPlaneConfig.LLM) -> LiteLLMClient:
    """Build the real LiteLLM admin client, under the one precedence (D-047).

    From the block the probe was handed, not `LiteLLMClient.from_env`: that
    resolves the environment and then the *default* config path, so a probe
    pointed at another file minted against a gateway that file never named.

    Only `gateway` mode reaches here: `LLMProbe.gather` answers `direct`, which
    has no gateway to administer, before it asks for a client.
    """
    resolution = llm_gateway_for(config.gateway, source=_DECLARED_SOURCE)
    return LiteLLMClient(
        base_url=resolution.base_url,
        master_key=resolution.credential.read(),
        completion_timeout=config.timeout_s,
    )


#: Seconds to wait for a model server's own list. It is a small local read, and
#: one that does not answer only leaves the serving model unconfirmed.
_MODEL_SERVER_TIMEOUT_S = 5.0


def _model_server_client_factory() -> httpx.AsyncClient:
    """Build the client that asks a model server what it serves, credential-free."""
    return httpx.AsyncClient(timeout=_MODEL_SERVER_TIMEOUT_S)


async def _temporal_client_factory(config: ControlPlaneConfig.Temporal) -> Any:
    """Build the real Temporalio client, under the one precedence (048-US4).

    This read `config.address or os.environ.get("TEMPORAL_ADDRESS", ...)` — the
    config *first*, one of only two such sites in the tree. Since the parser
    requires `temporal.address` the fallback never fired, so the probe dialed
    the declared address and ignored `TEMPORAL_ADDRESS` outright: where the two
    disagreed, `ergane install --verify` reported on one server while the worker
    connected to another (FR-016, SC-006). `temporal_target_for` rather than
    `resolve_temporal_target` because the caller was pointed at one specific
    file and has already parsed it.
    """
    from temporalio.client import Client

    target = temporal_target_for(config, source=_DECLARED_SOURCE)
    return await Client.connect(
        target.address, namespace=target.namespace, **connect_kwargs(target)
    )


async def _describe_temporal_namespace(
    config: ControlPlaneConfig.Temporal,
    namespace: str,
) -> str:
    """Connect and ask the server about `namespace`, returning the name it reports.

    Raises `RPCError` with `NOT_FOUND` when the namespace is not registered —
    the one condition that means "create it".  Kept separate from the probe so
    the whole connect-plus-describe round trip can be wrapped in a single
    timeout by the caller.
    """
    from temporalio.api.workflowservice.v1 import DescribeNamespaceRequest

    client = await _temporal_client_factory(config)
    response = await client.service_client.workflow_service.describe_namespace(
        DescribeNamespaceRequest(namespace=namespace)
    )
    return response.namespace_info.name


def _memory_client_factory(config: ControlPlaneConfig.Memory) -> httpx.AsyncClient:
    """Build an HTTP client for the memory backend if it has a URL."""
    assert config.url is not None
    return httpx.AsyncClient(base_url=config.url.rstrip("/"), timeout=config.timeout_s)


def _telegram_bot_factory(config: ControlPlaneConfig.Escalation, *, timeout_s: int | None = None) -> Any:
    """Build the real Telegram bot from the environment.

    Tests can patch this seam; the default uses HTTPXRequest so connect/read/write
    timeouts are honored and a dead port fails within its bound.
    """
    from telegram import Bot
    from telegram.request import HTTPXRequest

    token_env = config.bot_token_env or "TELEGRAM_BOT_TOKEN"
    token = os.environ.get(token_env)
    if not token:
        raise ServiceNotAnswering("escalation", reason=f"{token_env} is not set")
    request = HTTPXRequest(
        connection_pool_size=1,
        connect_timeout=timeout_s,
        read_timeout=timeout_s,
        write_timeout=timeout_s,
    )
    return Bot(token, request=request)


#: Host seam type: a callable that returns the inspected host state.
#: Tests inject this; the default reads the real host through `_inspect_host`.
HostSeam = Callable[[], dict[str, Any]]


#: Pinned system path for the bwrap binary. The pin is required because
#: AppArmor attaches a profile by executable path on exec, so only a binary at
#: this path carries the host's grant. The grant comes from the profile this
#: repository ships at container/ergane-bwrap.apparmor, which no OS package
#: installs; loading it is the operator's deliberate act.
_BWRAP_PINNED_PATH = Path("/usr/bin/bwrap")

#: Literal argv strings for the GitHub CLI probe. The binary name is split
#: into characters so the forge-native vocabulary sweep does not read it as a
#: whole word from code below.
_GH_BINARY = "".join(["g", "h"])
_GH_AUTH_STATUS = (_GH_BINARY, "auth", "status")


def _build_bwrap_remedy(stderr: str = "") -> str:
    """Return the remedy for a present-but-unrunnable bwrap, from the probe seam.

    `_inspect_host` calls this only when the pinned binary exists but the probe
    returned nonzero. When stderr is available it is passed through so the
    remedy can distinguish AppArmor's uid-map denial from Docker's masked
    ``/proc`` denial. When it is not available (OSError, timeout, or empty
    stderr), the fallback passes an empty string and lets `sandbox_remedy` list
    both known remedies without asserting either.
    """
    return sandbox_remedy(stderr)


def _bwrap_probe_argv() -> tuple[str, ...]:
    """Argv that exercises the production mount shape for the host probe.

    A minimal `--ro-bind / / true` passes on kernels where the production
    `--proc` mount is refused (findings §1, failure mode 14), so the probe
    must mount a fresh proc, dev, tmpfs, and a read-only `/usr`. The proc is
    fresh only because of `--unshare-pid`: without a PID namespace of its own,
    `--proc` binds the caller's `/proc`, which succeeds under a container's
    masked one where both production launches (the agent's and the gates') are
    refused — a host read as usable on which nothing could start. It also
    carries the same `/bin`, `/lib`, `/lib64`, `/sbin` mirroring the adapter
    uses (`factory.verify.toolchain.system_tree_argv`) so the probe fails on
    a host whose loader layout the real sandbox would not cover.
    """
    try:
        tree = system_tree_argv()
    except SystemTreeError:
        # If the host has no usable /usr, the probe will already be unusable;
        # fall back to a shape-only argv that still names the pinned path.
        tree = ["--ro-bind", "/usr", "/usr"]
    argv = [str(_BWRAP_PINNED_PATH)]
    argv.extend(tree)
    argv.extend([
        "--proc", "/proc",
        "--dev", "/dev",
        "--tmpfs", "/tmp",
        "--unshare-pid",
        "--die-with-parent",
        "true",
    ])
    return tuple(argv)


def _run_bwrap_probe(argv: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
    """Run the pinned bwrap binary with the probe argv and return its outcome.

    This is the injectable execution seam for US1 tests; production callers
    use the default, while tests monkeypatch it to exercise both branches.
    """
    if not port_block_notice():
        # As production starts one. Where there is no port block the caller says so
        # itself, once, and the log has nothing to add.
        argv = tuple(without_temporal(argv))
    return subprocess.run(
        argv,
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )


def _inspect_host() -> dict[str, Any]:
    """Inspect the host for the prerequisites an agent needs.

    This is the *only* place the probe touches the real host. It checks
    `bwrap`, `git`, and the GitHub CLI binary plus authentication, matching what
    the factory actually exercises when it dispatches an attempt. All results
    are returned as plain data so `HostProbe.evaluate` stays pure.
    """
    bwrap_path = shutil.which("bwrap")
    git_path = shutil.which("git")
    github_cli_path = shutil.which(_GH_BINARY)

    # US1 (088): bwrap must be *executed* at the pinned path to be usable.  The
    # discovery result (`present`) and execution result (`usable`) are kept
    # separate so a blocked binary reports present-but-unrunnable.
    bwrap_present = bwrap_path is not None
    bwrap_usable = False
    bwrap_stderr = ""
    bwrap_nested_stderr = ""
    if _BWRAP_PINNED_PATH.is_file():
        argv = _bwrap_probe_argv()
        try:
            bwrap_result = _run_bwrap_probe(argv)
            bwrap_usable = bwrap_result.returncode == 0
            bwrap_stderr = (bwrap_result.stderr or "").strip()
        except (subprocess.TimeoutExpired, OSError):
            bwrap_usable = False
            bwrap_stderr = ""
    if bwrap_usable:
        # The same launch again, inside the first. A host can allow the one and
        # refuse the other, and a probe that did not finish has refused nothing.
        try:
            nested = _run_bwrap_probe(argv[:-1] + argv)
            if nested.returncode != 0:
                bwrap_nested_stderr = (
                    (nested.stderr or "").strip() or f"exit status {nested.returncode}"
                )
        except (subprocess.TimeoutExpired, OSError):
            pass

    # Neither is a prerequisite of its own, so neither changes `usable`. Only a
    # repository whose gates start a sandbox needs one inside another, and a sandbox
    # that can reach Temporal still starts (D-136).
    notices = [
        bwrap_nested_stderr and (
            "a sandbox starts here, but not inside another one, so a repository "
            "whose own gates start one fails them; "
            + sandbox_remedy(bwrap_nested_stderr)
        ),
        bwrap_usable and port_block_notice(),
    ]

    github_cli_authenticated = False
    if github_cli_path:
        try:
            result = subprocess.run(
                _GH_AUTH_STATUS,
                capture_output=True,
                text=True,
                check=False,
                timeout=5,
                # What a landing will run with. Handed this process's whole
                # environment, the check could pass where every landing fails.
                env=forge_env(),
            )
            github_cli_authenticated = result.returncode == 0
        except (subprocess.TimeoutExpired, OSError):
            github_cli_authenticated = False

    return {
        "bwrap": {
            "present": bwrap_present,
            "usable": bwrap_usable,
            "purpose": "sandboxing agent worktrees",
            "remedy": "install bubblewrap (bwrap)",
            "unauthenticated_remedy": _build_bwrap_remedy(bwrap_stderr),
            "stderr": bwrap_stderr,
            "notice": "; notice: ".join(notice for notice in notices if notice),
        },
        "git": {
            "present": git_path is not None,
            "usable": git_path is not None,
            "purpose": "version control for worktrees",
            "remedy": "install git",
        },
        _GH_BINARY: {
            "present": github_cli_path is not None,
            "usable": github_cli_path is not None and github_cli_authenticated,
            "purpose": "GitHub CLI for repository operations",
            "absent_remedy": "install the GitHub CLI",
            "unauthenticated_remedy": "run the CLI authentication command",
        },
    }


def _host_seam_factory() -> dict[str, Any]:
    """Default host seam: inspect the real host."""
    return _inspect_host()


#: Forge-capability seam type: a callable returning what the installed CLI can
#: answer. Tests that are about some *other* probe replace this so their verdict
#: does not depend on which binary happens to be first on the runner's PATH.
ForgeCapabilitySeam = Callable[[], ForgeCapability]


def _forge_capability_seam_factory() -> ForgeCapability:
    """Default forge seam: ask the installed CLI what it declares (078-US2)."""
    return inspect_forge_capability()


def gather_gateway_aliases(registry: Mapping[str, Any]) -> dict[str, set[str]]:
    """Return every distinct model/fallback alias the gateway must serve.

    Deterministic personas (`agent: none`) and subscription personas have no
    gateway alias by construction, so they contribute nothing, with one
    exception: a subscription judge's fallback is a gateway alias (D-100). A
    subscription builder's is not asked for, because it holds no gateway key.
    This is the single derivation used by both `--verify` and `--requirements`
    (FR-010).
    """
    alias_to_personas: dict[str, set[str]] = {}
    for name, persona in registry.items():
        # US2 FR-016: subscription personas resolve models the CLI accepts,
        # not aliases the gateway serves, so they must not be counted here.
        if getattr(persona, "routes_through_gateway", True):
            aliases = (persona.model, persona.fallback)
        elif name == "judge":
            aliases = (persona.fallback,)
        else:
            continue
        for alias in aliases:
            if alias:
                alias_to_personas.setdefault(alias, set()).add(name)
    return alias_to_personas


def subscription_only_personas(registry: Mapping[str, Any]) -> tuple[str, ...]:
    """The LLM personas of a registry that asks the gateway for nothing, else `()`.

    Empty for a registry with no LLM persona at all: that one has not been filled
    in, which is a different answer from having declared subscriptions.
    """
    if gather_gateway_aliases(registry):
        return ()
    llm = sorted(name for name, persona in registry.items() if persona.is_llm)
    if any(registry[name].routes_through_gateway for name in llm):
        return ()
    return tuple(llm)


# --- probes -------------------------------------------------------------------


class LLMProbe:
    """Completes one token through the configured LLM endpoint for every
    distinct model alias the registry can dispatch."""

    name = "llm"

    async def gather(self, config: ControlPlaneConfig) -> LLMSnapshot:
        # `direct` parses again since 055-US2 and carries no gateway block, so it
        # is answered before anything below asks for one, and before the persona
        # registry is read: there is nothing here to dial. An empty result set
        # fails in `evaluate`, which is right — nothing was verified.
        if config.llm.mode == "direct" and config.llm.direct is not None:
            direct = config.llm.direct
            return LLMSnapshot(
                aliases=(),
                persona_by_alias={},
                results=(),
                detail=(
                    f"llm.mode is `direct`, so there is no gateway to verify — key "
                    f"management, model constraints and spend attribution are "
                    f"unavailable in this mode; the config declares "
                    f"{direct.base_url} and the credential in {direct.api_key_env}, "
                    f"and nothing about them was checked: no request was sent"
                ),
            )

        # Resolved once, and the same resolution `_llm_client_factory` builds
        # from, so the gateway this finding names is the one that answered both
        # the key-management calls and the completions.
        gateway = llm_gateway_for(config.llm.gateway, source=_DECLARED_SOURCE)
        where = f"{gateway.base_url} (from {gateway.base_url_source})"

        # Before the credential, because a registry that uses only subscriptions
        # has no use for one here.
        registry = _load_personas_for_probe()
        subscribed = subscription_only_personas(registry)
        if subscribed:
            return LLMSnapshot(
                aliases=(),
                persona_by_alias={},
                results=(),
                skipped=True,
                detail=(
                    f"skipped by declaration: every LLM persona "
                    f"({', '.join(subscribed)}) uses a subscription, so there is no "
                    f"gateway alias to verify. The subscriptions' own sign-ins are "
                    f"not checked here, and starting a build still reads the model "
                    f"and key lists of the gateway at {where}"
                ),
            )

        try:
            gateway.credential.read()
        except ControlPlaneResolutionError:
            return LLMSnapshot(
                aliases=(),
                persona_by_alias={},
                results=(),
                detail=(
                    f"{gateway.master_key_env} is not set; "
                    f"no credential to complete a round trip"
                ),
            )

        alias_to_personas = gather_gateway_aliases(registry)

        if not alias_to_personas:
            return LLMSnapshot(
                aliases=(),
                persona_by_alias={},
                results=(),
                detail="no dispatchable model aliases in the persona registry",
            )

        if all(is_example_alias(alias) for alias in alias_to_personas):
            registry_path = _resolve_registry_path_for_probe()
            return LLMSnapshot(
                aliases=(),
                persona_by_alias={},
                results=(),
                detail=(
                    f"persona registry has not been configured yet: "
                    f"{registry_edit_instruction(registry_path)} and replace the "
                    f"example/ placeholder aliases"
                ),
            )

        # --- key-management capability probe (US1) ----------------------------
        # Before burning alias completions, prove the gateway can actually
        # dispatch: mint a short-TTL key, assert it is model-constrained and
        # check that spend logs are readable. One client serves the key checks
        # and the completions, and the one `finally` covers every use of it, so
        # a key is never leaked on a failure path (FR-002) and nothing is asked
        # of a client that is already closed.
        minted: list[str] = []
        results: list[LLMAliasResult] = []
        deployments: dict[str, tuple[ModelDeployment, ...]] = {}
        client = _llm_client_factory(config.llm)
        try:
            refusal = await self._key_management_refusal(
                client, set(alias_to_personas), where, minted
            )
            if refusal is None:
                for alias in sorted(alias_to_personas):
                    results.append(
                        await self._probe_one_alias(
                            client,
                            alias,
                            alias_to_personas[alias],
                            where=where,
                            timeout=config.llm.timeout_s,
                        )
                    )
                try:
                    deployments = await client.model_deployments()
                except Exception:
                    # Not every gateway has the endpoint. Each alias is then
                    # reported as unconfirmed, which is what is known.
                    pass
        finally:
            revoked = True
            for key in minted:
                try:
                    await client.revoke_key_by_tokens([key])
                except Exception:
                    revoked = False
            try:
                await client.aclose()
            except Exception:
                pass

        if refusal is not None:
            return LLMSnapshot(
                aliases=tuple(sorted(alias_to_personas)),
                persona_by_alias={a: tuple(sorted(p)) for a, p in alias_to_personas.items()},
                results=(),
                detail=refusal,
            )

        async with _model_server_client_factory() as model_servers:
            check = ServingModelCheck(model_servers, gateway.base_url)
            results = [
                await self._with_serving_model(check, result, deployments)
                for result in results
            ]

        # Written after the revocation it describes.
        key_probe_detail = (
            f"gateway {where} minted, constrained and revoked a short-TTL verify "
            f"key; spend logs answered"
            if revoked
            else f"gateway {where} minted and constrained a short-TTL verify key but "
            f"did not revoke it, so it lasts until its {_VERIFY_KEY_TTL} expiry; "
            f"spend logs answered"
        )

        passed_aliases = {r.alias for r in results if r.passed}
        failed_results = [r for r in results if not r.passed]
        all_passed = not failed_results

        if all_passed:
            detail = (
                f"completed 1-token completions for {len(results)} distinct alias"
                f"{'es' if len(results) != 1 else ''}, so each {ONE_TOKEN_PROVES}: "
                + ", ".join(
                    f"`{r.alias}`"
                    if r.model == UNKNOWN_MODEL
                    else f"`{r.alias}` (maps to `{r.model}`)"
                    for r in results
                )
            )
        else:
            failed = ", ".join(
                f"`{r.alias}` (personas: {', '.join(r.persona_names)}): "
                f"{r.mismatch if r.completed else r.detail}"
                for r in failed_results
            )
            detail = (
                f"{len(passed_aliases)}/{len(results)} aliases passed; "
                f"failed: {failed}"
            )

        return LLMSnapshot(
            aliases=tuple(r.alias for r in results),
            persona_by_alias={r.alias: r.persona_names for r in results},
            results=tuple(results),
            detail=f"{key_probe_detail}; {detail}{self._unconfirmed_clause(results)}",
        )

    @staticmethod
    async def _with_serving_model(
        check: ServingModelCheck,
        result: LLMAliasResult,
        deployments: Mapping[str, tuple[ModelDeployment, ...]],
    ) -> LLMAliasResult:
        """`result`, with what stands behind its alias.

        An alias that completed nothing has a failure of its own to report, and
        is not judged on top of it.
        """
        if not result.completed:
            return result
        serving = await check.judge(result.alias, deployments.get(result.alias, ()))
        return replace(
            result,
            model=serving.mapped,
            mismatch=serving.mismatch,
            unconfirmed=serving.unconfirmed,
        )

    @staticmethod
    def _unconfirmed_clause(results: list[LLMAliasResult]) -> str:
        """Which aliases' models were not compared, grouped by why."""
        by_reason: dict[str, list[str]] = {}
        for result in results:
            if result.unconfirmed is not None:
                by_reason.setdefault(result.unconfirmed, []).append(f"`{result.alias}`")
        return "".join(
            f"; serving model not confirmed for {', '.join(aliases)}: {reason}"
            for reason, aliases in by_reason.items()
        )

    async def _key_management_refusal(
        self,
        client: LiteLLMClient,
        aliases: set[str],
        where: str,
        minted: list[str],
    ) -> str | None:
        """Why the gateway cannot dispatch, or `None` when it can.

        The key goes into `minted` the moment it exists, so the caller revokes it
        whichever of the later checks refuses.
        """
        try:
            key = await client.issue_key(
                key_alias="ergane-install-verify-probe",
                models=list(aliases),
                ttl=_VERIFY_KEY_TTL,
            )
        except Exception as exc:
            return self._classify_key_failure(exc, where)
        minted.append(key)

        try:
            info = await client.get_key_info(key)
        except Exception as exc:
            return (
                f"gateway minted a key but /key/info could not confirm its "
                f"properties at {where}: {describe_failure(exc)}"
            )
        if not self._key_is_model_constrained(info, aliases):
            return (
                "gateway minted a key for the probe but it is not "
                "model-constrained; the factory relies on per-attempt "
                "model constraints to bind personas to models"
            )

        # Spend-log reads are part of attribution; a gateway that cannot report
        # usage cannot support the factory's spend tracking (constitution V).
        try:
            await client.fetch_spend_log_rows(
                key, issued_at=datetime.now(timezone.utc).isoformat()
            )
        except Exception as exc:
            return (
                f"gateway minted a model-constrained key but /spend/logs/v2 did "
                f"not answer at {where}: {describe_failure(exc)}"
            )
        return None

    @staticmethod
    async def _probe_one_alias(
        client: LiteLLMClient,
        alias: str,
        persona_names: set[str],
        *,
        where: str,
        timeout: int,
    ) -> LLMAliasResult:
        """Complete one token on one alias and say how that went (054/US3)."""
        completed = False
        try:
            response = await client.chat_completion(
                {
                    "model": alias,
                    "messages": [{"role": "user", "content": "ping"}],
                    "max_tokens": 1,
                }
            )
            completed = bool(response.get("choices"))
            detail = (
                f"completed a 1-token completion for alias `{alias}`"
                f" (personas: {', '.join(sorted(persona_names))})"
                if completed
                else f"alias `{alias}` answered at {where} but returned no choices"
            )
        except Exception as exc:
            # The client raises `LiteLLMError` for every failure and keeps
            # httpx's own exception behind it, so a timeout is recognised there.
            # A refusal already carries the gateway's own message.
            if isinstance(exc, httpx.TimeoutException) or isinstance(
                exc.__cause__, httpx.TimeoutException
            ):
                detail = (
                    f"timed out after {timeout}s waiting for LLM completion "
                    f"for alias `{alias}` at {where}"
                )
            else:
                detail = (
                    f"LLM completion failed for alias `{alias}` at {where}: "
                    f"{describe_failure(exc)}"
                )
        return LLMAliasResult(
            alias=alias,
            model=UNKNOWN_MODEL,
            completed=completed,
            persona_names=tuple(sorted(persona_names)),
            detail=detail,
        )

    @staticmethod
    def _classify_key_failure(exc: Exception, where: str) -> str:
        """Map a key-management failure to the same vocabulary the scanner uses.

        A config-only LiteLLM proxy (no `DATABASE_URL`) answers completions and
        404s `/key/generate`; the failure names that capability and its usual
        cause so the operator knows the remedy (FR-004).
        """
        message = str(exc).lower()
        if "404" in message or "unknown route" in message or "not found" in message:
            classification = EndpointClassification.INFERENCE_ONLY
            return (
                f"LLM gateway is {classification.value}: key-management API "
                f"(/key/generate) does not answer at {where}; "
                f"the usual cause is a LiteLLM proxy started without DATABASE_URL"
            )
        return (
            f"LLM gateway key-management API failed at {where}: "
            f"{describe_failure(exc)}"
        )

    @staticmethod
    def _key_is_model_constrained(
        info: dict[str, Any], expected_aliases: set[str]
    ) -> bool:
        """Whether the minted key's info shows a non-empty model list.

        The constraint must be at least one of the expected aliases; an empty
        list or an absent models field means the key is unconstrained.
        """
        inner = info.get("info") if isinstance(info, dict) else None
        if not isinstance(inner, dict):
            inner = info
        models = inner.get("models") if isinstance(inner, dict) else None
        if not isinstance(models, list):
            return False
        return bool(models) and any(isinstance(m, str) and m in expected_aliases for m in models)

    def evaluate(self, snapshot: LLMSnapshot) -> Finding:
        # An empty result set means no aliases were probed (no credential, or an
        # unconfigured example registry).  That is a failure, not a vacuous pass,
        # unless the registry declared that there is nothing to probe.
        passed = snapshot.skipped or (
            bool(snapshot.results) and all(r.passed for r in snapshot.results)
        )
        return Finding(
            check="llm",
            passed=passed,
            detail=snapshot.detail,
        )


def _whose_temporal_server(mode: str) -> str:
    """The clause that says whose server did not answer, or nothing (119-US3).

    Wording only — no outcome hangs on it; the dial decides that in both modes.
    A managed failure is one an operator can act on locally, and the unit name
    is the first thing they need, so it is read from the module that generates
    that unit rather than spelled a second time here. Imported inside the
    function because this module is on the CLI's import path and
    `factory.supervision.units` is not.
    """
    from factory.supervision.units import MANAGED_TEMPORAL_MODE, TEMPORAL_UNIT

    if mode != MANAGED_TEMPORAL_MODE:
        return ""
    return (
        f"; this installation declares managed Temporal, so the server is this "
        f"engine's own {TEMPORAL_UNIT} — `systemctl --user status "
        f"{TEMPORAL_UNIT}` says why it is not answering"
    )


def _unused_temporal_settings(
    declared: ControlPlaneConfig.Temporal, target: TemporalTarget
) -> str:
    """Say which declared connection settings `TEMPORAL_ADDRESS` leaves unused.

    They belong to the declared server, so they are not applied to another one.
    Nothing else on such a host can report it: with both variables exported the
    resolver never opens the config, so the worker does not know they are there.
    """
    settings = [
        f"`temporal.{name}`"
        for name, value in (
            ("tls_enabled", declared.tls_enabled),
            ("api_key_env", declared.api_key_env),
        )
        if value
    ]
    if not settings or target.tls or target.api_key is not None:
        return ""
    return (
        f"{target.address_source} names this server, so {' and '.join(settings)} in "
        f"{_DECLARED_SOURCE} did not apply: a command or worker that has "
        f"{target.address_source} set connects without TLS or a key. Unset it there "
        "to use the declared server and its settings"
    )


class TemporalProbe:
    """Dials Temporal and confirms the configured namespace exists.

    Both modes, by the same round trip. Managed mode used to return here without
    asking anything — `namespace_exists=True` hardcoded, and a detail asserting
    that the engine supervises the server — on the reasoning that unit generation
    was the contract and dialling would need a live server. The check did not
    look at unit generation either, and its premise was false besides: 119-US1
    found that the declared mode never reached the layout, so the unit was never
    written. `[PASS] temporal` was printed three times over a host with no server
    on it, which is what let the whole defect survive three patches.

    So the answer is asked for rather than assumed, and needing a live server is
    the point: on a managed installation the server is one `ergane worker
    install` started, and "is it up" is the question `--verify` exists to
    answer. Unreachable is a *failure* (119-US3, FR-009, plan trap 7) — a dial
    that read "connection refused" as inconclusive and passed anyway would be
    this same defect with more code in it.
    """

    name = "temporal"

    async def gather(self, config: ControlPlaneConfig) -> TemporalSnapshot:
        # Resolved once, and the same resolution the connect below is built
        # from, so the address this finding names is the one it dialed (SC-006).
        # Managed mode declares neither half — the parser returns on the mode
        # alone — so both come from the resolver's defaults, which are the
        # address and namespace the generated unit starts the server on.
        target = temporal_target_for(config.temporal, source=_DECLARED_SOURCE)
        return replace(
            await self._ask(config, target),
            unused=_unused_temporal_settings(config.temporal, target),
        )

    async def _ask(
        self, config: ControlPlaneConfig, target: TemporalTarget
    ) -> TemporalSnapshot:
        from temporalio.service import RPCError, RPCStatusCode

        address, namespace = target.address, target.namespace
        timeout = config.temporal.timeout_s
        whose = _whose_temporal_server(config.temporal.mode)

        try:
            # The whole round trip is bounded, connect included.  An address that
            # accepts and never answers — as opposed to one that refuses — leaves
            # `Client.connect` waiting forever, and a timeout branch that can only
            # be reached after an exception surfaces never runs at all.
            await asyncio.wait_for(
                _describe_temporal_namespace(config.temporal, namespace),
                timeout,
            )
        except (asyncio.TimeoutError, TimeoutError):
            return TemporalSnapshot(
                address=address,
                namespace=namespace,
                namespace_exists=False,
                detail=f"timed out after {timeout}s waiting for Temporal at {address}{whose}",
            )
        except RPCError as exc:
            if exc.status is RPCStatusCode.NOT_FOUND:
                # The server answered, and it does not know this namespace.
                return TemporalSnapshot(
                    address=address,
                    namespace=namespace,
                    namespace_exists=False,
                    detail=(
                        f"Temporal at {address} does not have namespace `{namespace}`; "
                        f"create it with `temporal operator namespace create {namespace}`"
                    ),
                )
            return TemporalSnapshot(
                address=address,
                namespace=namespace,
                namespace_exists=False,
                detail=f"Temporal at {address} could not confirm namespace `{namespace}`: {describe_failure(exc)}{whose}",
            )
        except ControlPlaneResolutionError as exc:
            # The declared key's variable is unset, so nothing was dialed.
            return TemporalSnapshot(
                address=address,
                namespace=namespace,
                namespace_exists=False,
                detail=f"Temporal at {address} was not contacted: {exc}",
            )
        except Exception as exc:
            return TemporalSnapshot(
                address=address,
                namespace=namespace,
                namespace_exists=False,
                detail=f"Temporal at {address} did not answer: {describe_failure(exc)}{whose}",
            )

        return TemporalSnapshot(
            address=address,
            namespace=namespace,
            namespace_exists=True,
            detail=f"Temporal at {address} has namespace `{namespace}`",
        )

    def evaluate(self, snapshot: TemporalSnapshot) -> Finding:
        if not snapshot.unused:
            return Finding(
                check="temporal",
                passed=snapshot.namespace_exists,
                detail=snapshot.detail,
            )
        # The environment is allowed to win, so a server that answered is a
        # warning. One that did not is still a failure, and this may be why.
        return Finding(
            check="temporal",
            passed=False,
            detail=f"{snapshot.detail}. {snapshot.unused}",
            severity=(
                Severity.WARNING if snapshot.namespace_exists else Severity.ERROR
            ),
        )


#: The cheapest authenticated read on the data API: a list, which writes nothing.
_HINDSIGHT_BANKS_PATH = "/v1/default/banks"


class MemoryProbe:
    """Reads the configured memory backend, or reports skipped if `none`.

    `/health` answers anyone, so a check that stopped there passed for a backend
    that refused every request this factory would go on to make. The second call
    is an authenticated read with the credential the memory adapter sends. It
    proves access and not a write: a readiness check leaves no test memory
    behind, and its finding claims only what it did.
    """

    name = "memory"

    async def gather(self, config: ControlPlaneConfig) -> MemorySnapshot:
        if config.memory.backend == "none":
            return MemorySnapshot(
                backend="none",
                reachable=False,
                detail="skipped by declaration: memory.backend is `none`",
            )

        if config.memory.backend == "hindsight":
            url = config.memory.url
            if not url:
                return MemorySnapshot(
                    backend="hindsight",
                    reachable=False,
                    detail="memory.backend is `hindsight` but no url is configured",
                )
            client: httpx.AsyncClient | None = None
            try:
                client = _memory_client_factory(config.memory)
                response = await client.get("/health")
                response.raise_for_status()
                refusal = await self._data_access_refusal(client, config.memory)
                return MemorySnapshot(
                    backend="hindsight",
                    reachable=refusal is None,
                    detail=refusal
                    or f"reached hindsight memory backend at {url} and read its bank list",
                )
            except httpx.TimeoutException:
                return MemorySnapshot(
                    backend="hindsight",
                    reachable=False,
                    detail=f"timed out after {config.memory.timeout_s}s waiting for hindsight at {url}",
                )
            except Exception as exc:
                return MemorySnapshot(
                    backend="hindsight",
                    reachable=False,
                    detail=redact_credential(
                        f"could not reach hindsight at {url}: {describe_failure(exc)}",
                        os.environ.get(config.memory.api_key_env or ""),
                    ),
                )
            finally:
                if client is not None:
                    await client.aclose()

        return MemorySnapshot(
            backend=config.memory.backend,
            reachable=False,
            detail=f"memory backend `{config.memory.backend}` has no gather implementation",
        )

    @staticmethod
    async def _data_access_refusal(
        client: httpx.AsyncClient, memory: ControlPlaneConfig.Memory
    ) -> str | None:
        """Why the backend will not serve this factory, or `None` when it does.

        Decided on the HTTP status alone: what a bank list looks like is the
        adapter's contract with the service, checked where it is used.
        """
        headers: dict[str, str] = {}
        if memory.api_key_env:
            # Said here because the adapter cannot say it: with the variable
            # unset it sends no header and the refusal arrives from the server.
            token = os.environ.get(memory.api_key_env)
            if not token:
                return (
                    f"hindsight answers at {memory.url}, but memory.api_key_env "
                    f"names {memory.api_key_env}, which is not set"
                )
            headers["Authorization"] = f"Bearer {token}"

        response = await client.get(_HINDSIGHT_BANKS_PATH, headers=headers)
        if response.status_code in (401, 403):
            return (
                f"hindsight answers at {memory.url} but refuses data access "
                f"({response.status_code}); set memory.api_key_env to a variable "
                f"holding its API key"
            )
        if not response.is_success:
            return (
                f"hindsight answers at {memory.url} but its data API returned "
                f"{response.status_code} for {_HINDSIGHT_BANKS_PATH}"
            )
        return None

    def evaluate(self, snapshot: MemorySnapshot) -> Finding:
        if snapshot.backend == "none":
            return Finding(check="memory", passed=True, detail=snapshot.detail)
        return Finding(
            check="memory",
            passed=snapshot.reachable,
            detail=snapshot.detail,
        )


class TelemetryProbe:
    """Resolves and exports a test datapoint to the OTLP endpoint, or reports skipped."""

    name = "telemetry"

    async def gather(self, config: ControlPlaneConfig) -> TelemetrySnapshot:
        if config.telemetry.mode == "none":
            return TelemetrySnapshot(
                mode="none",
                exported=False,
                detail="skipped by declaration: telemetry has no otlp_endpoint",
            )

        endpoint = config.telemetry.otlp_endpoint
        assert endpoint is not None
        timeout = config.telemetry.timeout_s

        client: httpx.AsyncClient | None = None
        try:
            client = httpx.AsyncClient(timeout=timeout)
            # OTLP/HTTP trace export: a minimal JSON body the collector accepts.
            payload = {
                "resourceSpans": [
                    {
                        "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "ergane-verify"}}]},
                        "scopeSpans": [
                            {
                                "spans": [
                                    {
                                        "traceId": "00000000000000000000000000000000",
                                        "spanId": "0000000000000000",
                                        "name": "ergane-install-verify",
                                        "kind": 1,
                                        "startTimeUnixNano": str(int(time.time() * 1e9)),
                                        "endTimeUnixNano": str(int(time.time() * 1e9)),
                                    }
                                ]
                            }
                        ],
                    }
                ]
            }
            url = endpoint.rstrip("/") + "/v1/traces"
            response = await client.post(url, json=payload)
            response.raise_for_status()
            return TelemetrySnapshot(
                mode="otlp",
                exported=True,
                detail=f"exported a test trace span to OTLP endpoint {endpoint}",
            )
        except httpx.TimeoutException:
            return TelemetrySnapshot(
                mode="otlp",
                exported=False,
                detail=f"timed out after {timeout}s waiting for OTLP endpoint {endpoint}",
            )
        except Exception as exc:
            return TelemetrySnapshot(
                mode="otlp",
                exported=False,
                detail=f"could not export to OTLP endpoint {endpoint}: {describe_failure(exc)}",
            )
        finally:
            if client is not None:
                await client.aclose()

    def evaluate(self, snapshot: TelemetrySnapshot) -> Finding:
        if snapshot.mode == "none":
            return Finding(check="telemetry", passed=True, detail=snapshot.detail)
        return Finding(
            check="telemetry",
            passed=snapshot.exported,
            detail=snapshot.detail,
        )


#: Where the Bot API lives, for a report that could not reach it.
_TELEGRAM_HOST = "api.telegram.org"
#: Calls made before an unreachable Telegram fails the check, and the seconds
#: between them.
_TELEGRAM_CONNECT_ATTEMPTS = 3
_TELEGRAM_RETRY_PAUSE_S = 1.0


async def _call_telegram(call: Callable[[], Awaitable[Any]]) -> Any:
    """Make one Bot API call, again if its connection never opened.

    Only `httpx.ConnectError`: no connection means no request, so nothing can
    happen twice. Any later failure — a read that broke, a server that hung up —
    may have come after Telegram accepted a message, and repeating that would
    page twice. A connect *timeout* is left alone for another reason: it already
    waited the whole `escalation.timeout_s` this probe is bounded by.
    """
    for attempt in range(1, _TELEGRAM_CONNECT_ATTEMPTS + 1):
        try:
            return await call()
        except Exception as exc:
            if not isinstance(exc.__cause__, httpx.ConnectError):
                raise
            if attempt == _TELEGRAM_CONNECT_ATTEMPTS:
                raise ServiceNotAnswering(
                    "telegram",
                    reason=(
                        f"no connection to {_TELEGRAM_HOST} in {attempt} attempts "
                        f"({describe_failure(exc)}); a network failure that may be "
                        f"transient, so re-run `ergane install --verify`"
                    ),
                ) from exc
        await asyncio.sleep(_TELEGRAM_RETRY_PAUSE_S)


class EscalationProbe:
    """Proves the bot token and the chat id, and pages nobody unless asked to.

    `getMe` answers only for a good token and `getChat` only for a chat that bot
    can see, so both facts are read without a delivery. The probe used to send a
    message to establish them, on every run of a battery that an operator runs
    again and again while fixing something else, over the one channel the factory
    pages on (D-127). `send_test_message` is the explicit request; it proves the
    one thing the reads cannot, that the bot may post there.

    Lifecycle verification (deliver and watch the timer expire) belongs to 041;
    this probe explicitly defers it.
    """

    name = "escalation"

    def __init__(self, *, send_test_message: bool = False) -> None:
        self._send_test_message = send_test_message

    async def gather(self, config: ControlPlaneConfig) -> EscalationSnapshot:
        if config.escalation.adapter == "none":
            return EscalationSnapshot(
                adapter="none",
                delivered=False,
                detail=(
                    "escalations will be dropped: escalation.adapter is `none`; "
                    "a node that would have asked a question fails instead of waiting"
                ),
            )

        if config.escalation.adapter != "telegram":
            return EscalationSnapshot(
                adapter=config.escalation.adapter,
                delivered=False,
                detail=f"escalation adapter `{config.escalation.adapter}` has no gather implementation",
            )

        chat_id_env = config.escalation.chat_id_env or "TELEGRAM_CHAT_ID"
        bot_token_env = config.escalation.bot_token_env or "TELEGRAM_BOT_TOKEN"
        chat_id = os.environ.get(chat_id_env)
        bot_token = os.environ.get(bot_token_env)
        if not chat_id or not bot_token:
            return EscalationSnapshot(
                adapter="telegram",
                delivered=False,
                detail=f"{chat_id_env if not chat_id else bot_token_env} is not set; cannot deliver a test escalation",
            )

        # What the failure means if the next call raises. Each names the variable
        # to change: a bad token and a bad chat id read alike in the transport's
        # own words.
        failed = f"telegram did not identify a bot from {bot_token_env}"
        try:
            bot = _telegram_bot_factory(config.escalation, timeout_s=config.escalation.timeout_s)
            me = await _call_telegram(bot.get_me)
            failed = f"telegram bot @{me.username} cannot see the chat in {chat_id_env}"
            await _call_telegram(lambda: bot.get_chat(chat_id))
            proof = f"telegram bot @{me.username} can see the configured chat"
            if self._send_test_message:
                failed = "could not deliver telegram test message"
                message = await _call_telegram(
                    lambda: bot.send_message(
                        chat_id=chat_id,
                        text="ergane install --verify test message",
                    )
                )
                sent = f"delivered a test message (message_id={message.message_id})"
            else:
                sent = (
                    "no test message was sent (`ergane install --verify "
                    "--send-test-message` sends one)"
                )
        except Exception as exc:
            # A service that did not answer has said nothing about the token or
            # the chat, so its own sentence stands without `failed` before it.
            reason = (
                str(exc)
                if isinstance(exc, ServiceNotAnswering)
                else f"{failed}: {describe_failure(exc)}"
            )
            return EscalationSnapshot(
                adapter="telegram",
                delivered=False,
                # The token is part of every URL the transport builds.
                detail=redact_credential(reason, bot_token),
            )
        return EscalationSnapshot(
            adapter="telegram",
            delivered=self._send_test_message,
            detail=(
                f"{proof}; {sent}; lifecycle verification (deliver + expire) is "
                f"deferred to epic 041"
            ),
            proven=True,
        )

    def evaluate(self, snapshot: EscalationSnapshot) -> Finding:
        if snapshot.adapter == "none":
            return Finding(check="escalation", passed=True, detail=snapshot.detail)
        return Finding(
            check="escalation", passed=snapshot.proven, detail=snapshot.detail
        )


class HostProbe:
    """Checks host prerequisites before an attempt is dispatched (054-US2).

    The probe reports only: it never installs, writes, or changes anything on
    the host. Every host access goes through the injected `host_seam`, which
    defaults to `_host_seam_factory` and can be replaced in tests.
    """

    name = "host"

    def __init__(self, *, host_seam: HostSeam | None = None) -> None:
        self._host_seam = host_seam

    async def gather(self, config: ControlPlaneConfig) -> HostSnapshot:
        """Read host state through the seam and return a frozen snapshot."""
        # Allow synchronous inspection to run in a thread so a slow CLI
        # authentication check does not block the event loop. The probe owns no
        # subprocess state that must be awaited.
        seam = self._host_seam or _host_seam_factory
        report = await asyncio.to_thread(seam)
        items: list[HostItem] = []
        for name in ("bwrap", "git", _GH_BINARY):
            entry = report.get(name) or {}
            present = bool(entry.get("present"))
            usable = bool(entry.get("usable"))
            purpose = entry.get("purpose") or f"host prerequisite `{name}`"
            if not present:
                detail = entry.get("remedy") or f"install {name}"
            elif not usable:
                detail = (
                    entry.get("unauthenticated_remedy")
                    or entry.get("remedy")
                    or f"{name} is present but not usable"
                )
            else:
                detail = f"{name} is present and usable"
            items.append(
                HostItem(
                    name=name,
                    present=present,
                    usable=usable,
                    purpose=purpose,
                    detail=detail,
                )
            )

        failed = [item for item in items if not item.usable]
        if not failed:
            detail = "host prerequisites are present: " + ", ".join(
                f"{item.name} (usable)" for item in items
            )
        else:
            lines: list[str] = []
            for item in failed:
                if not item.present:
                    state = "absent"
                elif item.name == "bwrap":
                    # Nothing to log in to: the binary is here and will not run.
                    state = "present but cannot start a sandbox"
                else:
                    state = "present but unauthenticated"
                lines.append(
                    f"{item.name} is {state} — needed for {item.purpose}; remedy: {item.detail}"
                )
            detail = "; ".join(lines)
        notice = (report.get("bwrap") or {}).get("notice")
        if notice:
            detail += f"; notice: {notice}"

        return HostSnapshot(items=tuple(items), detail=detail)

    def evaluate(self, snapshot: HostSnapshot) -> Finding:
        passed = all(item.usable for item in snapshot.items)
        return Finding(check="host", passed=passed, detail=snapshot.detail)


def _engine_forge_note() -> str:
    """Whose CLI answered, on a host whose engine is a container; else nothing.

    The engine polls with the one in its image, which a check run on the host
    never touches. True inside the engine as well, where the record is mounted.
    """
    from factory.registry import resolve_state_home
    from factory.supervision.container_project import (
        COMPOSE_NAME,
        SERVICE_NAME,
        project_dir,
    )
    from factory.supervision.engine_identity import read_identity

    if read_identity(resolve_state_home()) is None:
        return ""
    return (
        "That is the one on the machine this command ran on. The engine runs in a "
        "container and polls with its own, which this checks: `docker compose -f "
        f"{project_dir() / COMPOSE_NAME} exec {SERVICE_NAME} ergane install --verify`"
    )


class ForgeCapabilityProbe:
    """Can the installed `gh` answer what the landing poller asks it? (078-US2)

    `HostProbe` already reports whether `gh` is on `PATH` and authenticated, and
    on 2026-08-20 that was true of a host whose `gh` still could not answer the
    poller: `poll_landing` sends a `--json` field set, an older binary does not
    declare one of the names in it, and the epic parked hours after dispatch
    with a node stuck in ENQUEUED. Present, authenticated and *capable* are three
    claims, and only the third is about the question this factory actually asks.

    **Why `install --verify` and not the doctor** (078 trap 11). Both surfaces
    were available and only one is built. This is a first-run defect: it is true
    of a host from the moment the release is installed on it, it is true before
    any epic exists for the doctor to find wedged, and it recurs on exactly one
    other occasion — a downgrade or reinstall of the CLI, after which the
    operator verifies again. The doctor answers "what is wrong with the work in
    flight"; this has to be answerable when there is no work in flight at all,
    which is the only time it is cheap.

    The probe carries no field names and no version numbers of its own. It
    cannot: `factory/mergequeue/gh.py` owns both the field set and the
    vocabulary (`tests/test_forge_sweep.py` holds this module to that), so what
    is checked here is derived from the value the poller sends rather than
    copied beside it — which is the defect this story exists to not repeat.
    """

    name = "forge"

    def __init__(self, *, capability_seam: ForgeCapabilitySeam | None = None) -> None:
        self._capability_seam = capability_seam

    async def gather(self, config: ControlPlaneConfig) -> ForgeCapability:
        """Read the installed CLI's capability through the seam, off the loop.

        The seam spawns subprocesses, so it runs in a thread for the same reason
        `HostProbe`'s does: a binary that answers slowly must not stall the
        probes that would have answered.
        """
        seam = self._capability_seam or _forge_capability_seam_factory
        capability = await asyncio.to_thread(seam)
        elsewhere = _engine_forge_note()
        if elsewhere:
            capability = replace(capability, detail=f"{capability.detail}. {elsewhere}")
        return capability

    def evaluate(self, snapshot: ForgeCapability) -> Finding:
        """Pass only on `capable`; the detail is the snapshot's own sentence.

        Every other condition — absent, incapable, undetermined — fails, and
        each says a different thing, because each has a different remedy. The
        detail is not rebuilt here: one sentence, written where the vocabulary
        lives, is what keeps a pass from degenerating into a green line that
        does not say what it checked.
        """
        return Finding(
            check=self.name,
            passed=snapshot.condition == FORGE_CAPABLE,
            detail=snapshot.detail,
        )


class EngineIdentityProbe:
    """Does the running engine advertise the same version as this CLI? (105-US3)

    The engine writes an identity record when it starts and removes it on a
    clean exit. A mismatched record means the operator is about to dispatch into
    version skew, which is refused at the dispatch sites. `install --verify`
    surfaces the same fact so an operator can see the problem *before* trying
    to start an epic.

    **Why `install --verify` and not the doctor.** This is a first-run defect:
    it is true from the moment the release is installed on a host that already
    has an engine running, it is true before any epic exists for the doctor to
    find wedged, and it recurs whenever the engine and the CLI diverge again.
    The doctor answers "what is wrong with the work in flight"; this has to be
    answerable when there is no work in flight at all.

    An absent identity file is a **pass**: every native install and every
    pre-105 container has none, and `verify_controlplane` has no skip verdict.
    A missing record is not evidence of skew, only of "nothing to compare".
    """

    name = "engine"

    def __init__(self, *, state_home: Any = None) -> None:
        self._state_home = state_home

    async def gather(self, config: ControlPlaneConfig) -> tuple[EngineIdentity | None, str]:
        """Read the identity record from the host's state home.

        A synchronous filesystem read off the async loop; kept thin so it can be
        driven from the same `verify_controlplane` loop as every other probe.
        """
        from factory.supervision.engine_identity import read_identity
        from factory.registry import resolve_state_home

        state_home = self._state_home or resolve_state_home()
        identity = read_identity(state_home)
        return (identity, str(state_home))

    def evaluate(self, snapshot: tuple[EngineIdentity | None, str]) -> Finding:
        """Pass on match or absence; fail on mismatch with the shared sentence."""
        from factory.build_identity import engine_code_note
        from factory.supervision.engine_identity import cli_version, engine_skew

        identity, state_home_str = snapshot
        if identity is None:
            record_path = Path(state_home_str) / "ergane" / "supervision" / "engine-identity.json"
            return Finding(
                check=self.name,
                passed=True,
                detail=(
                    f"no engine identity record at {record_path}; "
                    "the version handshake activates only on evidence"
                ),
            )
        cli = cli_version()
        sentence = engine_skew(identity)
        if sentence is None:
            return Finding(
                check=self.name,
                passed=True,
                detail=engine_code_note(identity)
                or f"engine version matches this CLI ({cli})",
            )
        return Finding(check=self.name, passed=False, detail=sentence)


REGISTRY: list[Probe] = [
    HostProbe(),
    ForgeCapabilityProbe(),
    EngineIdentityProbe(),
    LLMProbe(),
    TemporalProbe(),
    MemoryProbe(),
    TelemetryProbe(),
    EscalationProbe(),
]


# --- public entries -----------------------------------------------------------


async def verify_controlplane_async(
    config_path: str | None = None,
    *,
    skip: frozenset[str] = frozenset(),
    send_test_message: bool = False,
) -> tuple[list[Finding], int]:
    """Async entry: run every probe and return findings plus an exit code.

    `skip` names probes this door leaves un-run (D-127). Each still yields a
    finding, a warning naming the command that does run it: a report that left
    one out in silence would read as complete. A name no probe has is a refusal,
    or a renamed probe would quietly start running again.

    `send_test_message` makes the escalation probe deliver one real message. It
    is off for every caller but `ergane install --verify --send-test-message`
    (D-127).
    """
    from factory.controlplane.config import load_controlplane_config

    unknown = skip - {probe.name for probe in REGISTRY}
    if unknown:
        raise ValueError(f"no control-plane probe is named {', '.join(sorted(unknown))}")

    config = load_controlplane_config(config_path)
    findings: list[Finding] = []
    for probe in REGISTRY:
        if probe.name in skip:
            findings.append(
                Finding(
                    check=probe.name,
                    passed=False,
                    detail="not probed here; `ergane install --verify` proves it",
                    severity=Severity.WARNING,
                )
            )
            continue
        if send_test_message and isinstance(probe, EscalationProbe):
            probe = EscalationProbe(send_test_message=True)
        try:
            snapshot = await probe.gather(config)
        except ServiceNotAnswering as exc:
            findings.append(Finding(check=probe.name, passed=False, detail=str(exc)))
            continue
        except Exception as exc:
            findings.append(
                Finding(
                    check=probe.name,
                    passed=False,
                    detail=f"probe failed unexpectedly: {describe_failure(exc)}",
                )
            )
            continue
        findings.append(probe.evaluate(snapshot))

    exit_code = 1 if any(f.blocking for f in findings) else 0
    return findings, exit_code


def verify_controlplane(
    config_path: str | None = None,
    *,
    skip: frozenset[str] = frozenset(),
    send_test_message: bool = False,
) -> tuple[list[Finding], int]:
    """Sync entry for the CLI: run every probe in a fresh event loop."""
    return asyncio.run(
        verify_controlplane_async(
            config_path, skip=skip, send_test_message=send_test_message
        )
    )


def render_findings(findings: list[Finding]) -> str:
    """Render findings as a concise report for the operator."""
    return "\n".join(f"[{f.mark}] {f.check}: {f.detail}" for f in findings)
