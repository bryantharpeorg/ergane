"""Dispatch asks each model alias for one token before it starts an epic.

A gateway lists every alias it was configured with, whatever the server behind
one is doing. Reading that list alone let an epic start on a dead alias: its
first attempts were spent on connection errors, and the ladder moved the work to
a model nobody chose.

Everything here runs the real `LiteLLMClient` over the in-memory gateway.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from typing import Any, Callable

import httpx
import pytest

import factory.activities.roadmap_activities as roadmap_activities
import factory.cli.nouns.build as build_noun
import factory.workgraph.cli as workgraph_cli
import factory.workgraph.preflight as preflight_module
from factory.config import SUBSCRIPTION_AGENT, Persona, WriteScope
from factory.usage.litellm_client import LiteLLMClient
from factory.workgraph.models import WorkGraph, WorkNode
from factory.workgraph.preflight import PreflightFinding, check_aliases
from tests.conftest import FakeLiteLLM

COMPLETIONS = "/chat/completions"
BUILDER, SPARE, JUDGE = "builder-alias", "spare-alias", "judge-alias"


def _persona(name: str, model: str, *, agent: str = "claude-code", fallback: str | None = None) -> Persona:
    return Persona(
        name=name,
        agent=agent,
        model=model,
        fallback=fallback,
        skills=(),
        write_scope=WriteScope.WORKTREE,
        needs_worktree=True,
    )


REGISTRY = {
    "implementer": _persona("implementer", BUILDER, fallback=SPARE),
    "architect": _persona("architect", BUILDER),
    "judge": _persona("judge", JUDGE),
    # In the registry and in no node: not this epic's to ask about.
    "researcher": _persona("researcher", "unused-alias"),
}


def _graph(*personas: str) -> WorkGraph:
    return WorkGraph(
        epic_id="900-an-epic",
        feature="900-an-epic",
        specs_root="specs",
        target_repo="/nowhere/target",
        nodes=[
            WorkNode(
                id=f"us{index}",
                story_key=f"US{index}",
                persona=persona,
                spec_ref=f"900:US{index}",
                requirement_keys=[f"US{index}"],
                depends_on=[],
            )
            for index, persona in enumerate(personas, start=1)
        ],
    )


@pytest.fixture
def gateway() -> FakeLiteLLM:
    fake = FakeLiteLLM()
    fake.served_models = {BUILDER, SPARE, JUDGE, "unused-alias"}
    return fake


@pytest.fixture(autouse=True)
def _no_pauses(monkeypatch: pytest.MonkeyPatch) -> None:
    """The same number of tries, without the seconds between them."""
    tries = preflight_module._ASK_AGAIN_AFTER_S
    monkeypatch.setattr(preflight_module, "_ASK_AGAIN_AFTER_S", (0.0,) * len(tries))


def _client(
    gateway: FakeLiteLLM,
    answer: Callable[[httpx.Request], httpx.Response] | None = None,
) -> LiteLLMClient:
    """A real client; `answer` stands in for the gateway's completions."""

    def _handle(request: httpx.Request) -> httpx.Response:
        if answer is not None and request.url.path == COMPLETIONS:
            return answer(request)
        return gateway._handle(request)

    return LiteLLMClient(
        base_url=gateway.base_url,
        master_key=gateway.master_key,
        transport=httpx.MockTransport(_handle),
    )


def _asked(gateway: FakeLiteLLM) -> list[tuple[str, int]]:
    return sorted(
        (call.body["model"], call.body["max_tokens"])
        for call in gateway.calls_to(COMPLETIONS)
    )


async def test_an_advertised_alias_that_cannot_answer_is_a_refusal(
    gateway: FakeLiteLLM,
) -> None:
    def _dead_builder(request: httpx.Request) -> httpx.Response:
        if BUILDER in request.content.decode():
            return httpx.Response(
                500, json={"error": {"message": "Connection error to the upstream"}}
            )
        return gateway._handle(request)

    findings = await check_aliases(
        _graph("implementer", "architect"), REGISTRY, _client(gateway, _dead_builder)
    )

    (finding,) = findings
    assert finding.check == "model-aliases-answer"
    assert finding.passed is False
    assert finding.transport is True
    for named in (BUILDER, "architect", "implementer", gateway.base_url, "Connection error to the upstream"):
        assert named in finding.detail
    assert JUDGE not in finding.detail


