"""plate-solver, 2026-10-29: a target may bring its own personas.

One host-wide registry gave every target Ergane's builders, launch allowance
included, so plate-solver's first epic was refused at owner resolution ("launch
allowance target differs from dispatch"). A file beside the registry, named for
the target's directory, now replaces the personas it names for that target's
epics alone.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from factory.activities.agent_activities import resolve_graph
from factory.config import ConfigError, effective_route, load_personas, with_target_personas
from factory.workgraph.models import WorkGraph, WorkNode

ALLOWANCE = "ea31277b02aa11b74c6b38c97851c3c0baad53bff8cc787b38ac4739da1b679f"

SUBSCRIPTION_BUILDER = dict(
    agent="codex", route="subscription", model="gpt-sol", fallback=None,
    reasoning_effort="xhigh", launch_allowance=ALLOWANCE, timeout=14400,
    write_scope="worktree", needs_worktree=True,
)

GATEWAY_BUILDER = dict(
    agent="claude-code", model="ollama-cloud/glm-5.3",
    fallback="ollama-cloud/glm-5.3-flash", timeout=14400,
    write_scope="worktree", needs_worktree=True,
)


@pytest.fixture
def registry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "config" / "personas.yaml"
    path.parent.mkdir()
    path.write_text(yaml.safe_dump({
        "implementer": SUBSCRIPTION_BUILDER,
        "debugger": SUBSCRIPTION_BUILDER,
        "judge": dict(agent="claude-code", model="ollama-cloud/kimi", fallback=None,
                      timeout=3600, write_scope="read", needs_worktree=False),
    }))
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(path))
    return path


def _target_file(registry: Path, name: str, entries: object) -> Path:
    path = registry.parent / "personas.d" / f"{name}.yaml"
    path.parent.mkdir(exist_ok=True)
    path.write_text(yaml.safe_dump(entries))
    return path


def _graph(target_repo: Path, persona: str = "implementer") -> WorkGraph:
    node = WorkNode(id="us1", story_key="US1", persona=persona,
                    spec_ref="012-targets:US1", requirement_keys=["US1", "FR-001"],
                    depends_on=[])
    return WorkGraph(epic_id="012-targets", feature="012-targets",
                     specs_root=str(target_repo / "specs"),
                     target_repo=str(target_repo), nodes=[node])


def test_a_target_without_its_own_file_sees_the_registry_unchanged(
    registry: Path, tmp_path: Path,
) -> None:
    base = load_personas(registry)

    assert with_target_personas(base, tmp_path / "plate-solver") is base
    assert with_target_personas(base, "") is base


def test_a_named_persona_is_replaced_whole_and_the_rest_fall_through(
    registry: Path, tmp_path: Path,
) -> None:
    _target_file(registry, "plate-solver",
                 {"implementer": GATEWAY_BUILDER, "debugger": GATEWAY_BUILDER})

    seen = with_target_personas(load_personas(registry), tmp_path / "code" / "plate-solver")

    assert {name: (seen[name].agent, effective_route(seen[name].route, seen[name].agent),
                   seen[name].launch_allowance)
            for name in ("implementer", "debugger")} == {
        "implementer": ("claude-code", "gateway", None),
        "debugger": ("claude-code", "gateway", None),
    }
    assert seen["judge"].model == "ollama-cloud/kimi"


def test_only_the_target_of_that_name_sees_its_file(registry: Path, tmp_path: Path) -> None:
    _target_file(registry, "plate-solver", {"implementer": GATEWAY_BUILDER})

    other = with_target_personas(load_personas(registry), tmp_path / "ergane")

    assert other["implementer"].launch_allowance == ALLOWANCE


def test_a_target_file_that_does_not_load_refuses_rather_than_falling_back(
    registry: Path, tmp_path: Path,
) -> None:
    path = _target_file(registry, "plate-solver",
                        {"implementer": dict(GATEWAY_BUILDER, colour="blue")})

    with pytest.raises(ConfigError, match=str(path)):
        with_target_personas(load_personas(registry), tmp_path / "plate-solver")


async def test_epic_start_routes_a_target_by_its_own_personas(
    registry: Path, tmp_path: Path,
) -> None:
    _target_file(registry, "plate-solver", {
        "implementer": GATEWAY_BUILDER,
        "debugger": GATEWAY_BUILDER,
        "implementer-deepseek": dict(GATEWAY_BUILDER, model="ollama-cloud/deepseek"),
    })

    own = await resolve_graph(_graph(tmp_path / "plate-solver"))
    chosen = await resolve_graph(_graph(tmp_path / "plate-solver", "implementer-deepseek"))
    shared = await resolve_graph(_graph(tmp_path / "ergane"))

    assert (own[0].model_alias, own[0].launch_allowance) == ("ollama-cloud/glm-5.3", None)
    snapshot = own[0].routing_snapshot.personas
    assert snapshot["debugger"].launch_allowance is None
    assert snapshot["judge"].model_alias == "ollama-cloud/kimi"
    assert chosen[0].model_alias == "ollama-cloud/deepseek"
    assert (shared[0].model_alias, shared[0].launch_allowance) == ("gpt-sol", ALLOWANCE)
