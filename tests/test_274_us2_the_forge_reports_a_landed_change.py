"""274-US2: the forge reports a landed change's runs and hands over their files.

Every test names the edit it fails on. `FakeGh` is used as recorded, unedited:
it answers only the argv a test scripted, so a command the plan does not name
fails here rather than passing on whatever a looser fake would have returned.
"""

from __future__ import annotations

import dataclasses
import inspect
import json
from pathlib import Path

import pytest

from factory.mergequeue import forge as seam
from factory.mergequeue.forge import Forge, ForgeError, resolve_forge
from factory.mergequeue.gh import GhClient
from factory.mergequeue.github_forge import GithubForge
from tests.fake_forge import FakeForge, RepositoryModel
from tests.fake_gh import FakeGh
from tests.test_forge_seam import (
    EVIDENCE_OPERATIONS,
    FORGE_NATIVE_WORDS,
    LANDING_OPERATIONS,
    READING_OPERATIONS,
    RESET_OPERATIONS,
    WIRING_OPERATIONS,
    declared_names,
    public_methods,
    registered_forges,
)
from tests.test_gh_argv_contract import _extract_argvs, _public_command_methods

CLONE = "/srv/target"
HEAD = "b" * 40
LANDED = "c" * 40
OTHER = "d" * 40

#: The five `GhClient` methods this story adds, and the argv each issues.
_RUNS = "repos/{owner}/{repo}/actions/runs"
CLIENT_COMMANDS = {
    "commit_change_list": ("api", f"repos/{{owner}}/{{repo}}/commits/{LANDED}/pulls"),
    "workflow_runs": ("api", f"{_RUNS}?head_sha={HEAD}&per_page=100"),
    "run_jobs": ("api", f"{_RUNS}/{503}/jobs?per_page=100"),
    "run_artifacts": ("api", f"{_RUNS}/{503}/artifacts?per_page=100"),
    "download_run_artifact": (
        "run", "download", "503", "--name", "logs",
        "--dir", f"{CLONE}/evidence",
    ),
}


def _forge(gh: FakeGh) -> GithubForge:
    return GithubForge(GhClient(repo=CLONE, runner=gh))


def _change(number: int, state: str = "MERGED", merged_as: str = LANDED) -> dict:
    """One entry of the commit's change list, as the forge reports it."""
    return {"number": number, "state": state, "merge_commit_sha": merged_as, "head": {"sha": HEAD}}


def _run(
    run_id: int, workflow: str, event: str, sha: str, *, attempt: int = 1,
    status: str = "completed", conclusion: str | None = "success",
) -> dict:
    return {
        "id": run_id, "name": workflow, "event": event, "head_sha": sha,
        "run_attempt": attempt, "status": status, "conclusion": conclusion,
    }


def _script_landing(gh: FakeGh, *, changes: list[dict] | None = None) -> None:
    """A landed change with two workflows on each side, newest by run id.

    Each side also carries a run the side must not take: a greater run id under
    another event, and an older run under the right one.
    """
    gh.expect_json(
        "api", f"repos/{{owner}}/{{repo}}/commits/{LANDED}/pulls",
        payload=[
            _change(77),
            # Contains the commit but is not the change that landed it.
            _change(76, state="OPEN", merged_as=OTHER),
            _change(75, state="CLOSED"),
        ],
    )
    gh.expect_json(
        "api",
        f"repos/{{owner}}/{{repo}}/actions/runs?head_sha={HEAD}&per_page=100",
        payload={"workflow_runs": [
            _run(900, "Nightly", "push", HEAD),
            _run(501, "CI", "pull_request", HEAD),
            _run(610, "Lint", "pull_request", HEAD, attempt=2, status="in_progress",
                 conclusion=None),
            _run(503, "CI", "pull_request", HEAD),
        ]},
    )
    gh.expect_json(
        "api",
        f"repos/{{owner}}/{{repo}}/actions/runs?head_sha={LANDED}&per_page=100",
        payload={"workflow_runs": [
            _run(999, "CI", "pull_request", LANDED),
            _run(700, "CI", "merge_group", LANDED),
            _run(640, "Publish", "merge_group", LANDED),
            _run(702, "CI", "merge_group", LANDED),
        ]},
    )
    for run_id, jobs in {
        503: [("build", "success"), ("test", "success")],
        610: [("lint", None)],
        640: [("publish", "success")],
        702: [("build", "success"), ("test", "failure")],
    }.items():
        gh.expect_json(
            "api", f"repos/{{owner}}/{{repo}}/actions/runs/{run_id}/jobs?per_page=100",
            payload={"jobs": [{"name": n, "conclusion": c} for n, c in jobs]},
        )
        gh.expect_json(
            "api",
            f"repos/{{owner}}/{{repo}}/actions/runs/{run_id}/artifacts?per_page=100",
            payload={"artifacts": [{"name": "logs", "size_in_bytes": 2048,
                                    "expired": run_id == 610}]},
        )


