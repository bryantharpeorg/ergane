"""`ergane engine install`: the engine container, from the answers already saved.

The interview was the only way to a container project, so an install that saved
its config and then failed on a model alias had to be answered again from the
first question. This verb is the second half of that install on its own.

The Docker daemon, compose, the published port and the privileged profile load
are the seams `tests/test_install_container_bringup.py` closes, reused here: no
daemon is contacted and no kernel policy is touched.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import pytest

import factory.cli.init as init_module
import factory.cli.install as install_module
import factory.config as config_module
from factory.cli.errors import EXIT_OK, EXIT_USER, OperatorError
from factory.cli.install import BLANK_DOCUMENT, ENGINE_CONTAINER
from factory.controlplane.config import render_controlplane_document
from factory.locking import exclusive_lock
from factory.supervision import container_project
from factory.supervision.container_manifest import installed_project, own_image
from factory.supervision.container_project import project_dir
from factory.supervision.units import CommandResult

from tests.test_ergane_install_walkthrough import (  # noqa: F401
    Run,
    ScriptedPrompter,
    _answers,
    _invoke,
    config_path,
    walkthrough,
)
from tests.test_install_container_bringup import (  # noqa: F401
    CONSENT,
    Recorder,
    _verbs,
    engine,
    engine_host,
)

VERIFIED = CommandResult(0, "engine verified\n")

WORKING_REGISTRY = config_module.shipped_registry_text().replace("example/", "working/")


@pytest.fixture
def saved(engine_host: Path) -> Path:
    """What an install that got as far as its config left; returns its folder."""
    folder = install_module.resolve_config_path().parent
    (folder / "config.toml").write_text(
        render_controlplane_document(BLANK_DOCUMENT), encoding="utf-8"
    )
    (folder / "personas.yaml").write_text(WORKING_REGISTRY, encoding="utf-8")
    return folder


@pytest.fixture
def engine_install(monkeypatch: pytest.MonkeyPatch) -> Callable[..., tuple[Run, ScriptedPrompter]]:
    """Run the verb with a prompter that fails on any question past `answers`."""

    def run(*answers: str) -> tuple[Run, ScriptedPrompter]:
        prompter = ScriptedPrompter(list(answers))
        monkeypatch.setattr(init_module, "_prompter_factory", lambda: prompter)
        return _invoke(["engine", "install"]), prompter

    return run


def test_the_engine_comes_up_from_saved_answers_without_an_interview(
    saved: Path,
    engine: Callable[..., Recorder],
    engine_install: Callable[..., tuple[Run, ScriptedPrompter]],
) -> None:
    recorder = engine(verify=VERIFIED)
    before = {path.name: path.read_bytes() for path in saved.iterdir()}

    run, prompter = engine_install(CONSENT)

    assert run.code == EXIT_OK, run.stdout + run.stderr
    # Consent to the profile load is the only question; no interview question is.
    assert len(prompter.asked) == 1 and "AppArmor" in prompter.asked[0].prompt
    assert recorder.events == [
        "apparmor_parser", "compose up", "compose exec", "compose exec",
    ]
    assert installed_project() is not None
    after = {name: (saved / name).read_bytes() for name in before}
    assert after == before


def test_a_project_whose_engine_never_came_up_is_brought_up(
    saved: Path,
    engine: Callable[..., Recorder],
    engine_install: Callable[..., tuple[Run, ScriptedPrompter]],
) -> None:
    """The recovery case: files on disk, nothing running."""
    engine(verify=VERIFIED)
    engine_install(CONSENT)
    assert installed_project() is not None
    recorder = engine(verify=VERIFIED)

    run, _prompter = engine_install(CONSENT)

    assert run.code == EXIT_OK, run.stdout + run.stderr
    # Not running: asked by the verb, and again before anything replaces it.
    assert _verbs(recorder) == ["ps", "ps", "up", "exec", "exec"]


def test_a_running_engine_is_never_recreated(
    saved: Path,
    engine: Callable[..., Recorder],
    engine_install: Callable[..., tuple[Run, ScriptedPrompter]],
) -> None:
    """`compose up` on a changed project replaces the container under a build."""
    engine(verify=VERIFIED)
    engine_install(CONSENT)
    recorder = engine(verify=VERIFIED, port_answers=True, ps_running=True)

    run, prompter = engine_install()

    assert run.code == EXIT_USER
    assert "already running" in run.stderr
    assert (
        "Once no build is in flight, `ergane install` replaces it, with the "
        "answers behind it changed or kept"
    ) in run.stderr
    assert prompter.asked == []
    assert _verbs(recorder) == ["ps"]


def _no_config(saved: Path, _patch: pytest.MonkeyPatch) -> None:
    (saved / "config.toml").rename(saved / "set-aside.toml")


def _broken_config(saved: Path, _patch: pytest.MonkeyPatch) -> None:
    (saved / "config.toml").write_text("version = 1\n", encoding="utf-8")


def _example_aliases(saved: Path, _patch: pytest.MonkeyPatch) -> None:
    (saved / "personas.yaml").write_text(
        config_module.shipped_registry_text(), encoding="utf-8"
    )


def _broken_registry(saved: Path, _patch: pytest.MonkeyPatch) -> None:
    (saved / "personas.yaml").write_text("implementer: {}\n", encoding="utf-8")


def _no_daemon(_saved: Path, patch: pytest.MonkeyPatch) -> None:
    patch.setattr(install_module, "_docker_daemon_available", lambda *_a, **_k: False)


@pytest.mark.parametrize(
    ("missing", "said"),
    [
        (_no_config, "config.toml"),
        (_broken_config, "config.toml"),
        (_example_aliases, "personas.yaml"),
        (_broken_registry, "personas.yaml"),
        (_no_daemon, "Docker daemon"),
    ],
)
def test_what_the_engine_needs_and_does_not_have_is_named_and_nothing_is_written(
    missing: Callable[[Path, pytest.MonkeyPatch], None],
    said: str,
    saved: Path,
    engine: Callable[..., Recorder],
    engine_install: Callable[..., tuple[Run, ScriptedPrompter]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = engine(verify=VERIFIED)
    missing(saved, monkeypatch)

    run, prompter = engine_install()

    assert run.code == EXIT_USER
    assert said in run.stderr
    assert "unexpected error" not in run.stderr
    assert prompter.asked == []
    assert recorder.events == []
    assert not project_dir().exists()


def test_a_registry_the_engine_cannot_see_is_refused_with_where_to_copy_it(
    saved: Path,
    engine: Callable[..., Recorder],
    engine_install: Callable[..., tuple[Run, ScriptedPrompter]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """`install --from-file` leaves a source checkout on the checkout's own registry."""
    recorder = engine(verify=VERIFIED)
    registry = tmp_path_factory.mktemp("checkout") / "personas.yaml"
    (saved / "personas.yaml").rename(registry)
    monkeypatch.setattr(config_module, "_resolve_default_registry_path", lambda: registry)

    run, prompter = engine_install()

    assert run.code == EXIT_USER
    assert str(registry) in run.stderr
    assert f"Copy it to {saved / 'personas.yaml'}, which is mounted" in run.stderr
    assert prompter.asked == [] and recorder.events == []
    assert not project_dir().exists()


