"""286-US12: a worker deploy keeps a stable link to the build it deployed.

The link is `deployments/current`, pointed at the build a deploy makes current
by an atomic rename, and the reaper spares it. These tests run against
`tests/test_worker_deploy.py`'s fake host and fake Temporal deployment
directory, imported and left unedited; every path is under `tmp_path`.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from factory.cli.errors import OperatorError
from factory.supervision.deploy import (
    DeploymentSnapshot,
    DeploymentsUnavailable,
    ReapTarget,
    VersionState,
    reapable,
    sweep,
)
from factory.supervision.units import (
    InstallLayout,
    deployed_instances,
    worker_instance,
)

from tests.test_worker_deploy import (
    HEAD_SHORT,
    OLD_SHORT,
    FakeDeployments,
    FakeHost,
    layout,
    run_deploy,
)

#: The build the link names in the divergence scenarios, Temporal's current
#: version after a manual rollback, and a third build both drained.
LINKED = "ddddddd"
TEMPORAL_CURRENT = "9f8e7d6"
OTHER = "ooooooo"

DOC_SENTENCE = (
    "Once the version is current, the deploy points `deployments/current` at "
    "it, a link the reaper never removes, and the build it names is never "
    "reaped, so `deployments/current/tree/.venv/bin/ergane` runs the last "
    "build a deploy made current."
)


class LinkRecorder(FakeDeployments):
    """The fake directory, recording what the link holds at each seam.

    `set_current` is where the deploy promotes the build; `open_pinned` is
    called only by the tail's sweep (and `_reap`), so the two readings bracket
    the moment the link is pointed.
    """

    def __init__(self, host: FakeHost, link: Path, **kwargs: object) -> None:
        super().__init__(host, **kwargs)  # type: ignore[arg-type]
        self.link = link
        self.steps: list[str] = []
        self.read: dict[str, str | None] = {}

    def _read_link(self) -> str | None:
        try:
            return os.readlink(self.link)
        except OSError:
            return None

    def set_current(self, build_id: str) -> None:
        self.steps.append("set_current")
        self.read["set_current"] = self._read_link()
        super().set_current(build_id)

    def open_pinned(self, build_id: str) -> int:
        self.steps.append("open_pinned")
        self.read["open_pinned"] = self._read_link()
        return super().open_pinned(build_id)


class RefusedSetCurrent(FakeDeployments):
    """A Temporal that refuses the promotion (US12-S2)."""

    def set_current(self, build_id: str) -> None:
        raise DeploymentsUnavailable("localhost:7233", "conflict token changed")


def test_a_deploy_leaves_the_current_link_naming_its_build(
    layout: InstallLayout,
) -> None:
    """US12-S1: the link is a relative symlink, and `current_ergane`.

    The deploy's version registers, so the link names the build id it was
    frozen from; the path US6 records is the link, never the build's own
    folder, so it follows every deploy.
    """
    host = FakeHost()
    directory = FakeDeployments(host)

    run_deploy(layout, host, directory)

    link = layout.deployments_dir / "current"
    assert link.is_symlink()
    assert os.readlink(link) == HEAD_SHORT
    assert layout.current_ergane == (
        layout.deployments_dir / "current" / "tree" / ".venv/bin/ergane"
    )


def test_the_link_is_pointed_after_set_current_and_before_the_sweep(
    layout: InstallLayout,
) -> None:
    """US12-S1: promotion first, then the link, then the reap decision."""
    host = FakeHost()
    directory = LinkRecorder(host, layout.current_link)

    run_deploy(layout, host, directory)

    assert directory.steps[0] == "set_current"
    assert directory.steps[1:] == ["open_pinned"] * (len(directory.steps) - 1)
    assert directory.read["set_current"] is None
    assert directory.read["open_pinned"] == HEAD_SHORT


def test_an_already_current_deploy_keeps_the_link_and_makes_one_where_none_was(
    layout: InstallLayout,
) -> None:
    """US12-S1: re-running a deploy converges the link, both halves."""
    host = FakeHost()
    directory = FakeDeployments(host)

    run_deploy(layout, host, directory)
    run_deploy(layout, host, directory)
    assert os.readlink(layout.current_link) == HEAD_SHORT

    layout.current_link.unlink()
    run_deploy(layout, host, directory)

    assert layout.current_link.is_symlink()
    assert os.readlink(layout.current_link) == HEAD_SHORT
    # Only the first deploy promoted: an already-current build gets no
    # `set-current`, but is still pointed at.
    assert directory.set_calls == [HEAD_SHORT]


def test_a_version_that_never_registers_leaves_the_link_absent(
    layout: InstallLayout,
) -> None:
    """US12-S2: a degraded deploy made nothing current, so nothing is pointed."""
    host = FakeHost()
    directory = FakeDeployments(host, registers_after=10_000)

    report = run_deploy(layout, host, directory, wait_s=0.0, poll_s=0.0)

    assert report.degraded is not None
    assert not os.path.lexists(layout.current_link)


def test_a_refused_set_current_leaves_the_link_absent(
    layout: InstallLayout,
) -> None:
    """US12-S2: the promotion failed, so the link stays as it was."""
    host = FakeHost()

    with pytest.raises(OperatorError):
        run_deploy(layout, host, RefusedSetCurrent(host))

    assert not os.path.lexists(layout.current_link)


def test_a_refused_set_current_leaves_the_previous_build_linked(
    layout: InstallLayout,
) -> None:
    """US12-S2: the other "as it was": the previous build keeps the link."""
    layout.deployments_dir.mkdir(parents=True)
    os.symlink(OLD_SHORT, layout.current_link)
    host = FakeHost()

    with pytest.raises(OperatorError):
        run_deploy(layout, host, RefusedSetCurrent(host))

    assert os.readlink(layout.current_link) == OLD_SHORT


def test_a_real_folder_at_the_link_refuses_and_leaves_the_version_current(
    layout: InstallLayout,
) -> None:
    """US12-S3: a rename cannot replace a folder, so the deploy says so.

    The build is current regardless; the temporary link is removed in
    `finally`, so no `.current.*` entry is left behind.
    """
    layout.deployments_dir.mkdir(parents=True)
    stray = layout.current_link
    stray.mkdir()
    (stray / "keep.txt").write_text("an operator's folder", encoding="utf-8")
    host = FakeHost()
    directory = FakeDeployments(host)

    with pytest.raises(OperatorError) as raised:
        run_deploy(layout, host, directory)

    assert raised.value.code == 1
    assert str(layout.current_link) in str(raised.value)
    assert "move" in str(raised.value)
    assert directory.current == HEAD_SHORT
    assert list(layout.deployments_dir.glob(".current.*")) == []
    assert stray.is_dir() and not stray.is_symlink()


def test_reapable_spares_the_linked_build_beside_temporals_current() -> None:
    """US12-S4: the decision spares both names, and nothing else changes.

    With no link it returns exactly today's result.
    """
    snapshot = DeploymentSnapshot(
        current=TEMPORAL_CURRENT,
        versions=(
            VersionState(TEMPORAL_CURRENT, "current"),
            VersionState(LINKED, "drained"),
            VersionState(OTHER, "drained"),
        ),
    )
    units = tuple(worker_instance(build) for build in (TEMPORAL_CURRENT, LINKED, OTHER))
    open_work = {LINKED: 0, OTHER: 0}

    assert reapable(snapshot, open_work=open_work, units=units, linked=LINKED) == (
        ReapTarget(OTHER, worker_instance(OTHER)),
    )
    assert reapable(snapshot, open_work=open_work, units=units) == (
        ReapTarget(LINKED, worker_instance(LINKED)),
        ReapTarget(OTHER, worker_instance(OTHER)),
    )


def test_the_probe_sweep_reaps_neither_the_linked_nor_temporals_current(
    layout: InstallLayout,
) -> None:
    """US12-S4: the probe's `sweep` acts on that decision.

    The link and the build folders are made here, as the probe finds them;
    Temporal's current version R and the linked D are both drained and idle,
    and only O is taken.
    """
    for build in (LINKED, OTHER):
        layout.deployment_tree(build).mkdir(parents=True)
    os.symlink(LINKED, layout.current_link)
    host = FakeHost()
    host.units.update({worker_instance(LINKED), worker_instance(OTHER)})
    directory = FakeDeployments(
        host,
        current=TEMPORAL_CURRENT,
        versions={
            TEMPORAL_CURRENT: "current",
            LINKED: "drained",
            OTHER: "drained",
        },
    )

    report = sweep(layout, deployments=directory, run=host)

    assert [one.build_id for one in report.reaped] == [OTHER]
    assert directory.deleted == [OTHER]
    assert not layout.deployment_tree(OTHER).exists()
    assert layout.deployment_tree(LINKED).exists()
    assert worker_instance(LINKED) in host.units
    assert os.readlink(layout.current_link) == LINKED


def test_deployed_instances_skips_the_current_link(layout: InstallLayout) -> None:
    """US12-S5: `is_dir()` follows a link, so teardown must not.

    Two build folders are two instances; the link is not a third build named
    `current`.
    """
    first, second = "a1b2c3d", "9f8e7d6"
    for build in (first, second):
        layout.deployment_tree(build).mkdir(parents=True)
    os.symlink(first, layout.current_link)

    assert deployed_instances(layout) == tuple(
        worker_instance(build) for build in sorted((first, second))
    )


def test_the_worker_docs_carry_the_current_link_sentence() -> None:
    """US12-S6: the worker page states the link's contract word for word."""
    doc = Path(__file__).resolve().parents[1] / "docs/cli/worker.md"

    assert DOC_SENTENCE in doc.read_text(encoding="utf-8")