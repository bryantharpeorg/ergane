"""US3: governance authorizes the exact private pilot without landing it."""

from __future__ import annotations

from pathlib import Path
from dataclasses import replace
from typing import Any

import pytest

from factory.mergequeue.governance import AccountExecutionDeclaration, TargetObservation, account_execution_finding
from factory.activities.merge_activities import onboard_target_repo
from factory.mergequeue.models import Finding
from factory.mergequeue.wiring import repository_can_host_merge_queue
from factory.verify.factory_yaml import parse_factory_config
from factory.workgraph.governance import (
    account_execution_route_refusal,
    account_execution_run_refusal,
)
from factory.workgraph.workflow import _is_landing_only_check
from tests.fake_forge import FakeForge, RepositoryModel
from tests.target_repo import build_target_repo
from tests.test_interpreter import (
    PERSONAS,
    ScriptedWorld,
    make_graph,
    make_node,
    passing,
    run_epic,
    states,
)


@pytest.fixture
async def env():
    from temporalio.testing import WorkflowEnvironment

    environment = await WorkflowEnvironment.start_time_skipping()
    yield environment
    await environment.shutdown()

DECISIONS = Path(__file__).resolve().parents[1] / "docs" / "decisions.md"
CONSTITUTION = (
    Path(__file__).resolve().parents[1] / ".specify" / "memory" / "constitution.md"
)


def test_d057_appends_after_d056_and_keeps_the_private_cell_closed() -> None:
    """The amendment remains additive after later constitution amendments."""
    decisions = DECISIONS.read_text(encoding="utf-8")
    constitution = CONSTITUTION.read_text(encoding="utf-8")

    assert decisions.index("## D-056 ·") < decisions.index("## D-057 ·")
    assert "the repair rollout.\n\n## D-057 · Governance separates account execution " \
        "from landing (decided)\n" in decisions
    assert "agent:` names the runner and `route:` names the credential route" in decisions
    assert "unknown, not zero" in decisions
    assert "independent gateway judge" in decisions
    assert "Claude/gateway rollback" in decisions
    assert "`bryantharpeorg/paperpelican`" in decisions
    assert "no landing eligibility" in decisions
    assert "D-007/D-049" in decisions

    # D-061 is the explicit bounded successor; D-057's private PaperPelican
    # no-landing controls below remain unchanged.
    assert "**Version**: 2.25.0 |" in constitution
    assert "### XI. Runner and route are separate; account execution is explicitly scoped" in constitution
    assert "unknown, not zero" in constitution
    assert "independent gateway judge" in constitution
    assert "Claude/gateway rollback" in constitution


def test_d061_is_bounded_and_does_not_activate_or_waive_verification() -> None:
    decisions = DECISIONS.read_text(encoding="utf-8")
    constitution = CONSTITUTION.read_text(encoding="utf-8")
    successor = decisions.split("## D-061 ·", 1)[1]
    assert decisions.index("## D-060 ·") < decisions.index("## D-061 ·")
    for required in ("`bryantharpeorg/ergane`", "three", "`gpt-5.6-sol`", "`xhigh`",
                     "`codex-production`", "Approval is not activation", "independent gateway judge",
                     "native merge queue", "no", "fourth", "PaperPelican non-landing cell is unchanged"):
        assert required in successor
    # D-077 supersedes D-061 in the constitution; the log entry above is immutable
    # and keeps proving what D-061 decided at the time.
    assert "D-061" in constitution


