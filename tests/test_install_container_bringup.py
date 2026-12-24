"""104-US5: `ergane install` end to end onto the engine container.

*The engine container* is the Docker container `ergane install` brings up —
never bwrap's sandbox, never "a container of specs".

`tests/test_container_engine.py` proves each step; this module proves the
**order**, through the real `install_command` and the real interview — because
every step is correct in isolation and wrong in the wrong place: personas before
the engine that reads them comes up (R3), the project resolved before the sudo
prompt (R10), the profile decided before a byte is written (104-US4), and the
port preflighted before `compose up` (trap 6).

Gateway mode (trap 2): in `direct` mode `_interview_personas` asks nothing, so it
would leave the persona step out of the order proven here.

**Seam capture** (traps 11 and 14): the daemon predicate, the compose runner,
the port probe and the privileged runner are all injected, so no daemon is
contacted, no container started and no kernel policy touched. The verify output
the stubbed engine "prints" is this file's fixture text.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Sequence

import pytest
import yaml

import factory.cli.install as install_module
from factory.cli.errors import EXIT_OK, EXIT_USER
from factory.cli.install import ENGINE_CONTAINER
from factory import registry
from factory.supervision import (
    container_engine,
    container_profile,
    container_project,
    units,
)
from factory.supervision.container_manifest import installed_project
from factory.supervision.container_project import (
    APPARMOR_ARTIFACT,
    COMPOSE_NAME,
    SECCOMP_ARTIFACT,
    SERVICE_NAME,
    STORE_FILES,
    project_dir,
)
from factory.supervision.engine_identity import cli_version
from factory.supervision.units import CommandResult
from factory.versioning import OpenEpic

from tests.test_container_engine import FIXTURE_VERIFY_OUTPUT, settings_reply

# 033's walkthrough harness, imported rather than rebuilt.
from tests.test_ergane_install_walkthrough import (  # noqa: F401
    Run,
    ScriptedPrompter,
    _answers,
    config_path,
    walkthrough,
)

#: The one answer this story adds to a gateway interview after US1's: consent to
#: the AppArmor load, which defaults to yes (104-US4, trap 7).
CONSENT = "y"


@pytest.fixture
def engine_host(
    tmp_path: Path, config_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """A scratch host shaped like a real one, and relocated off `~`.

    Both details are the mount guard (trap 4), not hygiene: config and personas
    share one `~/.config/ergane`, because the project mounts the config
    *directory*; and the state home is off `~` (trap 5), so a path copied from
    the reference rather than resolved cannot pass.
    """
    home = tmp_path / "home"
    config_dir = home / ".config" / "ergane"
    state_home = tmp_path / "state"
    for directory in (config_dir, state_home / "ergane"):
        directory.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("ERGANE_STATE_HOME", str(state_home))
    monkeypatch.delenv("FACTORY_STATE_HOME", raising=False)
    for name in ("ERGANE_CONFIG_PATH", "FACTORY_CONFIG_PATH"):
        monkeypatch.setenv(name, str(config_dir / "config.toml"))
    for name in ("ERGANE_PERSONAS_PATH", "FACTORY_PERSONAS_PATH"):
        monkeypatch.setenv(name, str(config_dir / "personas.yaml"))
    return state_home


#: Where Docker says the running engine is published. No config names it.
ENGINE_ANSWERS_AT = "127.0.0.1:41999"


def _env_on_disk() -> dict[str, str]:
    path = project_dir() / ".env"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    return dict(line.partition("=")[::2] for line in text.splitlines() if "=" in line)


class Recorder:
    """One ordered log of everything the install did through a seam — a single
    list, because the claim under test is *order* across seams."""

    def __init__(
        self, verify: CommandResult, ps_running: bool, answers_before_up: bool
    ) -> None:
        self.events: list[str] = []
        self.compose: list[tuple[str, ...]] = []
        self.verify = verify
        self.ps_running = ps_running
        self.answers_before_up = answers_before_up

    def probe(self, address: str, timeout_s: float) -> bool:
        """The port seam, answering the way a real one would: silent until the
        engine is up, unless something already held the port — which is the
        difference between a collision and a re-entry."""
        return self.answers_before_up or "compose up" in self.events

    def run_compose(self, argv: Sequence[str]) -> CommandResult:
        verb = argv[4] if len(argv) > 4 else ""
        self.compose.append(tuple(argv))
        self.events.append(f"compose {verb}")
        # The engine has what compose reads out of the `.env` on disk.
        settings = settings_reply(argv, _env_on_disk())
        if settings is not None:
            return settings
        if verb == "port":
            return CommandResult(0, f"{ENGINE_ANSWERS_AT}\n")
        if verb == "exec":
            return self.verify
        if verb == "ps":
            return CommandResult(0, SERVICE_NAME if self.ps_running else "")
        return CommandResult(0, "")

    def run_privileged(self, argv: Sequence[str]) -> Any:
        self.events.append("apparmor_parser")
        return container_profile.PrivilegedResult(0, "", "")

    def personas(self, prompter: Any, document: Any, personas_path: Path) -> None:
        self.events.append("personas")


@pytest.fixture
def engine(
    monkeypatch: pytest.MonkeyPatch, engine_host: Path
) -> Callable[..., Recorder]:
    """Close every seam this path would reach through, and record — a factory,
    so a test chooses the verify result and whether the port already answers."""

    def install(
        *,
        verify: CommandResult,
        port_answers: bool = False,
        ps_running: bool = False,
    ) -> Recorder:
        recorder = Recorder(verify, ps_running, port_answers)
        monkeypatch.setattr(
            install_module, "_docker_daemon_available", lambda *_a, **_k: True
        )
        monkeypatch.setattr(container_engine, "_run_compose", recorder.run_compose)
        monkeypatch.setattr(container_engine, "_probe_address", recorder.probe)
        monkeypatch.setattr(container_engine, "_probe_temporal", recorder.probe)
        monkeypatch.setattr(units, "_open_epics", lambda _target: ())
        monkeypatch.setattr(
            container_profile, "_run_privileged", recorder.run_privileged
        )
        # 103's persona step reaches the gateway for real; stubbed with a
        # *recorder* rather than a no-op, so R3's ordering claim stays provable.
        monkeypatch.setattr(install_module, "_interview_personas", recorder.personas)
        return recorder

    return install


def _verbs(recorder: Recorder) -> list[str]:
    return [argv[4] for argv in recorder.compose if len(argv) > 4]


# --- T041 (US5-S1): the whole path, in order ---


def test_choosing_the_container_generates_consents_writes_ups_waits_and_verifies(
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
    engine_host: Path,
    config_path: Path,
) -> None:
    """US5-S1: one interview, and the six acts in the one order that works."""
    recorder = engine(verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT))

    run, prompter = walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])

    assert run.code == EXIT_OK, run.stdout + run.stderr

    # R3 and trap 6 as one ordered claim: personas, then the privileged act,
    # then the project up — and nothing up before the port was preflighted.
    assert recorder.events == [
        "personas", "apparmor_parser", "compose up", "compose exec", "compose exec",
    ]

    # On disk under the relocated state home: four generated files, remembered.
    directory = project_dir()
    assert directory == engine_host / "ergane" / "supervision" / "container"
    installed = installed_project()
    assert installed is not None
    assert set(installed.files) == {
        "compose.yaml",
        ".env",
        SECCOMP_ARTIFACT,
        APPARMOR_ARTIFACT,
    }

    # Up from the project just written, and verified *inside* it.
    assert recorder.compose[0] == (
        "docker", "compose", "-f", str(installed.compose_path), "up", "-d",
    )
    assert recorder.compose[1][-4:] == (SERVICE_NAME, "ergane", "install", "--verify")

    # The engine's own words, verbatim, under a header naming their side.
    assert FIXTURE_VERIFY_OUTPUT in run.stdout
    assert "engine container" in run.stdout
    # The consent prompt was asked once, and defaulted to yes (trap 7).
    consent = [a for a in prompter.asked if "AppArmor" in a.prompt]
    assert len(consent) == 1 and consent[0].default == "y"


def test_the_install_names_the_personas_the_engine_has_no_login_for(
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
    engine_host: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The engine mounts no login, so a subscription persona fails at its first
    dispatch. The operator hears it here, before the engine is brought up."""
    from tests.test_container_project import SUBSCRIPTION_PERSONAS

    registry = engine_host.parent / "home" / ".config" / "ergane" / "personas.yaml"
    registry.write_text(SUBSCRIPTION_PERSONAS, encoding="utf-8")
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    engine(verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT))

    run, _prompter = walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])

    assert run.code == EXIT_OK, run.stdout + run.stderr
    before_verify = run.stdout.partition(FIXTURE_VERIFY_OUTPUT)[0]
    assert "sub-builder" in before_verify and "CLAUDE_CODE_OAUTH_TOKEN" in before_verify
    assert "sub-reviewer" in before_verify


