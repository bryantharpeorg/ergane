"""How many paths one verification record may name.

A node's worktree can hold any number of files, and three records name paths out
of it: the Git evidence, the output check's refusals and the paths a gate wrote.
Each crosses from an activity to the workflow, and Temporal refuses a result over
2 MiB. A refused result is not a failed attempt: it ends the node with no verdict
and nobody asked. So each record names the first few and says how many there were.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from typing import TypeVar

T = TypeVar("T")

#: How many paths a record names. Nobody acts on the two hundredth path of a
#: build tree; they act on the directory it is in.
PATHS_NAMED = 200

#: And how many bytes of them, because a path can be 4096 bytes long.
PATH_BYTES_NAMED = 64 * 1024


def first_named(items: Sequence[T], text_of: Callable[[T], str]) -> list[T]:
    """The leading `items` a record has room for, in their order.

    Measured as the JSON a payload carries, where one character outside ASCII
    takes six bytes.
    """
    named: list[T] = []
    used = 0
    for item in items[:PATHS_NAMED]:
        used += len(json.dumps(text_of(item)))
        if used > PATH_BYTES_NAMED:
            break
        named.append(item)
    return named
