"""A remote `gh` cannot resolve is refused with the reason and the fix.

`gh` reads `.git/config` itself. It ignores `url.insteadOf`, and it follows an
SSH host alias only through `~/.ssh/config`, which the engine container does not
have. So a remote that works for git everywhere is a refusal in the container,
and the refusal named neither the alias nor what to do about it.

The remedy is decided from the repository's own remotes. How `gh` words a refusal
is `gh`'s to change, so its words can only take the remedy away: a refusal that
GitHub itself sent proves the remote was resolved.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Sequence

import pytest
from temporalio.testing import ActivityEnvironment

from factory.activities import merge_activities
from factory.mergequeue.gh import GhClient, GhError, GhRunResult
from factory.mergequeue.github_forge import GithubForge
from factory.mergequeue.wiring import WiringRefused
from tests.fake_gh import FakeGh
from tests.target_repo import build_target_repo, git

SET_URL = "git remote set-url origin https://github.com/<owner>/<repo>.git"
REFUSED = "refused, in whatever words"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return build_target_repo(tmp_path / "target")


def refusing_gh() -> FakeGh:
    gh = FakeGh()
    gh.expect_error("repo", "view", stderr=REFUSED)
    return gh


async def onboarding_says(repo: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setattr(
        merge_activities, "_client_factory",
        lambda *, repo_path: GithubForge(GhClient(repo=repo_path, runner=refusing_gh())),
    )
    profile = await ActivityEnvironment().run(
        merge_activities.validate_target_repo,
        merge_activities.ValidateTargetRepoInput(str(repo)),
    )
    [finding] = [f for f in profile.findings if f.check == "repo_read"]
    assert not finding.passed
    return finding.detail


@pytest.mark.parametrize(
    "url,host",
    [
        ("git@github-personal:acme/app.git", "github-personal"),
        ("git@github.com-work:acme/app.git", "github.com-work"),
        ("ssh://git@github-personal/acme/app.git", "github-personal"),
        ("gh:acme/app", "gh"),
    ],
)
async def test_an_aliased_remote_is_named_with_the_command_that_fixes_it(
    url: str, host: str, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(repo, "remote", "add", "origin", url)

    said = await onboarding_says(repo, monkeypatch)

    assert REFUSED in said
    assert f"`origin` names the host `{host}`" in said
    assert "url.insteadOf" in said and "~/.ssh/config" in said
    assert SET_URL in said


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/acme/app.git",
        "git@github.com:acme/app.git",
        "ssh://git@ssh.github.com:443/acme/app.git",
        "/srv/mirrors/app.git",
        None,
    ],
)
async def test_any_other_refusal_gains_no_remedy(
    url: str | None, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if url is not None:
        git(repo, "remote", "add", "origin", url)

    said = await onboarding_says(repo, monkeypatch)

    assert REFUSED in said
    assert "set-url" not in said


async def test_one_remote_gh_can_read_is_enough(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(repo, "remote", "add", "origin", "git@github-personal:acme/app.git")
    git(repo, "remote", "add", "upstream", "https://github.com/acme/app.git")

    assert "set-url" not in await onboarding_says(repo, monkeypatch)


@pytest.mark.parametrize("said", [
    "HTTP 429: slow down (https://api.github.com/graphql)",
    "GraphQL: Resource protected (repository)",
])
def test_a_refusal_github_sent_is_not_blamed_on_the_remote(said: str, repo: Path) -> None:
    """The alias works on this host. Rewriting it would fix nothing, and would
    drop the SSH identity the operator chose for pushes."""
    git(repo, "remote", "add", "origin", "git@github-personal:acme/app.git")
    gh = FakeGh()
    gh.expect_error("repo", "view", stderr=said)

    with pytest.raises(GhError) as refused:
        GhClient(repo=str(repo), runner=gh).repo_view()

    assert refused.value.stderr_tail == said


async def test_a_credential_in_the_remote_is_not_repeated(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(repo, "remote", "add", "origin", "https://user:s3cret@forge.internal/acme/app.git")

    said = await onboarding_says(repo, monkeypatch)

    assert "`forge.internal`" in said
    assert "s3cret" not in said


def test_wiring_prints_the_remedy_too(repo: Path) -> None:
    git(repo, "remote", "add", "origin", "git@github-personal:acme/app.git")
    gh = refusing_gh()
    gh.expect("auth", "status")

    with pytest.raises(WiringRefused) as refused:
        GithubForge(GhClient(repo=str(repo), runner=gh)).apply_landing_policy("main", ("test",))

    assert SET_URL in str(refused.value)


def test_the_hosts_own_gh_refuses_an_alias_and_its_words_arrive_whole(
    repo: Path, tmp_path: Path
) -> None:
    """The premise, asked of the tool: `gh` refuses an alias no SSH configuration
    defines. The name is one no host has, because `ssh` reads the account's own
    configuration whatever `HOME` says."""
    if shutil.which("gh") is None:
        pytest.skip("no gh on this host to ask")
    git(repo, "remote", "add", "origin", "git@ergane-test-no-such-alias:acme/app.git")
    env = {
        "PATH": os.environ["PATH"], "HOME": str(tmp_path), "GH_TOKEN": "not-a-credential",
        # Nothing here may leave the host, whatever gh decides to try.
        "HTTPS_PROXY": "http://127.0.0.1:1",
    }
    said: list[str] = []

    def host_gh(argv: Sequence[str], cwd: str) -> GhRunResult:
        done = subprocess.run(
            ["gh", *argv], capture_output=True, text=True, cwd=cwd, env=env, timeout=30
        )
        said.append(done.stderr)
        return GhRunResult(done.stdout, done.stderr, done.returncode)

    with pytest.raises(GhError) as refused:
        GhClient(repo=str(repo), runner=host_gh).repo_view()

    assert said[0].strip() and said[0].strip() in refused.value.stderr_tail
    assert SET_URL in refused.value.stderr_tail