def test_the_host_side_verify_never_runs_on_the_container_path(
    monkeypatch: pytest.MonkeyPatch,
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
) -> None:
    """R8: the battery runs in the engine, and its exit code is the verdict.

    The host's own `verify_controlplane` is a detonator here, so a path still
    reaching for it fails rather than verifying the wrong side of the mount; and
    this engine emits text no findings parser could read, exits 0, and passes.
    """

    def _detonate(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("the container path must not verify on the host")

    monkeypatch.setattr(install_module, "verify_controlplane", _detonate)
    unreadable = "ergane 9.9.9 :: subsystems nominal (schema v4)\n"
    recorder = engine(verify=CommandResult(0, unreadable))

    run, _prompter = walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])

    assert run.code == EXIT_OK, run.stdout + run.stderr
    assert unreadable in run.stdout
    assert _verbs(recorder) == ["up", "exec", "exec"]


# --- T041 (US5-S2): the failing verify, through the CLI ---


def test_a_failing_verify_ends_the_install_nonzero_with_the_engine_still_up(
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
) -> None:
    """US5-S2: nonzero, a named remedy, and nothing taken down."""
    recorder = engine(verify=CommandResult(1, FIXTURE_VERIFY_OUTPUT))

    run, _prompter = walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])

    assert run.code == EXIT_USER
    assert FIXTURE_VERIFY_OUTPUT in run.stdout  # the findings reached them first
    assert "still running" in run.stderr
    assert "ergane uninstall" in run.stderr
    assert _verbs(recorder) == ["up", "exec"]
    assert not [v for v in _verbs(recorder) if v in ("down", "stop", "rm", "kill")]
    # And the project is still on disk, which is what makes the re-run converge.
    assert installed_project() is not None


