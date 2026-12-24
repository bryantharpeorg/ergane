"""Tests for the LLM probe's persona sweep (054-US3).

The probe used to complete only for the hardcoded `implementer` persona. US3
requires it to prove every distinct model alias the registry can dispatch, once
per alias, while reporting every failure and skipping deterministic personas.

Suite output:

.. code-block:: text

    placeholder — will be updated after the first run.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

import factory.controlplane.verify as verify_module
from factory.config import DETERMINISTIC_AGENT, SUBSCRIPTION_AGENT, Persona, WriteScope
from factory.controlplane.config import ControlPlaneConfig as Cfg
from factory.usage.litellm_client import LiteLLMClient, ModelDeployment


@dataclass(frozen=True)
class _ProbeRecord:
    """One alias completion observed by the fake."""

    alias: str
    persona: str
    request_model: str


class _AliasRecordingLLMClient:
    """A fake LiteLLM client that records every completion and answers one choice."""

    def __init__(self) -> None:
        self.calls: list[_ProbeRecord] = []
        self.requests: list[dict[str, Any]] = []
        self._issued_models: list[str] = []

    async def chat_completion(self, request: dict[str, Any]) -> dict[str, Any]:
        # The request carries the model alias the probe resolved.
        alias = request.get("model", "unknown")
        # The caller context is reconstructed from the probe's internal state
        # via a side channel set by the fake factory below.
        persona = _current_probe_persona.get("persona", "unknown")
        self.calls.append(_ProbeRecord(alias=alias, persona=persona, request_model=alias))
        self.requests.append(request)
        return {"choices": [{"message": {"content": "pong"}}]}

    async def issue_key(
        self,
        *,
        key_alias: str,
        models: list[str],
        metadata: dict[str, Any] | None = None,
        ttl: str | None = None,
    ) -> str:
        self._issued_models = list(models)
        return "sk-fake-verify-key"

    async def get_key_info(self, key: str) -> dict[str, Any]:
        return {
            "key": key,
            "info": {
                "key_alias": "verify-probe",
                "models": list(self._issued_models),
                "metadata": {},
                "spend": 0.0,
            },
        }

    async def fetch_spend_log_rows(self, key: str, *, issued_at: str) -> list[dict[str, Any]]:
        return []

    async def revoke_key_by_tokens(self, keys: list[str]) -> bool:
        return True

    async def aclose(self) -> None:
        pass


_current_probe_persona: dict[str, str] = {}


class _RecordingLLMFactory:
    """Returns the same recording client; captures the config each time."""

    def __init__(self, client: _AliasRecordingLLMClient) -> None:
        self.client = client
        self.calls: list[Cfg.LLM] = []

    def __call__(self, config: Cfg.LLM) -> _AliasRecordingLLMClient:
        self.calls.append(config)
        return self.client


def _passing_host_seam() -> dict[str, Any]:
    """Simulate a host with every prerequisite present and usable."""
    return {
        "bwrap": {"present": True, "usable": True},
        "git": {"present": True, "usable": True},
        "gh": {"present": True, "usable": True},
    }


def _config(llm_base_url: str = "http://llm.test/v1") -> Cfg:
    """Build a minimal gateway-mode control-plane config."""
    from factory.controlplane.config import parse_controlplane_config

    toml = (
        "version = 1\n"
        "\n"
        "[llm]\n"
        'mode = "gateway"\n'
        f'base_url = "{llm_base_url}"\n'
        'master_key_env = "ERGANE_LLM_MASTER_KEY"\n'
        "\n"
        "[memory]\n"
        'backend = "none"\n'
        "\n"
        "[temporal]\n"
        'mode = "managed"\n'
        "\n"
        "[telemetry]\n"
        "\n"
        "[escalation]\n"
        'adapter = "telegram"\n'
    )
    return parse_controlplane_config(toml, source="test-config")


def _persona(
    name: str,
    model: str | None,
    *,
    agent: str = "claude-code",
    fallback: str | None = None,
) -> Persona:
    return Persona(
        name=name,
        agent=agent,
        model=model,
        fallback=fallback,
        skills=(),
        write_scope=WriteScope.WORKTREE,
        needs_worktree=True,
    )


@pytest.fixture
def recording_client() -> _AliasRecordingLLMClient:
    return _AliasRecordingLLMClient()


@pytest.fixture
def recording_factory(
    recording_client: _AliasRecordingLLMClient,
) -> _RecordingLLMFactory:
    return _RecordingLLMFactory(recording_client)


@pytest.fixture(autouse=True)
def _patch_host_and_llm_seams(
    monkeypatch: pytest.MonkeyPatch,
    recording_factory: _RecordingLLMFactory,
) -> None:
    """Give every test a passing host and a recording LLM seam."""
    monkeypatch.setattr(verify_module, "_host_seam_factory", _passing_host_seam)
    monkeypatch.setattr(verify_module, "_llm_client_factory", recording_factory)
    monkeypatch.setattr(verify_module, "_telegram_bot_factory", _raising_telegram_factory)
    monkeypatch.setattr(verify_module, "_temporal_client_factory", _raising_temporal_factory)


def _raising_telegram_factory(config: Cfg.Escalation, **kwargs: Any) -> Any:
    raise verify_module.ServiceNotAnswering("escalation", reason="not configured in this test")


def _raising_temporal_factory(config: Cfg.Temporal) -> Any:
    raise verify_module.ServiceNotAnswering("temporal", reason="not configured in this test")


# ---------------------------------------------------------------------------
# T020 [US3-S1] probed aliases equal distinct dispatchable aliases in registry
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_llm_probe_probes_every_distinct_dispatchable_alias(
    monkeypatch: pytest.MonkeyPatch,
    recording_factory: _RecordingLLMFactory,
) -> None:
    """US3-S1: the set of aliases probed equals the set of distinct aliases
    every LLM persona in the registry resolves to."""
    registry = {
        "architect": _persona("architect", "ollama-cloud/deepseek-v4-flash", fallback="local/qwen3.6-27b"),
        "implementer": _persona("implementer", "ollama-cloud/kimi-k2.7-code", fallback="local/qwen3.6-27b"),
        "verifier": _persona("verifier", None, agent=DETERMINISTIC_AGENT),
        "closer": _persona("closer", "anthropic/claude-opus-5", fallback="ollama-cloud/kimi-k2.7-code"),
    }
    monkeypatch.setattr(verify_module, "_load_personas_for_probe", lambda: registry)
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake")

    config = _config()
    probe = verify_module.LLMProbe()
    snapshot = await probe.gather(config)
    finding = probe.evaluate(snapshot)

    # Probe must have completed, and the recorded aliases must match the
    # distinct set of model + fallback aliases across all LLM personas.
    assert finding.passed is True, finding.detail
    expected = {
        "ollama-cloud/deepseek-v4-flash",
        "ollama-cloud/kimi-k2.7-code",
        "local/qwen3.6-27b",
        "anthropic/claude-opus-5",
    }
    actual = {call.alias for call in recording_factory.client.calls}
    assert actual == expected, f"probed {actual} != expected {expected}"


# ---------------------------------------------------------------------------
# T021 [US3-S2] two personas sharing one alias cause exactly one completion
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_llm_probe_probes_shared_alias_exactly_once(
    monkeypatch: pytest.MonkeyPatch,
    recording_factory: _RecordingLLMFactory,
) -> None:
    """US3-S2: when two personas share one model alias, the probe completes
    against that alias exactly once."""
    registry = {
        "a": _persona("a", "shared-alias"),
        "b": _persona("b", "shared-alias"),
    }
    monkeypatch.setattr(verify_module, "_load_personas_for_probe", lambda: registry)
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake")

    config = _config()
    probe = verify_module.LLMProbe()
    snapshot = await probe.gather(config)
    finding = probe.evaluate(snapshot)

    assert finding.passed is True, finding.detail
    calls_for_shared = [c for c in recording_factory.client.calls if c.alias == "shared-alias"]
    assert len(calls_for_shared) == 1


@pytest.mark.asyncio
async def test_a_passing_alias_probe_claims_only_that_the_alias_answers(
    monkeypatch: pytest.MonkeyPatch,
    recording_factory: _RecordingLLMFactory,
) -> None:
    """One token is all it asks for (103 FR-007), so one token is all it proved:
    a model that answers this can still be unable to finish a story."""
    monkeypatch.setattr(
        verify_module, "_load_personas_for_probe", lambda: {"a": _persona("a", "an-alias")}
    )
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake")

    probe = verify_module.LLMProbe()
    finding = probe.evaluate(await probe.gather(_config()))

    assert finding.passed is True, finding.detail
    assert [r["max_tokens"] for r in recording_factory.client.requests] == [1]
    assert "not that it can finish real work" in finding.detail


def _subscription(name: str, *, fallback: str | None = None) -> Persona:
    return _persona(name, f"cli-{name}", agent=SUBSCRIPTION_AGENT, fallback=fallback)


@pytest.mark.asyncio
async def test_a_registry_that_uses_only_subscriptions_is_not_a_failure(
    monkeypatch: pytest.MonkeyPatch,
    recording_factory: _RecordingLLMFactory,
) -> None:
    """It failed for the missing key, and with a key set it failed for having no
    aliases, so an operator with nothing to fix could never see it pass."""
    registry = {
        "implementer": _subscription("implementer"),
        "judge": _subscription("judge"),
        "verifier": _persona("verifier", None, agent=DETERMINISTIC_AGENT),
    }
    monkeypatch.setattr(verify_module, "_load_personas_for_probe", lambda: registry)
    monkeypatch.delenv("ERGANE_LLM_MASTER_KEY", raising=False)

    probe = verify_module.LLMProbe()
    finding = probe.evaluate(await probe.gather(_config()))

    assert finding.passed is True, finding.detail
    assert "skipped by declaration" in finding.detail
    assert "implementer, judge" in finding.detail and "verifier" not in finding.detail
    # Nothing was checked, and what a build start still asks for is not hidden.
    assert "http://llm.test/v1" in finding.detail
    assert recording_factory.calls == []


@pytest.mark.asyncio
async def test_the_judges_gateway_fallback_is_probed_and_a_builders_is_not(
    monkeypatch: pytest.MonkeyPatch,
    recording_factory: _RecordingLLMFactory,
) -> None:
    """D-100 gives a subscription judge a gateway fallback. A subscription builder
    holds no gateway key, so nothing ever asks the gateway for its fallback."""
    registry = {
        "implementer": _subscription("implementer", fallback="never-asked-for"),
        "judge": _subscription("judge", fallback="gateway-judge"),
    }
    monkeypatch.setattr(verify_module, "_load_personas_for_probe", lambda: registry)
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake")

    probe = verify_module.LLMProbe()
    snapshot = await probe.gather(_config())

    assert probe.evaluate(snapshot).passed is True, snapshot.detail
    assert [call.alias for call in recording_factory.client.calls] == ["gateway-judge"]
    assert snapshot.persona_by_alias == {"gateway-judge": ("judge",)}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "registry",
    [
        {},
        {"verifier": _persona("verifier", None, agent=DETERMINISTIC_AGENT)},
        {"implementer": _persona("implementer", "example/your-model")},
    ],
    ids=["empty", "deterministic-only", "example"],
)
async def test_a_registry_that_was_never_filled_in_still_fails(
    registry: dict[str, Persona], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(verify_module, "_load_personas_for_probe", lambda: registry)
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake")

    probe = verify_module.LLMProbe()
    finding = probe.evaluate(await probe.gather(_config()))

    assert finding.passed is False
    assert "skipped by declaration" not in finding.detail


# ---------------------------------------------------------------------------
# T022 [US3-S3] one unknown alias is reported, and the sweep continues
# ---------------------------------------------------------------------------


class _RefusingForOneAliasLLMClient:
    """Answers one choice for every alias except the unknown one."""

    def __init__(self, unknown_alias: str) -> None:
        self.unknown_alias = unknown_alias
        self.calls: list[_ProbeRecord] = []
        self._issued_models: list[str] = []

    async def chat_completion(self, request: dict[str, Any]) -> dict[str, Any]:
        alias = request.get("model", "unknown")
        persona = _current_probe_persona.get("persona", "unknown")
        self.calls.append(_ProbeRecord(alias=alias, persona=persona, request_model=alias))
        if alias == self.unknown_alias:
            raise RuntimeError(f"gateway does not know alias `{alias}`")
        return {"choices": [{"message": {"content": "pong"}}]}

    async def issue_key(
        self,
        *,
        key_alias: str,
        models: list[str],
        metadata: dict[str, Any] | None = None,
        ttl: str | None = None,
    ) -> str:
        self._issued_models = list(models)
        return "sk-fake-verify-key"

    async def get_key_info(self, key: str) -> dict[str, Any]:
        return {
            "key": key,
            "info": {
                "key_alias": "verify-probe",
                "models": list(self._issued_models),
                "metadata": {},
                "spend": 0.0,
            },
        }

    async def fetch_spend_log_rows(self, key: str, *, issued_at: str) -> list[dict[str, Any]]:
        return []

    async def revoke_key_by_tokens(self, keys: list[str]) -> bool:
        return True

    async def aclose(self) -> None:
        pass


@pytest.mark.asyncio
async def test_llm_probe_reports_unknown_alias_and_continues_sweep(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US3-S3: an alias the gateway does not know produces a finding naming
    the alias and the personas that use it; the remaining aliases still report."""
    unknown = "unknown-alias"
    registry = {
        "first": _persona("first", "known-a"),
        "second": _persona("second", unknown),
        "third": _persona("third", "known-b"),
    }
    monkeypatch.setattr(verify_module, "_load_personas_for_probe", lambda: registry)
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake")

    refusing_client = _RefusingForOneAliasLLMClient(unknown)
    monkeypatch.setattr(
        verify_module,
        "_llm_client_factory",
        lambda config: refusing_client,
    )

    config = _config()
    probe = verify_module.LLMProbe()
    snapshot = await probe.gather(config)
    finding = probe.evaluate(snapshot)

    assert finding.passed is False, finding.detail
    assert unknown in finding.detail
    # The finding must name the persona that would have used the unknown alias.
    assert "second" in finding.detail
    # The remaining aliases still passed and are reported.
    assert "known-a" in finding.detail or "known-b" in finding.detail or "passed" in finding.detail.lower()

    # Every alias was still attempted.
    actual_aliases = {call.alias for call in refusing_client.calls}
    assert actual_aliases == {"known-a", unknown, "known-b"}