@pytest.mark.parametrize("model", ["opus", SPARE])
async def test_a_subscription_judges_gateway_fallback_must_be_served(
    gateway: FakeLiteLLM, model: str
) -> None:
    """It is the one alias a subscription judge asks of the gateway (D-100), and
    the install's check already asked for it. Dispatch started an epic without it."""
    judge = replace(
        REGISTRY["judge"], route="subscription", model=model, fallback=SPARE
    )
    registry = {**REGISTRY, "judge": judge}

    assert await check_aliases(_graph("architect"), registry, _client(gateway)) == []
    # Listed is enough for a fallback, and the CLI's own model is not the gateway's.
    assert _asked(gateway) == [(BUILDER, 1)]

    gateway.served_models = {BUILDER}
    [finding] = await check_aliases(_graph("architect"), registry, _client(gateway))

    assert (finding.check, finding.passed) == ("model-aliases-served", False)
    assert SPARE in finding.detail and "judge" in finding.detail


async def test_each_alias_the_epic_will_start_on_is_asked_for_one_token(
    gateway: FakeLiteLLM,
) -> None:
    """Once each however many personas share it, and not the fallback: a dead
    spare stops nothing until something needs it."""
    findings = await check_aliases(
        _graph("implementer", "architect"), REGISTRY, _client(gateway)
    )

    assert findings == []
    assert _asked(gateway) == [(BUILDER, 1), (JUDGE, 1)]


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param(httpx.ReadTimeout("still loading"), id="no-answer-in-time"),
        pytest.param(httpx.Response(408, json={"error": "timed out"}), id="gateway-gave-up-waiting"),
        pytest.param(httpx.Response(504, json={"error": "timed out"}), id="gateway-timeout"),
        pytest.param(httpx.Response(400, json={"error": "max_tokens too small"}), id="refused-the-question"),
        pytest.param(httpx.Response(422, json={"error": "unprocessable"}), id="could-not-read-the-question"),
        pytest.param(httpx.Response(429, json={"error": "try again later"}), id="rate-limited"),
        pytest.param(httpx.Response(200, json={"choices": []}), id="no-completion"),
        pytest.param(httpx.Response(200, json={"error": {"message": "dead upstream"}}), id="error-body-under-200"),
        pytest.param(httpx.Response(200, text="<html>"), id="not-json"),
    ],
)
async def test_an_answer_that_does_not_show_a_dead_model_refuses_nothing(
    answer: httpx.Response | Exception, gateway: FakeLiteLLM
) -> None:
    """A cold local model takes longer than this to load, some models refuse a
    one-token request, a rate limit proves the alias routes, and a reply that is
    neither an error nor a completion proves nothing. None of them is a reason to
    park a healthy spec, and none of them is an answer."""

    def _answer(request: httpx.Request) -> httpx.Response:
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(answer.status_code, content=answer.content)

    findings = await check_aliases(
        _graph("implementer"), REGISTRY, _client(gateway, _answer)
    )

    assert findings, "what was not established is still said"
    assert all(finding.passed for finding in findings)
    assert all(finding.check == "model-aliases-answer" for finding in findings)


def _in_turn(
    gateway: FakeLiteLLM, *statuses: int, asked: list[str] | None = None
) -> Callable[[httpx.Request], httpx.Response]:
    """Answer each alias with `statuses` in turn, then as the gateway would."""
    left: dict[str, list[int]] = {}

    def _answer(request: httpx.Request) -> httpx.Response:
        alias = json.loads(request.content)["model"]
        if asked is not None:
            asked.append(alias)
        queue = left.setdefault(alias, list(statuses))
        if queue:
            status = queue.pop(0)
            return httpx.Response(status, json={"error": f"said {status}"})
        return gateway._handle(request)

    return _answer