# --- US2-S1 / US2-S2: the change, and the newest run of each workflow -----------


def test_one_landed_change_reports_the_newest_run_of_each_workflow_on_each_side() -> None:
    """Edit that fails this: keep the first run per workflow instead of the
    greatest id, or read runs of any event — the expected ids are then 501/700
    or 900/999, not 503/702."""
    gh = FakeGh()
    _script_landing(gh)

    change = _forge(gh).landed_change_runs(LANDED)

    artifact = seam.RunArtifact(name="logs", size=2048, expired=False)
    gone = seam.RunArtifact(name="logs", size=2048, expired=True)
    assert change == seam.LandedChange(
        proposal=77, head_revision=HEAD, landed_revision=LANDED,
        runs=(
            seam.DeliveryRun(
                side="proposal", workflow="CI", run_id=503, attempt=1,
                head_revision=HEAD, status="completed", conclusion="success",
                jobs=(("build", "success"), ("test", "success")), artifacts=(artifact,),
            ),
            seam.DeliveryRun(
                side="proposal", workflow="Lint", run_id=610, attempt=2,
                head_revision=HEAD, status="in_progress", conclusion="",
                jobs=(("lint", ""),), artifacts=(gone,),
            ),
            seam.DeliveryRun(
                side="landing", workflow="CI", run_id=702, attempt=1,
                head_revision=LANDED, status="completed", conclusion="success",
                jobs=(("build", "success"), ("test", "failure")), artifacts=(artifact,),
            ),
            seam.DeliveryRun(
                side="landing", workflow="Publish", run_id=640, attempt=1,
                head_revision=LANDED, status="completed", conclusion="success",
                jobs=(("publish", "success"),), artifacts=(artifact,),
            ),
        ),
    )
    asked = {call.args[1].split("/actions/runs/")[1].split("/")[0]
             for call in gh.calls if "/actions/runs/" in call.args[1]}
    assert asked == {"503", "610", "640", "702"}, sorted(asked)
    assert all(call.cwd == CLONE for call in gh.calls)


# --- US2-S3: a commit that is not exactly one change's landing -----------------


@pytest.mark.parametrize(
    ("changes", "count"),
    [
        ([], "0"),
        ([_change(76, state="OPEN", merged_as=OTHER), _change(75, state="CLOSED")], "0"),
        ([_change(77), _change(78)], "2"),
    ],
    ids=["none", "none-merged", "two"],
)
def test_a_commit_that_is_not_one_merged_change_refuses(changes: list, count: str) -> None:
    """Edit that fails this: take the first change, or answer `None` — the
    raise disappears; name neither the commit nor the count — the message check."""
    gh = FakeGh()
    gh.expect_json(
        "api", f"repos/{{owner}}/{{repo}}/commits/{LANDED}/pulls", payload=changes
    )

    with pytest.raises(ForgeError) as refused:
        _forge(gh).landed_change_runs(LANDED)

    assert LANDED in str(refused.value) and count in str(refused.value)
    assert len(gh.calls) == 1, "a refused commit reads no runs"


# --- US2-S4: an artifact's files, under the destination and nowhere else --------


def test_a_gh_read_failure_is_refused_as_data() -> None:
    """Edit that fails this: let `GhError` out of `landed_change_runs`."""
    gh = FakeGh()
    gh.expect_error("api", f"repos/{{owner}}/{{repo}}/commits/{LANDED}/pulls")

    with pytest.raises(ForgeError):
        _forge(gh).landed_change_runs(LANDED)


def test_an_entry_the_reader_cannot_make_sense_of_is_refused_as_data() -> None:
    """Edit that fails this: let a `ValueError` or `KeyError` out of the forge —
    the caller receives a crash where the seam promises a refusal."""
    gh = FakeGh()
    gh.expect_json(
        "api", f"repos/{{owner}}/{{repo}}/commits/{LANDED}/pulls", payload=[_change(77)]
    )
    gh.expect_json(
        "api",
        f"repos/{{owner}}/{{repo}}/actions/runs?head_sha={HEAD}&per_page=100",
        payload={"workflow_runs": [{**_run(503, "CI", "pull_request", HEAD), "id": "x"}]},
    )

    with pytest.raises(ForgeError) as refused:
        _forge(gh).landed_change_runs(LANDED)

    assert "could not be read" in str(refused.value)