def test_d077_makes_the_ladder_the_subscription_budget_without_waiving_verification() -> None:
    decisions = DECISIONS.read_text(encoding="utf-8")
    constitution = " ".join(CONSTITUTION.read_text(encoding="utf-8").split())
    successor = " ".join(decisions.split("## D-077 ·", 1)[1].split())
    assert decisions.index("## D-061 ·") < decisions.index("## D-077 ·")
    for required in ("Principle XI", "`bryantharpeorg/ergane`", "verification ladder's own dials",
                     "pins no model", "opt-in cap", "never required", "independent gateway judge",
                     "native merge-group checks", "operator's interactive login is never reused",
                     "Supersedes D-061", "not authorized here"):
        assert required in successor
    for required in ("D-077", "The verification ladder is the budget.", "pins no model",
                     "opt-in cap", "never required", "independent gateway judge",
                     "native merge-group checks", "operator login", "supersedes D-061"):
        assert required in constitution
    # The retired bound and pin must not survive as live constitutional text.
    assert "no fourth subscription attempt" not in constitution
    assert "`gpt-5.6-sol`" not in constitution


def test_d062_makes_size_a_safeguard_and_keeps_225s_broader_scope_at_08() -> None:
    decisions = DECISIONS.read_text(encoding="utf-8")
    constitution = CONSTITUTION.read_text(encoding="utf-8")
    successor = " ".join(decisions.split("## D-062 ·", 1)[1].split())
    normalized_constitution = " ".join(constitution.split())

    assert decisions.index("## D-061 ·") < decisions.index("## D-062 ·")
    for required in (
        "emergency safeguard, not a story budget",
        "95,733 bytes",
        "101,351 bytes",
        "Required tests and negative controls stay",
        "same output-size and hygiene code",
        "Raising a ceiling is a separately justified operator decision",
        "Landing and worker activation remain separate verified actions",
        "Spec 225 remains the 0.8 implementation",
        "must consume this correction as its baseline, not reimplement it",
    ):
        assert required in successor

    for required in (
        "emergency safeguard, not a story budget",
        "fit **comfortably**",
        "Never remove a required test or negative control",
        # D-081 (2.20.0) supersedes D-062 rule 4: the factory, not the
        # implementer, runs the exact check, before the suite where declared.
        "before the expensive complete suite",
        "same frozen base",
        "no other measurement counts (D-081)",
        "Raising the ceiling requires separate justification and approval",
    ):
        assert required in normalized_constitution


def test_d078_appends_to_the_assignment_base_and_declares_independent_limits() -> None:
    import hashlib
    import re
    import subprocess

    base = "6c7711513364c0f6a9066b736df13e7141779aa9"
    original = subprocess.check_output(["git", "show", f"{base}:docs/decisions.md"], cwd=DECISIONS.parents[1])
    current = DECISIONS.read_bytes()
    assert current.startswith(original)
    previous_ids = [int(n) for n in re.findall(r"^## D-(\d+) ·", original.decode(), re.M)]
    appended = current[len(original):].decode()
    # D-078 is the first entry appended after the base. Later decisions follow it
    # (D-079, 2026-10-29), so the limits below are read from D-078's own section.
    assert re.findall(r"^## D-(\d+) ·", appended, re.M)[:1] == [f"{max(previous_ids) + 1:03}"] == ["078"]
    appended = re.split(r"^## D-(?!078 ·)\d+ ·", appended, flags=re.M)[0]
    assert hashlib.sha256(current[:len(original)]).digest() == hashlib.sha256(original).digest()
    constitution = " ".join(CONSTITUTION.read_text().split())
    for document in (" ".join(appended.split()), constitution):
        for required in ("65,536", "98,304", "131,072", "preferred", "repository", "complete", "D-060", "D-062", "D-066", "D-068"):
            assert required in document
        assert "Landing is not activation" in document
    original_constitution = subprocess.check_output(["git", "show", f"{base}:.specify/memory/constitution.md"], cwd=DECISIONS.parents[1]).decode()
    old = re.search(r"\*\*Version\*\*: (\d+)\.(\d+)\.0", original_constitution)
    # D-078's bump is now a history note: D-141 (2.25.0) is the current version.
    assert f"{old[1]}.{int(old[2]) + 1}.0 — D-078:" in constitution
    # Historical amendment text is retained verbatim after the new version note.
    assert original_constitution.split("(2.17.0 —\n", 1)[1] in CONSTITUTION.read_text()