# ---------------------------------------------------------------------------
# T023 [US3-S4] a persona declared agent: none is skipped
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_llm_probe_skips_agent_none_persona(
    monkeypatch: pytest.MonkeyPatch,
    recording_factory: _RecordingLLMFactory,
) -> None:
    """US3-S4: personas with `agent: none` have no model by construction and
    must not trigger a completion attempt."""
    registry = {
        "worker": _persona("worker", "model-a"),
        "verifier": _persona("verifier", None, agent=DETERMINISTIC_AGENT),
    }
    monkeypatch.setattr(verify_module, "_load_personas_for_probe", lambda: registry)
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake")

    config = _config()
    probe = verify_module.LLMProbe()
    snapshot = await probe.gather(config)
    finding = probe.evaluate(snapshot)

    assert finding.passed is True, finding.detail
    assert all(call.persona != "verifier" for call in recording_factory.client.calls)
    assert {call.alias for call in recording_factory.client.calls} == {"model-a"}


# ---------------------------------------------------------------------------
# T024 [US3-S5] fallback aliases are probed explicitly
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_llm_probe_probes_fallback_aliases(
    monkeypatch: pytest.MonkeyPatch,
    recording_factory: _RecordingLLMFactory,
) -> None:
    """US3-S5: the probe's behavior on fallback aliases is explicit and held
    by this test. Fallback aliases are probed because the registry declares them
    as dispatchable models."""
    registry = {
        "primary": _persona("primary", "primary-alias", fallback="fallback-alias"),
    }
    monkeypatch.setattr(verify_module, "_load_personas_for_probe", lambda: registry)
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake")

    config = _config()
    probe = verify_module.LLMProbe()
    snapshot = await probe.gather(config)
    finding = probe.evaluate(snapshot)

    assert finding.passed is True, finding.detail
    actual = {call.alias for call in recording_factory.client.calls}
    assert actual == {"primary-alias", "fallback-alias"}


