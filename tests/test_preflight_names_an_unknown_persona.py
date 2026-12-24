"""A graph naming a persona the registry does not hold is refused before dispatch.

`validate_workgraph` is handed a registry built from the graph's own names, so on
the CLI its membership rule cannot fail, and the alias check skipped a persona it
could not find. The typo was first refused by `resolve_graph`, inside the epic it
had already started. The finding belongs to `check_aliases` because `build start`,
the older workgraph start and the roadmap's pre-dispatch activity all call it with
the registry dispatch will use.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Awaitable, Callable

import pytest
from temporalio.testing import ActivityEnvironment

from factory.activities import roadmap_activities
from factory.cli.nouns.build import load_workgraph
from factory.usage.litellm_client import LiteLLMClient
from factory.workgraph.preflight import check_aliases
from factory.workgraph.workflow import JUDGE_PERSONA
from tests.conftest import FakeLiteLLM
from tests.test_156_us1_build_start_refuses_skewed_worker import (
    EPIC_ID,
    PERSONAS,
    RecordingClient,
    Run,
    _write_graph,
    fake_lite_llm_and_preflight,
    run_async,
    start_env,
)

CHECK = "personas-in-registry"


def _graph_naming(persona: str, tmp_path: Path) -> Path:
    path = _write_graph(tmp_path)
    document = json.loads(path.read_text(encoding="utf-8"))
    document["nodes"][0]["persona"] = persona
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _client(fake: FakeLiteLLM) -> LiteLLMClient:
    return LiteLLMClient(
        base_url=fake.base_url, master_key=fake.master_key, transport=fake.transport
    )


@pytest.fixture
def proxy() -> FakeLiteLLM:
    fake = FakeLiteLLM()
    fake.served_models = {persona.model for persona in PERSONAS.values()}
    return fake


async def test_the_finding_names_the_node_the_persona_and_the_known_ones(
    proxy: FakeLiteLLM, tmp_path: Path
) -> None:
    graph = load_workgraph(_graph_naming("clsoer", tmp_path))

    findings = await check_aliases(graph, PERSONAS, _client(proxy))

    assert [(f.check, f.passed, f.transport) for f in findings] == [(CHECK, False, False)]
    detail = findings[0].detail
    assert graph.nodes[0].id in detail
    assert "clsoer" in detail
    assert "implementer" in detail and JUDGE_PERSONA in detail


async def test_a_missing_judge_is_named_although_no_node_routes_to_it(
    proxy: FakeLiteLLM, tmp_path: Path
) -> None:
    graph = load_workgraph(_write_graph(tmp_path))
    without_judge = {k: v for k, v in PERSONAS.items() if k != JUDGE_PERSONA}

    findings = await check_aliases(graph, without_judge, _client(proxy))

    assert [f.check for f in findings] == [CHECK]
    assert JUDGE_PERSONA in findings[0].detail


async def test_a_proxy_that_is_down_does_not_hide_the_typo(
    proxy: FakeLiteLLM, tmp_path: Path
) -> None:
    proxy.make_unreachable()
    graph = load_workgraph(_graph_naming("clsoer", tmp_path))

    findings = await check_aliases(graph, PERSONAS, _client(proxy))

    assert findings[0].check == CHECK
    assert all(finding.transport for finding in findings[1:]) and findings[1:]


async def test_a_graph_whose_personas_all_resolve_is_clean(
    proxy: FakeLiteLLM, tmp_path: Path
) -> None:
    graph = load_workgraph(_write_graph(tmp_path))

    assert await check_aliases(graph, PERSONAS, _client(proxy)) == []


async def test_build_start_refuses_and_starts_nothing(
    run_async: Callable[..., Awaitable[Run]],
    start_env: Callable[..., RecordingClient],
    tmp_path: Path,
) -> None:
    client = start_env()

    result = await run_async("build", "start", str(_graph_naming("clsoer", tmp_path)))

    assert result.code == 1, result.stderr
    assert f"preflight [{CHECK}]" in result.stderr
    assert "clsoer" in result.stderr
    assert client.started == []


async def test_the_roadmaps_preflight_reports_it_too(
    proxy: FakeLiteLLM, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    graph = load_workgraph(_graph_naming("clsoer", tmp_path))
    monkeypatch.setattr(roadmap_activities, "_preflight_registry", lambda: dict(PERSONAS))
    monkeypatch.setattr(roadmap_activities, "_preflight_client", lambda _url: _client(proxy))

    findings: list[Any] = await ActivityEnvironment().run(
        roadmap_activities.preflight_spec,
        roadmap_activities.PreflightInput(
            graph=graph,
            proxy_url=proxy.base_url,
            spec_dir=EPIC_ID,
            specs_root=str(tmp_path),
        ),
    )

    assert CHECK in [getattr(finding, "check", None) for finding in findings]