@pytest.mark.parametrize(
    "statuses", [(429,), (500,), (502,), (503,), (503, 429)], ids=str
)
async def test_an_error_that_is_over_before_the_last_try_is_no_finding(
    statuses: tuple[int, ...], gateway: FakeLiteLLM
) -> None:
    """A refusal takes a spec out of an unattended roadmap until someone unparks
    it, so one bad moment at a gateway must not be one."""
    findings = await check_aliases(
        _graph("implementer"), REGISTRY, _client(gateway, _in_turn(gateway, *statuses))
    )

    assert findings == []


@pytest.mark.parametrize(
    ("statuses", "refused"),
    [
        ((429, 429, 500), False),
        ((429, 429, 503), False),
        ((429, 500, 500), True),
        ((500, 429, 500), True),
        ((429, 500, 429), True),
        ((500, 500, 429), True),
    ],
    ids=str,
)
async def test_an_error_refuses_only_once_the_alias_was_asked_again(
    statuses: tuple[int, ...], refused: bool, gateway: FakeLiteLLM
) -> None:
    """First seen on the last try, it is one bad answer from a busy model."""
    findings = await check_aliases(
        _graph("implementer"), REGISTRY, _client(gateway, _in_turn(gateway, *statuses))
    )

    assert [finding.passed for finding in findings] == [not refused] * 2
    assert f"said {max(statuses)}" in findings[0].detail


async def test_an_alias_set_aside_after_an_error_is_told_by_the_error(
    gateway: FakeLiteLLM,
) -> None:
    """A gateway answers 429 for an alias it has just stopped using. Read alone,
    that is a rate limit, and a dead model would pass for a busy one."""
    findings = await check_aliases(
        _graph("implementer"),
        REGISTRY,
        _client(gateway, _in_turn(gateway, 500, 429, 429)),
    )

    assert [finding.passed for finding in findings] == [False, False]
    assert "said 500" in findings[0].detail


@pytest.mark.parametrize(("status", "tries"), [(500, 3), (429, 3), (401, 1), (400, 1), (504, 1)])
async def test_only_an_error_that_can_pass_is_asked_about_again(
    status: int, tries: int, gateway: FakeLiteLLM
) -> None:
    asked: list[str] = []

    await check_aliases(
        _graph("implementer"),
        REGISTRY,
        _client(gateway, _in_turn(gateway, *[status] * 9, asked=asked)),
    )

    assert sorted(asked) == sorted([BUILDER, JUDGE] * tries)