def test_d080_extends_the_subscription_route_to_plate_solver_and_nothing_else() -> None:
    decisions = DECISIONS.read_text(encoding="utf-8")
    constitution = " ".join(CONSTITUTION.read_text(encoding="utf-8").split())
    successor = " ".join(decisions.split("## D-080 ·", 1)[1].split())
    assert decisions.index("## D-079 ·") < decisions.index("## D-080 ·")
    for required in ("Principle XI", "2.19.0", "`bryantharpeorg/plate-solver`", "public",
                     "never inferred from the slug", "every pull request", "only merged content",
                     "opt-in cap", "never required", "independent gateway judge",
                     "native merge-group checks", "operator's interactive login is never reused",
                     "`bryantharpeorg/ergane` still requires observed private visibility",
                     "no other target, public or private", "FR-019"):
        assert required in successor
    # D-141 removed the list of targets. What D-080 says agents may read is kept.
    assert "Agents read only merged content." in constitution
    # D-080's bump is now a history note: D-141 (2.25.0) is the current version.
    assert "2.19.0 — D-080:" in constitution


def test_d081_moves_the_early_measurement_to_the_factory_and_gives_builders_no_cli() -> None:
    decisions = DECISIONS.read_text(encoding="utf-8")
    constitution = " ".join(CONSTITUTION.read_text(encoding="utf-8").split())
    successor = " ".join(decisions.split("## D-081 ·", 1)[1].split())
    assert decisions.index("## D-080 ·") < decisions.index("## D-081 ·")
    for required in ("Principle VIII", "2.20.0", "supersedes rule 4 of D-062",
                     "no other measurement counts", "never given the factory's CLI",
                     "a host cache", "the worktree's own copy", "an estimate, never the measurement",
                     "does not run it, says so in its evidence", "rules 1, 2, 3 and 5",
                     "remains an Operator and release verb", "Spec 269",
                     "keep their original prompt", "I don't want the builders to have the cli"):
        assert required in successor
    for required in ("no other measurement counts (D-081)", "It is never given the factory's CLI",
                     "a host cache", "the worktree's own copy", "an estimate, never the measurement",
                     "older than spec 269", "does not run it, says so in its evidence",
                     "Never remove a required test or negative control",
                     "never the routine recovery path (D-062)"):
        assert required in constitution
    # The implementer no longer runs the check itself.
    assert "The implementer runs the factory's exact output-size" not in constitution
    # D-081's bump is now a history note: D-141 (2.25.0) is the current version.
    assert "2.20.0 — D-081:" in constitution


def test_d082_admits_internal_repositories_and_widens_nothing_else() -> None:
    decisions = DECISIONS.read_text(encoding="utf-8")
    constitution = " ".join(CONSTITUTION.read_text(encoding="utf-8").split())
    successor = " ".join(decisions.split("## D-082 ·", 1)[1].split())
    assert decisions.index("## D-081 ·") < decisions.index("## D-082 ·")
    for required in ("Environment Constraints", "2.21.0", "public, internal, or private under GitHub Enterprise Cloud",
                     "needs no plan read", "never inferred from the visibility", "not the proof that a queue exists",
                     "D-049's four predicate cells", "no subscription builder, scorer or account-execution target is added",
                     "`bryantharpeorg/ergane` still requires observed private visibility", "Spec 270",
                     "doesnt support github internal repos"):
        assert required in successor
    for required in ("can host GitHub's native merge queue: public, internal, or private under GitHub Enterprise Cloud (D-082)",
                     "2.21.0 — D-082:", "Principle XI's targets are unchanged"):
        assert required in constitution
    # The stale public-only constraint is gone.
    assert "target repos are public" not in constitution
    # D-082's bump is now a history note: D-141 (2.25.0) is the current version.
    assert "2.21.0 — D-082:" in constitution