# --- T041 (US5-S3): re-entry against the stack the previous test left ---


def test_a_second_install_against_a_half_up_stack_converges(
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
) -> None:
    """US5-S3: same answers, same host, engine already up — and it converges.

    Every generated file already on disk, a port already answering, a service
    `ps` reports running — and none of them is an error.
    """
    first = engine(verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT))
    run_one, _ = walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])
    assert run_one.code == EXIT_OK, run_one.stdout + run_one.stderr
    before = installed_project()
    assert before is not None
    written = {
        name: (before.directory / name).read_bytes() for name in before.files
    }

    # Now the stack is half up: the port answers, and `ps` reports the answer
    # is our own service — which is the branch that decides converge or refuse.
    second = engine(
        verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT),
        port_answers=True,
        ps_running=True,
    )

    run_two, _ = walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])

    assert run_two.code == EXIT_OK, run_two.stdout + run_two.stderr
    # The preflight asked `ps`, recognised our own service and let `up` through.
    # Asked before the project is written and again just before `up`; between the
    # two the engine is asked what it is building, which is nothing.
    assert _verbs(second) == ["ps", "ps", "port", "exec", "ps", "up", "exec", "exec"]
    # Byte-identical: a converged install stops touching the directory.
    after = installed_project()
    assert after is not None
    assert after.files == before.files
    assert {name: (after.directory / name).read_bytes() for name in after.files} == written
    assert "already current" in run_two.stdout
    assert first.events[0] == second.events[0] == "personas"