# ---------------------------------------------------------------------------
# The model that answers is the one the alias is mapped to
# ---------------------------------------------------------------------------

_SERVER = "http://models.test:8080/v1"


def _mapped_gateway(
    monkeypatch: pytest.MonkeyPatch, model_info: Any, *, base_url: str = "http://llm.test"
) -> None:
    """A gateway that completes on alias `a` and reports `model_info` for it.

    The real client over a scripted transport, so the path, the credential and
    the close-before-use trap are all the shipped ones. `None` is a gateway that
    has no such endpoint.
    """

    def _answer(request: httpx.Request) -> httpx.Response:
        bodies: dict[str, Any] = {
            "/key/generate": {"key": "sk-minted"},
            "/key/info": {"info": {"models": ["a"]}},
            "/spend/logs/v2": {"data": [], "total_pages": 0},
            "/key/delete": {"deleted_keys": ["sk-minted"]},
            # The gateway echoes the alias, whatever ran: comparing this field
            # with the alias would agree with itself.
            "/chat/completions": {"model": "a", "choices": [{"message": {}}]},
        }
        if model_info is not None:
            bodies["/model/info"] = model_info
        if request.url.path not in bodies:
            return httpx.Response(404, json={"error": {"message": "no route"}})
        assert request.headers["authorization"] == "Bearer sk-fake"
        return httpx.Response(200, json=bodies[request.url.path])

    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake")
    monkeypatch.setattr(
        verify_module, "_load_personas_for_probe", lambda: {"p": _persona("p", "a")}
    )
    monkeypatch.setattr(
        verify_module,
        "_llm_client_factory",
        lambda _config: LiteLLMClient(
            base_url=base_url,
            master_key="sk-fake",
            transport=httpx.MockTransport(_answer),
        ),
    )


