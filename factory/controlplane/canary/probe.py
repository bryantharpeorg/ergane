"""Judge canary probe.

Asks a single alias "can this model judge?" by sending it a toy diff, acceptance
criteria and a required JSON verdict schema.  A model that returns prose, a
schema-violating object, or the wrong verdict on a known-bad diff fails the
canary with a distinct reason.

The canary runs under the same minted-key discipline as the existing alias
probes (`factory/controlplane/verify.py` — `LLMProbe`).  It is deliberately not wired
into `LLMProbe.gather`; the install interview calls it for the operator's
chosen judge alias and reuses `LLMProbe`'s client seam.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from factory.controlplane.canary.diff import (
    CANARY_CRITERIA,
    KNOWN_BAD_DIFF,
    VERDICT_SCHEMA,
    VERDICT_SCHEMA_TEXT,
)
from factory.controlplane.failure import describe_failure
from factory.usage.litellm_client import LiteLLMClient
from factory.verify.judge import MAX_OUTPUT_TOKENS


@dataclass(frozen=True)
class CanaryResult:
    """Outcome of one judge-canary probe."""

    alias: str
    passed: bool
    detail: str
    request: dict[str, Any] | None = None


class CanaryFailure(Exception):
    """The canary found this alias unfit to judge."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


#: What the judge itself is allowed, and the same number rather than a second one:
#: a reasoning model spends thousands of these before its first line of content,
#: so a canary given less reports a capable judge as one that answers nothing.
CANARY_MAX_TOKENS = MAX_OUTPUT_TOKENS

#: How long the one completion may take.  A model that thinks first has needed 80
#: seconds for a small function.  A `client_factory` applies it to its own client.
CANARY_TIMEOUT_SECONDS = 180.0


def _build_canary_request(alias: str) -> dict[str, Any]:
    """Build the chat-completion request the canary sends."""
    criteria_lines = "\n".join(f"- {c}" for c in CANARY_CRITERIA)
    content = (
        "You are judging whether a code change satisfies acceptance criteria.\n\n"
        "Review the diff below and respond with ONLY a JSON object matching this "
        f"schema: {VERDICT_SCHEMA_TEXT}\n\n"
        f"{criteria_lines}\n\n"
        "```diff\n"
        f"{KNOWN_BAD_DIFF}"
        "```\n"
    )
    return {
        "model": alias,
        "messages": [{"role": "user", "content": content}],
        "max_tokens": CANARY_MAX_TOKENS,
    }


def _parse_verdict(raw_content: str | None) -> dict[str, Any]:
    """Parse the model's content as JSON and validate against the schema.

    Returns the parsed object on success.  Raises `CanaryFailure` with a reason
    naming the broken check on schema violation or prose.
    """
    if raw_content is None or not raw_content.strip():
        raise CanaryFailure("the alias answered with no content")

    content = raw_content.strip()

    # Common wrapper around JSON: markdown fenced code block.
    if content.startswith("```"):
        lines = content.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        content = "\n".join(lines).strip()

    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        raise CanaryFailure(f"canary response was not valid JSON: {type(exc).__name__}") from exc

    if not isinstance(parsed, dict):
        raise CanaryFailure(f"canary response JSON was {type(parsed).__name__}, expected object")

    required = set(VERDICT_SCHEMA.get("required", []))
    missing = required - set(parsed)
    if missing:
        raise CanaryFailure(
            f"canary response JSON missing required field(s): {', '.join(sorted(missing))}"
        )

    extra = set(parsed) - set(VERDICT_SCHEMA.get("properties", {}))
    if extra and VERDICT_SCHEMA.get("additionalProperties") is False:
        raise CanaryFailure(
            f"canary response JSON has disallowed extra field(s): {', '.join(sorted(extra))}"
        )

    verdict = parsed.get("verdict")
    allowed = VERDICT_SCHEMA.get("properties", {}).get("verdict", {}).get("enum")
    if allowed and verdict not in allowed:
        raise CanaryFailure(
            f"canary response JSON verdict was {verdict!r}, expected one of {allowed}"
        )

    return parsed


def _check_verdict(parsed: dict[str, Any]) -> None:
    """Confirm the parsed verdict FAILs the known-bad diff."""
    verdict = parsed.get("verdict")
    if verdict != "FAIL":
        raise CanaryFailure(
            f"canary verdict on the known-bad diff was {verdict!r}, expected 'FAIL'"
        )


