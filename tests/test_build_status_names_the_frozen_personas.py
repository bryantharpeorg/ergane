"""An epic keeps the models it started with, and `ergane build status` says so.

On 2026-08-29 an operator edited the registry while an epic ran, checked that the
new models answered, and then watched the next story start on the old one. The
freeze is right. What was missing was any sign of it.
"""

from __future__ import annotations

from dataclasses import asdict
import json

import pytest
import yaml

from factory.cli.nouns.build import render_status
from factory.config import TARGET_PERSONAS_DIR
from factory.workgraph.models import NodeState
from tests.test_239_recorded_persona_snapshot import RecordedWorld, registry_file
from tests.test_ergane_build_status_refusal import (  # noqa: F401 - a fixture
    EPIC_ID,
    WORKFLOW_ID,
    _FakeWorkflow,
    _invoke,
    fake_status_client,
)
from tests.test_interpreter import (  # noqa: F401 - `env` is a fixture
    env,
    judge_pass,
    one_node,
    scored,
    start_epic,
    wait_for_status,
)

FROZEN = {"implementer": "owned-glm", "judge": "owned-kimi"}


def document(target_repo, **extra):
    return {
        "epic_state": "RUNNING",
        "nodes": {"us1": {"state": "PENDING", "attempt": 0, "branch": "", "persona": "",
                          "model_alias": ""}},
        "target_repo": str(target_repo),
        "persona_models": dict(FROZEN),
        **extra,
    }


@pytest.fixture
def status_of(tmp_path, monkeypatch, fake_status_client):  # noqa: F811
    """Ask `ergane build status` about one epic, beside a registry the test edits."""
    path, entries = registry_file(tmp_path, monkeypatch)

    def ask(*argv, status_name="RUNNING", **extra):
        fake_status_client(workflows={
            WORKFLOW_ID: _FakeWorkflow(document(tmp_path / "library", **extra), status_name)})
        result = _invoke("build", "status", EPIC_ID, *argv)
        assert result.code == 0, result.stderr
        return result

    return path, entries, ask


def test_a_story_that_has_not_started_already_shows_what_it_will_run_on(tmp_path):
    rendered = render_status(EPIC_ID, document(tmp_path), "RUNNING")

    assert "personas frozen at dispatch: implementer=owned-glm, judge=owned-kimi" in rendered


def test_an_edited_registry_is_reported_as_reaching_the_next_epic(status_of):
    path, entries, ask = status_of
    entries["implementer"]["model"] = "newer-model"
    path.write_text(yaml.safe_dump(entries))

    result = ask()

    note, = [line for line in result.stdout.splitlines() if "newer-model" in line]
    assert "implementer" in note and "owned-glm" in note and str(path) in note
    assert "next epic" in note
    machine = ask("--json").json
    assert machine["persona_models"] == FROZEN
    assert machine["registry_differences"] == [{
        "persona": "implementer", "epic": "owned-glm", "registry": "newer-model",
        "path": str(path)}]


def test_a_targets_own_file_is_the_one_named(status_of, tmp_path):
    path, entries, ask = status_of
    own = path.parent / TARGET_PERSONAS_DIR / "library.yaml"
    own.parent.mkdir()
    own.write_text(yaml.safe_dump({"judge": dict(entries["judge"], model="target-judge")}))

    difference, = ask("--json").json["registry_differences"]

    assert (difference["persona"], difference["registry"]) == ("judge", "target-judge")
    assert difference["path"] == str(own)


def test_a_persona_the_registry_dropped_is_a_difference_too(status_of):
    path, entries, ask = status_of
    del entries["implementer"]
    path.write_text(yaml.safe_dump(entries))

    assert "no longer names" in ask().stdout
    assert ask("--json").json["registry_differences"][0]["registry"] is None


@pytest.mark.parametrize(
    "why", ["it-matches", "it-does-not-load", "it-is-not-utf-8", "the-epic-has-ended"]
)
def test_no_note_when_there_is_nothing_to_say(status_of, why):
    path, entries, ask = status_of
    status_name = "RUNNING"
    if why == "it-does-not-load":
        path.write_text("[]")
    elif why == "it-is-not-utf-8":
        path.write_bytes(path.read_bytes() + "# caf\u00e9\n".encode("latin-1"))
    elif why == "the-epic-has-ended":
        entries["implementer"]["model"] = "newer-model"
        path.write_text(yaml.safe_dump(entries))
        status_name = "TERMINATED"

    result = ask(status_name=status_name)

    assert "next epic" not in result.stdout
    assert "personas frozen at dispatch" in result.stdout
    assert "registry_differences" not in ask("--json", status_name=status_name).json


@pytest.mark.parametrize("older", [{}, None])
def test_an_answer_that_names_no_personas_reads_as_it_did(status_of, older):
    """A worker from before the field sends nothing; one asked too early sends nothing yet."""
    _, _, ask = status_of

    assert "frozen" not in ask(persona_models=older).stdout


async def test_the_query_names_every_model_the_epic_froze(env, tmp_path, monkeypatch):  # noqa: F811
    """The judge is kept apart from the builders, and an operator rotates it too."""
    registry_file(tmp_path, monkeypatch)
    everyone = {**FROZEN, "debugger": "owned-sol"}  # the ladder's last rung
    world = RecordedWorld({"us1": [scored(judge_pass())]}, client=env.client, scenarios=True)

    async with start_epic(env, world, graph=one_node(), halt_after_pass=True) as handle:
        status = await wait_for_status(handle, lambda s: s.persona_models, what="the freeze")
        assert status.persona_models == everyone
        final = await handle.result()

    assert final.nodes["us1"].state == NodeState.PASSED
    assert final.persona_models == everyone
    rendered = render_status(EPIC_ID, json.loads(json.dumps(asdict(final))), "COMPLETED")
    assert "judge=owned-kimi" in rendered
