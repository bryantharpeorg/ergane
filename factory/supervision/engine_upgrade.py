"""105-US4: `ergane engine upgrade` — drain, replace, verify through, reclaim old images.

All docker interaction is behind one injectable seam.  The default runner uses
`docker compose` against the generated project directory; tests pass a fake.
"""

from __future__ import annotations

import dataclasses
import os
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Protocol, Sequence

import yaml

from factory.cli.errors import EXIT_USER, OperatorError
from factory.controlplane.verify import verify_controlplane
from factory.mergequeue.models import Finding
from factory.registry import resolve_state_home
from factory.supervision import container_engine
from factory.supervision.container_manifest import (
    OLD_STORE_FOLDERS,
    compose_was_edited,
    keeps_stores_inside,
    own_image,
    pending_changes,
    retarget_project,
)
from factory.supervision.container_project import (
    STORE_FILES,
    ContainerProject,
    split_image_reference,
    subscription_notices,
)
from factory.supervision.engine_identity import (
    IMAGE_REPOSITORY,
    cli_version,
    image_reference,
    read_identity,
)
from factory.supervision.units import CommandResult, supervision_home
from factory.versioning import OpenEpic


#: Directory name under the supervision home where `ergane install` (spec 104)
#: writes the engine container project.  Ruling R1 in 104's plan.
CONTAINER_PROJECT_DIRNAME = "container"

#: The compose file the project is required to contain.
COMPOSE_NAME = "compose.yaml"

#: The finding that carries what the battery said inside the new engine.
INSIDE_CHECK = "engine container"


class DockerSeam(Protocol):
    """One injectable seam for every docker interaction (FR-020)."""

    def stop(self) -> None: ...
    def start(self, image_reference: str, *, env: dict[str, str] | None = None) -> None: ...
    def verify(self) -> tuple[list[Finding], int]: ...
    def list_images(self) -> list[str]: ...
    def remove_image(self, ref: str) -> None: ...


@dataclasses.dataclass(frozen=True)
class UpgradeReport:
    """What the upgrade did, and whether the new engine is degraded."""

    degraded: bool
    forced: bool
    findings: tuple[Finding, ...]
    notes: tuple[str, ...]


@dataclasses.dataclass(frozen=True)
class _RetentionDecision:
    """Pure decision: which images to remove and what to tell the operator."""

    remove: tuple[str, ...]
    keep: tuple[str, ...]
    notes: tuple[str, ...]


# ---------------------------------------------------------------------------
# Default production runner
# ---------------------------------------------------------------------------


