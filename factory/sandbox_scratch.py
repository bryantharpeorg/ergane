"""Host-owned, disk-only scratch leases for Bubblewrap executions.

No child environment or worktree selects the production root. Inspection is
pure; allocation and release are explicit execution operations. Open directory
handles pin ownership across renames, and deletion never traverses symlinks.
"""
from __future__ import annotations

import ctypes
import json
import logging
import os
from pathlib import Path
import shutil
import stat
import uuid
from dataclasses import dataclass

from factory.registry import resolve_state_home


class ScratchError(RuntimeError):
    """An attributable, non-secret storage refusal."""


def scratch_parent() -> Path:
    path = resolve_state_home() / 'ergane' / 'sandbox-scratch'
    if not path.is_absolute() or '..' in path.parts:
        raise ScratchError('SANDBOX_SCRATCH_ROOT: state home must be absolute')
    return path


def inspection_source() -> Path:
    """A pure, visibly non-executable source for argv-only inspection."""
    return scratch_parent() / 'inspection-only'


def blank_file() -> Path:
    """An empty file to mount over one a sandbox must not show. Naming it is pure."""
    return scratch_parent().with_name('sandbox-blank')


def ensure_blank_file() -> None:
    """Make `blank_file` for a launch. It is shared, empty and never removed."""
    path = blank_file()
    try:
        parent_fd = _open_directory(path.parent, create=True)
        try:
            fd = os.open(path.name, os.O_RDONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                         0o400, dir_fd=parent_fd)
        finally:
            os.close(parent_fd)
        try:
            value = os.fstat(fd)
        finally:
            os.close(fd)
    except OSError as error:
        raise ScratchError(f'SANDBOX_BLANK_FILE: storage unavailable (errno={error.errno})') from error
    if not stat.S_ISREG(value.st_mode) or value.st_size:
        raise ScratchError(f'SANDBOX_BLANK_FILE: {path} is not an empty file')


# Linux statfs magic values with known persistent filesystem semantics. Unknown
# filesystems (including overlay with unproven upper storage) refuse explicitly.
_DISK = {0xEF53: 'ext', 0x58465342: 'xfs', 0x9123683E: 'btrfs',
         0x2FC12FC1: 'zfs', 0xF2F52010: 'f2fs', 0x3153464A: 'jfs'}


def disk_filesystem(fd: int) -> str:
    libc = ctypes.CDLL(None, use_errno=True)
    data = ctypes.create_string_buffer(256)
    if libc.fstatfs(ctypes.c_int(fd), ctypes.byref(data)) != 0:
        raise OSError(ctypes.get_errno(), 'cannot inspect scratch filesystem')
    magic = ctypes.c_ulong.from_buffer(data).value
    if magic not in _DISK:
        raise ScratchError(f'SANDBOX_SCRATCH_STORAGE: unproven or memory backing 0x{magic:x}')
    return _DISK[magic]


