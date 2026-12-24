"""`GhClient`: the one place this component spawns `gh` (plan.md § US1).

The whole merge-queue component talks to GitHub through this client, and only
through it. Two structural guarantees are what these tests actually defend:

- **`gh` runs with `cwd` = the target clone, never a worktree** (FR-001). A
  `gh pr merge --auto` issued from inside a node worktree would operate on the
  wrong repository's branch namespace — the push already happened from the
  clone, and the queue decision has to be made there too.
- **The command surface is exactly the plan's table, no wider** (FR-002,
  FR-008). The client issues `gh pr list --head`, `gh pr create --base/--head`,
  `gh pr merge <n> --auto --<method>`, `gh pr view <n> --json`, and
  `gh pr merge <n> --disable-auto`. It never issues a direct (non-`--auto`)
  merge — the factory's only merge invocation is the queue's — and no path ever
  passes `--delete-branch`, which would destroy the branch the queue still
  needs to land (FR-008, constitution VI).

Failures are classified, never crashed: `GhClient` raises a typed `GhFailure`
carrying a `kind` in the small taxonomy (`GH_AUTH`, `GH_NOT_FOUND`, `GH_REFUSED`
with stderr tail, `GH_UNAVAILABLE`) so an activity can catch it and return the
refusal as data — an enqueue rejected because the queue was disabled mid-flight
is a queue rejection routed to escalation, not a workflow failure (spec edge
case).

`FakeGh` (tests/fake_gh.py) is the injected runner. It records every invocation
with its `cwd`, so the tests below assert both *what* was issued and *from where*
— and an unscripted command fails the test immediately.

Written before `factory/mergequeue/gh.py` exists (T007 precedes T008): until the
module lands, every test here fails at import.
"""

from __future__ import annotations

import subprocess
from typing import Any

import pytest

from factory.mergequeue.gh import (
    GhClient,
    GhError,
    GH_AUTH,
    GH_NOT_FOUND,
    GH_REFUSED,
    GH_UNAVAILABLE,
    PrCheckEntry,
    _FAILED_LOG_PER_CHECK_LIMIT,
    _parse_run_id,
)
from factory.mergequeue.models import CheckFailure
from factory.verify.gates import scrubbed_env
from tests.fake_gh import FakeGh, FakeGhResult

TARGET_CLONE = "/srv/target"


# --- the runner seam ----------------------------------------------------------


def test_gh_client_spawns_the_injected_runner_with_cwd_the_target_clone() -> None:
    """`cwd` = target clone, asserted as a recorded fact (FR-001)."""
    gh = FakeGh()
    gh.expect_json(
        "pr", "list", "--head", "factory/003-merge-queue/us1", "--state", "open",
        "--json", "number,url", payload=[],
    )
    client = GhClient(runner=gh, repo=TARGET_CLONE)

    client.find_existing_pr("factory/003-merge-queue/us1")

    assert [(c.args, c.cwd) for c in gh.calls] == [
        (
            ("pr", "list", "--head", "factory/003-merge-queue/us1", "--state", "open",
             "--json", "number,url"),
            TARGET_CLONE,
        )
    ]


def test_json_output_is_parsed() -> None:
    gh = FakeGh()
    gh.expect_json(
        "pr", "list", "--head", "factory/003-merge-queue/us1", "--state", "open",
        "--json", "number,url", payload=[{"number": 7, "url": "https://x/pull/7"}],
    )
    client = GhClient(runner=gh, repo=TARGET_CLONE)

    found = client.find_existing_pr("factory/003-merge-queue/us1")

    assert found.number == 7
    assert found.url == "https://x/pull/7"


def test_no_existing_pr_is_none() -> None:
    gh = FakeGh()
    gh.expect_json(
        "pr", "list", "--head", "factory/003-merge-queue/us1", "--state", "open",
        "--json", "number,url", payload=[],
    )
    client = GhClient(runner=gh, repo=TARGET_CLONE)

    assert client.find_existing_pr("factory/003-merge-queue/us1") is None