def _model_server(
    monkeypatch: pytest.MonkeyPatch,
    listed: list[str] | None,
    *,
    path: str = "/v1/models",
) -> list[httpx.Request]:
    """The server behind an alias, listing `listed`; `None` is one that is down."""
    requests: list[httpx.Request] = []

    def _answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if listed is None:
            raise httpx.ConnectError("refused")
        if request.url.path != path:
            return httpx.Response(404, text="not here")
        return httpx.Response(200, json={"data": [{"id": name} for name in listed]})

    monkeypatch.setattr(
        verify_module,
        "_model_server_client_factory",
        lambda: httpx.AsyncClient(transport=httpx.MockTransport(_answer)),
    )
    return requests


def _info(model: str, api_base: str | None = _SERVER) -> dict[str, Any]:
    params = {"model": model} | ({"api_base": api_base} if api_base else {})
    return {"data": [{"model_name": "a", "litellm_params": params, "model_info": {}}]}


async def _llm_finding(base_url: str = "http://llm.test") -> tuple[Any, Any]:
    probe = verify_module.LLMProbe()
    snapshot = await probe.gather(_config(base_url))
    return snapshot, probe.evaluate(snapshot)


@pytest.mark.asyncio
async def test_a_server_that_runs_another_model_fails_the_alias(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """It answered 200 to a name it does not serve, and every record said `a`."""
    _mapped_gateway(monkeypatch, _info("openai/qwen-a"))
    requests = _model_server(monkeypatch, ["other-b"])

    snapshot, finding = await _llm_finding()

    assert finding.passed is False
    assert "`openai/qwen-a`" in finding.detail
    assert "`other-b`" in finding.detail
    assert _SERVER in finding.detail
    assert snapshot.results[0].model == "openai/qwen-a"
    # The address came from the gateway, not from the operator: no credential.
    assert requests
    assert all("authorization" not in request.headers for request in requests)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("mapped", "listed"),
    [
        ("openai/qwen-a", ["qwen-a"]),
        ("openai/qwen-a", ["/srv/models/Qwen-A-Q4_K_M.gguf"]),
        ("ollama_chat/qwen-a", ["qwen-a:latest"]),
        ("openai/org/qwen-a", ["org/qwen-a"]),
        ("openai/qwen-a", ["other-b", "qwen-a"]),
        ("openai/qwen-a", ["org/Qwen-A-GGUF:UD-Q4_K_XL"]),
        ("openai/qwen-a:latest", ["Qwen-A-Q8_0-00001-of-00003.gguf"]),
        ("openai/qwen-a-4bit", ["qwen-a"]),
        ("openai/qwen3.6-a", ["Qwen-3.6-A-FP8"]),
    ],
    ids=[
        "same", "gguf-path", "latest-tag", "organisation", "one-of-several",
        "repository-and-tag", "shard", "mapping-names-more", "punctuation",
    ],
)
async def test_a_server_that_lists_the_mapped_model_passes(
    monkeypatch: pytest.MonkeyPatch, mapped: str, listed: list[str]
) -> None:
    _mapped_gateway(monkeypatch, _info(mapped))
    _model_server(monkeypatch, listed)

    snapshot, finding = await _llm_finding()

    assert finding.passed is True, finding.detail
    assert snapshot.results[0].model == mapped
    assert f"`a` (maps to `{mapped}`)" in finding.detail
    assert "not confirmed" not in finding.detail


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("mapped", "listed"),
    [
        ("openai/qwen-a", "qwen-a-coder"),
        ("openai/Qwen-A-Instruct", "/models/qwen-a-q4_k_m.gguf"),
    ],
    ids=["a-different-model", "a-shortened-name"],
)
async def test_a_name_that_only_partly_matches_passes_and_is_not_confirmed(
    monkeypatch: pytest.MonkeyPatch, mapped: str, listed: str
) -> None:
    """The names cannot tell these two apart. The first was reported as agreement
    and the second as another model."""
    _mapped_gateway(monkeypatch, _info(mapped))
    _model_server(monkeypatch, [listed])

    _snapshot, finding = await _llm_finding()

    assert finding.passed is True, finding.detail
    assert "not confirmed" in finding.detail
    assert f"`{listed}`" in finding.detail and f"`{mapped}`" in finding.detail


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("mapped", "listed"),
    [("openai/qwen-a-8b", "qwen-a-4b"), ("openai/qwen-a-q8_0", "Qwen-A-Q4_K_M.gguf")],
    ids=["size", "quantisation"],
)
async def test_a_near_miss_is_still_another_model(
    monkeypatch: pytest.MonkeyPatch, mapped: str, listed: str
) -> None:
    """Most of the name agrees, which is what a mistyped mapping looks like."""
    _mapped_gateway(monkeypatch, _info(mapped))
    _model_server(monkeypatch, [listed])

    _snapshot, finding = await _llm_finding()

    assert finding.passed is False
    assert f"`{listed}`" in finding.detail and f"`{mapped}`" in finding.detail


