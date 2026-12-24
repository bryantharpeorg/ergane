"""The registry type shared by every noun module.

A noun is one module under `factory/cli/nouns/` that declares a module-level
`NOUN`. Discovery walks the package directory; there is no list elsewhere.

Shared seams that tests can patch without reloading individual noun modules
also live here, because this package `__init__.py` is not exec'd by discovery.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from temporalio.client import Client
from temporalio.service import RPCError

from factory.controlplane.resolve import (
    ControlPlaneResolutionError,
    TemporalTarget,
    connect_kwargs,
    resolve_temporal_target,
)
from factory.usage.litellm_client import LiteLLMClient
from factory.cli.errors import EXIT_TRANSPORT, OperatorError


@dataclass(frozen=True)
class Noun:
    name: str
    summary: str
    order: int
    add_parser: Callable[[Any], None]


def _open_preflight_client() -> LiteLLMClient:
    """Default preflight client factory; tests patch this seam."""
    return LiteLLMClient.from_env()


def _cli_revision_for_tests() -> str | None:
    """Tests override this package-level seam to avoid a real `git rev-parse`."""
    return None


async def _open_client(target: TemporalTarget | None = None) -> Client:
    """Default Temporal client factory; tests patch this seam.

    `target` is for a caller that means one server and not the shell's.

    `factory.cli.main` discovers noun modules by `exec_module`-ing each file
    into a fresh module object. A `monkeypatch` on the test file's imported
    `build` module therefore does not reach the module object the parser's
    `set_defaults(run=...)` function references. Putting this seam on the
    package, which discovery never reloads, makes the patch stick.
    """
    target = target or resolve_temporal_target()
    address, namespace = target.address, target.namespace
    try:
        security = connect_kwargs(target)
    except ControlPlaneResolutionError as error:
        raise OperatorError(str(error)) from error
    try:
        return await Client.connect(address, namespace=namespace, **security)
    except (RPCError, RuntimeError, OSError) as error:
        raise OperatorError(
            f"cannot reach Temporal at {address} (namespace '{namespace}'): {error}",
            EXIT_TRANSPORT,
        ) from error
