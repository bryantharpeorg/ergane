"""Bring the engine container up, wait for it, and verify through it (104-US5).

*The engine container* is the Docker container `ergane install` brings up —
never bwrap's sandbox, never "a container of specs".

The host side of the onramp. The project is already rendered
(`container_project.py`) and written (`container_manifest.py`); four acts remain.

1. **Preflight the published port** (trap 6): the reference floor's
   `127.0.0.1:7233` is the *native* managed Temporal's and `temporal.address`
   defaults to it, so taking it leaves the host CLI on one Temporal and the
   engine on another, both looking fine. Refuse unless the thing answering is
   this project's own service — the check that also makes re-entry converge.
2. **`docker compose up -d`**, which reconciles rather than duplicating.
3. **Wait, bounded** — `deploy._await_registration`'s contract with the engine's
   Temporal in place of a registration, and a refusal naming the address and
   the bound.
4. **Verify through the engine** (R8): the child's stdout passed through
   unaltered and its exit code taken as the verdict, because reading its words
   would be a string contract between two versions of one program.

**Nothing here ever takes the engine down.** A readiness timeout and a failing
verify both end nonzero with the container running, because that container is
the only place either failure reproduces. `down` is `ergane uninstall`'s verb.
Every process goes through `run`, every port through `probe` and every question
whether the engine's Temporal answers through `ready` (trap 11).
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import shlex
import socket
import subprocess
import time
from pathlib import Path
from typing import Callable, Iterable, Mapping, Sequence

from factory.cli.errors import EXIT_USER, OperatorError
from factory.supervision.container_project import (
    COMPOSE_NAME,
    ENGINE_TEMPORAL_PORT,
    ENV_NAME,
    SERVICE_NAME,
    STORE_FILES,
    ContainerProject,
)
from factory.supervision.units import CommandResult

#: One compose command, `units._run_command`'s own shape.
Runner = Callable[[Sequence[str]], CommandResult]

#: One TCP question: `(address, timeout_s) -> answered`.
Probe = Callable[[str, float], bool]

#: `docker compose`, two words: hyphenated `docker-compose` is v1, a different
#: program that cannot bring this project up. US1's refusal says so by name.
COMPOSE_COMMAND: tuple[str, ...] = ("docker", "compose")

#: The two variables that say which Temporal a shell's `ergane` dials.
_ADDRESS = "TEMPORAL_ADDRESS"
_NAMESPACE = "TEMPORAL_NAMESPACE"

#: What install runs inside the engine. `-T` because an install script has no
#: terminal, `exec` rather than `run` because the point is the *running* engine.
ENGINE_VERIFY_ARGV: tuple[str, ...] = ("ergane", "install", "--verify")

#: Generous on purpose: the first bring-up on a host may build the image.
DEFAULT_READINESS_WAIT_S = 180.0
DEFAULT_POLL_S = 1.0

#: One attempt's own bound: a poll that blocks is not bounded by `wait_s`. Long
#: enough for a server on a machine that is busy with a build.
DEFAULT_PROBE_TIMEOUT_S = 5.0

#: The preflight's, shorter still — nothing has started, and a slow answer is
#: still an answer.
PREFLIGHT_PROBE_TIMEOUT_S = 0.5

#: What a line of a `.env` assigns, in every form compose reads: `NAME=value`,
#: `NAME: value` and `export NAME=value`. A bare `NAME` takes the shell's value.
_ASSIGNED_NAME = re.compile(r"^[ \t]*(?:export[ \t]+)?(\w+)[ \t]*[=:]", re.MULTILINE)

#: Run in the engine with variable names as its arguments. The names are chosen,
#: because printing the whole environment would print the credentials in it.
_PRINT_VARIABLES = (
    'for name in "$@"; do printf "%s=%s\\n" "$name" "$(printenv "$name")"; done'
)


def compose_argv(compose_path: Path, *arguments: str) -> tuple[str, ...]:
    """`docker compose -f <project>/compose.yaml <arguments…>`, fixed argv —
    never a shell string, so an element holding a space stays one element."""
    return (*COMPOSE_COMMAND, "-f", str(compose_path), *arguments)


def compose_environment(compose_path: Path) -> dict[str, str]:
    """The operator's environment, without what the project's own `.env` assigns.

    To compose an exported variable beats the `.env`. A host with a native tier
    exports that tier's `ERGANE_ROOT` and store paths, so the engine was started
    on directories no mount of its own holds. The names are taken out rather than
    given the file's values, so that compose alone reads the file, with its quotes,
    comments and references. `HOME` and `PATH` stay: the docker CLI needs both.
    """
    try:
        text = (compose_path.parent / ENV_NAME).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return dict(os.environ)
    assigned = set(_ASSIGNED_NAME.findall(text)) - {"HOME", "PATH"}
    return {name: value for name, value in os.environ.items() if name not in assigned}


def _run_compose(argv: Sequence[str]) -> CommandResult:
    """Run one `compose_argv`. **The seam every test in this story closes.**

    stdout and stderr merged, as `deploy._run_command` merges them: compose says
    most of what matters on stderr.
    """
    finished = subprocess.run(  # noqa: S603 - fixed argv, no shell
        list(argv),
        capture_output=True,
        text=True,
        check=False,
        env=compose_environment(Path(argv[argv.index("-f") + 1])),
    )
    return CommandResult(finished.returncode, finished.stdout + finished.stderr)


def _probe_address(address: str, timeout_s: float) -> bool:
    """Whether anything answers TCP at `address`. The port seam — sync because
    the installer is, and asking once because the polling is `await_address`'s.
    """
    host, _, port = address.rpartition(":")
    try:
        with socket.create_connection((host, int(port)), timeout=timeout_s):
            return True
    except (OSError, ValueError):
        return False


def _probe_temporal(address: str, timeout_s: float) -> bool:
    """Whether a Temporal server answers at `address`: the readiness seam.

    `_probe_address` cannot say that of a published port. Docker accepts a
    connection there as soon as the container starts, before anything inside it
    listens, and then closes it.

    The declared `tls_enabled` and `api_key_env` are left out: they belong to the
    server the config names, and this is the engine's own, in plain text on a port
    of this host.
    """
    from temporalio.client import Client

    async def handshake() -> None:
        await asyncio.wait_for(Client.connect(address), timeout_s)

    try:
        asyncio.run(handshake())
    except Exception:  # noqa: BLE001 - whatever stopped it, no server answered
        return False
    return True


def host_address(ports: Iterable[str]) -> str | None:
    """The host side of the first `<ip>:<host port>:<engine port>`, or `None`."""
    for port in ports:
        fields = port.split(":")
        if len(fields) == 3:
            return ":".join(fields[:2])
    return None


def published_address(project: ContainerProject) -> str:
    """The host-side address the project's published port makes reachable.

    Derived from `project.ports`, not from `temporal.address` a second time, so
    the port compose binds and the port install dials are one fact.
    """
    address = host_address(project.ports)
    if address is not None:
        return address
    raise OperatorError(
        "the engine container's project publishes no port, so nothing on this "
        "host could reach the engine once it is up — not `ergane build`, not "
        "this install's own verify. The port comes from `temporal.address`, "
        "which names none; re-run `ergane install` and give it one "
        "(the default is 127.0.0.1:7233).",
        code=EXIT_USER,
    )


def _engine_listed(compose_path: Path, *which: str, run: Runner) -> bool:
    """Whether `docker compose ps` lists this project's engine among `which`.

    A project that has not been written yet has no container: compose fails to
    open it, and that is a no whatever its complaint says. Raises where compose
    fails on a project that is there, because no answer is not a no.
    """
    result = run(compose_argv(compose_path, "ps", "--services", *which))
    if result.code == 0:
        return SERVICE_NAME in result.out.split()
    if not compose_path.is_file():
        return False
    raise OperatorError(
        f"`docker compose ps` failed for {compose_path} (exit {result.code}): "
        f"{result.out.strip()}",
        code=EXIT_USER,
    )


def service_running(compose_path: Path, *, run: Runner) -> bool:
    """Whether *this project's* engine service is up, as compose sees it.

    Scoped to this project deliberately: "is something listening" and "is *our*
    engine listening" have opposite meanings at a preflight.
    """
    return _engine_listed(compose_path, "--status", "running", run=run)


def container_exists(compose_path: Path, *, run: Runner) -> bool:
    """Whether the engine has a container, running or stopped."""
    return _engine_listed(compose_path, "--all", run=run)


def running_address(compose_path: Path, *, run: Runner) -> str | None:
    """Where the engine that is running answers, or `None` if on no port here.

    Docker's answer and not the project's: the project on disk may have been
    edited, or written by an install whose `up` failed, since the engine started.
    """
    result = run(
        compose_argv(compose_path, "port", SERVICE_NAME, str(ENGINE_TEMPORAL_PORT))
    )
    address = result.out.partition("\n")[0].strip()
    return address if result.code == 0 and address else None


def engine_environment(
    compose_path: Path, names: Iterable[str], *, run: Runner
) -> dict[str, str]:
    """What the running engine has for each of `names`; an unset one is absent.

    Asked of the engine for `running_address`'s reason.
    """
    wanted = tuple(names)
    result = run(
        compose_argv(
            compose_path,
            *("exec", "-T", SERVICE_NAME, "sh", "-c", _PRINT_VARIABLES, "sh"),
            *wanted,
        )
    )
    if result.code != 0:
        raise OperatorError(
            f"the engine could not be asked for its settings (exit {result.code}): "
            f"{result.out.strip()}"
        )
    pairs = (line.partition("=") for line in result.out.splitlines())
    return {name: value for name, _sep, value in pairs if name in wanted and value}


def preflight_published_port(
    compose_path: Path,
    address: str,
    *,
    run: Runner,
    probe: Probe,
    timeout_s: float = PREFLIGHT_PROBE_TIMEOUT_S,
) -> None:
    """Refuse before `up` if the published port is somebody else's (trap 6).

    A silent port is ours to take; one answering from our own service is a
    half-up stack re-entry converges through (US5-S3); one answering from
    anything else produces not a crash but an install that looks like it worked.
    """
    if not probe(address, timeout_s):
        return
    if service_running(compose_path, run=run):
        return
    raise OperatorError(
        f"something is already listening on {address}, and `docker compose ps` "
        f"reports this project's `{SERVICE_NAME}` service is not running — so "
        "that port belongs to something else, most likely this host's own "
        "native Temporal tier. Publishing onto it would leave the host CLI on "
        "one Temporal and the engine on another, both looking healthy.\n"
        "  remedies, either one: drain the native tier (stop its managed "
        "Temporal unit, or `ergane worker uninstall`) and run `ergane engine "
        "install`; or re-run `ergane install`, answer `external` to the temporal "
        "mode question and give `temporal.address` a free port on 127.0.0.1, which "
        "is safe because the engine keeps its own Temporal database.",
        code=EXIT_USER,
    )


def preflight(
    project: ContainerProject,
    *,
    run: Runner | None = None,
    probe: Probe | None = None,
) -> str:
    """The address the engine will answer on, or a refusal when it cannot have it.

    `ergane install` asks before it writes the project or prompts for sudo, and
    `bring_up_and_verify` asks again just before `up`.
    """
    address = published_address(project)
    preflight_published_port(
        project.directory / COMPOSE_NAME,
        address,
        run=_run_compose if run is None else run,
        probe=_probe_address if probe is None else probe,
    )
    return address


def bring_up(compose_path: Path, *, run: Runner) -> None:
    """`docker compose up -d`, which reconciles rather than duplicates.

    Detached on purpose: a wait and a verify still have to run, and an attached
    compose would own the terminal until interrupted — stopping the engine.
    """
    result = run(compose_argv(compose_path, "up", "-d"))
    if result.code != 0:
        # `ergane engine install` refuses a running engine, and one is running
        # here whenever a changed project was being brought up over it.
        try:
            running = service_running(compose_path, run=run)
        except OperatorError:
            running = True  # not known, and `ergane install` takes either
        again = (
            "re-run `ergane install`, which converges."
            if running
            else "run `ergane engine install`, which starts it from the answers "
            "already saved."
        )
        raise OperatorError(
            f"`docker compose up -d` failed for the engine container project "
            f"at {compose_path} (exit {result.code}). Compose said:\n"
            f"{result.out.strip()}\n"
            f"  nothing was stopped or removed; fix what it names and {again}",
            code=EXIT_USER,
        )


def await_address(
    address: str,
    *,
    wait_s: float,
    poll_s: float,
    now: Callable[[], float],
    sleep: Callable[[float], None],
    probe: Probe,
    probe_timeout_s: float = DEFAULT_PROBE_TIMEOUT_S,
) -> bool:
    """Wait, bounded, for `address` to answer — `_await_registration`'s contract.

    A predicate, not a refusal: the last observation either way, and the caller
    words what `False` means. The final sleep is clipped to the deadline, so
    `wait_s` is the real bound and not `wait_s + poll_s`.
    """
    deadline = now() + wait_s
    while True:
        if probe(address, probe_timeout_s):
            return True
        remaining = deadline - now()
        if remaining <= 0:
            return False
        sleep(min(poll_s, remaining))


def await_engine(
    compose_path: Path,
    address: str,
    *,
    run: Runner,
    ready: Probe,
    now: Callable[[], float],
    sleep: Callable[[float], None],
    wait_s: float,
    poll_s: float = DEFAULT_POLL_S,
) -> str | None:
    """Wait, bounded, for the engine's Temporal. `None`, or why it is not there.

    A container that has stopped is not waited for: nothing starts it again.
    """
    stopped = False

    def settled(at: str, timeout_s: float) -> bool:
        nonlocal stopped
        if ready(at, timeout_s):
            return True
        with contextlib.suppress(OperatorError):  # not known to have stopped
            stopped = not service_running(compose_path, run=run)
        return stopped

    answered = await_address(
        address, wait_s=wait_s, poll_s=poll_s, now=now, sleep=sleep, probe=settled
    )
    if stopped:
        return f"the engine container stopped before it answered on {address}"
    if not answered:
        return f"the engine container did not answer on {address} within {wait_s:g}s"
    return None


def verify_through_engine(
    compose_path: Path,
    *,
    run: Runner,
    emit: Callable[[str], None] = print,
) -> int:
    """Run the verify battery *inside* the engine and pass its output through.

    R8, whole: stdout emitted unaltered under a header naming where it came
    from, the exit code returned as the verdict, nothing here reading the words.
    The renderer on the other side emits free text, so parsing it would be a
    contract whose failure mode is not an error but a skew that reports success.
    """
    result = run(compose_argv(compose_path, "exec", "-T", SERVICE_NAME, *ENGINE_VERIFY_ARGV))
    emit("")
    emit(
        f"verifying the control plane inside the engine container "
        f"(`{SERVICE_NAME}`), which is where the factory will actually run:"
    )
    emit(result.out)
    return result.code


def _export_lines(values: Mapping[str, str]) -> list[str]:
    return [f"  export {name}={shlex.quote(value)}" for name, value in values.items()]


def host_settings(project: ContainerProject, *, run: Runner) -> str:
    """What this host's shell needs in order to read the engine just verified.

    Compared with what the engine really has. A `.env` or compose file the
    operator changed is kept as it is, and an engine left running keeps what it
    was started with; in either case the project's own paths would be an empty
    file, or another tier's, presented as the engine's.
    """
    stores = {
        a.name: a.value for a in project.env_assignments if a.name in STORE_FILES
    }
    try:
        started = engine_environment(
            project.directory / COMPOSE_NAME, (*stores, _NAMESPACE), run=run
        )
    except OperatorError as error:
        return f"where the engine keeps its verdicts and usage is not known: {error}"

    elsewhere = [name for name in stores if started.get(name) != stores[name]]
    if elsewhere:
        lines = [
            "the engine is running without these settings, so it does not keep all "
            "its verdicts, usage and worktrees where this install puts them. What it "
            "writes to a path with no mount is lost with its container:",
            *(
                f"  {name}={stores[name]}  (it has {started.get(name) or 'none'})"
                for name in elsewhere
            ),
            f"Put those lines in {project.directory / ENV_NAME} and the names in the "
            f"`environment:` list of {project.directory / COMPOSE_NAME}, where they "
            "are missing. Then, once no build is in flight, re-run `ergane install`.",
        ]
    else:
        lines = [
            "the engine keeps its verdicts, usage and worktrees at these paths. "
            "`ergane` commands on this host read them there once your shell has:",
            *_export_lines(stores),
        ]

    # Only what this shell sets and the engine does not share: unset, the
    # commands take both from the config the project was generated from.
    dialled = {_ADDRESS: published_address(project), _NAMESPACE: started.get(_NAMESPACE)}
    others = {
        name: value
        for name, value in dialled.items()
        if value
        and os.environ.get(name)
        and os.environ[name].replace("localhost", "127.0.0.1") != value
    }
    if others:
        lines += [
            "",
            "this shell points `ergane` at another Temporal than the engine's. To "
            "reach the engine it needs:",
            *_export_lines(others),
        ]
    return "\n".join(lines)


def bring_up_and_verify(
    project: ContainerProject,
    *,
    run: Runner | None = None,
    probe: Probe | None = None,
    ready: Probe | None = None,
    now: Callable[[], float] | None = None,
    sleep: Callable[[float], None] | None = None,
    emit: Callable[[str], None] = print,
    wait_s: float = DEFAULT_READINESS_WAIT_S,
    poll_s: float = DEFAULT_POLL_S,
    left_running: str | None = None,
) -> None:
    """Preflight, up, wait, verify — and leave the engine up whatever happens.

    `left_running` says why an engine that already answers must keep its
    container. It is verified as it is, with no `up`, which could replace it.

    Raises `OperatorError` on every failure path, each naming a remedy, and
    returns `None` only when the engine is up and its own verify agreed.
    """
    runner = _run_compose if run is None else run
    port_probe = _probe_address if probe is None else probe

    compose_path = project.directory / COMPOSE_NAME
    address = preflight(project, run=runner, probe=port_probe)

    if left_running is not None:
        emit(left_running)
    else:
        emit(f"bringing the engine container up from {compose_path}...")
        bring_up(compose_path, run=runner)

        emit(f"waiting up to {wait_s:g}s for the engine to answer on {address}...")
        missing = await_engine(
            compose_path,
            address,
            run=runner,
            ready=_probe_temporal if ready is None else ready,
            now=time.monotonic if now is None else now,
            sleep=time.sleep if sleep is None else sleep,
            wait_s=wait_s,
            poll_s=poll_s,
        )
        if missing is not None:
            raise OperatorError(
                f"{missing}. It was left as it is, so that it can be diagnosed — "
                "nothing was stopped or removed.\n"
                f"  remedy: `docker compose -f {compose_path} logs {SERVICE_NAME}`, "
                "then re-run `ergane install`, which converges. `ergane uninstall` "
                "takes it down when you are done.",
                code=EXIT_USER,
            )

    if verify_through_engine(compose_path, run=runner, emit=emit) != 0:
        raise OperatorError(
            "the engine container came up, and its own verify reported "
            "failures. It is still running, deliberately, so they can be "
            "reproduced against it — nothing was stopped or removed.\n"
            "  remedy: the findings above name what did not answer; re-run "
            "`ergane install` to change the answers behind them (it "
            f"converges), or `docker compose -f {compose_path} logs "
            f"{SERVICE_NAME}` for what the engine said. `ergane uninstall` "
            "takes it down when you are done.",
            code=EXIT_USER,
        )

    emit("")
    emit(host_settings(project, run=runner))
