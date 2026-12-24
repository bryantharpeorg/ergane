"""A roadmap run's history holds what happened, not the corpus.

Every activity that needs a spec used to be handed its text, so one tick over the
factory's own specs recorded about 14 MB of documents and 0.3 MB of facts: the
text went up to the workflow as one activity's result and down again as the next
one's input. The activities run where the files are, and now read them there.

Runs that were open when this changed keep the old commands; the histories in
`tests/test_roadmap_histories_replay.py` were recorded before it and hold that.
"""

from __future__ import annotations

import dataclasses
import os
from pathlib import Path
from typing import Any, Callable

import pytest
from temporalio.testing import WorkflowEnvironment

from factory.activities import roadmap_activities as ra
from factory.roadmap.models import LandedKind, LandedStatus, SpecState
from tests.test_roadmap_drift import (
    EPIC_ID,
    _commit,
    _git,
    _git_env,
    _spec,
    repo_builder,  # noqa: F401
)
from tests.test_roadmap_scheduler import (  # noqa: F401
    RoadmapWorld,
    build_corpus,
    env,
    run_roadmap,
)

SENTINEL = "a-sentence-only-the-spec-document-holds"


async def test_a_whole_pass_records_no_spec_text(
    env: WorkflowEnvironment,  # noqa: F811
    tmp_path: Path,
) -> None:
    """A landed spec, one built but unattested, and one derived and dispatched."""
    specs_root = build_corpus(
        tmp_path,
        {
            "001-attested": dict(state=SpecState.LANDED),
            "002-built": dict(state=SpecState.READY),
            "003-ready": dict(state=SpecState.READY),
        },
    )
    for document in specs_root.glob("*/spec.md"):
        text = document.read_text(encoding="utf-8")
        document.write_text(
            text.replace("\n## ", f"\n{SENTINEL}\n\n## ", 1), encoding="utf-8"
        )
        assert SENTINEL in document.read_text(encoding="utf-8")

    def landed(request: Any) -> LandedStatus | None:
        built = request.spec_dir == "002-built"
        return LandedStatus(landed=True, kind=LandedKind.OBSERVED) if built else None

    dispatched: list[str] = []
    async with run_roadmap(
        env,
        RoadmapWorld(landed_runner=landed),
        str(specs_root),
        on_dispatch=dispatched.append,
    ) as handle:
        # The dispatch ends the first run in continue-as-new; that run's history
        # is the one with every read in it.
        await handle.result()
        history = await env.client.get_workflow_handle(
            handle.id, run_id=handle.first_execution_run_id
        ).fetch_history()

    scheduled = [
        event.activity_task_scheduled_event_attributes.activity_type.name
        for event in history.events
        if event.HasField("activity_task_scheduled_event_attributes")
    ]
    assert dispatched == ["003-ready"]
    assert {"landed_for_spec", "drift_for_spec", "derive_spec"} <= set(scheduled)
    assert "read_spec_text_activity" not in scheduled
    carriers = [
        event.event_id
        for event in history.events
        if SENTINEL.encode() in event.SerializeToString()
    ]
    assert carriers == []


@pytest.fixture
def landed_spec(repo_builder: Callable[..., Path]) -> Path:  # noqa: F811
    """A repository whose one spec landed both its stories, unchanged since."""
    repo = repo_builder(with_spec=True)
    git_env = _git_env(Path(os.environ.get("HOME", "/nonexistent")))
    (repo / "specs" / EPIC_ID / "spec.md").write_text(
        _spec(stories=["US1", "US2"]), encoding="utf-8"
    )
    _git(repo, "add", "-A", env=git_env)
    _commit(repo, "both stories", env=git_env)
    for number in (1, 2):
        _commit(
            repo,
            f"{EPIC_ID}/us{number}: US{number} (#{number})",
            env=git_env,
            allow_empty=True,
        )
    return repo


def _by_path(repo: Path) -> dict[str, str]:
    return {"specs_root": str(repo / "specs")}


def _carried(repo: Path) -> dict[str, str]:
    """What a run started before the change sends."""
    text = (repo / "specs" / EPIC_ID / "spec.md").read_text(encoding="utf-8")
    return {"spec_text": text}


@pytest.mark.parametrize("source", [_by_path, _carried])
async def test_the_landed_and_drift_reads_answer_from_either_shape(
    landed_spec: Path, source: Callable[[Path], dict[str, str]]
) -> None:
    identity = dict(target_repo=str(landed_spec), spec_dir=EPIC_ID)

    landed = await ra.landed_for_spec(ra.LandedInput(**identity, **source(landed_spec)))
    assert landed is not None and landed.landed
    assert not await ra.drift_for_spec(ra.DriftInput(**identity, **source(landed_spec)))

    (landed_spec / "specs" / EPIC_ID / "spec.md").write_text(
        _spec(stories=["US1", "US2"], changed_us2=True), encoding="utf-8"
    )
    assert await ra.drift_for_spec(ra.DriftInput(**identity, **source(landed_spec)))


@pytest.mark.parametrize("carry", [False, True])
async def test_derivation_answers_from_either_shape(
    landed_spec: Path, carry: bool
) -> None:
    text = _spec(stories=["US1", "US2"], changed_us2=True)
    (landed_spec / "specs" / EPIC_ID / "spec.md").write_text(text, encoding="utf-8")
    # On the branch as well: an amendment nobody landed is refused, not derived from.
    git_env = _git_env(Path(os.environ.get("HOME", "/nonexistent")))
    _git(landed_spec, "add", "-A", env=git_env)
    _commit(landed_spec, "amend the second story", env=git_env)

    graph = await ra.derive_spec(
        ra.DeriveInput(
            epic_id=EPIC_ID,
            feature=EPIC_ID,
            specs_root=str(landed_spec / "specs"),
            target_repo=str(landed_spec),
            **({"spec_text": text} if carry else {}),
        )
    )

    assert [node.id for node in graph.nodes] == ["us2"]


async def test_an_unreadable_spec_is_an_error_and_not_an_unknown(
    landed_spec: Path,
) -> None:
    """`None` means the history could not say; a file that is not there is not that."""
    request = ra.LandedInput(
        target_repo=str(landed_spec),
        spec_dir="999-not-there",
        specs_root=str(landed_spec / "specs"),
    )
    with pytest.raises(FileNotFoundError, match="999-not-there"):
        await ra.landed_for_spec(request)


@pytest.mark.parametrize("record", [ra.DeriveInput, ra.DriftInput, ra.LandedInput])
def test_the_text_is_optional_so_an_older_input_still_decodes(record: type) -> None:
    fields = {field.name: field for field in dataclasses.fields(record)}
    assert fields["spec_text"].default == ""
    assert "specs_root" in fields
