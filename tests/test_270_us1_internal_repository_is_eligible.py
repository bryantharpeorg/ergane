"""D-082: internal repositories are eligible at readiness and wiring."""

from pathlib import Path
from typing import Any

import pytest

from factory.mergequeue import wiring
from factory.activities.merge_activities import onboard_target_repo
from factory.mergequeue.gh import GH_REFUSED, GhClient, GhError
from factory.mergequeue.github_forge import GithubForge
from factory.mergequeue.models import Finding
from factory.mergequeue.wiring import wire_repo
from tests.target_repo import build_target_repo
from tests.test_ergane_init_wiring import FakeGitHub
from tests.test_forge_readiness import D007_REMEDY, GithubRepositoryModel
from tests.test_wiring_us3 import GITHUB_AVAILABILITY_SENTENCE


INTERNAL_DETAIL = (
    "repo is internal, which GitHub offers only to enterprise-owned organizations"
)
INTERNAL_REFUSAL = D007_REMEDY.replace("'PRIVATE'", "'INTERNAL'")


class PlanUnreadableRepository(GithubRepositoryModel):
    """A token that can read the repository but cannot read its plan."""

    def repo_view(self) -> dict[str, Any]:
        payload = super().repo_view()
        if self.is_in_organization is None:
            payload.pop("isInOrganization")
        return payload

    def organization_plan(self, owner_repo: str) -> str | None:
        raise GhError(GH_REFUSED, "plan not visible to this token")


@pytest.mark.parametrize(
    ("visibility", "ownership", "plan", "passed", "detail"),
    [
        pytest.param("INTERNAL", True, None, True, INTERNAL_DETAIL, id="internal-org"),
        pytest.param("internal", True, None, True, INTERNAL_DETAIL, id="lowercase-org"),
        pytest.param(" InTeRnAl ", True, None, True, INTERNAL_DETAIL, id="mixed-case-org"),
        pytest.param("INTERNAL", False, None, False, INTERNAL_REFUSAL, id="internal-user"),
        pytest.param("INTERNAL", None, None, False, INTERNAL_REFUSAL, id="ownership-unknown"),
        pytest.param("PUBLIC", False, None, True, "repo is public", id="public-user-control"),
        pytest.param(
            "PRIVATE", True, "enterprise", True,
            "repo is private in an organization on GitHub Enterprise Cloud",
            id="private-enterprise-control",
        ),
        pytest.param("PRIVATE", True, "team", False, D007_REMEDY, id="private-team-control"),
    ],
)
def test_readiness_visibility_table(
    tmp_path: Path,
    visibility: str,
    ownership: bool | None,
    plan: str | None,
    passed: bool,
    detail: str,
) -> None:
    repo = build_target_repo(tmp_path / "target")
    model_type = (
        PlanUnreadableRepository
        if visibility.strip().lower() == "internal"
        else GithubRepositoryModel
    )
    model = model_type(
        visibility=visibility,
        is_in_organization=ownership,
        organization_plan_name=plan,
    )

    profile = onboard_target_repo(GithubForge(model), str(repo))

    assert profile.findings[0] == Finding("visibility", passed, detail)
    assert profile.passed is passed, [f for f in profile.findings if not f.passed]


def test_internal_organization_is_wired() -> None:
    github = FakeGitHub(visibility="INTERNAL")

    steps = wire_repo(
        GhClient(repo="/srv/target", runner=github),
        landing_branch="main",
        gates=["test"],
    )

    assert any(step.name == "merge queue" for step in steps)
    assert github.rulesets
    assert len([call for call in github.calls if call[:2] == ("repo", "view")]) == 1
    assert not any("orgs/" in arg for call in github.calls for arg in call)


def test_user_owned_internal_repository_is_refused_before_ruleset_calls() -> None:
    github = FakeGitHub(
        owner_repo="user/app", visibility="INTERNAL", is_in_organization=False,
    )

    with pytest.raises(wiring.WiringRefused) as raised:
        wire_repo(
            GhClient(repo="/srv/target", runner=github),
            landing_branch="main",
            gates=["test"],
        )

    assert not any("rulesets" in arg for call in github.calls for arg in call)
    message = str(raised.value)
    assert "organization ownership" in message
    assert "public" not in message
    assert "Enterprise Cloud" not in message


@pytest.mark.parametrize("visibility", ["INTERNAL", "internal", " InTeRnAl "])
@pytest.mark.parametrize("ownership", [True, False])
def test_internal_predicate_requires_organization_ownership(
    visibility: str, ownership: bool,
) -> None:
    assert wiring.repository_can_host_merge_queue(
        is_in_organization=ownership, visibility=visibility,
    ) is ownership


def test_module_documentation_keeps_the_quote_and_names_both_internal_cells() -> None:
    assert GITHUB_AVAILABILITY_SENTENCE in wiring.__doc__
    rows = {line.strip() for line in wiring.__doc__.splitlines()}
    assert (
        "Organization  | internal   | yes (internal exists only under an enterprise account)"
        in rows
    )
    assert (
        "User          | internal   | no  (GitHub has no user-owned internal repository)"
        in rows
    )


def test_getting_started_names_organization_owned_internal_repositories() -> None:
    docs = Path(__file__).resolve().parents[1] / "docs" / "getting-started.md"

    assert (
        "public and internal repositories owned by an organization"
        in docs.read_text(encoding="utf-8")
    )
