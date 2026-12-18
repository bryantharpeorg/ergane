"""Transport-neutral values shared by the gateway and subscription scorers."""

from __future__ import annotations

from dataclasses import dataclass

from factory.attestation.models import JudgeDelivery


class JudgeUnavailableError(RuntimeError):
    """Unavailable scoring; typed subscription outages may use a declared fallback."""

    def __init__(self, message: str, *, deliveries: tuple[JudgeDelivery, ...] = (),
                 outage: bool = False, permanent: bool = False):
        super().__init__(message)
        self.deliveries = deliveries
        self.outage = outage
        self.permanent = permanent


@dataclass(frozen=True)
class Completion:
    """One completed scoring transport response and its usage evidence."""

    content: str
    response_id: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    deliveries: tuple[JudgeDelivery, ...] = ()
    cached_input_tokens: int | None = None