def test_it_takes_the_image_the_failed_install_was_given(
    saved: Path,
    engine: Callable[..., Recorder],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The saved answers do not hold it, and the default would replace it."""
    own = f"team/ergane-extended:{container_project._engine_image_version()}"
    engine(verify=VERIFIED)
    monkeypatch.setattr(
        init_module, "_prompter_factory", lambda: ScriptedPrompter([CONSENT])
    )

    run = _invoke(["engine", "install", "--engine-image", own])

    assert run.code == EXIT_OK, run.stdout + run.stderr
    assert own_image(project_dir()) == own


def test_it_waits_its_turn_behind_an_install(
    saved: Path,
    engine: Callable[..., Recorder],
    engine_install: Callable[..., tuple[Run, ScriptedPrompter]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = engine(verify=VERIFIED)
    monkeypatch.setattr(install_module, "DEFAULT_LOCK_TIMEOUT_S", 0.0)

    with exclusive_lock(saved / "config.toml", timeout_s=5.0):
        run, _prompter = engine_install()

    assert run.code == EXIT_USER
    assert "holds the lock" in run.stderr
    assert recorder.events == []


def test_a_failed_persona_interview_names_the_way_back(
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    engine: Callable[..., Recorder],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine(verify=VERIFIED)

    def _fails(*_args: Any) -> None:
        raise OperatorError("no alias passed")

    monkeypatch.setattr(install_module, "_interview_personas", _fails)

    run, _prompter = walkthrough(_answers() + [ENGINE_CONTAINER])

    assert run.code == EXIT_USER
    assert "no alias passed" in run.stderr
    assert "`ergane engine install`" in run.stderr


def test_a_failed_persona_interview_names_no_container_nobody_chose(
    walkthrough: Callable[..., tuple[Run, ScriptedPrompter]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _fails(*_args: Any) -> None:
        raise OperatorError("no alias passed")

    monkeypatch.setattr(install_module, "_interview_personas", _fails)

    run, _prompter = walkthrough(_answers())

    assert "no alias passed" in run.stderr
    assert "ergane engine install" not in run.stderr
