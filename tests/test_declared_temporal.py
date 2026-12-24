"""048-US4: Temporal connects to what was declared.

US1 built the precedence and pointed it at the LLM gateway. This story points
the *same* precedence at `temporal.address` and `temporal.namespace`: the
environment overrides the declaration, and the declaration is consulted only
where the environment is silent. Three properties shape the tests below.

- **The fixture config and environment disagree on every value they both carry**
  (plan traps 5 and 8) — four distinct strings; if they agreed, no test here
  could tell which source was consulted.
- **Every test binds the config path explicitly**, so none reads the operator's
  real `~/.config/ergane/config.toml` (FR-012, plan trap 4) — a file that exists
  on this host and not on the grader's.
- **Every test deletes both `TEMPORAL_*` variables before asserting anything
  about the declared route**, since `scripts/ergane-env.sh` exports them here
  and a test inheriting them would measure the shell.

Temporal also has a third source, a built-in default, so resolution refuses
only for a config the parser rejects (US1's FR-005 shape).

Runtime evidence is pasted verbatim at the bottom (constitution VIII / D-037).
"""

from __future__ import annotations

import ast
import asyncio
from pathlib import Path
from typing import Any, Callable

import pytest

from factory.controlplane.resolve import (
    ControlPlaneResolutionError,
    resolve_temporal_target,
)
from factory.env import ERGANE_CONFIG_PATH_ENV, FACTORY_CONFIG_PATH_ENV
from factory.notify.service import (
    DEFAULT_TEMPORAL_ADDRESS,
    DEFAULT_TEMPORAL_NAMESPACE,
    TEMPORAL_ADDRESS_ENV,
    TEMPORAL_NAMESPACE_ENV,
)

# --- fixture values: the two sources disagree on everything (plan trap 5) -----

DECLARED_ADDRESS = "declared.temporal.test:7233"
DECLARED_NAMESPACE = "declared-namespace"

OVERRIDE_ADDRESS = "override.temporal.test:7233"
OVERRIDE_NAMESPACE = "override-namespace"

#: The declared LLM values, needed because the parser requires all five blocks.
#: Distinct from anything Temporal so a crossed wire is visible.
DECLARED_BASE_URL = "http://declared.gateway.test/v1"
DECLARED_KEY_VAR = "DECLARED_KEY_VAR"


def _write_config(tmp_path: Path, *, temporal_extra: str = "") -> Path:
    """A complete, parseable config at a bound path.

    All five blocks, since the parser requires all five — and `address` and
    `namespace` are both required under `temporal.mode = "external"`. A fixture
    omitting either is refused as US1's broken-config error, which sends you
    hunting in the wrong module (plan trap 12b).
    """
    path = tmp_path / "config.toml"
    path.write_text(
        f"""\
version = 1

[llm]
mode = "gateway"
base_url = "{DECLARED_BASE_URL}"
master_key_env = "{DECLARED_KEY_VAR}"

[memory]
backend = "none"

[temporal]
mode = "external"
address = "{DECLARED_ADDRESS}"
namespace = "{DECLARED_NAMESPACE}"
{temporal_extra}
[telemetry]

[escalation]
adapter = "telegram"
chat_id_env = "DECLARED_CHAT_ID"
bot_token_env = "DECLARED_BOT_TOKEN"
""",
        encoding="utf-8",
    )
    return path


