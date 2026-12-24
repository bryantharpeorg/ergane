"""A schedule that names another host's paths says so, instead of finding nothing.

After the control plane was moved to a new machine, a roadmap schedule still
named the old machine's checkout. A specs root that does not exist reads as an
empty corpus, so every tick would have succeeded and dispatched nothing.

A repository with no `specs/` yet is still an empty corpus: that is what a
freshly initialised one looks like.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment

from factory.roadmap.workflow import ReadCorpusInput, read_corpus_activity
from tests.test_roadmap_failure_notifications import (  # noqa: F401
    NotificationRecorder,
    env,
    run_roadmap_with_notifications,
)
from tests.test_roadmap_scheduler import RoadmapWorld


async def test_a_specs_root_whose_repository_is_not_here_is_an_error(
    tmp_path: Path,
) -> None:
    specs_root = tmp_path / "gone" / "repo" / "specs"

    with pytest.raises(ApplicationError) as caught:
        await read_corpus_activity(ReadCorpusInput(specs_root=str(specs_root)))

    assert caught.value.non_retryable
    for said in (
        str(specs_root),
        "`ergane init`",
        "`temporal schedule delete --schedule-id <id>`",
    ):
        assert said in caught.value.message


async def test_control_a_repository_without_specs_yet_is_an_empty_corpus(
    tmp_path: Path,
) -> None:
    roadmap = await read_corpus_activity(
        ReadCorpusInput(specs_root=str(tmp_path / "specs"))
    )
    assert roadmap.entries == []


async def test_the_operator_is_told_which_path_is_missing(
    env: WorkflowEnvironment,  # noqa: F811
    tmp_path: Path,
) -> None:
    specs_root = str(tmp_path / "gone" / "repo" / "specs")
    recorder = NotificationRecorder()

    async with run_roadmap_with_notifications(
        env, RoadmapWorld(), specs_root, recorder
    ) as handle:
        with pytest.raises(Exception):
            await handle.result()

    [notice] = recorder.calls
    assert specs_root in notice.message
