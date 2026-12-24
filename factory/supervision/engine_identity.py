"""Engine identity vocabulary: version, image reference, and on-disk record.

This module is intentionally standard-library-only: the host CLI imports it on
the `build start` path, and heavier dependencies must not slow or complicate
that import.
"""

from __future__ import annotations

import ipaddress
import json
import os
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from factory.registry import resolve_state_home

#: The filename of the engine identity record inside the supervision home.
IDENTITY_FILENAME = "engine-identity.json"

#: The image repository that CI pushes to and the compose reference consumes.
#: Pinned by US3 tests against `container/compose.reference.yaml:10`.
IMAGE_REPOSITORY = "ghcr.io/bryantharpeorg/ergane"


@dataclass(frozen=True)
class EngineIdentity:
    """What the running engine advertises about itself."""

    version: str
    started_at: str
    image_reference: str | None
    image_digest: str | None
    #: `build_identity.modules_digest` of the engine's code; absent in older records.
    build: str | None = None


def cli_version() -> str:
    """Single answer to "what version is this CLI".

    Falls back to ``"unknown"`` when the distribution is not installed, which
    keeps the banner and the handshake from raising.
    """
    try:
        from importlib.metadata import version

        return version("ergane-cli")
    except Exception:
        return "unknown"


def image_reference(version: str) -> str:
    """Fully-qualified image reference for a pinned CLI version."""
    return f"{IMAGE_REPOSITORY}:{version}"


def engine_skew(identity: EngineIdentity | None) -> str | None:
    """Refusal sentence when the running engine's version differs from the CLI.

    Returns ``None`` when the versions match or when no identity file was found,
    preserving today's "check activates only on evidence" behaviour for native
    engines and pre-105 containers.

    The sentence names both versions, the two remedies (`ergane engine upgrade`
    and `docker pull <repo>:<cli>`), what to do when neither can work because the
    release published no image (175-US3), and the absolute path of the identity
    record so an operator whose engine is gone can clear a stale record that a
    killed container never removed.
    """
    if identity is None:
        return None
    cli = cli_version()
    if identity.version == cli:
        return None
    path = identity_path(resolve_state_home()).resolve()
    return (
        f"engine is running ergane {identity.version}; this CLI is {cli} — they must match. "
        f"Upgrade with `ergane engine upgrade`, or pull the pinned image directly: "
        f"docker pull {image_reference(cli)}. "
        f"Both need a published image, which not every release has. Without one, "
        f"wait until no build is in flight, then re-run `ergane install` from a "
        f"source checkout of {cli}, which builds it and replaces the engine. "
        f"If that engine is gone, this record is stale — remove {path}."
    )


def loopback_gateway(url: str, source: str) -> str | None:
    """Refusal sentence when the engine is a container and ``url`` is this machine.

    The gateway's address is resolved on this host and used by the worker. Inside
    the engine container a loopback address is the container itself, so the first
    call to it fails, and what used to find out was the judge, after a full build.

    Returns ``None`` for any other address, and when no identity record says a
    container is running: on a native host the address means the same to both.
    The sentence names ``source``, what supplied the address, and the record, for
    the same reason `engine_skew` does: a killed container leaves one behind.
    """
    if not _is_loopback(url):
        return None
    state_home = resolve_state_home()
    if read_identity(state_home) is None:
        return None
    return (
        f"the gateway address {url} (from {source}) means the machine it is used "
        "on, and the engine runs in a container, where that is the container "
        "itself: no agent and no judge could reach the gateway. Give an address "
        "that this host and the container both reach; LITELLM_PROXY_URL, while it "
        "is set, overrides the one the control-plane config declares. If that "
        "engine is gone, this record is stale — remove "
        f"{identity_path(state_home).resolve()}."
    )


def _is_loopback(url: str) -> bool:
    """Whether a URL, with or without its scheme, means the machine it is used on.

    The unspecified address is one: a client that dials ``0.0.0.0`` on Linux
    reaches its own machine, so it works on the host just as loopback does.
    """
    try:
        host = urlsplit(url if "://" in url else f"//{url}").hostname or ""
    except ValueError:
        return False
    host = host.removesuffix(".")
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_unspecified


def identity_path(state_home: str | Path) -> Path:
    """Absolute path to the identity record under a state home.

    This performs the same join as ``supervision_home()`` so the host and the
    container converge on one path, but it takes the resolved state home as an
    argument rather than re-resolving from environment variables.  Inside the
    supervisor, ``state_home`` comes from the injected ``config``; on the host,
    callers pass ``resolve_state_home()``.
    """
    return Path(state_home) / "ergane" / "supervision" / IDENTITY_FILENAME


def _now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_identity(state_home: str | Path, identity: EngineIdentity) -> Path:
    """Write the identity record atomically: temp file, then rename.

    Atomic rename means a restart replaces the file whole and a concurrent
    reader never sees a partial JSON document.
    """
    path = identity_path(state_home)
    path.parent.mkdir(parents=True, exist_ok=True)
    document: dict[str, Any] = {
        "version": identity.version,
        "started_at": identity.started_at,
        "image_reference": identity.image_reference,
        "image_digest": identity.image_digest,
        "build": identity.build,
    }
    with tempfile.NamedTemporaryFile(
        mode="w",
        prefix=f".{IDENTITY_FILENAME}.",
        suffix=".tmp",
        dir=str(path.parent),
        delete=False,
    ) as tmp:
        tmp.write(json.dumps(document, indent=2))
        tmp_path = Path(tmp.name)
    tmp_path.replace(path)
    return path


def read_identity(state_home: str | Path) -> EngineIdentity | None:
    """Read and parse the identity record, or return None when absent/unparseable."""
    path = identity_path(state_home)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    try:
        return EngineIdentity(
            version=document["version"],
            started_at=document["started_at"],
            image_reference=document.get("image_reference"),
            image_digest=document.get("image_digest"),
            build=document.get("build"),
        )
    except Exception:
        return None


def remove_identity(state_home: str | Path) -> None:
    """Best-effort removal of the identity record.

    A missing file is not an error; no exception escapes.  This is the second
    half of the lifetime contract: an engine that has stopped advertises
    nothing.
    """
    try:
        identity_path(state_home).unlink(missing_ok=True)
    except Exception:
        pass