def _no_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove both variables this development host exports (plan trap 1)."""
    monkeypatch.delenv(TEMPORAL_ADDRESS_ENV, raising=False)
    monkeypatch.delenv(TEMPORAL_NAMESPACE_ENV, raising=False)


def _bind_config_path(monkeypatch: pytest.MonkeyPatch, path: Path) -> None:
    """Bind both config-path variables for the CLI paths (FR-012)."""
    monkeypatch.setenv(ERGANE_CONFIG_PATH_ENV, str(path))
    monkeypatch.setenv(FACTORY_CONFIG_PATH_ENV, str(path))


# --- T034 / US4-S2 — the override wins, and this host keeps connecting untouched


def test_the_environment_overrides_the_declaration_for_both_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """US4-S2, FR-015: a host exporting both variables resolves exactly as today.

    Written first, and the acceptance condition rather than a nicety (plan
    trap 1): the worker here reads both from `scripts/ergane-env.sh` with no
    config file behind them, and a change requiring this machine to be
    re-provisioned to keep polling would be a failed change.
    """
    config_path = _write_config(tmp_path)
    monkeypatch.setenv(TEMPORAL_ADDRESS_ENV, OVERRIDE_ADDRESS)
    monkeypatch.setenv(TEMPORAL_NAMESPACE_ENV, OVERRIDE_NAMESPACE)

    target = resolve_temporal_target(config_path=config_path)

    assert target.address == OVERRIDE_ADDRESS
    assert target.address_source == TEMPORAL_ADDRESS_ENV
    assert target.namespace == OVERRIDE_NAMESPACE
    assert target.namespace_source == TEMPORAL_NAMESPACE_ENV

    # The declared values are in the file and lost the race — the only reason
    # this test can distinguish the two sources at all.
    assert target.address != DECLARED_ADDRESS
    assert target.namespace != DECLARED_NAMESPACE


# --- T033 / US4-S1 — the declaration supplies both when nothing overrides it


def test_the_declaration_supplies_both_values_when_nothing_overrides(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """US4-S1, FR-015: a freshly installed host connects to what it declared.

    The whole defect in one assertion: before this story an operator wrote an
    address at the interview and still had to export `TEMPORAL_ADDRESS`.
    """
    config_path = _write_config(tmp_path)
    _no_overrides(monkeypatch)

    target = resolve_temporal_target(config_path=config_path)

    assert target.address == DECLARED_ADDRESS
    assert target.address_source == str(config_path)
    assert target.namespace == DECLARED_NAMESPACE
    assert target.namespace_source == str(config_path)


def test_each_value_resolves_on_its_own_rather_than_as_a_block(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A host that exports one variable and declares the other reports both truthfully.

    The precedence is per *value*, not per subsystem: a resolver taking the
    environment's whole answer the moment any one variable was set would pass
    every other test in this file and fail only here.
    """
    config_path = _write_config(tmp_path)
    _no_overrides(monkeypatch)
    monkeypatch.setenv(TEMPORAL_ADDRESS_ENV, OVERRIDE_ADDRESS)

    target = resolve_temporal_target(config_path=config_path)

    assert target.address == OVERRIDE_ADDRESS
    assert target.address_source == TEMPORAL_ADDRESS_ENV
    assert target.namespace == DECLARED_NAMESPACE
    assert target.namespace_source == str(config_path)


# --- T036 / US4-S4 — neither source: the built-in defaults, exactly as today


def test_neither_source_falls_back_to_the_built_in_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """US4-S4: an unprovisioned host with no config keeps the pre-048 behaviour.

    The expected values are imported rather than restated: a test spelling
    `"localhost:7233"` out would still pass if a site grew its own copy.
    """
    _no_overrides(monkeypatch)
    missing = tmp_path / "config.toml"

    target = resolve_temporal_target(config_path=missing)

    assert target.address == DEFAULT_TEMPORAL_ADDRESS
    assert target.namespace == DEFAULT_TEMPORAL_NAMESPACE
    # The source says the default stood in — it does not claim a file that is
    # not there declared anything.
    assert str(missing) not in target.address_source
    assert str(missing) not in target.namespace_source


# --- FR-002, one subsystem over — when both overrides speak, the file is not opened


def test_overrides_set_means_the_config_file_is_never_opened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bound to unparseable TOML, resolution still succeeds.

    A resolver that opened this file could not have passed. Making the read
    fatal is the only way to observe a read that did not happen — US1-S3's
    anti-vacuity, reused because the property is the same.
    """
    broken = tmp_path / "config.toml"
    broken.write_text('version = 1\n[temporal\nmode = "external"\n', encoding="utf-8")
    monkeypatch.setenv(TEMPORAL_ADDRESS_ENV, OVERRIDE_ADDRESS)
    monkeypatch.setenv(TEMPORAL_NAMESPACE_ENV, OVERRIDE_NAMESPACE)

    target = resolve_temporal_target(config_path=broken)

    assert target.address == OVERRIDE_ADDRESS
    assert target.namespace == OVERRIDE_NAMESPACE


def test_a_config_the_parser_refuses_surfaces_the_parsers_own_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FR-005 one subsystem over: refuse for a broken config, degrade for a missing one.

    Falling back to `localhost:7233` because the file would not parse is the
    worse half of this defect: a worker silently polling a server the operator
    never named (plan trap 3).
    """
    broken = tmp_path / "config.toml"
    broken.write_text('version = 1\n[temporal\nmode = "external"\n', encoding="utf-8")
    _no_overrides(monkeypatch)

    with pytest.raises(ControlPlaneResolutionError) as refusal:
        resolve_temporal_target(config_path=broken)

    message = str(refusal.value)
    assert str(broken) in message
    assert "malformed_toml" in message
    assert DEFAULT_TEMPORAL_ADDRESS not in message


# --- T035 / US4-S3 / SC-006 — the probe and the worker agree about the server


