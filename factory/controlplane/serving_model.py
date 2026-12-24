"""Whether the model behind an alias is the one the gateway maps it to.

A local model server often answers any name with whatever model it has loaded. A
mistyped mapping in the gateway then completes happily, and every record of the
attempt carries the name that was asked for. The completion's own `model` cannot
show it, because the gateway echoes the alias there. So the comparison is made
one step back: the model the gateway is configured to ask for, against the list
the server itself publishes.

It is a careful accusation. Only a server that lists exactly one model, and a
different one, is reported as wrong: a server with several usually refuses a name
it does not have, and it has already answered this one. Everything that could not
be compared, a name that is only partly the other included, is reported as not
confirmed, never as agreement.

The server's address is learned from the gateway rather than declared by the
operator, so it is asked with no credential, as every discovered address is (spec
055).
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from typing import Sequence
from urllib.parse import urlsplit, urlunsplit

import httpx

from factory.usage.litellm_client import ModelDeployment

#: What an alias maps to when the gateway does not say. Never the alias itself.
UNKNOWN_MODEL = "unknown"

#: How many of a server's names a report repeats, and how much of each.
_LISTED_NAMES = 3
_NAME_CHARS = 120

#: Parts of a name that say how a file is stored, never which model is in it.
_STORAGE = re.compile(r"-(?:gguf|mlx|latest|\d{5}-of-\d{5})(?=-|$)")

#: The quantisation at the end of a name. One that is not recognised here costs a
#: confirmation and nothing else: the names then only partly agree.
_QUANTISATION = re.compile(
    r"(?:-(?:(?:(?:ud|i1)-)?i?q\d(?:-(?:[01k]|xxs|xs|s|m|l|xl|nl))*"
    r"|(?:bf|fp|f|int|nf)\d{1,2}|\d{1,2}-?bit|awq|gptq))+$"
)


@dataclass(frozen=True)
class ServingModel:
    """What stands behind one alias, as far as could be read.

    `mismatch` is a sentence when a server was found to run another model;
    `unconfirmed` is the reason the comparison settled nothing. Both `None` means
    every server behind the alias lists the mapped model.
    """

    mapped: str
    mismatch: str | None = None
    unconfirmed: str | None = None


class ServingModelCheck:
    """Asks each server once, however many aliases stand on it."""

    def __init__(self, client: httpx.AsyncClient, gateway_url: str) -> None:
        self._client = client
        self._gateway_is_local = _is_loopback(gateway_url)
        self._listings: dict[str, tuple[str, ...]] = {}

    async def judge(
        self, alias: str, deployments: Sequence[ModelDeployment]
    ) -> ServingModel:
        named = [deployment for deployment in deployments if deployment.model]
        if not named:
            return ServingModel(
                mapped=UNKNOWN_MODEL,
                unconfirmed="the gateway does not report what the alias maps to",
            )

        mapped = ", ".join(dict.fromkeys(str(entry.model) for entry in named))
        unconfirmed: str | None = None
        for deployment in named:
            model = str(deployment.model)
            address = _public_address(deployment.api_base)
            if address is None:
                unconfirmed = "the gateway reports no server address to ask"
                continue
            if _is_loopback(address) and not self._gateway_is_local:
                unconfirmed = f"{address} is an address on the gateway's own host"
                continue
            listed = await self._listing(address)
            if not listed:
                unconfirmed = f"no model list could be read at {address}"
                continue
            agreement = {name: _same_model(model, name) for name in listed}
            if True in agreement.values():
                continue
            undecided = [name for name, same in agreement.items() if same is None]
            if undecided:
                unconfirmed = (
                    f"the server at {address} lists `{_shown(undecided[0])}`, which "
                    f"may or may not be `{model}`"
                )
                continue
            if len(listed) == 1:
                return ServingModel(
                    mapped=mapped,
                    mismatch=(
                        f"alias `{alias}` maps to `{model}`, but the server at "
                        f"{address} serves only `{_shown(listed[0])}`, so an attempt "
                        f"on this alias runs that model and records the other; "
                        f"correct the alias's model in the gateway, or start the "
                        f"server under the mapped name"
                    ),
                )
            unconfirmed = (
                f"the server at {address} lists {len(listed)} models and not "
                f"`{model}`: "
                + ", ".join(f"`{_shown(name)}`" for name in listed[:_LISTED_NAMES])
                + (", ..." if len(listed) > _LISTED_NAMES else "")
            )
        return ServingModel(mapped=mapped, unconfirmed=unconfirmed)

    async def _listing(self, address: str) -> tuple[str, ...]:
        """The names the server at `address` publishes, or nothing readable."""
        if address not in self._listings:
            self._listings[address] = await self._read_listing(address)
        return self._listings[address]

    async def _read_listing(self, address: str) -> tuple[str, ...]:
        # An address may or may not carry the `/v1` its model list lives under.
        paths = ["/models"]
        if not address.endswith("/v1"):
            paths.append("/v1/models")
        for path in paths:
            try:
                response = await self._client.get(f"{address}{path}")
            except Exception:
                # Nothing answered, so the second path would wait for nothing.
                # Any error, not only httpx's: the address is whatever the
                # gateway was configured with, and the alias itself has already
                # answered, so no way of failing to ask may fail the check.
                return ()
            try:
                body = response.json() if response.status_code == 200 else None
            except ValueError:
                continue
            entries = body.get("data") if isinstance(body, dict) else None
            if isinstance(entries, list):
                return tuple(
                    dict.fromkeys(
                        entry["id"]
                        for entry in entries
                        if isinstance(entry, dict)
                        and isinstance(entry.get("id"), str)
                        and any(char.isalnum() for char in entry["id"])
                    )
                )
        return ()


def _same_model(mapped: str, listed: str) -> bool | None:
    """Whether two spellings name one model, or `None` when they do not settle it.

    A name that leaves its quantisation out agrees with any. A name that is only
    part of the other may be a shorter spelling of it or a different model
    (`-instruct`, `-coder`), and the names alone cannot say which.
    """
    left, left_quantisation = _model_and_quantisation(mapped)
    right, right_quantisation = _model_and_quantisation(listed)
    if left == right:
        return (
            left_quantisation in right_quantisation
            or right_quantisation in left_quantisation
        )
    return None if left in right or right in left else False


def _model_and_quantisation(name: str) -> tuple[str, str]:
    """A name's two halves, without its provider, directory or punctuation."""
    last = name.strip().replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower()
    spelled = _STORAGE.sub("", re.sub(r"[\W_]+", "-", last).strip("-"))
    found = _QUANTISATION.search(spelled)
    model = spelled[: found.start()] if found else spelled
    return model.replace("-", ""), spelled[len(model) :].replace("-", "")


def _shown(name: str) -> str:
    """A server's own text, kept to one short line."""
    return " ".join(name.split())[:_NAME_CHARS]


def _public_address(address: str | None) -> str | None:
    """`address` without the credentials a URL can carry, or `None` if unusable."""
    try:
        parts = urlsplit(address or "")
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not host:
        return None
    return urlunsplit(
        (parts.scheme, parts.netloc.rpartition("@")[2], parts.path.rstrip("/"), "", "")
    )


def _is_loopback(address: str) -> bool:
    """Whether `address` means the machine it is used on."""
    host = urlsplit(address).hostname or ""
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        parsed = ipaddress.ip_address(host)
    except ValueError:
        return False
    return parsed.is_loopback or parsed.is_unspecified