async def test_tries_that_outlast_the_time_allowed_refuse_nothing(
    gateway: FakeLiteLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The roadmap's activity has two minutes for this and two gateway reads."""
    monkeypatch.setattr(preflight_module, "_ASKING_LIMIT_S", 0.01)
    monkeypatch.setattr(preflight_module, "_ASK_AGAIN_AFTER_S", (3600.0,))

    findings = await check_aliases(
        _graph("implementer"), REGISTRY, _client(gateway, _in_turn(gateway, 500))
    )

    assert [finding.passed for finding in findings] == [True, True]
    assert "said 500" in findings[0].detail


async def test_a_codex_builder_is_not_refused_over_an_endpoint_it_never_uses(
    gateway: FakeLiteLLM,
) -> None:
    """Codex asks `/responses`, and a model can be served there and nowhere else."""
    registry = {**REGISTRY, "implementer": _persona("implementer", BUILDER, agent="codex")}

    findings = await check_aliases(
        _graph("implementer"),
        registry,
        _client(gateway, lambda _request: httpx.Response(404, json={"error": "no"})),
    )

    by_alias = {alias: f.passed for alias in (BUILDER, JUDGE) for f in findings if alias in f.detail}
    assert by_alias == {BUILDER: True, JUDGE: False}


@pytest.mark.parametrize("status", [401, 404, 500, 502, 503])
async def test_an_error_that_lasts_is_a_refusal(
    status: int, gateway: FakeLiteLLM
) -> None:
    findings = await check_aliases(
        _graph("implementer"),
        REGISTRY,
        _client(gateway, lambda request: httpx.Response(status, json={"error": "no"})),
    )

    assert [finding.passed for finding in findings] == [False, False]
    assert BUILDER in findings[0].detail and JUDGE in findings[1].detail


async def test_a_gateway_that_will_not_list_its_models_is_asked_for_nothing_more(
    gateway: FakeLiteLLM,
) -> None:
    gateway.make_unreachable()

    findings = await check_aliases(_graph("implementer"), REGISTRY, _client(gateway))

    assert [finding.check for finding in findings] == [
        "model-aliases-served",
        "first-attempt-key-aliases",
    ]
    assert gateway.calls_to(COMPLETIONS) == []


async def test_an_unserved_alias_is_that_refusal_and_costs_no_token(
    gateway: FakeLiteLLM,
) -> None:
    gateway.served_models.discard(SPARE)

    findings = await check_aliases(_graph("implementer"), REGISTRY, _client(gateway))

    assert [finding.check for finding in findings] == ["model-aliases-served"]
    assert gateway.calls_to(COMPLETIONS) == []


async def test_an_epic_that_never_uses_the_gateway_asks_it_for_nothing(
    gateway: FakeLiteLLM,
) -> None:
    subscription = {
        name: _persona(name, "a-cli-model", agent=SUBSCRIPTION_AGENT)
        for name in ("implementer", "judge")
    }

    findings = await check_aliases(
        _graph("implementer"), subscription, _client(gateway)
    )

    assert findings == []
    assert gateway.calls_to(COMPLETIONS) == []


SAID = PreflightFinding(check="model-aliases-answer", passed=True, detail="timed out after 30s")
REFUSED = PreflightFinding(check="model-aliases-served", passed=False, detail="gone")


async def _said_and_refused(*_args: Any) -> list[PreflightFinding]:
    return [SAID, REFUSED]


@pytest.mark.parametrize("command", [workgraph_cli, build_noun], ids=["workgraph", "build"])
def test_a_dispatch_command_shows_what_was_not_established_and_starts_past_it(
    command: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(command, "engine_skew_findings", lambda: [])
    monkeypatch.setattr(command, "_preflight_registry", lambda: {})
    monkeypatch.setattr(command, "with_target_personas", lambda registry, _repo: registry)
    monkeypatch.setattr(command, "_open_preflight_client", lambda: None)
    monkeypatch.setattr(command, "check_aliases", _said_and_refused)
    if command is build_noun:
        monkeypatch.setattr(command, "prompt_assembly_preflight", lambda *_args: [])
        monkeypatch.setattr(command, "landing_readiness_preflight", lambda *_args: [])
        monkeypatch.setattr(command, "_preflight_factory_root", lambda: None)

    assert asyncio.run(command._run_preflight(_graph("implementer"))) == [REFUSED]
    printed = capsys.readouterr()
    assert SAID.detail in printed.err
    assert REFUSED.detail not in printed.err, "the caller prints its refusals"
    assert printed.out == ""


async def test_the_roadmap_logs_what_was_not_established_and_parks_on_the_rest(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(roadmap_activities, "prompt_assembly_preflight", lambda *_args: [])
    monkeypatch.setattr(roadmap_activities, "landing_readiness_preflight", lambda *_args: [])
    monkeypatch.setattr(roadmap_activities, "_preflight_factory_root", lambda: None)
    monkeypatch.setattr(roadmap_activities, "_preflight_registry", lambda: {})
    monkeypatch.setattr(roadmap_activities, "with_target_personas", lambda registry, _repo: registry)
    monkeypatch.setattr(roadmap_activities, "_preflight_client", lambda _url: None)
    monkeypatch.setattr(roadmap_activities, "check_aliases", _said_and_refused)

    findings = await roadmap_activities.preflight_spec(
        roadmap_activities.PreflightInput(
            graph=_graph("implementer"),
            proxy_url="http://gateway.invalid",
            spec_dir="900-an-epic",
            specs_root="specs",
        )
    )

    assert findings == [REFUSED]
    assert "900-an-epic" in caplog.text and SAID.detail in caplog.text
