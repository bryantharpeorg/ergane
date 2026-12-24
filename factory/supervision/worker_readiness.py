"""Builder readiness requirements and actual worker observations."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import time
import yaml
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from factory.supervision.antigravity import (
    MINIMUM_AGY_VERSION,
    read_agy_version,
    read_antigravity_limits,
)
from factory.supervision.readiness_checks import (
    local_executable_identity,
)
from factory.supervision.readiness_receipt import (
    CHECK_STATUSES,
    CheckRecord,
    ExecutionIdentity,
    HostIdentity,
    PolicyProvenance,
    Receipt,
    ReceiptValue,
    ReceiptValidationError,
    RunnerIdentity,
    TargetIdentity,
    normalized_receipt,
    serialize_receipt,
    unavailable,
)
from factory.supervision.units import undeclared_codex_owner
from factory.verify.diffbounds import DIFF_REFUSAL_THRESHOLD
from factory.config import (
    ANTIGRAVITY_AGENT,
    ANTIGRAVITY_BUS_PROXY,
    ANTIGRAVITY_EXECUTABLE,
    CLAUDE_CODE_EXECUTABLE,
    DETERMINISTIC_AGENT,
    load_personas,
    with_target_personas,
)
from factory.verify.factory_yaml import (
    FactoryConfigError,
    load_factory_config,
    resolve_manifest_path,
)
from factory.verify.ladder import DEBUGGER_PERSONA
from factory.workgraph.models import WorkGraph


BUILDER_REQUIREMENTS_VERSION = 1
BOOT_PROVIDER_VERSION = 1
MANIFEST_FINGERPRINT = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

#: The executables each runner's adapter starts, found on the worker's `PATH`. A
#: runner's name is not always the name of its binary: `claude-code` runs
#: `claude`. A runner missing from this table requires its own name, so a new
#: adapter is never waved through unchecked.
RUNNER_EXECUTABLES: Mapping[str, tuple[str, ...]] = {
    "claude-code": (CLAUDE_CODE_EXECUTABLE,),
    "codex": ("codex",),
    ANTIGRAVITY_AGENT: (ANTIGRAVITY_EXECUTABLE, ANTIGRAVITY_BUS_PROXY),
    DETERMINISTIC_AGENT: (),
}


@dataclass(frozen=True)
class WorkerBootIdentity:
    """The once-per-worker-process facts a readiness check must observe."""

    observed_host_id: str
    boot_identity: str | None
    deployment_identity: str | None


@dataclass(frozen=True)
class ObservedBuilderHost:
    """Freshly-read host facts, not a cached permission."""

    config_fingerprint: str
    executable_identities: Mapping[str, str]
    #: What `_launch_fingerprint` makes of the manifest as it stands now; empty
    #: when this worker cannot read it, which no frozen value ever is.
    launch_fingerprint: str = ""


worker_boot_provider: Callable[[], WorkerBootIdentity] | None = None
builder_owner_provider: Callable[[], tuple[str, str] | None] | None = None

#: Runners whose subscription credential is a leased owner the attempt must be
#: admitted to. A missing admission for one of these is `unavailable`; for any
#: other subscription runner there is no owner, so the check does not apply.
_OWNED_SUBSCRIPTION_RUNNERS = frozenset({"codex"})


def set_worker_boot_provider(provider: Callable[[], WorkerBootIdentity]) -> None:
    """Install the one actual worker's boot facts at process construction."""
    global worker_boot_provider
    worker_boot_provider = provider


def set_builder_owner_provider(provider: Callable[[], tuple[str, str] | None]) -> None:
    """Install the activity-host's dynamic credential-owner observation."""
    global builder_owner_provider
    builder_owner_provider = provider


def current_worker_boot_identity() -> WorkerBootIdentity:
    """Resolve from the installed provider, or honestly unavailable facts."""
    if worker_boot_provider is None:
        return WorkerBootIdentity(
            observed_host_id=_host_id(),
            boot_identity=None,
            deployment_identity=None,
        )
    boot = worker_boot_provider()
    if boot is None:
        return WorkerBootIdentity(
            observed_host_id=_host_id(),
            boot_identity=None,
            deployment_identity=None,
        )
    return boot


def _host_id() -> str:
    return socket.gethostname() or "unknown-host"


