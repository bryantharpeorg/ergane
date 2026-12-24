"""Which verification store a command reads, said out loud.

With neither variable set the store is `.factory/verification.db` under the
working directory, and the worker's is somewhere else. A command run from the
wrong directory therefore read an empty store, or made one, and answered
"nothing pending" with exit 0 while a question waited in the real one. Moving
the default is spec 129's question. What belongs here is that no answer hides
which file it came from, and that a read never leaves a store behind for the
next one to trust.
"""

from __future__ import annotations

import os
from pathlib import Path

from factory.activities.verify_activities import DEFAULT_VERIFICATION_DB_PATH
from factory.cli.errors import OperatorError
from factory.env import (
    ERGANE_VERIFICATION_DB_PATH_ENV,
    FACTORY_VERIFICATION_DB_PATH_ENV,
    resolve_env_path,
)

#: Both names the store may be declared under, the one that wins first.
_DECLARATIONS = (ERGANE_VERIFICATION_DB_PATH_ENV, FACTORY_VERIFICATION_DB_PATH_ENV)


def verification_store_path() -> Path:
    """The store this process reads, absolute, so that printing it names a file."""
    return resolve_env_path(*_DECLARATIONS, DEFAULT_VERIFICATION_DB_PATH).absolute()


def _declared_by() -> str | None:
    """The variable that named the store, or `None` for the directory's default."""
    return next((name for name in _DECLARATIONS if name in os.environ), None)


def store_is_declared() -> bool:
    """Whether somebody named the store, or it is only this directory's default."""
    return _declared_by() is not None


def store_reading(path: Path) -> str:
    """`read <path>`, with the caveat a store nobody declared has to carry."""
    if store_is_declared():
        return f"read {path}"
    return (
        f"read {path}, this directory's default because {' and '.join(_DECLARATIONS)} "
        "are not set; it may not be the store the worker writes"
    )


def store_missing(path: Path) -> str:
    """The refusal's sentence: what was looked for, who named it, and the remedy."""
    declared = _declared_by()
    origin = (
        f"from {declared}"
        if declared is not None
        else f"this directory's default; {' and '.join(_DECLARATIONS)} are not set"
    )
    return (
        f"there is no verification store at {path} ({origin}); set "
        f"{ERGANE_VERIFICATION_DB_PATH_ENV} to the store the worker writes"
    )


def existing_verification_store() -> Path:
    """The store's path, or a refusal when no store is there.

    For the verbs that open it through the writer's door, which creates what it
    does not find.
    """
    path = verification_store_path()
    if not path.exists():
        raise OperatorError(store_missing(path))
    return path
