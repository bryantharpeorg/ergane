"""The host's own persona registry does not decide whether the suite passes.

An epic whose scripted world carries no routing snapshot reads the registry the
resolver finds, and with no variable set that is `~/.config/ergane/personas.yaml`.
While an operator had a launch allowance armed there, every scripted epic run
from their shell failed on an activity its worker does not register. The child
session below runs under such a host file.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest
import yaml

from factory.config import ERGANE_PERSONAS_PATH_ENV, FACTORY_PERSONAS_PATH_ENV

REPO_ROOT = Path(__file__).resolve().parents[1]
ALLOWANCE = "a" * 64

CHILD_SESSION = """\
from factory.config import load_personas
from factory.workgraph.workflow import EpicWorkflow
from tests.test_interpreter import (
    EpicState, ScriptedWorld, env, one_node, passing, run_epic,
)


def armed(registry):
    return sorted(name for name, entry in registry.items() if entry.launch_allowance)


def test_a_workflow_reads_no_allowance_from_the_host():
    assert armed(EpicWorkflow()._read_registry()) == []


async def test_a_scripted_epic_completes(env):
    script = ScriptedWorld({"us1": [passing()]}, client=env.client)
    status = await run_epic(env, script, graph=one_node())
    assert status.epic_state == EpicState.COMPLETED


def test_a_live_smoke_still_reads_the_hosts_registry(operator_persona_registry):
    assert armed(load_personas()) == ["closer", "debugger", "implementer"]
"""


@pytest.fixture
def armed_registry(tmp_path: Path) -> Path:
    """This repository's registry, where the host has armed its three builders."""
    entries = yaml.safe_load((REPO_ROOT / "personas.yaml").read_text(encoding="utf-8"))
    for name in ("implementer", "closer", "debugger"):
        entries[name].update(
            agent="codex", route="subscription", model="example-builder", fallback=None,
            reasoning_effort="high", launch_allowance=ALLOWANCE,
        )
    path = tmp_path / "xdg" / "ergane" / "personas.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(yaml.safe_dump(entries), encoding="utf-8")
    return path


def _child(tmp_path: Path, body: str, **variables: str) -> dict[str, str | None]:
    """Run `body` as its own session: `{test: what went wrong, or None}`."""
    module, report = tmp_path / "test_child.py", tmp_path / "report.xml"
    module.write_text(body, encoding="utf-8")
    environment = {
        name: value
        for name, value in os.environ.items()
        if name not in (ERGANE_PERSONAS_PATH_ENV, FACTORY_PERSONAS_PATH_ENV)
    }
    subprocess.run(
        [
            sys.executable, "-m", "pytest", "-c", str(REPO_ROOT / "pyproject.toml"),
            "-p", "tests.conftest", "-p", "no:cacheprovider",
            f"--junitxml={report}", str(module),
        ],
        cwd=REPO_ROOT,
        env={**environment, "XDG_CONFIG_HOME": str(tmp_path / "xdg"), **variables},
        capture_output=True,
        text=True,
        timeout=180,
    )
    outcomes: dict[str, str | None] = {}
    for case in ElementTree.parse(report).iter("testcase"):
        problems = [*case.findall("failure"), *case.findall("error")]
        outcomes[case.attrib["name"]] = "\n".join(p.text or "" for p in problems) or None
    return outcomes


def test_an_allowance_armed_on_the_host_reaches_no_scripted_epic(
    tmp_path: Path, armed_registry: Path
) -> None:
    assert _child(tmp_path, CHILD_SESSION) == {
        "test_a_workflow_reads_no_allowance_from_the_host": None,
        "test_a_scripted_epic_completes": None,
        "test_a_live_smoke_still_reads_the_hosts_registry": None,
    }


@pytest.mark.parametrize("name", [ERGANE_PERSONAS_PATH_ENV, FACTORY_PERSONAS_PATH_ENV])
def test_a_registry_named_on_purpose_still_wins(
    tmp_path: Path, armed_registry: Path, name: str
) -> None:
    """The guards of 122 and 123 hand a child session a changed registry this way."""
    chosen = armed_registry.rename(tmp_path / "chosen.yaml")
    body = (
        "from factory.config import resolve_default_registry_path\n\n\n"
        "def test_the_named_registry_is_read():\n"
        f"    assert str(resolve_default_registry_path()) == {str(chosen)!r}\n"
    )
    assert _child(tmp_path, body, **{name: str(chosen)}) == {
        "test_the_named_registry_is_read": None
    }