def test_d098_a_test_never_spells_out_a_third_party_tools_message() -> None:
    decisions = DECISIONS.read_text(encoding="utf-8")
    constitution = " ".join(CONSTITUTION.read_text(encoding="utf-8").split())
    successor = " ".join(decisions.split("## D-098 ·", 1)[1].split())
    assert decisions.index("## D-097 ·") < decisions.index("## D-098 ·")
    for required in ("**Source**: Bryan, 2026-12-11", "Principle II", "2.22.0", "git first of all",
                     "exit status", "`--porcelain`", "`-z`", "a documented error code",
                     "asked of the tool at test time", "verbatim", "#282", "`d25ad8a7`",
                     "`fatal: not a git repository: (null)`", "Git 2.56.0", "#894", "`6192e242`",
                     "ci/a-test-that-spells-out-gits-own-wording-breaks-on-the-next-git-release",
                     "supersedes nothing"):
        assert required in successor
    # The rule is Principle II's, beside D-054's ambient-state rule and after it.
    principle_ii = constitution.split("### II. Test-First", 1)[1].split("### III.", 1)[0]
    for required in ("A test or check never spells out a third-party tool's message.",
                     "git first of all", "releases and locales", "**what the tool guarantees**",
                     "its exit status", "`--porcelain`", "`-z`", "a documented error code",
                     "asked of the tool at test time", "under the same argv and environment",
                     "asserted to arrive verbatim", "#282", "#894",
                     "part of a message that has not changed yet is not a fix"):
        assert required in principle_ii
    assert principle_ii.index("never on ambient host state") < principle_ii.index(
        "third-party tool's message")
    # D-054's paragraph is not rewritten by the amendment that follows it.
    assert ("A test that cannot pass on a host doing unrelated work is not measuring the code."
            in principle_ii)
    # D-098's bump is now a history note: D-141 (2.25.0) is the current version.
    assert "2.22.0 — D-098:" in constitution


def test_d100_lets_a_claude_code_scorer_judge_any_target_and_fall_back_loudly() -> None:
    decisions = DECISIONS.read_text(encoding="utf-8")
    constitution = " ".join(CONSTITUTION.read_text(encoding="utf-8").split())
    successor = " ".join(decisions.split("## D-100 ·", 1)[1].split())
    assert decisions.index("## D-099 ·") < decisions.index("## D-100 ·")
    for required in ("**Date**: 2026-12-12", "**Source**: Bryan, 2026-12-11", "Principle XI", "2.23.0",
                     "`agent: claude-code` on `route: subscription`", "a timeout of 1–600 seconds",
                     "no tool offered", "`CLAUDE_CODE_OAUTH_TOKEN`", "never uses an API key",
                     "may score any target Ergane builds", "supersedes D-059's",
                     "the independent judge D-077 and D-080 require",
                     "No builder and judge pair is refused for sharing a runner or an account",
                     "one gateway `fallback` model", "never from a tool's message text",
                     "never falls back", "The fallback is never silent",
                     "Actual judge agreement is still required", "the gateway judge is the default",
                     "the judge never runs in CI", "\"Loudly fall back\"", "Spec 288 lands the code"):
        assert required in successor
    # The amendment is Principle XI's, after D-080's paragraph, which it does not rewrite.
    principle_xi = constitution.split("### XI. Runner and route are separate", 1)[1].split(
        "## Environment Constraints", 1)[0]
    for required in ("D-100 widens the scoring-only exception, and nothing else.",
                     "a Codex/subscription or a Claude Code/subscription **scorer** for any target",
                     "observed visibility no longer decides it", "a timeout of at most 600 seconds",
                     "may declare one gateway fallback model", "never silent",
                     "an isolation refusal never falls back",
                     "Actual judge agreement is required either way.",
                     "worker-declared long-lived token the subscription builders use",
                     "never with the operator's interactive login or an API key",
                     "\"the independent gateway judge\" D-077 and D-080 require",
                     "the one exception to \"without provider keys or fallback\" above",
                     "Builder routes, targets and landing are unchanged."):
        assert required in principle_xi
    assert principle_xi.index("Agents read only merged content.") < principle_xi.index(
        "D-100 widens the scoring-only exception")
    # D-059's scorer sentence stays as it was.
    assert "explicitly select a Codex/subscription **scorer** for an observed private target" in principle_xi
    # D-100's bump is now a history note: D-141 (2.25.0) is the current version.
    assert "2.23.0 — D-100:" in constitution


