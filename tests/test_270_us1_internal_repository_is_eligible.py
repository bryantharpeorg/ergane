"""D-082: internal repositories are eligible at readiness and wiring."""

from pathlib import Path

from factory.activities.merge_activities import onboard_target_repo
from factory.mergequeue.gh import GH_REFUSED, GhClient, GhError
from factory.mergequeue.github_forge import GithubForge
from factory.mergequeue.models import Finding
from factory.mergequeue.wiring import wire_repo
from tests.target_repo import build_target_repo
from tests.test_ergane_init_wiring import FakeGitHub
from tests.test_forge_readiness import GithubRepositoryModel


class PlanUnreadableRepository(GithubRepositoryModel):
    """A token that can read the repository but cannot read its plan."""

    def organization_plan(self, owner_repo: str) -> str | None:
        raise GhError(GH_REFUSED, "plan not visible to this token")


def test_internal_organization_passes_readiness_without_a_plan_read(
    tmp_path: Path,
) -> None:
    repo = build_target_repo(tmp_path / "target")
    model = PlanUnreadableRepository(
        visibility="INTERNAL", is_in_organization=True,
    )

    profile = onboard_target_repo(GithubForge(model), str(repo))

    assert profile.findings[0] == Finding(
        "visibility",
        True,
        "repo is internal, which GitHub offers only to enterprise-owned organizations",
    )
    assert profile.passed is True, [f for f in profile.findings if not f.passed]


def test_internal_organization_is_wired() -> None:
    github = FakeGitHub(visibility="INTERNAL")

    steps = wire_repo(
        GhClient(repo="/srv/target", runner=github),
        landing_branch="main",
        gates=["test"],
    )

    assert any(step.name == "merge queue" for step in steps)
    assert github.rulesets