@pytest.mark.asyncio
async def test_a_server_with_several_models_and_not_this_one_passes_and_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Such a server usually refuses a name it lacks, and it answered this one."""
    _mapped_gateway(monkeypatch, _info("openai/qwen-a"))
    _model_server(monkeypatch, ["other-b", "other-c"])

    _snapshot, finding = await _llm_finding()

    assert finding.passed is True
    assert "not confirmed" in finding.detail
    assert "`other-b`" in finding.detail


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "listed", [None, []], ids=["server-unreachable", "empty-list"]
)
async def test_an_unreadable_model_list_is_said_and_does_not_fail(
    monkeypatch: pytest.MonkeyPatch, listed: list[str] | None
) -> None:
    _mapped_gateway(monkeypatch, _info("openai/qwen-a"))
    _model_server(monkeypatch, listed)

    _snapshot, finding = await _llm_finding()

    assert finding.passed is True, finding.detail
    assert "not confirmed" in finding.detail


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "model_info",
    [None, {"data": "?"}, {"data": [{"model_name": "b"}]}, _info("openai/qwen-a", None)],
    ids=["no-endpoint", "other-shape", "alias-absent", "hosted-provider"],
)
async def test_a_gateway_that_names_no_server_passes_and_asks_nobody(
    monkeypatch: pytest.MonkeyPatch, model_info: Any
) -> None:
    _mapped_gateway(monkeypatch, model_info)
    requests = _model_server(monkeypatch, ["other-b"])

    snapshot, finding = await _llm_finding()

    assert finding.passed is True, finding.detail
    assert "not confirmed" in finding.detail
    assert requests == []
    # Unknown is said, never filled in with the alias.
    assert snapshot.results[0].model != "a"


@pytest.mark.asyncio
async def test_a_remote_gateways_own_loopback_server_is_not_looked_for_here(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`localhost` in its mapping is its host, and ours may run something else."""
    _mapped_gateway(monkeypatch, _info("openai/qwen-a", "http://localhost:8080/v1"))
    requests = _model_server(monkeypatch, ["other-b"])

    _snapshot, finding = await _llm_finding()

    assert finding.passed is True, finding.detail
    assert "not confirmed" in finding.detail
    assert requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "api_base",
    ["os.environ/MODEL_SERVER", "http://[broken", "http://models.test:notaport/v1"],
)
async def test_a_mapping_that_is_no_usable_address_is_not_a_failure(
    monkeypatch: pytest.MonkeyPatch, api_base: str
) -> None:
    """The alias answered. What could not be asked is unconfirmed, not broken."""
    _mapped_gateway(monkeypatch, _info("openai/qwen-a", api_base))
    _model_server(monkeypatch, ["qwen-a"])

    _snapshot, finding = await _llm_finding()

    assert finding.passed is True, finding.detail
    assert "not confirmed" in finding.detail