class _DialRecorder:
    """Captures what `Client.connect` was asked for; connects to nothing."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    async def connect(self, address: str, *, namespace: str, **_: object) -> object:
        self.calls.append((address, namespace))
        return object()


@pytest.fixture
def dialed(monkeypatch: pytest.MonkeyPatch) -> _DialRecorder:
    """Replace the real connect so a probe dials no live server."""
    import temporalio.client

    recorder = _DialRecorder()
    monkeypatch.setattr(temporalio.client.Client, "connect", recorder.connect)
    return recorder


@pytest.mark.asyncio
async def test_the_verify_probe_dials_the_address_the_worker_would_use(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, dialed: _DialRecorder
) -> None:
    """US4-S3, FR-016, SC-006: the story's reason to exist.

    `verify.py` read the config *first* — the opposite precedence from the rest
    of the tree (plan trap 13). Where the two disagreed, `ergane install
    --verify` probed one server while the worker connected to another: a green
    check about a machine nothing runs on, worse than the parent defect, which
    at least fails loudly at the first build. Asserted against the fixture
    *literal*, never a second call to the resolver, which would compare the
    production code with itself.
    """
    from factory.controlplane.config import load_controlplane_config
    from factory.controlplane import verify as verify_module

    config_path = _write_config(tmp_path)
    monkeypatch.setenv(TEMPORAL_ADDRESS_ENV, OVERRIDE_ADDRESS)
    monkeypatch.setenv(TEMPORAL_NAMESPACE_ENV, OVERRIDE_NAMESPACE)
    config = load_controlplane_config(str(config_path))

    await verify_module._temporal_client_factory(config.temporal)

    assert dialed.calls == [(OVERRIDE_ADDRESS, OVERRIDE_NAMESPACE)]
    # And the declared address, which the probe used to prefer, was not dialed.
    assert DECLARED_ADDRESS not in [address for address, _ in dialed.calls]


@pytest.mark.asyncio
async def test_the_probe_snapshot_names_the_server_it_actually_dialed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, dialed: _DialRecorder
) -> None:
    """SC-006: gather resolves once, so its report and its dial cannot disagree.

    `gather` resolved the target and `_temporal_client_factory` resolved it
    again, independently — two copies of one rule agree only by luck.
    """
    from factory.controlplane.config import load_controlplane_config
    from factory.controlplane import verify as verify_module

    config_path = _write_config(tmp_path)
    monkeypatch.setenv(TEMPORAL_ADDRESS_ENV, OVERRIDE_ADDRESS)
    monkeypatch.setenv(TEMPORAL_NAMESPACE_ENV, OVERRIDE_NAMESPACE)
    config = load_controlplane_config(str(config_path))

    snapshot = await verify_module.TemporalProbe().gather(config)

    assert snapshot.address == OVERRIDE_ADDRESS
    assert snapshot.namespace == OVERRIDE_NAMESPACE
    assert dialed.calls and dialed.calls[0][0] == snapshot.address
    assert dialed.calls[0][1] == snapshot.namespace


# --- T036 second half / US4-S4 — no site keeps its own copy of the contract

#: Every module that opens a Temporal connection. The plan named ten sites;
#: `factory/roadmap/schedule.py` is an eleventh it missed, found by grepping for
#: the constants rather than by reading the list.
_CONNECT_SITES = (
    "worker.py",
    "cli/nouns/__init__.py",
    "cli/main.py",
    "cli/roadmap.py",
    "cli/repo.py",
    "workgraph/cli.py",
    "doctor/probes.py",
    "controlplane/verify.py",
    "roadmap/schedule.py",
)

#: Literals a connect site may not spell for itself. `"factory"` — the
#: namespace default — is deliberately absent: it is also the package name, the
#: task-queue name and a workflow-id prefix, so asserting on it would be an
#: assertion satisfiable by an entirely unrelated string.
_FORBIDDEN_LITERALS = ("localhost:7233", "TEMPORAL_ADDRESS", "TEMPORAL_NAMESPACE")


def _non_docstring_strings(tree: ast.AST) -> list[str]:
    """Every string constant in `tree` that is not a docstring.

    Excluded because `factory/worker.py`'s module docstring carries a worked
    `TEMPORAL_ADDRESS=localhost:7233 ...` command line — documentation of the
    contract, not a second copy of it.
    """
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body:
            first = body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                if isinstance(first.value.value, str):
                    docstrings.add(id(first.value))
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
    ]


#: Importing any of these reaches `os.environ` without spelling a forbidden
#: literal — `os.environ.get(TEMPORAL_ADDRESS_ENV)` names no banned string at
#: all, so closing only the literal route looks strict and is not.
_CONTRACT_NAMES = (
    "TEMPORAL_ADDRESS_ENV",
    "TEMPORAL_NAMESPACE_ENV",
    "DEFAULT_TEMPORAL_ADDRESS",
    "DEFAULT_TEMPORAL_NAMESPACE",
)

#: The two entry points into the one precedence. `verify.py` uses the second,
#: having been pointed at a specific file it already parsed; both are the same
#: rule, since `resolve_temporal_target` is written in terms of the other.
_RESOLVER_ENTRY_POINTS = ("resolve_temporal_target", "temporal_target_for")

#: `notify/service.py` *defines* the constants, so the rules above cannot hold
#: it — but it dials Temporal, so it must resolve like everything else.
_RESOLVER_SITES = _CONNECT_SITES + ("notify/service.py",)


def test_no_connect_site_keeps_its_own_copy_of_the_temporal_contract() -> None:
    """US4-S4: the constants are named, never restated — by either route.

    Four sites carried hardcoded `"TEMPORAL_ADDRESS"` / `"localhost:7233"` and
    agreed with the constants by luck: the day `DEFAULT_TEMPORAL_ADDRESS`
    changes, the copies keep dialing the old one. Both routes are checked
    together because closing one leaves the other wide open.
    """
    factory_root = Path(__file__).resolve().parent.parent / "factory"
    offenders: list[str] = []

    for relative in _CONNECT_SITES:
        path = factory_root / relative
        assert path.is_file(), f"{relative} moved; this test is pinned to a stale path"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for text in _non_docstring_strings(tree):
            for forbidden in _FORBIDDEN_LITERALS:
                if forbidden in text:
                    offenders.append(f"{relative}: literal {text!r}")
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name in _CONTRACT_NAMES:
                        offenders.append(f"{relative}: imports {alias.name}")

    assert offenders == []


def test_every_connect_site_reaches_the_one_resolver() -> None:
    """FR-015: "at every operational connect site", asserted rather than claimed.

    Walks the AST for the imported name, so a comment claiming a site moved
    cannot satisfy it.
    """
    factory_root = Path(__file__).resolve().parent.parent / "factory"
    unmoved: list[str] = []

    for relative in _RESOLVER_SITES:
        tree = ast.parse(
            (factory_root / relative).read_text(encoding="utf-8"), filename=relative
        )
        reaches = any(
            isinstance(node, ast.ImportFrom)
            and (node.module or "") == "factory.controlplane.resolve"
            and any(alias.name in _RESOLVER_ENTRY_POINTS for alias in node.names)
            for node in ast.walk(tree)
        )
        if not reaches:
            unmoved.append(relative)

    assert unmoved == []


# --- a declared `tls_enabled` and `api_key_env` reach the connection -----------

API_KEY_VAR = "DECLARED_TEMPORAL_KEY_VAR"
API_KEY = "the-declared-temporal-key"

_TLS_AND_KEY = f'tls_enabled = true\napi_key_env = "{API_KEY_VAR}"\n'
_KEY_ONLY = f'api_key_env = "{API_KEY_VAR}"\n'
_TLS_ONLY = "tls_enabled = true\n"


class _Dialed(BaseException):
    """Stops an entry point at its dial.

    A `BaseException`, so no site's `except Exception` turns it into its own
    "cannot reach Temporal" and every entry point can be driven the same way.
    """


@pytest.fixture
def dials(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict[str, Any]]]:
    """Each address dialed, with every keyword the site passed."""
    import temporalio.client

    calls: list[tuple[str, dict[str, Any]]] = []

    async def connect(address: str, **kwargs: Any) -> None:
        calls.append((address, kwargs))
        raise _Dialed

    monkeypatch.setattr(temporalio.client.Client, "connect", connect)
    return calls


def _drive_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    from factory import worker

    monkeypatch.setattr(worker, "check_runtime_root", lambda: None)
    monkeypatch.setattr(worker, "raise_open_files_limit", lambda: None)
    monkeypatch.setattr(worker.gates, "share_gate_slots_across_workers", lambda: None)
    asyncio.run(worker.main())


def _drive_workgraph_cli(_: pytest.MonkeyPatch) -> None:
    from factory.workgraph import cli

    asyncio.run(cli._connect())


def _drive_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    from factory.cli import repo

    # The site refuses to dial under pytest, and the dial here is a recorder.
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    asyncio.run(repo._open_client())


def _drive_roadmap(_: pytest.MonkeyPatch) -> None:
    from factory.cli import roadmap

    asyncio.run(roadmap._connect())


def _drive_nouns(_: pytest.MonkeyPatch) -> None:
    from factory.cli import nouns

    asyncio.run(nouns._open_client())


def _drive_schedule(monkeypatch: pytest.MonkeyPatch) -> None:
    from factory.roadmap import schedule

    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    asyncio.run(schedule._default_schedule_client())


def _drive_bridge(monkeypatch: pytest.MonkeyPatch) -> None:
    from factory.notify import service

    monkeypatch.setenv(service.BOT_TOKEN_ENV, "a-token-nothing-sends")
    asyncio.run(service.main())


def _drive_deployments(_: pytest.MonkeyPatch) -> None:
    from factory.supervision.deploy import TemporalDeployments

    TemporalDeployments().snapshot()


def _drive_roadmap_wedge(_: pytest.MonkeyPatch) -> None:
    from factory.doctor.probes import RoadmapWedgeProbe

    RoadmapWedgeProbe().gather()


def _drive_epic_wedge(_: pytest.MonkeyPatch) -> None:
    from factory.doctor.probes import EpicWedgeProbe

    EpicWedgeProbe().gather()


def _drive_closed_epics(_: pytest.MonkeyPatch) -> None:
    from factory.doctor.probes import _closed_epics_from_temporal

    asyncio.run(_closed_epics_from_temporal({"an-epic"}))


def _drive_verify(_: pytest.MonkeyPatch) -> None:
    from factory.controlplane import verify
    from factory.controlplane.config import load_controlplane_config

    config = load_controlplane_config(None)
    asyncio.run(verify._temporal_client_factory(config.temporal))


#: Every entry point that dials, by the module that holds the dial.
_ENTRY_POINTS: tuple[tuple[str, Callable[[pytest.MonkeyPatch], None]], ...] = (
    ("worker.py", _drive_worker),
    ("workgraph/cli.py", _drive_workgraph_cli),
    ("cli/repo.py", _drive_repo),
    ("cli/roadmap.py", _drive_roadmap),
    ("cli/nouns/__init__.py", _drive_nouns),
    ("roadmap/schedule.py", _drive_schedule),
    ("notify/service.py", _drive_bridge),
    ("supervision/deploy.py", _drive_deployments),
    ("doctor/probes.py", _drive_roadmap_wedge),
    ("doctor/probes.py", _drive_epic_wedge),
    ("doctor/probes.py", _drive_closed_epics),
    ("controlplane/verify.py", _drive_verify),
)

every_entry_point = pytest.mark.parametrize(
    "drive",
    [drive for _, drive in _ENTRY_POINTS],
    ids=[drive.__name__.removeprefix("_drive_") for _, drive in _ENTRY_POINTS],
)


def _calls(function: str, tree: ast.AST) -> list[ast.Call]:
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and ast.unparse(node.func) == function
    ]


def _dials_in(source: str) -> list[tuple[int, bool]]:
    """Each `Client.connect(...)` in a module: its line, and whether it expands
    `connect_kwargs(...)`, written there or kept in a name first."""
    if "Client.connect" not in source:
        return []
    tree = ast.parse(source)
    helper_calls = _calls("connect_kwargs", tree)
    kept = {
        ast.unparse(node.targets[0])
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign) and node.value in helper_calls
    }
    return [
        (
            call.lineno,
            any(
                ast.unparse(keyword.value) in kept
                or bool(_calls("connect_kwargs", keyword.value))
                for keyword in call.keywords
                if keyword.arg is None
            ),
        )
        for call in _calls("Client.connect", tree)
    ]


#: The one dial that must not carry the declared settings: it asks whether the
#: engine container's own server answers, in plain text on a port of this host.
_THE_ENGINES_OWN_SERVER = "supervision/container_engine.py"


def test_every_dial_in_the_factory_is_driven_below_and_expands_the_helper() -> None:
    """A new connect site cannot be added without the settings reaching it.

    The counts are read out of the tree, so a dial nobody lists here fails this
    test instead of quietly connecting in plain text.
    """
    factory_root = Path(__file__).resolve().parent.parent / "factory"
    found: dict[str, int] = {}
    bare: list[str] = []
    for path in sorted(factory_root.rglob("*.py")):
        relative = str(path.relative_to(factory_root))
        for line, expands in _dials_in(path.read_text(encoding="utf-8")):
            found[relative] = found.get(relative, 0) + 1
            if not expands:
                bare.append(f"{relative}:{line}")

    assert found.pop(_THE_ENGINES_OWN_SERVER) == 1
    bare = [dial for dial in bare if not dial.startswith(f"{_THE_ENGINES_OWN_SERVER}:")]
    driven = [relative for relative, _ in _ENTRY_POINTS]
    assert found == {relative: driven.count(relative) for relative in driven}
    assert bare == []


@every_entry_point
def test_a_declared_tls_and_key_reach_every_dial(
    drive: Callable[[pytest.MonkeyPatch], None],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dials: list[tuple[str, dict[str, Any]]],
) -> None:
    """An operator who declares both used to get plain text, no key and no error."""
    _no_overrides(monkeypatch)
    _bind_config_path(monkeypatch, _write_config(tmp_path, temporal_extra=_TLS_AND_KEY))
    monkeypatch.setenv(API_KEY_VAR, API_KEY)

    with pytest.raises(_Dialed):
        drive(monkeypatch)

    assert dials == [
        (DECLARED_ADDRESS, {"namespace": DECLARED_NAMESPACE, "tls": True, "api_key": API_KEY})
    ]


@every_entry_point
def test_with_neither_declared_a_dial_carries_an_address_and_a_namespace_only(
    drive: Callable[[pytest.MonkeyPatch], None],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dials: list[tuple[str, dict[str, Any]]],
) -> None:
    """The host with a plain local server connects exactly as it did."""
    _no_overrides(monkeypatch)
    _bind_config_path(monkeypatch, _write_config(tmp_path))
    monkeypatch.setenv(API_KEY_VAR, API_KEY)

    with pytest.raises(_Dialed):
        drive(monkeypatch)

    assert dials == [(DECLARED_ADDRESS, {"namespace": DECLARED_NAMESPACE})]


@every_entry_point
def test_a_declared_key_whose_variable_is_unset_refuses_and_dials_nothing(
    drive: Callable[[pytest.MonkeyPatch], None],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dials: list[tuple[str, dict[str, Any]]],
) -> None:
    """Connecting without the key would be the old defect with a warning on it."""
    _no_overrides(monkeypatch)
    _bind_config_path(monkeypatch, _write_config(tmp_path, temporal_extra=_TLS_AND_KEY))
    monkeypatch.delenv(API_KEY_VAR, raising=False)

    with pytest.raises(Exception) as refusal:
        drive(monkeypatch)

    assert API_KEY_VAR in str(refusal.value)
    assert dials == []


@pytest.mark.parametrize(
    "drive", [_drive_workgraph_cli, _drive_repo, _drive_roadmap, _drive_nouns]
)
def test_a_command_says_which_variable_is_unset_and_does_not_call_it_an_outage(
    drive: Callable[[pytest.MonkeyPatch], None],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dials: list[tuple[str, dict[str, Any]]],
) -> None:
    """The commands that go on without Temporal catch the operator error alone.

    `ergane status` still prints the corpus and `ergane worker` still sweeps, so
    the refusal has to arrive as the exception they already handle.
    """
    from factory.cli.errors import OperatorError
    from factory.workgraph.cli import _OperatorError

    config_path = _write_config(tmp_path, temporal_extra=_TLS_AND_KEY)
    _no_overrides(monkeypatch)
    _bind_config_path(monkeypatch, config_path)
    monkeypatch.delenv(API_KEY_VAR, raising=False)

    with pytest.raises((OperatorError, _OperatorError)) as refusal:
        drive(monkeypatch)

    assert API_KEY_VAR in str(refusal.value)
    assert str(config_path) in str(refusal.value)
    assert "cannot reach Temporal" not in str(refusal.value)


@every_entry_point
def test_a_key_is_never_sent_to_a_server_the_environment_names(
    drive: Callable[[pytest.MonkeyPatch], None],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dials: list[tuple[str, dict[str, Any]]],
) -> None:
    """The key belongs to the declared server, and `TEMPORAL_ADDRESS` names another."""
    _no_overrides(monkeypatch)
    _bind_config_path(monkeypatch, _write_config(tmp_path, temporal_extra=_TLS_AND_KEY))
    monkeypatch.setenv(TEMPORAL_ADDRESS_ENV, OVERRIDE_ADDRESS)
    monkeypatch.setenv(API_KEY_VAR, API_KEY)

    with pytest.raises(_Dialed):
        drive(monkeypatch)

    assert dials == [(OVERRIDE_ADDRESS, {"namespace": DECLARED_NAMESPACE})]


@pytest.mark.parametrize(
    ("declared", "expected"),
    [
        (_TLS_ONLY, {"tls": True}),
        # A key in plain text would be readable by anyone on the path.
        (_KEY_ONLY, {"tls": True, "api_key": API_KEY}),
    ],
    ids=["tls-only", "key-only"],
)
def test_either_setting_alone_is_honoured(
    declared: str, expected: dict[str, Any], tmp_path: Path
) -> None:
    from factory.controlplane.resolve import connect_kwargs

    config_path = _write_config(tmp_path, temporal_extra=declared)
    target = resolve_temporal_target(environ={}, config_path=config_path)

    assert connect_kwargs(target, environ={API_KEY_VAR: API_KEY}) == expected
    assert API_KEY not in repr(target)


async def _temporal_finding(config_path: Path) -> Any:
    """What `ergane install --verify` reports about Temporal for this config."""
    from factory.controlplane import verify
    from factory.controlplane.config import load_controlplane_config

    probe = verify.TemporalProbe()
    return probe.evaluate(await probe.gather(load_controlplane_config(str(config_path))))


async def _namespace_answers(*_: object) -> str:
    return DECLARED_NAMESPACE


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("declared", "named"),
    [
        (_TLS_AND_KEY, ("tls_enabled", "api_key_env")),
        (_TLS_ONLY, ("tls_enabled",)),
        (_KEY_ONLY, ("api_key_env",)),
    ],
    ids=["tls-and-key", "tls-only", "key-only"],
)
async def test_verify_warns_when_an_export_leaves_the_declared_settings_unused(
    declared: str,
    named: tuple[str, ...],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The one place such a host can learn it.

    With both variables exported the resolver never opens the config, so no
    process that dials can say that the file asked for more.
    """
    from factory.controlplane import verify

    _no_overrides(monkeypatch)
    monkeypatch.setenv(TEMPORAL_ADDRESS_ENV, OVERRIDE_ADDRESS)
    monkeypatch.setattr(verify, "_describe_temporal_namespace", _namespace_answers)

    finding = await _temporal_finding(_write_config(tmp_path, temporal_extra=declared))

    assert not finding.passed
    assert not finding.blocking, "the environment is allowed to win"
    assert TEMPORAL_ADDRESS_ENV in finding.detail
    for setting in ("tls_enabled", "api_key_env"):
        assert (setting in finding.detail) is (setting in named)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("declared", "exported"),
    [("", OVERRIDE_ADDRESS), (_TLS_AND_KEY, None)],
    ids=["nothing-declared", "nothing-exported"],
)
async def test_verify_passes_when_nothing_declared_goes_unused(
    declared: str,
    exported: str | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from factory.controlplane import verify

    _no_overrides(monkeypatch)
    if exported is not None:
        monkeypatch.setenv(TEMPORAL_ADDRESS_ENV, exported)
    monkeypatch.setattr(verify, "_describe_temporal_namespace", _namespace_answers)

    finding = await _temporal_finding(_write_config(tmp_path, temporal_extra=declared))

    assert finding.passed
    assert TEMPORAL_ADDRESS_ENV not in finding.detail


@pytest.mark.asyncio
async def test_verify_names_the_unset_key_variable_and_not_an_outage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_overrides(monkeypatch)
    monkeypatch.delenv(API_KEY_VAR, raising=False)

    finding = await _temporal_finding(_write_config(tmp_path, temporal_extra=_TLS_AND_KEY))

    assert finding.blocking
    assert API_KEY_VAR in finding.detail
    assert "did not answer" not in finding.detail


# --- T037 / US4-S5 — `ergane env --sources` reports Temporal too


def _run_sources(capsys: pytest.CaptureFixture[str]) -> str:
    from argparse import Namespace

    from factory.cli.env import env_command

    code = env_command(Namespace(sources=True))
    assert code == 0, "a report is not a gate (US3-S4)"
    return capsys.readouterr().out


def test_env_sources_names_the_config_as_the_winner_for_temporal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """US4-S5: FR-011 says "every value this spec resolves" — until now, two of four."""
    config_path = _write_config(tmp_path)
    _no_overrides(monkeypatch)
    _bind_config_path(monkeypatch, config_path)

    out = _run_sources(capsys)

    assert "Temporal address" in out
    assert "Temporal namespace" in out
    assert DECLARED_ADDRESS in out
    assert DECLARED_NAMESPACE in out
    assert out.count(str(config_path)) >= 2
    # The LLM half US3 built is still reported: this added to the report, it
    # did not replace it.
    assert "LLM gateway endpoint" in out


def test_env_sources_names_the_variable_as_the_winner_for_temporal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """US4-S5: on a host like this one, the report names the override.

    The declared values must be absent entirely: reporting what the config
    *would* have said would mean opening a file FR-002 forbids reading.
    """
    config_path = _write_config(tmp_path)
    _bind_config_path(monkeypatch, config_path)
    monkeypatch.setenv(TEMPORAL_ADDRESS_ENV, OVERRIDE_ADDRESS)
    monkeypatch.setenv(TEMPORAL_NAMESPACE_ENV, OVERRIDE_NAMESPACE)

    out = _run_sources(capsys)

    assert OVERRIDE_ADDRESS in out
    assert OVERRIDE_NAMESPACE in out
    assert TEMPORAL_ADDRESS_ENV in out
    assert TEMPORAL_NAMESPACE_ENV in out
    assert DECLARED_ADDRESS not in out
    assert DECLARED_NAMESPACE not in out


# --- Plan trap 12b — `ergane --version` reports what this install points at


def test_the_version_banner_reports_the_declared_control_plane(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Plan trap 12b: US1 left `cli/main.py:154` reading `os.environ` directly.

    So `ergane --version` said "not configured" about a gateway just declared,
    and named `localhost:7233` on a host whose config said otherwise. A banner
    reading a different source than the dispatch path is a diagnostic that lies.
    """
    from factory.cli.main import _version_text

    config_path = _write_config(tmp_path)
    _no_overrides(monkeypatch)
    _bind_config_path(monkeypatch, config_path)
    monkeypatch.delenv("LITELLM_PROXY_URL", raising=False)
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)

    banner = _version_text()

    assert DECLARED_ADDRESS in banner
    assert DECLARED_NAMESPACE in banner
    assert DECLARED_BASE_URL in banner
    assert "not configured" not in banner


def test_the_version_banner_still_says_not_configured_with_nothing_declared(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other half of trap 12b: an unprovisioned host reads as it did before.

    Without it, `_version_text` could satisfy the test above by printing the
    config's values unconditionally and never be seen to fall back.
    """
    from factory.cli.main import _version_text

    _no_overrides(monkeypatch)
    _bind_config_path(monkeypatch, tmp_path / "absent.toml")
    monkeypatch.delenv("LITELLM_PROXY_URL", raising=False)
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)

    banner = _version_text()

    assert "not configured" in banner
    assert DEFAULT_TEMPORAL_ADDRESS in banner
    assert DEFAULT_TEMPORAL_NAMESPACE in banner


# === Runtime evidence (constitution VIII / D-037): pasted, not described. ===
#
# --- Red, before the resolver knew what Temporal was ------------------------
#
#   $ uv run pytest -q tests/test_declared_temporal.py
#   E   ImportError: cannot import name 'resolve_temporal_target' from
#       'factory.controlplane.resolve'
#   1 error in 0.08s
#
# A collection error only says a module is absent; with the resolver added and
# no site yet moved the split was sharper: `8 failed, 7 passed in 0.20s`.
#
# --- Mutation testing, one per behaviour ------------------------------------
#
# Both ran against the COMMITTED implementation, so `git checkout --` reverted
# to a green tree rather than an unimplemented one; both ended `tree after
# battery: clean`. Every run purges `__pycache__` first: two mutations differing
# only by a reordering share a SIZE, and a `.pyc` is validated on (mtime, size),
# so the second silently ran the first's bytecode — 5 of M13b's 6 kills, once.
#
#   $ uv run pytest -q tests/test_declared_temporal.py [+ the file mutated]
#
#   M1  precedence inverted             3 | M10  --sources drops Temporal  6
#   M2  declaration never runs           5 | M11  banner back to os.environ 2
#   M3  declared source mislabelled      3 | M12  broken config swallowed   2
#   M4b either var takes the block       1 | M13  config read though set    2
#   M5  defaults hardcoded again         2 | M13b M13 + precedence inverted 6
#   M6  verify.py back to config-first   3 | M14  a site drops the resolver 1
#   M7  gather resolves apart from dial  2 | M15  the bridge drops it       1
#   M8  a site keeps reading os.environ  1 | M9   a site spells literals    1
#
# All fourteen tests here are killed by at least one mutation. Two results kept
# rather than tidied away: the first M4 SURVIVED, because it made the *address*
# fall back to the namespace variable while the test that would notice leaves
# the namespace unset — wrong mutation, not a weak test. And override-wins
# needed M13b, not a plain inversion: with both variables set the config is
# never *opened*, so reordering branches changes nothing. FR-002 working.
#
# --- The probe and the worker, on one host (SC-006) -------------------------
#
# Under `env -i` with a scratch HOME; the config declares 127.0.0.1:2, and
# nothing below touched the operator's config or runtime root.
#
#   $ ... TEMPORAL_ADDRESS=127.0.0.1:3 ergane install --verify
#   [FAIL] temporal: Temporal at 127.0.0.1:3 did not answer: ... ConnectError
#   ("tcp connect error", 127.0.0.1:3, ... kind: ConnectionRefused ...)
#
#   $ ... ergane install --verify          # same config, no override
#   [FAIL] temporal: Temporal at 127.0.0.1:2 did not answer: ... 127.0.0.1:2 ...
#
# The refused connection is the evidence: the probe did not merely name that
# address, it dialed it. Both runs dialed 127.0.0.1:2 before this story —
# `temporal.address` is parser-required, so config-first never fell back.
#
# --- The full suite, on the tree in this diff -------------------------------
#
#   $ uv run pytest -q
#   2914 passed, 44 skipped, 5 warnings in 302.08s (0:05:02)