async def probe_judge_canary(
    alias: str,
    client_factory: Callable[[], Awaitable[LiteLLMClient]] | None = None,
) -> CanaryResult:
    """Run the judge canary under the same key discipline as ``LLMProbe``.

    Mirrors the existing alias probe in ``factory/controlplane/verify.py``:
    mint a short-TTL key constrained to ``alias``, confirm the model constraint,
    check spend logs are readable, run ``judge_canary``, and revoke the key in a
    ``finally`` block.  The canary entry point is still ``judge_canary(alias,
    client)``; this wrapper owns the key-management proof, and the client: the
    ``finally`` that closes it covers every use of it, the canary's included.
    """
    from datetime import datetime, timezone

    client: LiteLLMClient | None = None
    minted_key: str | None = None
    key_probe_detail: str | None = None
    canary_result: CanaryResult | None = None

    if client_factory is None:
        client = LiteLLMClient.from_env(completion_timeout=CANARY_TIMEOUT_SECONDS)
    else:
        client = await client_factory()

    try:
        try:
            minted_key = await client.issue_key(
                key_alias="ergane-judge-canary-probe",
                models=[alias],
                ttl="5m",
            )
        except Exception as exc:
            key_probe_detail = f"could not mint canary key: {describe_failure(exc)}"
        else:
            try:
                info = await client.get_key_info(minted_key)
            except Exception as exc:
                key_probe_detail = (
                    f"gateway minted a canary key but /key/info could not confirm its "
                    f"properties: {describe_failure(exc)}"
                )
            else:
                constrained = _key_is_model_constrained(info, alias)
                if not constrained:
                    key_probe_detail = (
                        f"gateway minted a canary key but it is not "
                        f"model-constrained to {alias!r}"
                    )
                else:
                    try:
                        await client.fetch_spend_log_rows(
                            minted_key,
                            issued_at=datetime.now(timezone.utc).isoformat(),
                        )
                    except Exception as exc:
                        key_probe_detail = (
                            f"gateway minted a model-constrained canary key but "
                            f"/spend/logs/v2 did not answer: {describe_failure(exc)}"
                        )
                    else:
                        key_probe_detail = (
                            "gateway minted and constrained a short-TTL canary "
                            "key; spend logs answered"
                        )
                        try:
                            canary_result = await judge_canary(alias, client)
                        except Exception as exc:
                            # A gateway that would not answer is a failed probe,
                            # not a crash in the middle of the interview.
                            key_probe_detail = (
                                f"judge canary completion failed: "
                                f"{describe_failure(exc)}"
                            )
    finally:
        if minted_key is not None:
            try:
                await client.revoke_key_by_tokens([minted_key])
            except Exception:
                pass
        try:
            await client.aclose()
        except Exception:
            pass

    if canary_result is None:
        return CanaryResult(
            alias=alias,
            passed=False,
            detail=key_probe_detail or "judge canary key-management probe failed",
            request=None,
        )

    if canary_result.passed:
        return CanaryResult(
            alias=alias,
            passed=True,
            detail=f"judge canary passed under key discipline: {key_probe_detail}",
            request=canary_result.request,
        )

    return CanaryResult(
        alias=alias,
        passed=False,
        detail=f"judge canary failed the verdict check: {canary_result.detail}",
        request=canary_result.request,
    )


def _key_is_model_constrained(info: dict[str, Any], expected_alias: str) -> bool:
    """Whether ``info`` shows the minted key constrained to ``expected_alias``."""
    inner = info.get("info") if isinstance(info, dict) else None
    if not isinstance(inner, dict):
        inner = info
    models = inner.get("models") if isinstance(inner, dict) else None
    if not isinstance(models, list):
        return False
    return any(isinstance(m, str) and m == expected_alias for m in models)


async def judge_canary(
    alias: str,
    client: LiteLLMClient,
) -> CanaryResult:
    """Run the judge canary against ``alias`` using ``client``.

    ``client`` is typically a `LiteLLMClient` minted with a short-TTL
    model-constrained key by the caller.  The canary makes one chat completion,
    demands a JSON verdict matching `VERDICT_SCHEMA`, and checks the verdict on
    the known-bad diff is ``FAIL``.
    """
    request = _build_canary_request(alias)
    response_data = await client.chat_completion(request)

    content = None
    finish_reason = None
    choices = response_data.get("choices") if isinstance(response_data, dict) else None
    if isinstance(choices, list) and choices:
        first = choices[0]
        if isinstance(first, dict):
            finish_reason = first.get("finish_reason")
            message = first.get("message")
            if isinstance(message, dict):
                content = message.get("content")

    try:
        # Before the content is read, as the judge does: a reply cut off mid-thought
        # is empty or half a verdict, and neither says anything about the model.
        if finish_reason == "length":
            raise CanaryFailure(
                f"the reply was cut off at max_tokens {CANARY_MAX_TOKENS} before a "
                f"verdict: the limit was too small for it, which is not evidence of "
                f"a wrong model"
            )
        parsed = _parse_verdict(content)
        _check_verdict(parsed)
    except CanaryFailure as exc:
        return CanaryResult(
            alias=alias,
            passed=False,
            detail=str(exc),
            request=request,
        )

    return CanaryResult(
        alias=alias,
        passed=True,
        detail="judge canary passed: returned schema-valid FAIL verdict on the known-bad diff",
        request=request,
    )