def known_value(value: Any, source: str) -> ReceiptValue:
    return ReceiptValue(value=value, source=source, reason=None)


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_file(path: Path) -> str | None:
    try:
        return _sha256_bytes(path.read_bytes())
    except OSError:
        return None


def _manifest_path(target: Path) -> Path:
    return resolve_manifest_path(target)[0]


def _launch_fingerprint(document: Any) -> str:
    """Identify the part of a target's manifest that a builder's launch reads.

    The adapter takes the sandbox from it, the prompt names its standards, and
    this module looks for its tools. A gate's command and the ladder's dials are
    not read there: gates run from the node's own worktree, and the dials were
    pinned at dispatch. Sandbox caches come from the worktree too.
    """
    declared = document if isinstance(document, Mapping) else {}
    readiness = declared.get("readiness")
    tools = readiness.get("required_tools") if isinstance(readiness, Mapping) else None
    return _sha256_bytes(json.dumps(
        {
            "runtime": declared.get("runtime"),
            "standards": declared.get("standards"),
            "required_tools": sorted(map(str, tools)) if isinstance(tools, list) else [],
        },
        sort_keys=True, separators=(",", ":"), default=str,
    ).encode("utf-8"))


def _observed_launch_fingerprint(manifest: Path) -> str:
    """The same reading of the manifest a launch would load right now.

    Parsed as the launch parses it: a manifest this worker refuses cannot start an
    agent, whatever its launch settings say.
    """
    try:
        load_factory_config(manifest)
        return _launch_fingerprint(yaml.safe_load(manifest.read_bytes()))
    except (FactoryConfigError, OSError, yaml.YAMLError):
        return ""


def freeze_builder_requirements(
    graph: WorkGraph,
    *,
    diff_refusal_bytes: int = DIFF_REFUSAL_THRESHOLD,
    registry: Mapping[str, Any] | None = None,
    rung_personas: Iterable[str] = (DEBUGGER_PERSONA,),
) -> dict[str, Any]:
    """Freeze the target's policy and executable requirements at dispatch.

    This is the common construction for direct and roadmap dispatch. It reads
    the target's actual committed declaration, not a CLI default or a path
    inferred from the process working directory.

    `rung_personas` names the personas a ladder rung may run a node as
    (`factory.verify.ladder.rung_personas`). Their runners are frozen beside
    each node's own, because a debugger or promotion attempt runs under its
    rung's persona: a Haiku node's debugger is Sol on Codex, and comparing that
    attempt with the node's own runner refused every one of them.

    A node requires the executables its runner starts (`RUNNER_EXECUTABLES`),
    not one named after the runner.
    """
    target = Path(graph.target_repo)
    manifest = _manifest_path(target)
    manifest_fingerprint = _sha256_file(manifest)
    if manifest_fingerprint is None:
        raise ValueError(
            f"builder requirements cannot read {_manifest_path(target).name} at {target}"
        )
    document = yaml.safe_load(manifest.read_bytes()) or {}
    declared_standards = (
        document.get("standards") if isinstance(document, Mapping) else None
    )
    declared_readiness = (
        document.get("readiness") if isinstance(document, Mapping) else None
    )
    standards_fingerprint = MANIFEST_FINGERPRINT
    if declared_standards is not None:
        observed = _sha256_file(target / str(declared_standards))
        if observed is None:
            raise ValueError(
                f"builder requirements cannot read standards {declared_standards}"
            )
        standards_fingerprint = observed
    if registry is None:
        registry = with_target_personas(load_personas(), graph.target_repo)
    runners: dict[str, str] = {}
    for node in graph.nodes:
        persona = getattr(node, "persona", None)
        if isinstance(persona, str) and persona in registry:
            runners[getattr(node, "id")] = registry[persona].agent
    declared_tools = tuple(
        tool
        for tool in (
            declared_readiness.get("required_tools", ())
            if isinstance(declared_readiness, Mapping)
            else ()
        )
        if isinstance(tool, str)
    )
    runner_tools: tuple[str, ...] = ()
    for runner in runners.values():
        runner_tools += RUNNER_EXECUTABLES.get(runner, (runner,))
    required_tools = sorted({*declared_tools, *runner_tools})
    rung_runners = sorted(
        {registry[name].agent for name in rung_personas if name in registry}
    )
    return {
        "schema_version": BUILDER_REQUIREMENTS_VERSION,
        "policy_version": f"builder-readiness-v{BUILDER_REQUIREMENTS_VERSION}",
        "config_fingerprint": manifest_fingerprint,
        "launch_fingerprint": _launch_fingerprint(document),
        "standards_fingerprint": standards_fingerprint,
        "standards": str(declared_standards or ""),
        "required_tools": required_tools,
        "runners": runners,
        "rung_runners": rung_runners,
        "diff_bound": int(diff_refusal_bytes),
    }


