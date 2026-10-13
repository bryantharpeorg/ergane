"""Qualification facts for the production Codex bwrap boundary."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from factory.verify.toolchain import CODEX_RUNNER, CodexToolchainLayout
from factory.workgraph.adapter import CODEX_BYPASS_FLAG, AgentInvocation, BwrapBackend


CODE = "CONFINEMENT_PROFILE_MISMATCH"
MOUNT_CODE = "CONFINEMENT_MOUNT_MISMATCH"
EXECUTABLE_CODE = "CONFINEMENT_EXECUTABLE_MISMATCH"
PAYLOAD_CODE = "CONFINEMENT_PAYLOAD_MISMATCH"
REVISION_CODE = "CONFINEMENT_WORKER_REVISION_MISMATCH"


@dataclass(frozen=True)
class ConfinementProfile:
    """The facts one synthetic production launch is qualified against."""

    worker_revision: str
    boundary: tuple[tuple[str, str], ...]
    mounts: tuple[tuple[str, str, str], ...]
    executable: str
    install_root: Path
    declared_version: str
    observed_version: str
    payload_facts: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class ConfinementRefusal:
    """One changed deployment fact, with its stable preflight code."""

    code: str
    fact: str


def _mount_facts(argv: Sequence[str]) -> tuple[tuple[str, str, str], ...]:
    """Read the bwrap mount set, including the owner-store tmpfs overlay."""
    mounts: list[tuple[str, str, str]] = []
    index = 0
    while index < len(argv):
        flag = argv[index]
        if flag in {"--ro-bind", "--bind", "--symlink"}:
            source, destination = argv[index + 1 : index + 3]
            mounts.append((flag, source, destination))
            index += 3
            continue
        if flag == "--tmpfs":
            destination = argv[index + 1]
            mounts.append((flag, "tmpfs", destination))
            index += 2
            continue
        index += 1
    return tuple(mounts)


def build_confinement_profile(
    backend: BwrapBackend,
    invocation: AgentInvocation,
    layout: CodexToolchainLayout,
    *,
    worker_revision: str,
) -> ConfinementProfile:
    """Derive exact launch facts without allocating temporary directories.

    Qualification of an execution supplies invocation.scratch once, before
    building the declared profile, and launches that same invocation. An argv
    inspection without a lease is explicitly marked inspection-only.
    """
    if backend.executable != CODEX_RUNNER or layout.executable.name != CODEX_RUNNER:
        raise ValueError("confinement qualification requires the codex runner")
    argv = backend._build_argv(invocation)
    boundary = (
        ("backend", backend.name),
        ("scratch", repr(invocation.scratch.lease.facts()) if invocation.scratch.lease
         else "inspection-only"),
        ("binary", str(backend._binary())),
        ("clear-environment", "--clearenv" if "--clearenv" in argv else "absent"),
        (
            "pid-namespace",
            "--unshare-pid" if "--unshare-pid" in argv else "absent",
        ),
        (
            "die-with-parent",
            "--die-with-parent" if "--die-with-parent" in argv else "absent",
        ),
        ("chdir", str(invocation.worktree.resolve())),
        ("home", str(Path(invocation.env["HOME"]).resolve())),
        (
            "codex-bypass-inside-boundary",
            "present" if CODEX_BYPASS_FLAG in invocation.argv else "absent",
        ),
    )
    return ConfinementProfile(
        worker_revision=worker_revision,
        boundary=boundary,
        mounts=_mount_facts(argv),
        executable=str(layout.executable.found_at.resolve()),
        install_root=layout.install_root,
        declared_version=layout.declared_version,
        observed_version=layout.observed_version,
        payload_facts=layout.payload_facts,
    )


def preflight_confinement_profile(
    actual: ConfinementProfile,
    declared: ConfinementProfile,
) -> tuple[ConfinementRefusal, ...]:
    """Compare actual and declared facts; every mismatch is independently named."""
    compared = (
        ("worker_revision", actual.worker_revision, declared.worker_revision, REVISION_CODE),
        ("boundary", actual.boundary, declared.boundary, CODE),
        ("mounts", actual.mounts, declared.mounts, MOUNT_CODE),
        ("executable", actual.executable, declared.executable, EXECUTABLE_CODE),
        (
            "install_root",
            actual.install_root,
            declared.install_root,
            EXECUTABLE_CODE,
        ),
        (
            "declared_version",
            actual.declared_version,
            declared.declared_version,
            PAYLOAD_CODE,
        ),
        (
            "observed_version",
            actual.observed_version,
            declared.observed_version,
            PAYLOAD_CODE,
        ),
        (
            "payload_facts",
            actual.payload_facts,
            declared.payload_facts,
            PAYLOAD_CODE,
        ),
    )
    return tuple(
        ConfinementRefusal(code=code, fact=fact)
        for fact, actual_value, declared_value, code in compared
        if actual_value != declared_value
    )