def test_d139_leaves_generated_files_out_of_the_review_and_nothing_else() -> None:
    decisions = DECISIONS.read_text(encoding="utf-8")
    constitution = " ".join(CONSTITUTION.read_text(encoding="utf-8").split())
    successor = " ".join(decisions.split("## D-139 ·", 1)[1].split("\n## ", 1)[0].split())
    for required in ("**Source**: Bryan, 2026-12-23", "Principle VIII", "2.24.0", "`generated_paths`",
                     "read from the landing branch and never from the builder's own copy",
                     "The list is empty by default", "with its line counts",
                     "still weigh the same bytes", "which a node can move",
                     "only when both of its names do", "A complete-input grant (D-066)",
                     "D-078's rule", "The three limits keep their values",
                     "names no lockfile or package manager itself",
                     "The judge cannot see what is inside a listed file"):
        assert required in successor
    principle_viii = constitution.split("### VIII. Acceptance Criteria", 1)[1].split("### IX.", 1)[0]
    for required in ("One exception to sending a change whole (D-139):",
                     "landing branch lists under `generated_paths`", "neither counted nor sent",
                     "told of each such file and how much was left out", "names the largest",
                     "read from the landing branch on the remote, never from the builder's copy"):
        assert required in principle_viii
    # The rule it is an exception to, and D-078's limits, stay as they were.
    for kept in ("Every admitted diff and every formatted gate block must reach the judge whole",
                 "**65,536 bytes**", "**98,304 bytes**", "**131,072 bytes**"):
        assert kept in principle_viii
    # D-139's bump is now a history note: D-141 (2.25.0) is the current version.
    assert "2.24.0 — D-139:" in constitution


def test_d141_lets_a_codex_subscription_builder_build_any_target() -> None:
    decisions = DECISIONS.read_text(encoding="utf-8")
    constitution = " ".join(CONSTITUTION.read_text(encoding="utf-8").split())
    successor = " ".join(decisions.split("## D-141 ·", 1)[1].split("\n## ", 1)[0].split())
    for required in ("**Source**: Bryan, 2026-12-24", "just remove the rule overall", "Principle XI", "2.25.0",
                     "no longer checks the target's name, visibility or ownership",
                     "the operator's interactive login is never reused", "the verification ladder is the budget",
                     "the independent judge", "agents read only merged content", "D-057's PaperPelican cell"):
        assert required in successor
    principle_xi = constitution.split("### XI. Runner and route are separate", 1)[1].split(
        "## Environment Constraints", 1)[0]
    for required in ("It is open to every target Ergane builds", "no list of repositories limits it",
                     "worker-declared dedicated factory credential owner", "never reuse the operator login",
                     "do not expand any scorer or trust permission",
                     "never from an open pull request, an issue or a fork"):
        assert required in principle_xi
    for gone in ("requires observed private visibility", "`bryantharpeorg/ergane`", "`bryantharpeorg/plate-solver`"):
        assert gone not in principle_xi
    assert "**Version**: 2.25.0 | **Ratified**: 2026-07-24 | **Last Amended**: 2026-12-24 (2.25.0 — D-141:" \
        in constitution


APPROVED = AccountExecutionDeclaration(
    target="bryantharpeorg/paperpelican",
    route="subscription",
    halt_after_pass=True,
)
OBSERVED = TargetObservation(
    address="bryantharpeorg/paperpelican",
    is_in_organization=True,
    visibility="PRIVATE",
)