# --- a build in flight --------------------------------------------------------


def _changed_project_over_a_running_engine(
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
    repo: Path,
) -> tuple[Recorder, bytes]:
    """An engine that came up from a project the next install will not generate."""
    engine(verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT))
    walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])
    repo.mkdir()
    registry.register("joined-since", repo)
    before = (project_dir() / COMPOSE_NAME).read_bytes()
    recorder = engine(
        verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT), port_answers=True, ps_running=True
    )
    return recorder, before


def _one_open(_target: Any) -> Any:
    return (OpenEpic("epic-042-a-spec"),)


def _no_reading(_target: Any) -> Any:
    raise RuntimeError("nothing answered there")


@pytest.mark.parametrize(
    ("open_epics", "said"),
    [(_one_open, "epic-042-a-spec"), (_no_reading, "nothing answered there")],
    ids=["one-open", "unreadable"],
)
def test_a_changed_project_does_not_replace_an_engine_that_is_building(
    open_epics: Callable[[Any], Any],
    said: str,
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`up -d` recreates the container, and every attempt inside it dies."""
    recorder, before = _changed_project_over_a_running_engine(
        walkthrough, engine, tmp_path / "joined"
    )
    monkeypatch.setattr(units, "_open_epics", open_epics)

    run, _prompter = walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])

    assert run.code == EXIT_USER
    assert said in run.stderr
    assert "up" not in _verbs(recorder)
    assert (project_dir() / COMPOSE_NAME).read_bytes() == before
    # The way through for an operator who means it anyway.
    assert f"docker compose -f {project_dir() / COMPOSE_NAME} stop" in run.stderr


def test_a_changed_project_waits_for_an_engine_whose_temporal_is_silent(
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """It may be starting, or too busy with a build to answer in time."""
    recorder, before = _changed_project_over_a_running_engine(
        walkthrough, engine, tmp_path / "joined"
    )
    monkeypatch.setattr(container_engine, "_probe_temporal", lambda *_args: False)

    run, _prompter = walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])

    assert run.code == EXIT_USER
    assert f"does not answer on {ENGINE_ANSWERS_AT}" in run.stderr
    assert "up" not in _verbs(recorder)
    assert (project_dir() / COMPOSE_NAME).read_bytes() == before


def test_a_changed_project_replaces_an_engine_that_is_not_building(
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
    tmp_path: Path,
) -> None:
    recorder, before = _changed_project_over_a_running_engine(
        walkthrough, engine, tmp_path / "joined"
    )

    run, _prompter = walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])

    assert run.code == EXIT_OK, run.stdout + run.stderr
    assert "up" in _verbs(recorder)
    assert (project_dir() / COMPOSE_NAME).read_bytes() != before


@pytest.mark.parametrize(
    ("open_epics", "said"),
    [(_one_open, "epic-042-a-spec"), (_no_reading, "nothing answered there")],
    ids=["one-open", "unreadable"],
)
def test_an_unchanged_project_leaves_an_engine_that_is_building_alone(
    open_epics: Callable[[Any], Any],
    said: str,
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Measured: `up -d` from a shell with another TERM recreates the container of
    a project whose files are the same, and so does a rebuilt image."""
    engine(verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT))
    walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])
    recorder = engine(
        verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT), port_answers=True, ps_running=True
    )
    monkeypatch.setattr(units, "_open_epics", open_epics)

    run, _prompter = walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])

    # No file waits to be applied, so the install finishes on the engine there is.
    assert run.code == EXIT_OK, run.stdout + run.stderr
    assert "up" not in _verbs(recorder)
    assert FIXTURE_VERIFY_OUTPUT in run.stdout
    assert "the running engine was left as it is" in run.stdout and said in run.stdout
    assert f"docker compose -f {project_dir() / COMPOSE_NAME} stop" in run.stdout


