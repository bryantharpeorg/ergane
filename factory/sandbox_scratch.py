"""Private disk leases owned by a single sandbox execution, never a janitor."""
from __future__ import annotations

import ctypes
import errno
import json
import logging
import os
from pathlib import Path
import shutil
import stat
import uuid

logger = logging.getLogger(__name__)
_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
# Positive qualification of local persistent filesystems. Overlay/network and
# unknown types cannot prove where retained bytes live and are refused.
_DISK = {0xEF53: "ext4", 0x58465342: "xfs", 0x9123683E: "btrfs",
         0x2FC12FC1: "zfs", 0xF2F52010: "f2fs"}


class ScratchRefused(OSError):
    """An attributable infrastructure refusal, with no storage fallback."""


def scratch_parent() -> Path:
    from factory.registry import resolve_state_home
    base = resolve_state_home()
    if not base.is_absolute():
        raise ScratchRefused("sandbox scratch: state-home declaration must be absolute")
    return base / "ergane" / "sandbox-scratch"


def _open_directory(path: Path, *, create: bool = False) -> int:
    """Walk from / with no symlink traversal, even in intermediate parents."""
    fd = os.open("/", _DIRECTORY)
    try:
        for component in path.parts[1:]:
            if component in {".", ".."}:
                raise ScratchRefused("sandbox scratch: invalid path component")
            if create:
                try:
                    os.mkdir(component, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(component, _DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def _identity(fd: int) -> tuple[int, int]:
    info = os.fstat(fd)
    return info.st_dev, info.st_ino


def _private(fd: int) -> None:
    info = os.fstat(fd)
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ScratchRefused("sandbox scratch: directory must be owned by launcher and mode 0700")


def filesystem(fd: int) -> str:
    """Read the filesystem of the open directory, not a guessed path prefix."""
    buffer = ctypes.create_string_buffer(256)
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.fstatfs(fd, ctypes.byref(buffer)) != 0:
        raise ScratchRefused("sandbox scratch: filesystem backing unavailable")
    magic = ctypes.c_long.from_buffer(buffer).value & 0xFFFFFFFF
    if magic not in _DISK:
        raise ScratchRefused(f"sandbox scratch: memory-backed or unproven filesystem 0x{magic:x}")
    return _DISK[magic]


class ScratchLease:
    """Pinned root and leaf identities; an uncertain lease is retained in place."""

    def __init__(self, parent: Path, name: str, root_fd: int, fd: int):
        self.parent, self.name = parent, name
        self.path = parent / name
        self.root_fd, self.fd = root_fd, fd
        self.root_identity, self.identity = _identity(root_fd), _identity(fd)
        self.backing = filesystem(fd)
        self.closed = False
        self.claimed = False

    def claim(self) -> None:
        self.validate()
        if self.claimed:
            raise ScratchRefused("sandbox scratch: lease already assigned to an execution")
        self.claimed = True

    def validate(self) -> None:
        if self.closed:
            raise ScratchRefused("sandbox scratch: lease already closed")
        current = _open_directory(self.parent)
        try:
            _private(current)
            if _identity(current) != self.root_identity:
                raise ScratchRefused("sandbox scratch: root identity replaced")
            leaf = os.open(self.name, _DIRECTORY, dir_fd=current)
            try:
                _private(leaf)
                if _identity(leaf) != self.identity or _identity(self.fd) != self.identity:
                    raise ScratchRefused("sandbox scratch: leaf identity replaced")
                filesystem(leaf)
            finally:
                os.close(leaf)
        finally:
            os.close(current)

    def facts(self, status: str, reason: str = "") -> dict:
        return {"path": str(self.path), "device": self.identity[0], "inode": self.identity[1],
                "filesystem": self.backing, "status": status, "reason": reason,
                "retained_path": str(self.parent / self.name) if status == "retained" else None}

    def release(self, *, tree_dead: bool) -> dict:
        """Remove only the pinned leaf, after the caller's process/evidence fence."""
        status, reason = "retained", "process-tree death unproven"
        try:
            if tree_dead:
                self.validate()
                if not shutil.rmtree.avoids_symlink_attacks:
                    raise ScratchRefused("symlink-safe removal unavailable")
                # Detach atomically, then prove the object moved was our lease.
                # Replacement before rename is never deleted. The pinned parent
                # descriptor also prevents traversal through a replaced ancestor.
                tomb = "releasing-" + uuid.uuid4().hex
                os.rename(self.name, tomb, src_dir_fd=self.root_fd, dst_dir_fd=self.root_fd)
                self.name = tomb
                moved = os.stat(tomb, dir_fd=self.root_fd, follow_symlinks=False)
                if (moved.st_dev, moved.st_ino) != self.identity:
                    # A concurrent replacement can occupy the original name.
                    # Restoring blindly would overwrite foreign bytes there.
                    # Retain the detached object and report its exact path.
                    raise ScratchRefused("leaf changed during removal")
                def removal_error(function, path, exception):
                    # rmdir('.') cannot unlink its own anchor. Only that final
                    # operation is deferred; every content error remains fatal.
                    if function is os.rmdir and path == "." and exception[1].errno == errno.EINVAL:
                        return
                    raise exception[1]
                # Traversal starts at the pinned leaf, so a directory swapped
                # in after the identity check never becomes the removal root.
                shutil.rmtree(".", dir_fd=self.fd, onerror=removal_error)
                current = os.stat(tomb, dir_fd=self.root_fd, follow_symlinks=False)
                if (current.st_dev, current.st_ino) != self.identity:
                    raise ScratchRefused("leaf changed during removal")
                os.rmdir(tomb, dir_fd=self.root_fd)
                status, reason = "removed", ""
        except OSError as error:
            # No secret-bearing exception text: errno and the lifecycle stage
            # suffice to attribute uncertainty without exposing child filenames.
            reason = f"ownership or cleanup refused ({type(error).__name__}, errno={error.errno})"
        finally:
            if not self.closed:
                os.close(self.fd)
                os.close(self.root_fd)
                self.closed = True
        facts = self.facts(status, reason)
        (logger.info if status == "removed" else logger.warning)(
            "sandbox-scratch %s", json.dumps(facts, sort_keys=True))
        return facts


def allocate_scratch() -> ScratchLease:
    """Allocate from the engine declaration; no child environment enters here."""
    root_fd = fd = None
    lease = None
    parent = scratch_parent()
    name = "execution-" + uuid.uuid4().hex
    created = False
    try:
        root_fd = _open_directory(parent, create=True)
        _private(root_fd)
        filesystem(root_fd)
        os.mkdir(name, 0o700, dir_fd=root_fd)
        created = True
        fd = os.open(name, _DIRECTORY, dir_fd=root_fd)
        lease = ScratchLease(parent, name, root_fd, fd)
        lease.validate()
        return lease
    except OSError as error:
        if lease is not None:
            # Allocation has not spawned anything, but a replaced root or leaf
            # is still unsafe to unlink. Apply the same pinned-identity fence
            # as terminal cleanup, rather than removing the name blindly.
            record_scratch(lease, tree_dead=True)
            fd = root_fd = None  # release owns these descriptors
        elif created:
            # Opening/qualifying the leaf did not finish: ownership is unknown.
            logger.warning("sandbox scratch: allocation residue retained: %s", name)
        if fd is not None:
            os.close(fd)
        if root_fd is not None:
            os.close(root_fd)
        if isinstance(error, ScratchRefused):
            raise
        raise ScratchRefused(f"sandbox scratch: allocation unavailable (errno={error.errno})") from error


def scratch_binds(lease: ScratchLease | None) -> list[tuple[str, str, str]]:
    """Pure inspection uses a named non-launchable representation; never allocates."""
    if lease is None:
        return [("--bind", str(scratch_parent() / "inspection-only"), "/tmp")]
    return [("--bind-fd", str(lease.fd), "/tmp")]


def record_scratch(lease: ScratchLease | None, *, tree_dead: bool,
                   archive: Path | str | None = None) -> dict | None:
    if lease is None or lease.closed:
        return None
    facts = lease.release(tree_dead=tree_dead)
    if archive is not None:
        try:
            with (Path(archive) / "sandbox-scratch.jsonl").open("a") as stream:
                stream.write(json.dumps(facts, sort_keys=True) + "\n")
        except OSError:
            logger.warning("sandbox scratch: lifecycle archive unavailable")
    return facts


def group_dead(pgid: int) -> bool:
    """Prove no non-zombie group member remains; inaccessible facts are unknown."""
    if pgid <= 0:
        return False
    try:
        for path in Path("/proc").iterdir():
            if not path.name.isdecimal():
                continue
            try:
                fields = (path / "stat").read_text().rsplit(")", 1)[1].split()
                if pgid in (int(fields[2]), int(fields[3])) and fields[0] != "Z":
                    return False
            except (FileNotFoundError, ProcessLookupError):
                continue
            except (OSError, ValueError, IndexError):
                return False
        return True
    except OSError:
        return False