def test_the_exact_private_halting_subscription_cell_is_the_only_positive() -> None:
    """One declared/observed fact at a time mutates the approved cell to a refusal."""
    positive = account_execution_finding(APPROVED, OBSERVED)
    assert positive.passed is True
    assert positive.check == "account_execution"
    assert "non-landing" in positive.detail

    mutations = [
        ("undeclared", None, OBSERVED),
        ("public", APPROVED, replace_observed(visibility="PUBLIC")),
        ("user-owned", APPROVED, replace_observed(is_in_organization=False)),
        ("mismatched", APPROVED, replace_observed(address="bryantharpeorg/other")),
        ("gateway route", replace_declaration(route="gateway"), OBSERVED),
        ("not halting", replace_declaration(halt_after_pass=False), OBSERVED),
        ("unknown owner", APPROVED, replace_observed(is_in_organization=None)),
        ("unknown visibility", APPROVED, replace_observed(visibility=None)),
        ("unknown target", APPROVED, replace_observed(address="")),
    ]
    for mutation_name, declaration, observation in mutations:
        finding = account_execution_finding(declaration, observation)
        assert finding.passed is False, mutation_name
        assert finding.check == "account_execution"
        assert finding.severity.name == "ERROR"
        assert "nothing may be executed or mutated" in finding.detail


def replace_observed(**changes: object) -> TargetObservation:
    from dataclasses import replace

    return replace(OBSERVED, **changes)


def replace_declaration(**changes: object) -> AccountExecutionDeclaration:
    from dataclasses import replace

    return replace(APPROVED, **changes)


ACCOUNT_MANIFEST = """
version: 2
runtime: bwrap
gates:
  test: "uv run pytest -q"
account_execution:
  target: bryantharpeorg/paperpelican
  route: subscription
  halt_after_pass: true
"""


def test_the_target_manifest_declares_the_private_nonlanding_cell() -> None:
    """Schema v2 carries target, route and halt without changing defaults."""
    config = parse_factory_config(ACCOUNT_MANIFEST)
    assert config.account_execution == APPROVED


def test_private_halt_onboarding_passes_but_local_readiness_still_refuses(
    tmp_path: Path,
) -> None:
    """Landing findings are ignorable only in the approved halting cell."""
    repo = build_target_repo(tmp_path / "target")
    (repo / "ergane.yaml").write_text(ACCOUNT_MANIFEST, encoding="utf-8")
    model = RepositoryModel(
        address=APPROVED.target,
        visibility="PRIVATE",
        is_in_organization=True,
        findings=(Finding("visibility", False, "repo is 'PRIVATE'"),),
    )
    profile = onboard_target_repo(FakeForge(model), str(repo))

    assert profile.passed is True
    assert profile.account_execution_allowed is True
    assert "account_execution" in {finding.check for finding in profile.findings}
    assert "visibility" not in {finding.check for finding in profile.findings}

    model.unreachable = "the forge cannot answer"
    failed = onboard_target_repo(FakeForge(model), str(repo))
    failing = {finding.check for finding in failed.findings if not finding.passed}
    assert "account_execution" in failing
    assert "repo_read" in failing
    assert not _is_landing_only_check("account_execution")
    assert not _is_landing_only_check("factory_yaml")


def test_private_account_execution_refuses_when_the_run_is_not_halting() -> None:
    """A runtime halt flag must agree with the frozen declaration."""
    assert account_execution_run_refusal(True, halt_after_pass=True) is None
    refusal = account_execution_run_refusal(True, halt_after_pass=False)
    assert refusal is not None
    assert "halt" in refusal
    assert "landing" in refusal
    assert account_execution_run_refusal(False, halt_after_pass=False) is None


def test_private_account_execution_requires_subscription_routes() -> None:
    """The node route, not an ambient remote or checkout, supplies authority."""
    assert account_execution_route_refusal({"us1": "subscription"}) is None
    refusal = account_execution_route_refusal({"us1": "gateway"})
    assert refusal is not None
    assert "gateway" in refusal
    assert "subscription" in refusal