def test_the_engine_that_is_running_is_the_one_asked(
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A native tier's exports name its own Temporal, and the project on disk may
    be one whose `up` failed. Neither is where the build is."""
    engine(verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT))
    walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])
    recorder = engine(
        verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT), port_answers=True, ps_running=True
    )
    monkeypatch.setenv("TEMPORAL_ADDRESS", "localhost:7233")
    monkeypatch.setenv("TEMPORAL_NAMESPACE", "factory")
    asked: list[Any] = []

    def listed(target: Any) -> Any:
        asked.append((target.address, target.namespace))
        return _one_open(target)

    monkeypatch.setattr(units, "_open_epics", listed)

    walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])

    assert asked == [(ENGINE_ANSWERS_AT, _env_on_disk()["TEMPORAL_NAMESPACE"])]
    assert "up" not in _verbs(recorder)


def _unedited(text: str) -> str:
    return text


def _edited(text: str) -> str:
    return text + "# a line of the operator's own\n"


def _with_a_mount(text: str) -> str:
    return text.replace("    volumes:\n", "    volumes:\n      - /srv/kept:/opt/ergane/.factory\n", 1)


def _with_the_names(text: str) -> str:
    names = "".join(f"      - {name}\n" for name in STORE_FILES)
    return text.replace("    environment:\n", f"    environment:\n{names}", 1)


@pytest.mark.parametrize(
    ("there", "edit", "refused"),
    [
        pytest.param(True, _unedited, True, id="container"),
        pytest.param(False, _unedited, False, id="no-container"),
        pytest.param(True, _edited, True, id="edited"),
        pytest.param(False, _edited, False, id="edited-no-container"),
        pytest.param(True, _with_a_mount, False, id="own-mount"),
        pytest.param(True, _with_the_names, False, id="names-added"),
    ],
)
def test_a_container_with_the_only_copy_of_its_records_is_not_replaced(
    there: bool,
    edit: Callable[[str], str],
    refused: bool,
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An older Ergane kept them in the container's own layer, and the install
    that moves them to a mount discarded them without a word. An edited compose file
    is kept, but its container is still replaced for the new version in `.env`."""
    names = container_project._OPERATIONAL_ENVIRONMENT_NAMES
    older = tuple(name for name in names if name not in STORE_FILES)
    engine(verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT))
    with monkeypatch.context() as as_it_was:
        as_it_was.setattr(container_project, "_OPERATIONAL_ENVIRONMENT_NAMES", older)
        walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])
    compose = project_dir() / COMPOSE_NAME
    as_written = compose.read_text(encoding="utf-8")
    compose.write_text(edit(as_written), encoding="utf-8")
    assert edit is _unedited or compose.read_text(encoding="utf-8") != as_written
    before = compose.read_bytes()
    recorder = engine(verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT))
    # Stopped, as the operator was told to leave it: only `--all` lists it.
    listed = recorder.run_compose

    def run_compose(argv: Sequence[str]) -> CommandResult:
        answer = listed(argv)
        return CommandResult(0, SERVICE_NAME) if there and "--all" in argv else answer

    monkeypatch.setattr(container_engine, "_run_compose", run_compose)

    run, _prompter = walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])

    if refused:
        assert run.code == EXIT_USER
        assert "up" not in _verbs(recorder)
        assert compose.read_bytes() == before
        assert f"docker compose -f {compose} cp {SERVICE_NAME}:" in run.stderr
        assert f"docker compose -f {compose} down" in run.stderr
        # An install writes the four names itself, unless it keeps the file.
        assert (f"add {', '.join(STORE_FILES)} to" in run.stderr) is (edit is _edited)
    else:
        assert run.code == EXIT_OK, run.stdout + run.stderr
        assert "up" in _verbs(recorder)
        written = set(STORE_FILES) <= set(_engine_service()["environment"])
        assert written is (edit in (_unedited, _with_the_names))