def _open_directory(path: Path, *, create: bool = False) -> int:
    """Walk from / using no-follow opens, including every ancestor."""
    fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:]:
            if create:
                try:
                    os.mkdir(part, mode=0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            following = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = following
        return fd
    except BaseException:
        os.close(fd)
        raise


def _identity(fd: int) -> tuple[int, int]:
    value = os.fstat(fd)
    if value.st_uid != os.geteuid() or stat.S_IMODE(value.st_mode) != 0o700:
        raise ScratchError('SANDBOX_SCRATCH_OWNER: directory must be owned and mode 0700')
    return value.st_dev, value.st_ino


@dataclass
class ScratchLease:
    path: Path
    filesystem: str
    _parent_fd: int
    _leaf_fd: int
    _parent_identity: tuple[int, int]
    _leaf_identity: tuple[int, int]
    launched: bool = False
    closed: bool = False
    status: str = 'allocated'

    @classmethod
    def allocate(cls, kind: str) -> ScratchLease:
        if kind not in {'agent', 'gate'}:
            raise ScratchError('SANDBOX_SCRATCH_OWNER: unknown execution kind')
        parent = scratch_parent()
        parent_fd = leaf_fd = None
        name = kind + '-' + uuid.uuid4().hex
        created = False
        try:
            parent_fd = _open_directory(parent, create=True)
            parent_identity = _identity(parent_fd)
            filesystem = disk_filesystem(parent_fd)
            os.mkdir(name, 0o700, dir_fd=parent_fd)
            created = True
            leaf_fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
            lease = cls(parent / name, filesystem, parent_fd, leaf_fd,
                        parent_identity, _identity(leaf_fd))
            lease.validate()
            return lease
        except (OSError, ScratchError) as error:
            if created:
                # Allocation has not exposed the empty directory to any child.
                try:
                    os.rmdir(name, dir_fd=parent_fd)
                except OSError:
                    pass
            for fd in (leaf_fd, parent_fd):
                if fd is not None:
                    os.close(fd)
            if isinstance(error, ScratchError):
                raise
            raise ScratchError(f'SANDBOX_SCRATCH_ALLOCATE: storage unavailable (errno={error.errno})') from error

    def validate(self) -> None:
        if self.closed:
            raise ScratchError('SANDBOX_SCRATCH_OWNER: lease already closed')
        try:
            parent_fd = _open_directory(self.path.parent)
            try:
                if _identity(parent_fd) != self._parent_identity:
                    raise ScratchError('SANDBOX_SCRATCH_OWNER: root replaced')
            finally:
                os.close(parent_fd)
            leaf_fd = os.open(self.path.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                              dir_fd=self._parent_fd)
            try:
                if _identity(leaf_fd) != self._leaf_identity:
                    raise ScratchError('SANDBOX_SCRATCH_OWNER: leaf replaced')
            finally:
                os.close(leaf_fd)
            if _identity(self._parent_fd) != self._parent_identity or _identity(self._leaf_fd) != self._leaf_identity:
                raise ScratchError('SANDBOX_SCRATCH_OWNER: pinned ownership changed')
            if disk_filesystem(self._leaf_fd) != self.filesystem:
                raise ScratchError('SANDBOX_SCRATCH_STORAGE: backing changed')
        except OSError as error:
            raise ScratchError(f'SANDBOX_SCRATCH_OWNER: inaccessible or replaced (errno={error.errno})') from error

    @property
    def mount_source(self) -> str:
        # Pass this descriptor through spawn: a path replacement after validation
        # cannot substitute the mounted bytes. The profile records this exact FD.
        return f'/proc/self/fd/{self._leaf_fd}'

    @property
    def pass_fds(self) -> tuple[int, ...]:
        return (self._leaf_fd,)

    def release(self, *, process_dead: bool) -> str:
        if self.closed:
            return self.status
        try:
            if not process_dead:
                raise ScratchError('process-tree death unproven')
            self.validate()
            # Operate inside the pinned leaf. Even a concurrent rename cannot
            # redirect traversal to foreign bytes; shutil's fd algorithm refuses
            # substituted symlinks. The final name is revalidated before rmdir.
            if not shutil.rmtree.avoids_symlink_attacks:
                raise ScratchError('symlink-safe removal unavailable')
            for name in os.listdir(self._leaf_fd):
                value = os.stat(name, dir_fd=self._leaf_fd, follow_symlinks=False)
                if stat.S_ISDIR(value.st_mode):
                    shutil.rmtree(name, dir_fd=self._leaf_fd)
                else:
                    os.unlink(name, dir_fd=self._leaf_fd)
            self.validate()
            os.rmdir(self.path.name, dir_fd=self._parent_fd)
            self.status = 'removed'
        except (OSError, ScratchError) as error:
            reason = str(error) if isinstance(error, ScratchError) else f'removal unavailable (errno={error.errno})'
            self.status = 'retained: ' + reason
        finally:
            os.close(self._leaf_fd)
            os.close(self._parent_fd)
            self.closed = True
        return self.status

    def facts(self) -> dict[str, object]:
        return {'path': str(self.path), 'filesystem': self.filesystem,
                'device': self._leaf_identity[0], 'inode': self._leaf_identity[1],
                'status': self.status}


def finish_scratch(lease: ScratchLease | None, *, process_dead: bool,
                   diagnostic: Path | None = None) -> str:
    """Report cleanup separately; never overwrite the child's outcome."""
    if lease is None:
        return ''
    lease.release(process_dead=process_dead)
    report = 'SANDBOX_SCRATCH: ' + json.dumps(lease.facts(), sort_keys=True)
    try:
        if diagnostic is not None:
            diagnostic.write_text(json.dumps(lease.facts(), sort_keys=True) + '\n', encoding='utf-8')
        else:
            # Compact host diagnostics survive scratch removal; no fixture data
            # is archived. The parent is private and opened without symlinks.
            directory = lease.path.parent.parent / 'sandbox-diagnostics'
            fd = _open_directory(directory, create=True)
            try:
                _identity(fd)
                record = os.open(lease.path.name + '.json', os.O_WRONLY | os.O_CREAT |
                    os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
                with os.fdopen(record, 'w') as sink:
                    sink.write(json.dumps(lease.facts(), sort_keys=True) + '\n')
            finally:
                os.close(fd)
    except (OSError, ScratchError) as error:
        reason = str(error) if isinstance(error, ScratchError) else f'errno={error.errno}'
        report += f' diagnostic unavailable ({reason})'
    logging.getLogger(__name__).log(
        logging.WARNING if lease.status.startswith('retained') or 'unavailable' in report
        else logging.INFO, '%s', report)
    return report


@dataclass
class ScratchSlot:
    """One execution's mutable host lifecycle inside an immutable invocation."""
    lease: ScratchLease | None = None