PRIVATE_POSITIVE_PROFILE_FIELDS: dict[str, object] = {
    "repo": "bryantharpeorg/paperpelican",
    "default_branch": "main",
    "visibility": "PRIVATE",
    "queue_enabled": False,
    "required_checks": (),
    "declared_gates": ("test",),
    "findings": (
        Finding(
            "account_execution",
            True,
            "approved private non-landing account execution is allowed",
        ),
    ),
    "passed": True,
    "account_execution_allowed": True,
}


def _private_profile() -> object:
    from factory.mergequeue.models import TargetRepoProfile

    return TargetRepoProfile(**PRIVATE_POSITIVE_PROFILE_FIELDS)


async def test_private_halt_runs_but_reaches_no_landing_seam(
    env: Any,
    monkeypatch: Any,
) -> None:
    """The approved cell stops at PASSED, before every forge mutation seam."""
    persona = PERSONAS["implementer"]
    monkeypatch.setitem(
        PERSONAS,
        "implementer",
        replace(persona, route="subscription"),
    )
    script = ScriptedWorld({"us1": [passing()]}, client=env.client)
    script.onboard_profile = _private_profile()

    status = await run_epic(
        env,
        script,
        graph=make_graph([make_node("us1", "US1")]),
        halt_after_pass=True,
    )

    assert states(status) == {"us1": "PASSED"}
    forbidden = {
        "archive_and_clear_remote_branch",
        "disable_auto_merge",
        "enqueue_landing",
        "open_landing_pr",
        "poll_landing",
        "prepare_landing_pr",
    }
    assert forbidden.isdisjoint(script.calls)
    assert script.landing_requests == []
    assert script.enqueue_requests == []
    assert script.poll_requests == []


async def test_private_account_execution_without_runtime_halt_refuses_first(
    env: Any,
) -> None:
    """A declared positive cell is inert if the run is not itself halting."""
    script = ScriptedWorld({}, client=env.client)
    script.onboard_profile = _private_profile()

    from temporalio.client import WorkflowFailureError

    with pytest.raises(WorkflowFailureError) as failure:
        await run_epic(env, script, graph=make_graph([make_node("us1", "US1")]))

    assert "halt" in str(failure.value.__cause__)
    assert "landing" in str(failure.value.__cause__)
    assert script.calls == ["validate_target_repo"]
    assert script.prepare_requests == []
    assert script.attempts == []


async def test_public_gateway_landing_remains_unchanged(env: Any) -> None:
    """The old public organization-owned path still proposes and enqueues."""
    script = ScriptedWorld({"us1": [passing()]}, client=env.client)

    status = await run_epic(env, script, graph=make_graph([make_node("us1", "US1")]))

    assert states(status) == {"us1": "MERGED"}
    assert "open_landing_pr" in script.calls
    assert "enqueue_landing" in script.calls
    assert script.landing_requests and script.enqueue_requests


def test_merge_queue_predicate_keeps_its_exact_four_cells() -> None:
    """D-007/D-049 do not widen because a private pilot can execute."""
    assert repository_can_host_merge_queue(
        is_in_organization=True, visibility="PUBLIC"
    )
    assert repository_can_host_merge_queue(
        is_in_organization=False, visibility="PUBLIC"
    ) is False
    assert repository_can_host_merge_queue(
        is_in_organization=True, visibility="PRIVATE"
    ) is False
    assert repository_can_host_merge_queue(
        is_in_organization=False, visibility="PRIVATE"
    ) is False


def test_authority_reads_no_ambient_identity() -> None:
    """Only declarations and observed forge facts can authorize execution."""
    from inspect import signature

    finding_inputs = set(signature(account_execution_finding).parameters)
    assert finding_inputs == {"declaration", "observation"}
    assert set(signature(account_execution_run_refusal).parameters) == {
        "account_execution_allowed",
        "halt_after_pass",
    }
    assert set(signature(account_execution_route_refusal).parameters) == {
        "persona_routes"
    }