def test_github_downloads_by_run_and_name_into_the_destination(tmp_path: Path) -> None:
    """Edit that fails this: fetch the archive through the text-mode runner, or
    pass a directory other than `destination`."""
    gh = FakeGh()
    gh.expect("run", "download", "503")
    destination = tmp_path / "evidence"

    _forge(gh).download_run_artifact(503, "logs", destination)

    assert [(c.args, c.cwd) for c in gh.calls] == [(
        ("run", "download", "503", "--name", "logs", "--dir", str(destination)), CLONE,
    )]


    refused = FakeGh()
    refused.expect_error("run", "download", "503")
    with pytest.raises(ForgeError):
        _forge(refused).download_run_artifact(503, "missing", destination)


def test_the_fake_forge_writes_the_scripted_files_under_the_destination(
    tmp_path: Path,
) -> None:
    """Edit that fails this: answer nothing for an unknown revision, or write a
    scripted path outside the folder — the outside set is no longer empty."""
    change = seam.LandedChange(proposal=77, head_revision=HEAD, landed_revision=LANDED)
    model = RepositoryModel(
        landed_changes={LANDED: change},
        artifact_files={
            (503, "logs"): (("report.json", "{}"), ("nested/log.txt", "line\n")),
            (503, "escape"): (("../outside.txt", "x"),),
        },
    )
    forge = FakeForge(model)
    before = set(tmp_path.rglob("*"))

    assert forge.landed_change_runs(LANDED) is change
    forge.download_run_artifact(503, "logs", tmp_path / "evidence")

    written = set(tmp_path.rglob("*")) - before
    assert {p.relative_to(tmp_path / "evidence").as_posix() for p in written} == {
        ".", "report.json", "nested", "nested/log.txt",
    }
    assert (tmp_path / "evidence" / "nested" / "log.txt").read_text() == "line\n"
    with pytest.raises(ForgeError):
        forge.landed_change_runs(OTHER)
    with pytest.raises(ForgeError):
        forge.download_run_artifact(503, "missing", tmp_path / "again")
    with pytest.raises(ForgeError):
        forge.download_run_artifact(503, "escape", tmp_path / "escape")
    assert set(tmp_path.rglob("*")) - before == written


# --- US2-S5: every registered forge answers both -------------------------------


@pytest.mark.parametrize("name", sorted(registered_forges()))
def test_every_registered_forge_refuses_a_revision_no_change_landed_as(name: str) -> None:
    """Edit that fails this: a forge without the operation raises `AttributeError`
    here instead of `ForgeError`, or answers without the revision or the count."""
    gh = FakeGh()
    gh.expect_json(
        "api", f"repos/{{owner}}/{{repo}}/commits/{LANDED}/pulls", payload=[]
    )
    forge = resolve_forge(
        name, client=GhClient(repo=CLONE, runner=gh), repo_path=CLONE
    )

    with pytest.raises(ForgeError) as refused:
        forge.landed_change_runs(LANDED)

    assert LANDED in str(refused.value) and "0" in str(refused.value)


# --- US2-S6: the seam gains the two operations, in neutral words ----------------


def test_the_seam_gains_exactly_two_operations_and_no_forges_word() -> None:
    """Edit that fails this: a third new operation on `Forge`, a field named
    with a forge's own word, or a record field without a default."""
    today = READING_OPERATIONS | LANDING_OPERATIONS | WIRING_OPERATIONS | RESET_OPERATIONS
    assert EVIDENCE_OPERATIONS == {"landed_change_runs", "download_run_artifact"}
    assert public_methods(Forge) - today == EVIDENCE_OPERATIONS
    assert inspect.get_annotations(Forge.landed_change_runs, eval_str=True)["return"] == (
        "LandedChange"
    )

    names = declared_names()
    assert not [n for n in names if set(n.lower().split("_")) & FORGE_NATIVE_WORDS]
    for record in (seam.LandedChange, seam.DeliveryRun, seam.RunArtifact):
        fields = dataclasses.fields(record)
        assert {f.name for f in fields} <= set(names)
        assert all(f.default is not dataclasses.MISSING for f in fields)
        assert record.__dataclass_params__.frozen


# --- US2-S7: every new client method issues the argv the plan names -------------


def test_every_new_client_method_issues_the_planned_argv() -> None:
    """Edit that fails this: any other endpoint or flag — the recorded argv
    differs; a method the argv contract cannot call — `_extract_argvs` raises."""
    gh = FakeGh()
    gh.expect("api", stdout="{}", times=4)
    gh.expect("run", "download", "503")
    client = GhClient(repo=CLONE, runner=gh)

    assert client.commit_change_list(LANDED) == []
    assert client.workflow_runs(HEAD) == []
    assert client.run_jobs(503) == []
    assert client.run_artifacts(503) == []
    client.download_run_artifact(503, "logs", f"{CLONE}/evidence")

    assert [call.args for call in gh.calls] == list(CLIENT_COMMANDS.values())
    assert all(call.cwd == CLONE for call in gh.calls)

    assert set(CLIENT_COMMANDS) <= set(_public_command_methods())
    for method in CLIENT_COMMANDS:
        assert _extract_argvs(method), method