# --- the operator's own image -------------------------------------------------


def _engine_service() -> dict[str, Any]:
    document = yaml.safe_load((project_dir() / COMPOSE_NAME).read_text(encoding="utf-8"))
    return document["services"][SERVICE_NAME]


def test_an_own_image_is_asked_for_by_flag_and_kept_by_the_next_install(
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
) -> None:
    """The guide says how to extend the image, and nothing could then run it."""
    own = f"team/ergane-extended:{cli_version()}"
    engine(verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT))

    # Naming an engine image answers where the engine runs, so that is not asked.
    run, prompter = walkthrough(_answers() + [CONSENT], "--engine-image", own)

    assert run.code == EXIT_OK, run.stdout + run.stderr
    assert not [a for a in prompter.asked if a.prompt.startswith("engine backend")]
    assert _engine_service()["image"] == own
    assert "build" not in _engine_service()

    engine(
        verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT), port_answers=True, ps_running=True
    )
    run, _prompter = walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])

    assert run.code == EXIT_OK, run.stdout + run.stderr
    assert _engine_service()["image"] == own


def test_an_own_image_the_cli_has_moved_past_is_named_before_anything_is_written(
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
    config_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """After an upgrade of the CLI the operator's image has the old tag."""
    own = f"team/ergane-extended:{cli_version()}"
    engine(verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT))
    walkthrough(_answers() + [CONSENT], "--engine-image", own)
    before = (project_dir() / COMPOSE_NAME).read_bytes()
    monkeypatch.setattr(container_project, "_engine_image_version", lambda: "9.9.9")
    recorder = engine(verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT))

    run, _prompter = walkthrough(_answers() + [ENGINE_CONTAINER, CONSENT])

    assert run.code == EXIT_USER
    assert own in run.stderr and "team/ergane-extended:9.9.9" in run.stderr
    assert recorder.events == []
    assert (project_dir() / COMPOSE_NAME).read_bytes() == before


# --- A port the engine cannot have is refused before the project is written ---


@pytest.mark.parametrize(
    ("overrides", "held", "said"),
    [
        ({"temporal_address": "temporal.internal"}, False, "publishes no port"),
        ({}, True, "already listening on 127.0.0.1:4"),
    ],
    ids=["no-port", "port-held-by-something-else"],
)
def test_a_port_the_engine_cannot_have_leaves_no_project_behind(
    overrides: dict[str, str],
    held: bool,
    said: str,
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
) -> None:
    """Both refusals came after four files and a sudo prompt."""
    recorder = engine(verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT), port_answers=held)

    run, prompter = walkthrough(_answers(**overrides) + [ENGINE_CONTAINER, CONSENT])

    assert run.code == EXIT_USER
    assert said in run.stderr
    assert not project_dir().exists()
    assert not [asked for asked in prompter.asked if "AppArmor" in asked.prompt]
    assert "apparmor_parser" not in recorder.events
    assert set(_verbs(recorder)) <= {"ps"}


def test_a_managed_temporal_install_reaches_its_engine(
    monkeypatch: pytest.MonkeyPatch,
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
) -> None:
    monkeypatch.setattr(install_module, "_systemd_user_session_available", lambda: True)
    recorder = engine(verify=CommandResult(0, FIXTURE_VERIFY_OUTPUT))
    answers = _answers(temporal_mode="managed")
    at = answers.index("managed")
    del answers[at + 1 : at + 5]  # managed asks for no address, namespace, key or TLS

    run, _prompter = walkthrough(answers + [ENGINE_CONTAINER, CONSENT])

    assert run.code == EXIT_OK, run.stdout + run.stderr
    assert "answer on 127.0.0.1:7233" in run.stdout
    assert _verbs(recorder) == ["up", "exec", "exec"]