@pytest.mark.asyncio
async def test_a_transport_that_raises_its_own_error_is_not_a_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Not every refusal to connect is an httpx error."""
    _mapped_gateway(monkeypatch, _info("openai/qwen-a"))

    def _raise(_request: httpx.Request) -> httpx.Response:
        raise UnicodeError("label empty or too long")

    monkeypatch.setattr(
        verify_module,
        "_model_server_client_factory",
        lambda: httpx.AsyncClient(transport=httpx.MockTransport(_raise)),
    )

    _snapshot, finding = await _llm_finding()

    assert finding.passed is True, finding.detail
    assert "not confirmed" in finding.detail


@pytest.mark.asyncio
async def test_the_model_list_is_found_beside_a_base_without_v1_and_credentials_stay_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mapped_gateway(
        monkeypatch,
        _info("openai/qwen-a", "http://user:hunter2@models.test:8080?key=hunter2"),
    )
    requests = _model_server(monkeypatch, ["other-b"])

    _snapshot, finding = await _llm_finding()

    assert finding.passed is False
    assert [request.url.path for request in requests] == ["/models", "/v1/models"]
    assert all("authorization" not in request.headers for request in requests)
    assert all("hunter2" not in str(request.url) for request in requests)
    assert "hunter2" not in finding.detail


@pytest.mark.asyncio
async def test_every_deployment_behind_an_alias_is_checked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A gateway may balance one alias over two servers; one wrong is wrong."""
    body = _info("openai/other-b")
    body["data"] += _info("openai/qwen-a")["data"]
    _mapped_gateway(monkeypatch, body)
    requests = _model_server(monkeypatch, ["other-b"])

    _snapshot, finding = await _llm_finding()

    assert finding.passed is False
    assert "`openai/qwen-a`" in finding.detail
    # Both name one server, and it is asked once.
    assert len(requests) == 1


@pytest.mark.asyncio
async def test_the_client_reads_the_flat_model_info_shape_too() -> None:
    body = {"a": {"litellm_params": {"model": "openai/qwen-a", "api_base": _SERVER}}}
    client = LiteLLMClient(
        base_url="http://llm.test",
        master_key="sk-fake",
        transport=httpx.MockTransport(lambda _request: httpx.Response(200, json=body)),
    )
    async with client:
        assert await client.model_deployments() == {
            "a": (ModelDeployment(model="openai/qwen-a", api_base=_SERVER),)
        }