def _as_requirements(payload: Any) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping) or payload.get("schema_version") != (
        BUILDER_REQUIREMENTS_VERSION
    ):
        raise ValueError("builder readiness requirements are absent or unsupported")
    for field in ("config_fingerprint", "standards_fingerprint", "required_tools", "runners"):
        if field not in payload:
            raise ValueError(f"builder readiness requirements omit {field}")
    return payload


def observed_builder_host(
    requirements: Mapping[str, Any],
    *,
    target_repo: str,
) -> ObservedBuilderHost:
    """Observe config and executable identity freshly on the executing host."""
    target = Path(target_repo) if target_repo else Path.cwd()
    manifest = _manifest_path(target)
    manifest_fingerprint = _sha256_file(manifest)
    if manifest_fingerprint is None:
        manifest_fingerprint = ""
    executable_identities: dict[str, str] = {}
    for tool in requirements.get("required_tools", ()):
        observed = local_executable_identity(tool)
        if observed is not None:
            executable_identities[tool] = _serialize_executable_identity(
                tool, observed
            )
    return ObservedBuilderHost(
        config_fingerprint=manifest_fingerprint,
        executable_identities=executable_identities,
        launch_fingerprint=_observed_launch_fingerprint(manifest),
    )


def _serialize_executable_identity(tool: str, observed: Any) -> str:
    """Project one filesystem identity onto four JSON-safe primitives."""
    if not isinstance(observed, tuple) or len(observed) != 4:
        raise ValueError(f"unsupported executable identity for {tool}")
    name, path, size, mtime_ns = observed
    if (
        not isinstance(name, str)
        or name != tool
        or not isinstance(path, Path)
        or type(size) is not int
        or type(mtime_ns) is not int
    ):
        raise ValueError(f"unsupported executable identity for {tool}")
    return json.dumps(
        {
            "name": name,
            "resolved_path": str(path),
            "size": size,
            "mtime_ns": mtime_ns,
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def _check(
    check_id: str,
    status: str,
    reason: str,
    observation_time: datetime,
) -> CheckRecord:
    if status not in CHECK_STATUSES:
        raise ValueError(f"invalid readiness status {status}")
    return CheckRecord(
        check_id=check_id,
        status=status,
        reason=reason,
        observation_time=observation_time.isoformat(),
        expiry_time=None,
    )


def _check_builder(
    requirements: Mapping[str, Any],
    *,
    context: Any,
    boot: WorkerBootIdentity,
    observed: ObservedBuilderHost,
    owner_state: tuple[str, str] | None,
    delivery_id: str,
) -> tuple[list[CheckRecord], ReceiptValidationError | None, HostIdentity]:
    observation_time = datetime.now(timezone.utc)
    checks: list[CheckRecord] = []
    if not delivery_id:
        checks.append(
            _check("delivery", "unavailable", "delivery identity is unavailable", observation_time)
        )
    else:
        checks.append(
            _check("delivery", "satisfied", "delivery identity was observed", observation_time)
        )

    if boot.boot_identity is None:
        checks.append(
            _check("boot", "unavailable", "worker boot identity is unavailable", observation_time)
        )
    else:
        checks.append(_check("boot", "satisfied", "worker boot identity was observed", observation_time))
    if boot.deployment_identity is None:
        checks.append(
            _check("deployment", "unavailable", "deployment identity is unavailable", observation_time)
        )
    else:
        checks.append(
            _check("deployment", "satisfied", "deployment identity was observed", observation_time)
        )

    # The target is the checkout the operator is told to keep current, so its
    # manifest moves while epics run. Requirements frozen before the launch
    # fingerprint have none, and keep the whole-file comparison.
    frozen_launch = requirements.get("launch_fingerprint")
    if observed.config_fingerprint == requirements["config_fingerprint"]:
        checks.append(_check("configuration", "satisfied", "target manifest matched dispatch", observation_time))
    elif frozen_launch and getattr(observed, "launch_fingerprint", "") == frozen_launch:
        checks.append(
            _check("configuration", "satisfied", "manifest changed; launch settings unchanged", observation_time)
        )
    else:
        checks.append(
            _check("configuration", "mismatch", "target manifest changed after dispatch", observation_time)
        )

    required_tools = requirements.get("required_tools", ())
    missing = [tool for tool in required_tools if tool not in observed.executable_identities]
    if missing:
        checks.append(
            _check("required-tools", "mismatch", f"required executable is missing: {', '.join(missing)}", observation_time)
        )
    else:
        checks.append(
            _check("required-tools", "satisfied", "required executable identities were observed", observation_time)
        )

    runners = requirements.get("runners", {})
    selected = runners.get(getattr(context, "node_id", ""))
    # A rung's attempt runs under the rung's persona, so its runner is one the
    # dispatch allowed too. Requirements frozen before the field have none,
    # and keep the node-only comparison they were frozen under.
    rung_runners = requirements.get("rung_runners", ())
    agent = getattr(context, "agent", "")
    if selected is not None and agent != selected and agent not in rung_runners:
        checks.append(
            _check("runner", "mismatch", "selected runner changed after dispatch", observation_time)
        )
    else:
        checks.append(_check("runner", "satisfied", "selected runner matched dispatch", observation_time))

    if ANTIGRAVITY_AGENT in runners.values():
        # Only a graph with an Antigravity node asks its host for `agy`. Its
        # version and login are read here, before the attempt is charged
        # (275-US5). Every other graph runs nothing.
        checks.append(_antigravity_check(observation_time))

    if owner_state is None and getattr(context, "route", "") == "gateway":
        checks.append(
            _check(
                "owner-admission",
                "not_applicable",
                "gateway route has no durable owner",
                observation_time,
            )
        )
    elif (owner_state is None
          and getattr(context, "route", "") == "subscription"
          and getattr(context, "agent", "") not in _OWNED_SUBSCRIPTION_RUNNERS):
        # Only a Codex subscription attempt holds an owner lease (180, 252-US4).
        # A Claude one authenticates with the worker's long-lived token, or
        # with its per-node copy of the host login (125), so there is no owner
        # to admit and the workflow attaches none. Reading that absence as
        # `unavailable` refused every claude-code/subscription builder before
        # its agent started.
        checks.append(
            _check(
                "owner-admission",
                "not_applicable",
                "claude subscription route has no durable owner",
                observation_time,
            )
        )
    elif owner_state is None:
        # An ordinary dispatch to a worker that declares no owner ends here, so
        # this is where its operator reads what to set (D-137).
        checks.append(
            _check(
                "owner-admission",
                "unavailable",
                undeclared_codex_owner()
                or "this attempt was not admitted to the codex login its worker declares",
                observation_time,
            )
        )
    elif owner_state == ("free", "admitted"):
        checks.append(_check("owner-admission", "satisfied", "free/admitted", observation_time))
    elif (owner_state == ("owned", "admitted")
          and getattr(context, "route", "") == "subscription"
          and getattr(context, "owner_admission", None) == owner_state):
        checks.append(_check("owner-admission", "satisfied", "this attempt owns admission", observation_time))
    else:
        checks.append(_check("owner-admission", "mismatch", f"{owner_state[0]}/{owner_state[1]}", observation_time))
    return checks, None, HostIdentity(
        observed_host_id=boot.observed_host_id,
        boot_identity=known_value(boot.boot_identity, "observed worker")
        if boot.boot_identity is not None
        else unavailable("worker boot identity is unavailable"),
        deployment_identity=known_value(boot.deployment_identity, "observed worker")
        if boot.deployment_identity is not None
        else unavailable("deployment identity is unavailable"),
    )


def _antigravity_check(observation_time: datetime) -> CheckRecord:
    """Confirm `agy` is new enough and logged in, or say which one it is not."""
    version = read_agy_version()
    limits = read_antigravity_limits()
    oldest = ".".join(str(part) for part in MINIMUM_AGY_VERSION)
    if version is None:
        seen = "agy --version printed no version"
        if limits.refusal:
            seen = f"{seen}; {limits.refusal}"
        return _check("antigravity", "unavailable", seen, observation_time)
    if version < MINIMUM_AGY_VERSION:
        found = ".".join(str(part) for part in version)
        return _check(
            "antigravity", "mismatch", f"agy {found} is older than {oldest}", observation_time
        )
    if limits.refusal:
        return _check("antigravity", "unavailable", limits.refusal, observation_time)
    return _check("antigravity", "satisfied", f"agy is {oldest} or newer and is logged in", observation_time)


def _receipt_id(context: Any, delivery_id: str, host_id: str) -> str:
    identity = f"{context.epic_id}:{context.node_id}:{context.invocation_id}:{delivery_id}:{host_id}"
    return _sha256_bytes(identity.encode("utf-8"))


def check_builder_requirements(
    requirements_payload: Any,
    context: Any,
    *,
    boot: WorkerBootIdentity | None = None,
    observed: ObservedBuilderHost | None = None,
    owner_state: tuple[str, str] | None = None,
    delivery_id: str,
    execution: ExecutionIdentity | None = None,
) -> Any:
    """Compare one frozen dispatch against one delivery's freshly observed host."""
    requirements = _as_requirements(requirements_payload)
    boot = boot or current_worker_boot_identity()
    if observed is None:
        observed = observed_builder_host(
            requirements, target_repo=getattr(context, "target_repo", "")
        )
    if owner_state is None:
        provider = builder_owner_provider
        owner_state = provider() if provider is not None else None

    checks, validation_error, host = _check_builder(
        requirements,
        context=context,
        boot=boot,
        observed=observed,
        owner_state=owner_state,
        delivery_id=delivery_id,
    )
    target = Path(getattr(context, "target_repo", ""))
    receipt = Receipt(
        receipt_id=_receipt_id(context, delivery_id, host.observed_host_id),
        schema_version=1,
        observation_time=datetime.now(timezone.utc).isoformat(),
        scope="execution",
        host=host,
        target=TargetIdentity(
            target=str(target.resolve(strict=False)),
            base_revision=known_value("", "dispatch"),
            spec_revision=known_value(requirements["standards_fingerprint"], "frozen standards"),
        ),
        runner=RunnerIdentity(
            role="builder",
            runner=str(getattr(context, "agent", "")),
            backend=None,
            model=str(getattr(context, "model_alias", "")),
            route=str(getattr(context, "route", "")),
            reasoning_effort=getattr(context, "reasoning_effort", None),
        ),
        execution=execution
        or ExecutionIdentity(
            invocation_id=str(context.invocation_id),
            workflow_id="activity",
            run_id=str(context.session_id),
            node_id=str(context.node_id),
            activity_delivery_id=str(delivery_id),
        ),
        judge=None,
        bindings=(),
        policy=PolicyProvenance(
            policy_version=known_value(requirements["policy_version"], "frozen dispatch"),
            manifest_fingerprint=known_value(requirements["config_fingerprint"], "frozen dispatch"),
            standards_fingerprint=known_value(requirements["standards_fingerprint"], "frozen dispatch"),
            resolved_values=(),
            common_uncertainty=unavailable("common policy uncertainty was not resolved"),
        ),
        checks=tuple(checks),
        diff_bound=known_value(requirements["diff_bound"], "frozen dispatch"),
        refinement_estimate=None,
    )
    try:
        normalized = normalized_receipt(receipt)
    except ReceiptValidationError as error:
        raise ValueError(f"builder readiness receipt is invalid: {error}") from error
    if validation_error is not None:
        raise ValueError(f"builder readiness observation is invalid: {validation_error}")
    return normalized


def builder_readiness_refusal(receipt: Receipt) -> str | None:
    """Return one bounded refusal, or None when every required check passed."""
    blocking = tuple(
        check for check in receipt.checks if check.status in {"mismatch", "unavailable"}
    )
    if not blocking:
        return None
    reasons = ", ".join(
        f"{check.check_id}={check.reason}" for check in blocking
    )
    statuses = {check.status for check in blocking}
    if "mismatch" in statuses:
        return f"builder readiness mismatch: {reasons}"
    return f"builder readiness evidence unavailable: {reasons}"


def persist_builder_receipt(root: Path | str, receipt: Any) -> Path:
    """Write one bounded execution receipt without replacing an earlier one."""
    directory = Path(root) / "readiness-receipts"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / f"{receipt.receipt_id}.json"
    payload = serialize_receipt(receipt)
    if path.exists():
        return path
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(payload, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    temporary.replace(path)
    return path
