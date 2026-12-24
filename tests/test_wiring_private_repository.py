"""`ergane init --wire` on a private repository answers as readiness does.

GitHub hosts a merge queue on a private repository when its organization is on
Enterprise Cloud. `ergane repo onboard` admitted such a repository while
`init --wire` refused it, with the advice to move to the plan it was already on.
"""

from __future__ import annotations

import pytest

from factory.mergequeue import wiring
from factory.mergequeue.gh import GhClient
from tests.test_ergane_init_wiring import FakeGitHub


def wire(github: FakeGitHub) -> dict[str, wiring.WiringStep]:
    steps = wiring.wire_repo(
        GhClient(repo="/srv/target", runner=github), landing_branch="main", gates=["test"]
    )
    return {step.name: step for step in steps}


def test_a_private_repository_on_enterprise_cloud_is_wired() -> None:
    github = FakeGitHub(visibility="PRIVATE", organization_plan="enterprise")

    steps = wire(github)

    assert steps["merge queue"].status == wiring.APPLIED
    assert github.rulesets
    # Nothing is uncertain here, so nothing asks for attention.
    assert wiring.ATTENTION not in {step.status for step in steps.values()}


@pytest.mark.parametrize("plan", ["free", "team"])
def test_a_plan_without_a_merge_queue_is_still_refused_before_any_change(
    plan: str,
) -> None:
    github = FakeGitHub(visibility="PRIVATE", organization_plan=plan)

    with pytest.raises(wiring.WiringRefused, match="GitHub Team does not include it"):
        wire(github)

    assert github.mutations() == []
    assert not any("rulesets" in arg for call in github.calls for arg in call)


UNREAD = pytest.mark.parametrize(
    "unread", [{"organization_plan": None}, {"refuse_plan": True}],
    ids=["not-returned", "refused"],
)


@UNREAD
def test_a_plan_the_token_cannot_read_leaves_the_answer_to_github(
    unread: dict[str, object],
) -> None:
    """GitHub shows the plan to the organization's owners only, so an admin of the
    repository who is not one reads nothing. That is no reason to refuse."""
    github = FakeGitHub(visibility="PRIVATE", **unread)

    steps = wire(github)

    assert github.rulesets
    plan = steps["organization plan"]
    assert plan.status == wiring.ATTENTION
    assert "Enterprise Cloud" in plan.detail

    # GitHub's no is the operator's answer, with the plan named as the likely
    # cause, and it comes before the settings a refused repository has no use for.
    refusing = FakeGitHub(visibility="PRIVATE", refuse_queue=True, **unread)
    before = refusing.snapshot()
    with pytest.raises(wiring.WiringRefused) as refused:
        wire(refusing)
    assert "Invalid rule 'merge_queue'" in str(refused.value)
    assert "Enterprise Cloud" in str(refused.value)
    assert refusing.snapshot() == before


@UNREAD
def test_nothing_is_changed_while_github_has_not_been_asked(
    unread: dict[str, object],
) -> None:
    """A new repository has no workflow on its branch yet, so the first run cannot
    ask GitHub for the queue. The two settings wait for that answer with it."""
    github = FakeGitHub(visibility="PRIVATE", refuse_queue=True, workflows={}, **unread)

    steps = wire(github)

    assert github.mutations() == []
    assert steps["merge queue"].status == wiring.ATTENTION
    waiting = steps["squash-merge title and auto-merge"]
    assert waiting.status == wiring.ATTENTION
    assert "neither was changed" in waiting.detail

    # The run that may ask, and is told yes, does all three.
    github.refuse_queue = False
    github.workflows = None
    steps = wire(github)
    assert steps["merge queue"].status == wiring.APPLIED
    assert (github.squash_merge_commit_title, github.allow_auto_merge) == ("PR_TITLE", True)


@pytest.mark.parametrize(
    "github",
    [
        FakeGitHub(visibility="PUBLIC"),
        FakeGitHub(visibility="PRIVATE", owner_repo="user/app", is_in_organization=False),
    ],
    ids=["public", "user-owned"],
)
def test_no_plan_is_read_where_it_would_decide_nothing(github: FakeGitHub) -> None:
    try:
        wire(github)
    except wiring.WiringRefused:
        pass
    assert not any(arg.startswith("orgs/") for call in github.calls for arg in call)