class _ComposeDockerSeam:
    """Default docker seam: `docker compose` against the project directory."""

    def __init__(self, project_dir: Path) -> None:
        self._project_dir = project_dir

    def _compose(
        self, *arguments: str, env: dict[str, str] | None = None
    ) -> CommandResult:
        compose_path = self._project_dir / COMPOSE_NAME
        argv = ["docker", "compose", "-f", str(compose_path), *arguments]
        finished = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            check=False,
            cwd=str(self._project_dir),
            env={**container_engine.compose_environment(compose_path), **(env or {})},
        )
        return CommandResult(finished.returncode, finished.stdout + finished.stderr)

    def stop(self) -> None:
        result = self._compose("down")
        if result.code != 0:
            raise OperatorError(
                f"`docker compose down` failed for the engine container project "
                f"at {self._project_dir} (exit {result.code}). Compose said:\n"
                f"{result.out.strip()}"
            )

    def start(self, image_reference: str, *, env: dict[str, str] | None = None) -> None:
        env = dict(env) if env else {}
        env.setdefault("ERGANE_VERSION", image_reference.rsplit(":", 1)[-1])
        result = self._compose("up", "-d", "--no-build", env=env)
        if result.code != 0:
            raise OperatorError(
                f"`docker compose up -d` failed for the engine container project "
                f"at {self._project_dir} (exit {result.code}). Compose said:\n"
                f"{result.out.strip()}"
            )

    def verify(self) -> tuple[list[Finding], int]:
        """Run the `install --verify` battery on this host and inside the engine.

        On the host for its `engine` finding, which `degraded` reads. Inside the
        engine for everything about the new image, its `gh` above all: the
        host's answers say nothing of what the container ships.
        """
        inside = self._verify_inside()
        findings, code = verify_controlplane()
        return [*findings, inside], code if inside.passed else EXIT_USER

    def _verify_inside(self) -> Finding:
        """The battery's verdict in the engine, its output passed through."""
        compose_path = self._project_dir / COMPOSE_NAME
        address = _published_address(compose_path)
        missing = None
        if address is not None:
            missing = container_engine.await_engine(
                compose_path,
                address,
                run=container_engine._run_compose,
                ready=container_engine._probe_temporal,
                now=time.monotonic,
                sleep=time.sleep,
                wait_s=container_engine.DEFAULT_READINESS_WAIT_S,
            )
        if missing is not None:
            return Finding(
                check=INSIDE_CHECK,
                passed=False,
                detail=(
                    f"{missing}, so nothing inside it was checked; it was left as it "
                    f"is, and `docker compose -f {compose_path} logs` says what it did"
                ),
            )
        code = container_engine.verify_through_engine(
            compose_path, run=container_engine._run_compose
        )
        if code == 0:
            detail = "`ergane install --verify` passed inside the new engine"
        else:
            detail = (
                "`ergane install --verify` failed inside the new engine "
                f"(exit {code}); what it found is printed above"
            )
        return Finding(check=INSIDE_CHECK, passed=code == 0, detail=detail)

    def list_images(self) -> list[str]:
        result = subprocess.run(
            ["docker", "images", "--format", "{{.Repository}}:{{.Tag}}"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise OperatorError(
                f"`docker images` failed (exit {result.returncode}). Docker said:\n"
                f"{result.stdout.strip()}{result.stderr.strip()}"
            )
        return [line.strip() for line in result.stdout.splitlines() if line.strip()]

    def remove_image(self, ref: str) -> None:
        result = subprocess.run(
            ["docker", "rmi", ref],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise OperatorError(
                f"`docker rmi {ref}` failed (exit {result.returncode}). Docker said:\n"
                f"{result.stdout.strip()}{result.stderr.strip()}"
            )


# ---------------------------------------------------------------------------
# Project resolution
# ---------------------------------------------------------------------------


def _project_directory() -> Path:
    """Where the generated compose project is expected to live.

    Derived from `supervision_home() / "container"` per 104 plan ruling R1.
    `ERGANE_COMPOSE_PROJECT` is honoured only as an operator override; nothing
    sets it and the refusal does not ask the operator to set it (trap 25).
    When 104 lands, this can delegate to `container_project.installed_project()`.
    """
    env_override = os.environ.get("ERGANE_COMPOSE_PROJECT")
    if env_override:
        return Path(env_override)
    return supervision_home() / CONTAINER_PROJECT_DIRNAME


def _require_project(directory: Path) -> None:
    """Refuse with the directory and the right remedy when the project is absent."""
    if not directory.is_dir():
        raise OperatorError(
            f"no engine container project at {directory}: "
            "run `ergane install` to generate it before upgrading the engine."
        )
    compose = directory / COMPOSE_NAME
    if not compose.is_file():
        raise OperatorError(
            f"engine container project at {directory} has no {COMPOSE_NAME}: "
            "run `ergane install` to generate it before upgrading the engine."
        )


# ---------------------------------------------------------------------------
# Drain decision
# ---------------------------------------------------------------------------


def _drain_refusal(open_epics: Sequence[OpenEpic]) -> str:
    """The refusal sentence for in-flight work, shaped like units.py:791-797."""
    ids = sorted(epic.epic_id for epic in open_epics)
    return (
        f"refusing to upgrade the engine while {', '.join(ids)} is in flight: "
        "stopping the engine mid-epic strands the attempt it is running; "
        "let it land, or kill it first, or pass `--force` to proceed anyway"
    )


def epics_on_the_engine(
    compose_path: Path,
    *,
    run: container_engine.Runner,
    ready: container_engine.Probe,
) -> tuple[OpenEpic, ...]:
    """The epics open on the engine this project has running; none if none runs.

    That engine is asked, at the port Docker publishes for it and in the namespace
    it was started with. The Temporal this shell dials may be another tier's.
    Raises where the answer cannot be had, because an unread list is not an empty
    one: a Temporal that is silent may be starting, or overloaded by a build.
    """
    if not container_engine.service_running(compose_path, run=run):
        return ()
    address = container_engine.running_address(compose_path, run=run)
    if address is None:
        raise OperatorError("Docker names no port of the engine's Temporal here")
    if not ready(address, container_engine.DEFAULT_PROBE_TIMEOUT_S):
        raise OperatorError(f"the engine's Temporal does not answer on {address}")

    from factory.controlplane.resolve import TemporalTarget
    from factory.notify.service import DEFAULT_TEMPORAL_NAMESPACE, TEMPORAL_NAMESPACE_ENV
    from factory.supervision import units

    source = "the running engine container"
    started = container_engine.engine_environment(
        compose_path, (TEMPORAL_NAMESPACE_ENV,), run=run
    )
    namespace = started.get(TEMPORAL_NAMESPACE_ENV) or DEFAULT_TEMPORAL_NAMESPACE
    return units._open_epics(TemporalTarget(address, source, namespace, source))


def refuse_to_replace_a_busy_engine(
    project: ContainerProject,
    *,
    run: container_engine.Runner,
    ready: container_engine.Probe,
) -> str | None:
    """Raise when applying this project would end a build the engine is running, or
    discard the only records of the builds it ran.

    Asked before the project is written, so a refusal changes nothing.

    With no project file to change there is nothing to refuse, but `docker compose
    up -d` can still replace the container: it does so for a rebuilt image, an
    edit by hand, a project an earlier install wrote and could not start, and any
    other TERM or token in this shell, both of which the project passes on.
    So the answer is then the sentence that says why the engine is left running,
    and the caller must not run `up`. `None` means that `up` ends no build.
    """
    compose_path = project.directory / COMPOSE_NAME
    if not compose_path.is_file():
        return None
    try:
        building = sorted(
            epic.epic_id
            for epic in epics_on_the_engine(compose_path, run=run, ready=ready)
        )
    except Exception as error:  # noqa: BLE001 - whatever stopped it, it was not read
        reason = (
            f"what it is building could not be read ({type(error).__name__}: {error})"
        )
    else:
        if not building:
            _refuse_to_discard_records(project, run=run)
            return None
        reason = (
            f"{', '.join(building)} is in flight, and replacing the engine "
            "strands the attempt it is running"
        )

    anyway = _stop_it_first(compose_path)
    if pending_changes(project):
        raise OperatorError(
            f"refusing to replace the running engine: {reason}. Its project at "
            f"{project.directory} was not changed. Once no build is in flight, re-run "
            f"`ergane install`. {anyway}"
        )
    return (
        f"the running engine was left as it is: {reason}. If its image, its project "
        "or this shell's settings changed since it started, re-run `ergane install` "
        f"once no build is in flight. {anyway}"
    )


def _stop_it_first(compose_path: Path) -> str:
    return (
        f"To replace it anyway, stop it first with "
        f"`docker compose -f {compose_path} stop`"
    )


def _refuse_to_discard_records(
    project: ContainerProject, *, run: container_engine.Runner
) -> None:
    """Raise when a container that holds its own records is there to be replaced.

    Whatever this project would change. A compose file edited by hand is kept, but
    the container is still replaced for a new version in `.env`; and through 0.9.0 no
    engine started unless somebody had taken `PATH` out of that file, so an edited
    one is the likeliest to hold records at all.
    """
    compose_path = project.directory / COMPOSE_NAME
    if keeps_stores_inside(project.directory) and container_engine.container_exists(
        compose_path, run=run
    ):
        raise OperatorError(
            f"refusing to replace the engine container of {project.directory}: it "
            "keeps its verdicts and usage inside itself, as every project did that an "
            "older Ergane generated, and they would be lost with it. Its project was "
            f"not changed. {_keep_the_records(compose_path)}"
        )


def _keep_the_records(compose_path: Path) -> str:
    """How to get past an engine that keeps its records in its container."""
    compose = f"docker compose -f {compose_path}"
    copied = (
        f"Once no build is in flight, copy {' and '.join(OLD_STORE_FOLDERS)} out of "
        "it if you want them, each with "
        f"`{compose} cp {container_engine.SERVICE_NAME}:<folder> <where to>`, and "
        f"remove the container with `{compose} down`. Then "
    )
    if compose_was_edited(compose_path.parent):
        return (
            f"{copied}add {', '.join(STORE_FILES)} to the `environment:` list in "
            f"{compose_path}, which `ergane install` keeps as it is because it was "
            "edited by hand, and run `ergane install`. That puts the new engine's "
            "records on a mount"
        )
    return (
        f"{copied}run `ergane install`, which generates the project again for this "
        "CLI's version and puts the new engine's records on a mount"
    )


def _published_address(compose_path: Path) -> str | None:
    """Where the engine of a project on disk answers, or `None` if nowhere."""
    document = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    ports = document["services"][container_engine.SERVICE_NAME].get("ports") or ()
    return container_engine.host_address(str(port) for port in ports)


# ---------------------------------------------------------------------------
# Retention decision (pure)
# ---------------------------------------------------------------------------


def _numeric_release_tag(image: str) -> tuple[int, int, int] | None:
    """Parse an exact-repository numeric major.minor.patch release tag."""
    prefix = f"{IMAGE_REPOSITORY}:"
    if not image.startswith(prefix):
        return None

    tag = image.rsplit(":", 1)[-1]
    components = tag.split(".")
    if len(components) != 3 or not all(component.isdigit() for component in components):
        return None
    return tuple(int(component) for component in components)


def _retention_decision(
    images: Sequence[str],
    *,
    target_image: str,
    previous_image: str | None,
) -> _RetentionDecision:
    """Which images to remove, purely (deploy.py:168-202 pattern).

    Never the target (newly-started) version.  Never the immediately previous
    version.  Unknown is not zero: if the identity record does not name the image
    that was running, nothing is removed.
    """
    if previous_image is None:
        return _RetentionDecision(
            remove=(),
            keep=tuple(images),
            notes=(
                "could not read which image was running from the identity record; "
                "keeping every local image",
            ),
        )

    target_release = _numeric_release_tag(target_image)
    previous_release = _numeric_release_tag(previous_image)
    if target_release is None or previous_release is None:
        return _RetentionDecision(
            remove=(),
            keep=tuple(images),
            notes=(
                "target or previous image is not a recognized numeric release; "
                "keeping every local image",
            ),
        )

    remove: list[str] = []
    keep: list[str] = []
    for image in images:
        if image in {target_image, previous_image}:
            keep.append(image)
            continue

        release = _numeric_release_tag(image)
        if release is None or release >= previous_release:
            keep.append(image)
            continue

        remove.append(image)

    notes: list[str] = [
        f"keeping target image {target_image}",
        f"keeping previous image {previous_image}",
    ]
    if remove:
        notes.append(f"removing {len(remove)} older image(s): {', '.join(remove)}")

    return _RetentionDecision(
        remove=tuple(remove),
        keep=tuple(keep),
        notes=tuple(notes),
    )


# ---------------------------------------------------------------------------
# Public entry
# ---------------------------------------------------------------------------


def upgrade(
    *,
    force: bool = False,
    open_epics: Callable[[], Sequence[OpenEpic]] | None = None,
    docker: DockerSeam | None = None,
    _state_home: Path | str | None = None,
) -> UpgradeReport:
    """Upgrade the engine container to the CLI's pinned image version.

    Refuses while work is in flight unless ``force`` is true.  Stops the running
    engine, starts the new pinned image, verifies through it, and reaps images
    older than the previous version.  Before anything disruptive it validates
    the generated project's ownership and retargets the persisted image and
    version declarations, so a refusal or persistence failure leaves the prior
    project untouched (spec 174 US2).
    """
    project_dir = _project_directory()
    if open_epics is None:
        _require_project(project_dir)
        compose_path = project_dir / COMPOSE_NAME
        try:
            epics = epics_on_the_engine(
                compose_path,
                run=container_engine._run_compose,
                ready=container_engine._probe_temporal,
            )
        except OperatorError as error:
            raise OperatorError(
                "refusing to upgrade the engine: what it is building could not be "
                f"read ({error}). {_stop_it_first(compose_path)}",
                code=error.code,
            ) from error
    else:
        epics = tuple(open_epics())
    if epics and not force:
        raise OperatorError(_drain_refusal(epics))

    _require_project(project_dir)

    target_version = cli_version()
    target_image = image_reference(target_version)

    own = own_image(project_dir)
    if own is not None:
        theirs = f"{split_image_reference(own)[0]}:{target_version}"
        raise OperatorError(
            f"the engine at {project_dir} runs an image of your own, {own}, and this "
            f"command would replace it with {target_image}, which has none of what "
            f"yours adds. Rebuild yours from the engine image of {target_version} as "
            f"{theirs}. Then, once no build is in flight, run "
            f"`ergane install --engine-image {theirs}`"
        )

    if keeps_stores_inside(project_dir):
        raise OperatorError(
            f"the engine at {project_dir} keeps its verdicts and usage inside its "
            "container, as every project did that an older Ergane generated. This "
            "command replaces the container and changes only the image it runs, so "
            "the old records would be lost and the new engine would lose its own the "
            f"same way. {_keep_the_records(project_dir / COMPOSE_NAME)}"
        )

    if docker is None:
        docker = _ComposeDockerSeam(project_dir)

    state_home = _state_home or resolve_state_home()
    identity = read_identity(state_home)
    previous_image = identity.image_reference if identity is not None else None

    notes: list[str] = []
    if force and epics:
        notes.append(
            f"proceeding with upgrade despite {', '.join(epic.epic_id for epic in epics)} in flight"
        )

    # Ownership is not bypassable: `force` reaches the in-flight-work refusal
    # only, so no force is passed here.  Refusals and persistence failures
    # leave the project bytes untouched and stop before docker.stop (FR-007,
    # FR-008).
    retargeted = retarget_project(
        project_dir, image=target_image, version=target_version
    )
    if retargeted.retargeted:
        notes.append(
            f"retargeted {', '.join(retargeted.retargeted)} to {target_image}"
        )
    else:
        notes.append(f"project at {project_dir} already selects {target_image}")

    # Compose takes the token from this shell, so an upgrade run without it takes
    # the login away from the engine that had it. Said here as install says it.
    notes += subscription_notices()

    docker.stop()

    # The new engine needs ERGANE_VERSION set so compose.reference.yaml:10 resolves
    # the image tag it was pinned to (trap 9).
    docker.start(target_image, env={"ERGANE_VERSION": target_version})

    findings, _verify_exit = docker.verify()
    findings = list(findings)

    # `degraded` is keyed on the engine finding alone (FR-019).
    engine_finding = next((f for f in findings if f.check == "engine"), None)
    degraded = False if engine_finding is None else not engine_finding.passed
    engine_verified = engine_finding is not None and engine_finding.passed

    local_images = docker.list_images() if engine_verified else ()
    retention = _retention_decision(
        local_images,
        target_image=target_image,
        previous_image=previous_image,
    )

    for note in retention.notes:
        notes.append(note)

    for image in retention.remove:
        docker.remove_image(image)

    return UpgradeReport(
        degraded=degraded,
        forced=force,
        findings=tuple(findings),
        notes=tuple(notes),
    )