def test_create_pr_uses_base_head_title_and_body_file_never_draft() -> None:
    """Ready, never draft — a draft PR does not enter the queue (US1).

    `gh pr create` prints the PR URL on stdout; the client extracts the number
    from that URL rather than parsing JSON (US2, FR-008).
    """
    gh = FakeGh()
    gh.expect(
        "pr", "create", "--base", "main", "--head", "factory/003-merge-queue/us1",
        "--title", "003-merge-queue/us1: story title", "--body-file",
        "/tmp/pr-body.md",
        stdout="https://x/pull/7\n",
    )
    client = GhClient(runner=gh, repo=TARGET_CLONE)

    created = client.create_pr(
        base="main",
        head="factory/003-merge-queue/us1",
        title="003-merge-queue/us1: story title",
        body_file="/tmp/pr-body.md",
    )

    assert created.number == 7
    assert created.url == "https://x/pull/7"
    assert "--draft" not in [a for c in gh.calls for a in c.args]


# --- the credential the forge's own CLI gets ----------------------------------


@pytest.fixture
def spawned(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    """The environment of every process the client starts; none really runs."""
    seen: list[dict[str, str]] = []

    def run(argv: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        seen.append(dict(kwargs["env"]))
        return subprocess.CompletedProcess(argv, 0, stdout="[]", stderr="")

    monkeypatch.setattr("factory.mergequeue.gh.subprocess.run", run)
    return seen


@pytest.mark.parametrize("name", ["GH_TOKEN", "GITHUB_TOKEN"])
def test_a_token_in_the_workers_environment_reaches_gh_and_nothing_else_does(
    name: str, spawned: list[dict[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A container has no keyring, so without this no landing can log in there."""
    for other in ("GH_TOKEN", "GITHUB_TOKEN"):
        monkeypatch.delenv(other, raising=False)
    plain = scrubbed_env() | {"GIT_TERMINAL_PROMPT": "0"}
    for var in (name, "LITELLM_MASTER_KEY", "TELEGRAM_BOT_TOKEN", "GH_REPO", "GH_HOST"):
        monkeypatch.setenv(var, f"{var}-value")

    GhClient(repo=TARGET_CLONE).find_existing_pr("factory/e/us1")

    assert spawned == [plain | {name: f"{name}-value"}]
    assert name not in scrubbed_env(), "a gate is the repository's own command"


def test_an_empty_token_is_not_handed_on(
    spawned: list[dict[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The demonstration compose file passes `GH_TOKEN` empty when it is unset."""
    monkeypatch.setenv("GH_TOKEN", "")
    monkeypatch.setenv("GITHUB_TOKEN", "")

    GhClient(repo=TARGET_CLONE).find_existing_pr("factory/e/us1")

    assert spawned == [scrubbed_env() | {"GIT_TERMINAL_PROMPT": "0"}]


# --- the failure taxonomy -----------------------------------------------------


@pytest.mark.parametrize(
    ("exit_code", "stderr", "expected_kind"),
    [
        (4, "gh: not authenticated", GH_AUTH),
        (4, "To get started with GitHub CLI, please run:  gh auth login", GH_AUTH),
        # The same words, for a remote it cannot resolve: nobody is logged out.
        (1, "To tell gh about a new GitHub host, please use `gh auth login`", GH_REFUSED),
        (1, "HTTP 404: Not Found (pr not found)", GH_NOT_FOUND),
        (1, "gh: error: merge queue is disabled for this repository", GH_REFUSED),
    ],
    ids=["auth", "logged-out", "unknown-remote", "not-found", "refused"],
)
def test_nonzero_exit_is_classified_not_crashed(
    exit_code: int, stderr: str, expected_kind: str
) -> None:
    gh = FakeGh()
    gh.expect(
        "pr", "merge", "7", "--auto",
        stderr=stderr, returncode=exit_code,
    )
    client = GhClient(runner=gh, repo=TARGET_CLONE)

    with pytest.raises(GhError) as excinfo:
        client.enqueue_pr(7, merge_method="squash")

    assert excinfo.value.kind == expected_kind


@pytest.mark.parametrize(
    ("stderr", "unanswered"),
    [
        ('Post "http://127.0.0.1:40443/x": dial tcp 127.0.0.1:40443: connect: connection refused', True),
        ("dial tcp: lookup api.github.com: host not found, no such host", True),
        ("gh: Pull request #1404 is not mergeable (HTTP 422)", False),
        ("gh: commit 401404aa is not authorized for this author (HTTP 422)", False),
    ],
    ids=["port", "lookup", "pull-request-number", "commit-hash"],
)
def test_digits_that_are_not_a_status_do_not_make_something_missing(
    stderr: str, unanswered: bool
) -> None:
    """"Not found" is believed: a caller goes on as if the thing were not there. A
    port of 40443 in a refused connection read that way, and failed a merge run."""
    gh = FakeGh()
    gh.expect("pr", "merge", "7", "--auto", stderr=stderr, returncode=1)
    client = GhClient(runner=gh, repo=TARGET_CLONE)

    with pytest.raises(GhError) as excinfo:
        client.enqueue_pr(7, merge_method="squash")

    assert (excinfo.value.kind, excinfo.value.unanswered) == (GH_REFUSED, unanswered)


def test_refused_carries_the_stderr_tail() -> None:
    """GH_REFUSED is actionable — it quotes the last of what `gh` refused with."""
    gh = FakeGh()
    gh.expect(
        "pr", "merge", "7", "--auto",
        stderr="gh: error: merge queue is disabled for this repository",
        returncode=1,
    )
    client = GhClient(runner=gh, repo=TARGET_CLONE)

    with pytest.raises(GhError) as excinfo:
        client.enqueue_pr(7, merge_method="squash")

    assert excinfo.value.kind == GH_REFUSED
    assert "merge queue is disabled" in excinfo.value.stderr_tail


def test_runner_raising_os_error_is_unavailable() -> None:
    """A runner that cannot spawn `gh` at all is unavailable, not refused."""
    client = GhClient(repo=TARGET_CLONE, runner=_raising_runner)

    with pytest.raises(GhError) as excinfo:
        client.poll_pr(7)

    assert excinfo.value.kind == GH_UNAVAILABLE


def _raising_runner(argv, cwd):  # type: ignore[no-untyped-def]
    raise OSError("no such gh")


# --- structural guards (FR-002, FR-008) ---------------------------------------


def test_the_only_merge_form_is_auto_or_disable_auto() -> None:
    """No direct merge ever: enqueue is `--auto`, kill cleanup is `--disable-auto`."""
    gh = FakeGh()
    gh.expect("pr", "merge", "7", "--auto")
    gh.expect("pr", "merge", "7", "--disable-auto")
    client = GhClient(runner=gh, repo=TARGET_CLONE)

    client.enqueue_pr(7, merge_method="squash")
    client.disable_auto_merge(7)

    # Flagless: a queue-ruleset branch owns its merge method (proved live
    # 2026-08-07 — gh refuses the strategy flag on queue-governed branches).
    merge_forms = [c.args for c in gh.calls]
    assert merge_forms == [
        ("pr", "merge", "7", "--auto"),
        ("pr", "merge", "7", "--disable-auto"),
    ]


def test_no_code_path_passes_delete_branch() -> None:
    """FR-008: the branch is the queue's to land, never the cleanup's to delete."""
    import inspect

    from factory.mergequeue import gh as gh_module

    source = inspect.getsource(gh_module)
    assert "--delete-branch" not in source


def test_poll_pr_uses_the_full_json_field_set() -> None:
    gh = FakeGh()
    payload = FakeGh.pr_view_payload(auto_merge=False)
    gh.expect_json(
        "pr", "view", "7", "--json",
        # 069-US1 added `baseRefOid`: the head the PR is offered against, which
        # is what tells a rejection caused by a sibling landing from one caused
        # by the node's own tree. Asked for by name here because a field the
        # classifier reads and `gh` was never asked for is `None` in production
        # and green in the suite.
        "state,isDraft,mergedAt,mergeCommit,closedAt,mergeStateStatus,autoMergeRequest,"
        "statusCheckRollup,baseRefOid",
        payload=payload,
    )
    gh.expect_json("api", "graphql", payload={"data": {"repository": {"pullRequest": {
        "isInMergeQueue": True,
        "mergeQueueEntry": {"state": "AWAITING_CHECKS"},
        "timelineItems": {"nodes": []},
    }}}})
    client = GhClient(runner=gh, repo=TARGET_CLONE)

    snapshot = client.poll_pr(7)

    assert snapshot.state == "OPEN"
    assert snapshot.auto_merge_requested is False


# --- US2: check-failure evidence (plan.md § US2, FR-005/006/007) --------------


def test_pr_checks_parses_name_state_and_link() -> None:
    """`gh pr view --json statusCheckRollup` becomes (name, state, link) entries."""
    gh = FakeGh()
    gh.expect_json(
        "pr", "view", "7", "--json", "statusCheckRollup",
        payload={
            "statusCheckRollup": [
                {"__typename": "CheckRun", "name": "lint", "conclusion": "FAIL",
                 "detailsUrl": "https://github.com/acme/target/actions/runs/123/job/456"},
                {"__typename": "CheckRun", "name": "test", "conclusion": "SUCCESS",
                 "detailsUrl": "https://github.com/acme/target/actions/runs/124/job/457"},
            ],
        },
    )
    client = GhClient(runner=gh, repo=TARGET_CLONE)

    checks = client.pr_checks(7)

    assert len(checks) == 2
    assert checks[0] == PrCheckEntry(
        name="lint", state="FAIL", link="https://github.com/acme/target/actions/runs/123/job/456"
    )
    assert checks[1] == PrCheckEntry(
        name="test", state="SUCCESS", link="https://github.com/acme/target/actions/runs/124/job/457"
    )
    assert [(c.args, c.cwd) for c in gh.calls] == [
        (("pr", "view", "7", "--json", "statusCheckRollup"), TARGET_CLONE),
    ]


def test_workflow_files_are_read_off_the_branch_github_holds() -> None:
    """One read, contents included. A branch or a folder that is not there is a
    repository with no workflows; an answer that makes no sense is not."""

    def files(payload: object) -> dict[str, str]:
        gh = FakeGh()
        gh.expect_json("api", "graphql", payload=payload)
        read = GhClient(repo="/srv/target", runner=gh).workflow_files(
            "acme/app", "release/1.0"
        )
        assert "tree=refs/heads/release/1.0:.github/workflows" in gh.calls[0].args
        assert {"owner=acme", "name=app"} <= set(gh.calls[0].args)
        return read

    def reading(tree: object) -> dict[str, object]:
        return {"data": {"repository": {"object": tree}}}

    assert files(reading({"entries": [
        {"name": "ci.yml", "object": {"text": "jobs: {}"}},
        {"name": "more.yaml", "object": {"text": None}},
        {"name": "README.md", "object": {"text": "no"}},
        {"name": "folder", "object": {}},
    ]})) == {"ci.yml": "jobs: {}", "more.yaml": ""}
    assert files(reading(None)) == {}

    for nonsense in ({"data": {"repository": None}}, {"errors": [{"message": "no"}]}, []):
        with pytest.raises(GhError):
            files(nonsense)


def test_run_failed_log_issues_gh_run_view_log_failed_and_returns_tail() -> None:
    """`gh run view <id> --log-failed` returns the failing step log, bounded."""
    gh = FakeGh()
    big_log = "line\n" * 2000 + "FAILED tests/test_calc.py::test_add\n"
    gh.expect(
        "run", "view", "123", "--log-failed",
        stdout=big_log,
    )
    client = GhClient(runner=gh, repo=TARGET_CLONE)

    tail = client.run_failed_log("123")

    assert "FAILED tests/test_calc.py::test_add" in tail
    assert len(tail.encode("utf-8")) <= _FAILED_LOG_PER_CHECK_LIMIT


def test_run_id_is_parsed_from_actions_run_link() -> None:
    assert _parse_run_id("https://github.com/acme/target/actions/runs/123/job/456") == "123"
    assert _parse_run_id("https://github.com/acme/target/actions/runs/123") == "123"


def test_run_id_parse_fails_for_non_run_links() -> None:
    assert _parse_run_id("https://github.com/acme/target/checks") is None
    assert _parse_run_id("") is None
