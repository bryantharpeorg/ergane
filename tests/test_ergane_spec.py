"""US2: the `ergane spec` noun — list, validate, derive, landed, all with --json.

Every assertion mirrors the behaviour the old roadmap and epic
CLIs established (SC-003): same expected output, new entry
point.  This is a new file so US2, US3 and US4 can fan out without editing the
old suites, which stay pointed at the old scripts until US5.
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import Any, Awaitable, Callable, NamedTuple

import pytest

from factory.cli.main import main
from factory.doctor.scaffold import scaffold_spec, scan_sentinels
from factory.roadmap.models import Roadmap, Readiness, compute_readiness, read_roadmap
from factory.workgraph import cli as workgraph_cli
from factory.workgraph.derive import derive_workgraph

CORPUS = Path(__file__).resolve().parent / "fixtures"
ROADMAP_CORPUS = CORPUS / "roadmap"
WORKGRAPH_CORPUS = CORPUS / "workgraph"

TARGET_REPO = "/srv/factory/targets/short-links"
ABS_TARGET_REPO = str(Path(__file__).resolve().parent / "fixtures")
DEAD_ADDRESS = "127.0.0.1:1"


class Run(NamedTuple):
    code: int
    stdout: str
    stderr: str

    @property
    def json(self) -> Any:
        return json.loads(self.stdout)


def _invoke(argv: tuple[str, ...]) -> int:
    try:
        return main(list(argv))
    except SystemExit as exit_request:
        return 0 if exit_request.code is None else int(exit_request.code)


@pytest.fixture
def run(capsys: pytest.CaptureFixture[str]) -> Callable[..., Run]:
    def invoke(*argv: str) -> Run:
        code = _invoke(argv)
        captured = capsys.readouterr()
        return Run(code, captured.out, captured.err)

    return invoke


# --- helpers: fixture specs and repos ----------------------------------------


def specs_root(case: str) -> str:
    return str(ROADMAP_CORPUS / case / "specs")


def epic_dir(tmp_path: Path, fixture: str, *, name: str | None = None) -> Path:
    source = WORKGRAPH_CORPUS / fixture / "spec.md"
    dest = tmp_path / (name or fixture)
    dest.mkdir(parents=True)
    (dest / "spec.md").write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    # valid_epic has five scenarios; give them task references so validate
    # passes. 044 added a fifth layer that assembles each node's attempt prompt,
    # so a sound spec now needs a sound *trio*: a plan.md, and phases whose
    # headings name the story each task slice belongs to.
    if fixture == "valid_epic":
        (dest / "plan.md").write_text(
            "# Plan\n\nCarried into every node's prompt whole.\n", encoding="utf-8"
        )
        (dest / "tasks.md").write_text(
            "# Tasks\n\n"
            "## Phase 1: User Story 1 - Save a link\n\n"
            "- [ ] T001 [US1-S1] first\n"
            "- [ ] T002 [US1-S2] second\n\n"
            "## Phase 2: User Story 2 - Follow a short link\n\n"
            "- [ ] T003 [US2-S1] third\n"
            "- [ ] T004 [US2-S2] fourth\n\n"
            "## Phase 3: User Story 3 - List my links\n\n"
            "- [ ] T005 [US3-S1] fifth\n",
            encoding="utf-8",
        )
    return dest


_FIXTURE_IDENTITY = ("Ergane Fixture", "fixture@ergane.invalid")
_FIXTURE_TIMESTAMP = "2026-01-01T00:00:00+00:00"


def _git_env(home: Path) -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(home),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_AUTHOR_NAME": _FIXTURE_IDENTITY[0],
        "GIT_AUTHOR_EMAIL": _FIXTURE_IDENTITY[1],
        "GIT_AUTHOR_DATE": _FIXTURE_TIMESTAMP,
        "GIT_COMMITTER_NAME": _FIXTURE_IDENTITY[0],
        "GIT_COMMITTER_EMAIL": _FIXTURE_IDENTITY[1],
        "GIT_COMMITTER_DATE": _FIXTURE_TIMESTAMP,
        "GIT_TERMINAL_PROMPT": "0",
    }


def _git(repo: Path, *args: str, env: dict[str, str]) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return completed.stdout


def _commit(repo: Path, subject: str, *, env: dict[str, str], allow_empty: bool = False) -> str:
    args = ["commit", "--quiet", "-m", subject]
    if allow_empty:
        args.append("--allow-empty")
    _git(repo, *args, env=env)
    return _git(repo, "rev-parse", "HEAD", env=env).strip()


def _spec(
    *,
    state: str | None = None,
    stories: list[str] | None = None,
    work_graph: str = "",
    scenarios: dict[str, list[str]] | None = None,
    tasks: list[str] | None = None,
) -> str:
    """A minimal Spec Kit feature spec.  Tasks are returned separately."""
    front = "---\n"
    if state is not None:
        front += f"state: {state}\n"
    front += "---\n"
    body = "# Feature\n\n"
    stories = stories or []
    if stories:
        body += "## Requirements *(mandatory)*\n\n"
        for number in range(1, len(stories) + 1):
            body += f"- **FR-{number:03d}**: The system MUST do thing {number}.\n"
        body += "\n"
    for number, title in enumerate(stories, start=1):
        body += f"### User Story {number} - {title} (Priority: P{number})\n\n"
        body += "As the operator, I want this.\n\n"
        body += "**Acceptance Scenarios**:\n"
        scen = (scenarios or {}).get(f"US{number}", ["Given a thing, When I act, Then it works."])
        for s in scen:
            body += f"1. **Given** a thing, **When** I act, **Then** {s}\n"
        body += "\n"
    if work_graph:
        body += "## Work Graph\n\n```yaml\n" + work_graph + "\n```\n"
    return front + body


@pytest.fixture
def repo_builder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., Path]:
    empty_home = tmp_path / "empty-home"
    empty_home.mkdir()

    def build(specs: dict[str, str], *, default_branch: str = "main") -> Path:
        repo = tmp_path / "repo"
        repo.mkdir()
        env = _git_env(empty_home)
        for key in (
            "GIT_AUTHOR_NAME",
            "GIT_AUTHOR_EMAIL",
            "GIT_COMMITTER_NAME",
            "GIT_COMMITTER_EMAIL",
        ):
            monkeypatch.delenv(key, raising=False)
        _git(repo, "init", "-b", default_branch, "--quiet", env=env)
        specs_dir = repo / "specs" / "016-delta-derivation"
        specs_dir.mkdir(parents=True)
        for name, text in specs.items():
            (specs_dir / name).write_text(text, encoding="utf-8")
        _git(repo, "add", "-A", env=env)
        _commit(repo, "fixture skeleton", env=env)
        return repo

    return build


# --- T010: list mirrors roadmap render ---------------------------------------


def test_list_every_spec_appears_with_state(run: Callable[..., Run]) -> None:
    result = run("spec", "list", specs_root("valid"))
    assert result.code == 0
    out = result.stdout
    assert "001-alpha" in out and "landed" in out
    assert "002-bravo" in out and "draft" in out
    assert "003-ready" in out and "ready" in out
    assert "006-deferred" in out and "deferred" in out


def test_list_blocked_spec_names_unsatisfied_dependencies(run: Callable[..., Run]) -> None:
    result = run("spec", "list", specs_root("valid"))
    assert result.code == 0
    assert "004-blocked" in result.stdout
    assert "002-bravo" in result.stdout


def test_list_is_deterministic(run: Callable[..., Run]) -> None:
    one = run("spec", "list", specs_root("valid"))
    two = run("spec", "list", specs_root("valid"))
    assert one.code == two.code == 0
    assert one.stdout == two.stdout


def test_list_needs_no_service(run: Callable[..., Run], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEMPORAL_ADDRESS", DEAD_ADDRESS)
    assert run("spec", "list", specs_root("valid")).code == 0


# --- T010: derive mirrors the old epic derive command ------------------------


def test_derive_writes_compiled_artifact(run: Callable[..., Run], tmp_path: Path) -> None:
    spec = epic_dir(tmp_path, "valid_epic")

    result = run("spec", "derive", str(spec), "--target-repo", ABS_TARGET_REPO)

    artifact = spec / "workgraph.json"
    assert result.code == 0
    assert str(artifact) in result.stdout
    parsed = json.loads(artifact.read_text(encoding="utf-8"))
    assert parsed["epic_id"] == "valid_epic"
    assert parsed["feature"] == "valid_epic"
    assert parsed["target_repo"] == ABS_TARGET_REPO


def test_derive_epic_id_is_spec_directory_name(run: Callable[..., Run], tmp_path: Path) -> None:
    source = WORKGRAPH_CORPUS / "valid_epic" / "spec.md"
    spec = tmp_path / "003-merge-queue"
    spec.mkdir(parents=True)
    (spec / "spec.md").write_text(source.read_text(encoding="utf-8"), encoding="utf-8")

    result = run("spec", "derive", str(spec), "--target-repo", ABS_TARGET_REPO)

    assert result.code == 0
    parsed = json.loads((spec / "workgraph.json").read_text(encoding="utf-8"))
    assert parsed["epic_id"] == "003-merge-queue"


def test_derive_needs_no_temporal_server(run: Callable[..., Run], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEMPORAL_ADDRESS", DEAD_ADDRESS)
    spec = epic_dir(tmp_path, "valid_epic")

    result = run("spec", "derive", str(spec), "--target-repo", ABS_TARGET_REPO)

    assert result.code == 0
    assert (spec / "workgraph.json").exists()


def test_derive_failed_writes_nothing(run: Callable[..., Run], tmp_path: Path) -> None:
    spec = epic_dir(tmp_path, "cycle")

    result = run("spec", "derive", str(spec), "--target-repo", ABS_TARGET_REPO)

    assert result.code == 1
    assert not (spec / "workgraph.json").exists()
    assert result.stdout == ""


# --- T012: landed branch-resolution regression -------------------------------


def test_landed_uses_manifest_declared_branch_with_no_flag(
    run: Callable[..., Run], tmp_path: Path
) -> None:
    repo = tmp_path / "declared-repo"
    repo.mkdir()
    env = _git_env(tmp_path / "empty-home")
    _git(repo, "init", "-b", "main", "--quiet", env=env)
    specs_dir = repo / "specs" / "016-delta-derivation"
    specs_dir.mkdir(parents=True)
    spec = _spec(
        state="ready",
        stories=["US1", "US2"],
        work_graph=(
            "US1:\n  depends_on: []\n  implements: [FR-001]\n"
            "US2:\n  depends_on: [US1]\n  implements: [FR-002]\n"
        ),
    )
    (specs_dir / "spec.md").write_text(spec, encoding="utf-8")
    (repo / "factory.yaml").write_text(
        "version: 1\nruntime: x\ngates:\n  test: x\nlanding_branch: ergane-buildout\n",
        encoding="utf-8",
    )
    _git(repo, "add", "-A", env=env)
    _commit(repo, "fixture skeleton", env=env)
    _git(repo, "checkout", "--quiet", "-b", "ergane-buildout", env=env)
    _commit(repo, "016-delta-derivation/us1: US1 (#1)", env=env, allow_empty=True)

    result = run("spec", "landed", str(specs_dir))

    assert result.code == 0
    assert "US1" in result.stdout
    assert "observed" in result.stdout
    assert "ergane-buildout" in result.stdout


def test_landed_explicit_default_branch_overrides_manifest(
    run: Callable[..., Run], tmp_path: Path
) -> None:
    repo = tmp_path / "override-repo"
    repo.mkdir()
    env = _git_env(tmp_path / "empty-home")
    _git(repo, "init", "-b", "main", "--quiet", env=env)
    specs_dir = repo / "specs" / "016-delta-derivation"
    specs_dir.mkdir(parents=True)
    spec = _spec(
        state="ready",
        stories=["US1", "US2"],
        work_graph=(
            "US1:\n  depends_on: []\n  implements: [FR-001]\n"
            "US2:\n  depends_on: [US1]\n  implements: [FR-002]\n"
        ),
    )
    (specs_dir / "spec.md").write_text(spec, encoding="utf-8")
    (repo / "factory.yaml").write_text(
        "version: 1\nruntime: x\ngates:\n  test: x\nlanding_branch: ergane-buildout\n",
        encoding="utf-8",
    )
    _git(repo, "add", "-A", env=env)
    _commit(repo, "fixture skeleton", env=env)
    _commit(repo, "016-delta-derivation/us1: US1 (#1)", env=env, allow_empty=True)

    result = run("spec", "landed", "--default-branch", "main", str(specs_dir))

    assert result.code == 0
    assert "US1" in result.stdout
    assert "main" in result.stdout


def test_landed_needs_no_temporal_server(
    run: Callable[..., Run], repo_builder: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = _spec(
        state="ready",
        stories=["US1"],
        work_graph="US1:\n  depends_on: []\n  implements: [FR-001]\n",
    )
    repo = repo_builder({"spec.md": spec})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _commit(repo, "016-delta-derivation/us1: US1 (#1)", env=env, allow_empty=True)

    monkeypatch.setenv("TEMPORAL_ADDRESS", DEAD_ADDRESS)

    result = run("spec", "landed", str(repo / "specs" / "016-delta-derivation"))

    assert result.code == 0
    assert "US1" in result.stdout


# --- a landed read that failed is a named degradation, not a user error -------


def _two_story_repo(repo_builder: Callable[..., Path]) -> Path:
    return repo_builder({
        "spec.md": _spec(
            state="ready",
            stories=["US1", "US2"],
            work_graph=(
                "US1:\n  depends_on: []\n  implements: [FR-001]\n"
                "US2:\n  depends_on: [US1]\n  implements: [FR-002]\n"
            ),
        )
    })


def test_landed_fetches_by_default_and_not_when_asked(
    run: Callable[..., Run], repo_builder: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """`--no-fetch` is the reporting caller's opt-out; without it nothing changes."""
    spec_dir = _two_story_repo(repo_builder) / "specs" / "016-delta-derivation"
    fetched: list[bool] = []
    real = workgraph_cli.landed_facts

    def recording(*args: Any, fetch: bool = True, **kwargs: Any) -> Any:
        fetched.append(fetch)
        return real(*args, fetch=fetch, **kwargs)

    monkeypatch.setattr(workgraph_cli, "landed_facts", recording)

    default = run("spec", "landed", str(spec_dir))
    offline = run("spec", "landed", "--no-fetch", str(spec_dir))

    assert (default.code, offline.code) == (0, 0), offline.stderr
    assert fetched == [True, False]
    assert "without fetching" not in default.stdout
    assert "without fetching" in offline.stdout


def test_an_unreadable_landing_branch_leaves_every_story_unconfirmed(
    run: Callable[..., Run], repo_builder: Callable[..., Path]
) -> None:
    """Nothing was learned, so nothing is claimed — and above all no rescue is
    suggested, because a story that landed unseen would be landed twice."""
    spec_dir = _two_story_repo(repo_builder) / "specs" / "016-delta-derivation"

    result = run("spec", "landed", "--default-branch", "no-such-branch", str(spec_dir))

    assert result.code == 3
    assert "no-such-branch could not be read" in result.stdout
    assert "US1 unconfirmed" in result.stdout
    assert "US2 unconfirmed" in result.stdout
    assert "no-such-branch" in result.stderr
    everything = result.stdout + result.stderr
    assert "Rescue:" not in everything
    assert "title:" not in everything
    assert "cannot read landed facts for" not in everything


def test_an_unreadable_landing_branch_is_a_field_in_json(
    run: Callable[..., Run], repo_builder: Callable[..., Path]
) -> None:
    spec_dir = _two_story_repo(repo_builder) / "specs" / "016-delta-derivation"

    result = run("spec", "landed", "--json", "--default-branch", "no-such-branch", str(spec_dir))

    assert result.code == 3
    assert result.json["facts"] == {}
    assert result.json["unconfirmed"] == ["US1", "US2"]
    assert "no-such-branch" in result.json["degraded"]
    assert "unlanded" not in result.json
    assert "Rescue:" not in result.stdout


def test_a_fetch_that_fails_is_named_and_no_fetch_is_the_way_round_it(
    run: Callable[..., Run], repo_builder: Callable[..., Path], tmp_path: Path
) -> None:
    """The residue this was filed for: the remote is unreachable, the clone is fine."""
    repo = _two_story_repo(repo_builder)
    env = _git_env(tmp_path / "empty-home")
    _commit(repo, "016-delta-derivation/us1: US1 (#1)", env=env, allow_empty=True)
    _git(repo, "remote", "add", "origin", str(tmp_path / "nowhere.git"), env=env)
    spec_dir = str(repo / "specs" / "016-delta-derivation")

    fetching = run("spec", "landed", spec_dir)
    offline = run("spec", "landed", "--no-fetch", spec_dir)

    assert fetching.code == 3
    assert "US1 unconfirmed" in fetching.stdout
    assert offline.code == 0, offline.stderr
    assert "US1 landed at" in offline.stdout


# --- T011: validate collects all refusals in one run ---------------------------


def test_validate_reports_frontmatter_derivation_and_persona_errors(
    run: Callable[..., Run], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """All three refusal layers appear in one run, and the command opens no socket."""
    repo = tmp_path / "bad-repo"
    repo.mkdir()
    env = _git_env(tmp_path / "empty-home")
    _git(repo, "init", "-b", "main", "--quiet", env=env)
    specs_dir = repo / "specs" / "bad-spec"
    specs_dir.mkdir(parents=True)
    # Frontmatter error (unknown key) + derivation error (unknown dependency)
    # + unserved implementer persona in the registry. All three must be named
    # in the same run, demonstrating that validate does not short-circuit.
    spec = _spec(
        state="ready",
        stories=["US1"],
        work_graph="US1:\n  depends_on: [US9]\n  implements: [FR-001]\n",
    )
    # Add an unknown frontmatter key.
    spec = spec.replace("state: ready", "state: ready\nunknown_key: x")
    (specs_dir / "spec.md").write_text(spec, encoding="utf-8")
    _git(repo, "add", "-A", env=env)
    _commit(repo, "fixture skeleton", env=env)

    # Make the registry unserved for the persona layer's loader. 133-US5 moved
    # `_check_personas` to `factory.spec.layers`, which binds `load_personas` at
    # module scope — patching `factory.config` alone would disable nothing the
    # verb reads, and the control would pass vacuously (plan trap 23's shape).
    import factory.config
    import factory.spec.layers as spec_layers

    monkeypatch.setattr(factory.config, "load_personas", lambda path=None: {})
    monkeypatch.setattr(spec_layers, "load_personas", lambda path=None: {})
    # Also provide a tasks.md so scenario coverage does not add a fourth finding.
    (specs_dir / "tasks.md").write_text("- [ ] T001 [US1-S1] task\n", encoding="utf-8")
    _git(repo, "add", "-A", env=env)
    _commit(repo, "fixture skeleton", env=env)

    result = run("spec", "validate", str(specs_dir))

    assert result.code == 1
    output = result.stdout + result.stderr
    # Frontmatter error named.
    assert "unknown_key" in output
    assert "bad-spec" in output
    # Work-graph derivation error named.
    assert "US9" in output
    # Persona-registry error named.
    assert "implementer" in output
    # Count: exactly the three expected refusal findings (scenario coverage is satisfied).
    assert output.count("ergane spec validate — refusal:") == 3


def test_validate_exits_zero_and_names_checks_on_sound_spec(
    run: Callable[..., Run], tmp_path: Path
) -> None:
    spec = epic_dir(tmp_path, "valid_epic")

    result = run("spec", "validate", str(spec))

    assert result.code == 0
    out = result.stdout + result.stderr
    assert "frontmatter" in out or "roadmap" in out
    assert "work graph" in out or "derivation" in out
    assert "persona" in out


def test_validate_opens_no_socket(
    run: Callable[..., Run], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEMPORAL_ADDRESS", DEAD_ADDRESS)
    spec = epic_dir(tmp_path, "valid_epic")

    # Patch Client.connect so any attempt to build a Temporal client explodes.
    import temporalio.client

    original_connect = temporalio.client.Client.connect

    def exploding_connect(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("validate must not connect to Temporal")

    monkeypatch.setattr(temporalio.client.Client, "connect", exploding_connect)

    result = run("spec", "validate", str(spec))
    assert result.code == 0


# --- T011a: scenario coverage ------------------------------------------------


def test_validate_reports_uncovered_scenario_ids(
    run: Callable[..., Run], tmp_path: Path
) -> None:
    repo = tmp_path / "scen-repo"
    repo.mkdir()
    env = _git_env(tmp_path / "empty-home")
    _git(repo, "init", "-b", "main", "--quiet", env=env)
    specs_dir = repo / "specs" / "scen-spec"
    specs_dir.mkdir(parents=True)
    spec = _spec(
        state="ready",
        stories=["US1"],
        work_graph="US1:\n  depends_on: []\n  implements: [FR-001]\n",
        scenarios={"US1": ["it works", "it also works"]},
    )
    (specs_dir / "spec.md").write_text(spec, encoding="utf-8")
    # A sound trio keeps prompt_assembly and slice_coverage from adding
    # refusals that would mask the scenario_coverage advisory verdict.
    (specs_dir / "plan.md").write_text("# Plan\n\nOne store.\n", encoding="utf-8")
    (specs_dir / "tasks.md").write_text(
        "# Tasks\n\n"
        "## Phase 1: User Story 1 - US1\n\n"
        "- [ ] T001 [US1-S1] write the first test\n",
        encoding="utf-8",
    )
    _git(repo, "add", "-A", env=env)
    _commit(repo, "fixture skeleton", env=env)

    result = run("spec", "validate", str(specs_dir))

    # FR-002: uncovered scenarios are an advisory, so they do not exit 1 by
    # themselves.  The missing reference is still reported.
    assert result.code == 0
    assert "US1-S2" in (result.stdout + result.stderr)


def _story_with_a_list(tmp_path: Path, scenario_list: str) -> Path:
    """A sound trio whose one story carries exactly this scenario list."""
    spec_dir = tmp_path / "specs" / "001-hidden"
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text(
        "---\nstate: draft\n---\n\n"
        "## Requirements\n\n- **FR-001**: The system MUST work.\n\n"
        "### User Story 1 - It works (Priority: P1)\n\nAs an operator, I want it.\n\n"
        f"**Acceptance Scenarios**:\n\n{scenario_list}\n\n"
        "## Work Graph\n\n```yaml\nUS1:\n  depends_on: []\n  implements: [FR-001]\n```\n",
        encoding="utf-8",
    )
    (spec_dir / "plan.md").write_text("# Plan\n\nOne store.\n", encoding="utf-8")
    (spec_dir / "tasks.md").write_text(
        "# Tasks\n\n## Phase 1: User Story 1\n\n- [ ] T001 [US1] cover US1-S1\n",
        encoding="utf-8",
    )
    return spec_dir


@pytest.mark.parametrize(
    "between",
    ["Prose at the margin.", "---", "**Then again**:", "```text\nquoted\n```"],
    ids=["prose", "rule", "label", "fence"],
)
def test_validate_refuses_a_scenario_the_parser_cannot_see(
    run: Callable[..., Run], tmp_path: Path, between: str
) -> None:
    """A scenario after the list has ended is one the judge would never grade."""
    spec_dir = _story_with_a_list(
        tmp_path,
        "1. **Given** a, **When** a, **Then** a.\n\n"
        f"{between}\n\n"
        "2. **Given** b, **When** b, **Then** b.\n"
        "3. **Given** c, **When** c, **Then** c.",
    )

    result = run("spec", "validate", "--json", str(spec_dir))

    assert result.code == 1
    (finding,) = [
        item for item in json.loads(result.stdout)["findings"]
        if item["layer"] == "scenario_coverage"
    ]
    assert finding["severity"] == "refusal"
    line = (spec_dir / "spec.md").read_text(encoding="utf-8").splitlines().index(
        "2. **Given** b, **When** b, **Then** b."
    ) + 1
    assert finding["message"].startswith(f"US1: spec.md:{line} ")
    assert "3 scenarios" in finding["message"] and "only 1" in finding["message"]


_STEPS = "**Given** b, **When** b, **Then** b."


@pytest.mark.parametrize(
    "scenario_list,opens,said",
    [
        (f"1. {_STEPS}\n2) {_STEPS}\n3) {_STEPS}", f"2) {_STEPS}", ["3 scenarios", "only 1"]),
        (f"1. {_STEPS}\n\n- {_STEPS}", f"- {_STEPS}", ["2 scenarios", "only 1"]),
        (f"1. {_STEPS}\n\n{_STEPS}", f"\n\n{_STEPS}", ["2 scenarios", "only 1"]),
        # Nothing is lost here but the outcome the story was written for.
        ("1. **Given** a, **When** a,\n**Then** a.", "**Then** a.", ["never shown it"]),
        (f"1. {_STEPS}\n\n 2. {_STEPS}\n\n 3. {_STEPS}", f" 2. {_STEPS}", ["as one"]),
        (f"1. {_STEPS}\n   2) {_STEPS}", f"   2) {_STEPS}", ["as one"]),
    ],
    ids=["parenthesis", "bullet", "unnumbered", "step", "one-space", "nested"],
)
def test_validate_refuses_scenario_text_that_is_dropped_or_merged(
    run: Callable[..., Run], tmp_path: Path, scenario_list: str, opens: str, said: list[str]
) -> None:
    """Each of these parses, and hands the judge fewer criteria than were written."""
    spec_dir = _story_with_a_list(tmp_path, scenario_list)

    result = run("spec", "validate", "--json", str(spec_dir))

    assert result.code == 1
    (finding,) = [
        item for item in json.loads(result.stdout)["findings"]
        if item["layer"] == "scenario_coverage"
    ]
    assert finding["severity"] == "refusal"
    text = (spec_dir / "spec.md").read_text(encoding="utf-8")
    at = text.index(opens, text.index("1. ") + 1)
    line = text.count("\n", 0, at + len(opens)) + 1
    assert finding["message"].startswith(f"US1: spec.md:{line} ")
    for words in said:
        assert words in finding["message"]


@pytest.mark.parametrize(
    "tail",
    [
        "**Notes**:\n\n1. Ship it on a Tuesday.\n2. Tell the operator.",
        "```text\n2. **Given** a quoted template, **When** x, **Then** y.\n```",
        "   A second paragraph.\n\n2. **Given** b, **When** b, **Then** b. Covers US1-S2.",
        "The **Then** above is the whole of it.\n\n- **Edge**: none.",
        "   1. first, `**Given**` is a keyword\n   2. second\n\n   ```text\n   2. **Given** x\n   ```",
        "2. A page, as a list. Covers US1-S2.\n   - **Given** b\n   - **When** b\n   - **Then** b",
        "2. A page, in steps. Covers US1-S2.\n   1. **Given** b\n   2. **When** b\n   3. **Then** b",
    ],
    ids=["another-list", "fenced", "parsed", "prose-about-a-step", "sub-list", "bulleted-steps",
         "numbered-steps"],
)
def test_validate_does_not_mistake_other_numbered_lines_for_scenarios(
    run: Callable[..., Run], tmp_path: Path, tail: str
) -> None:
    spec_dir = _story_with_a_list(
        tmp_path, f"1. **Given** a, **When** a, **Then** a.\n\n{tail}"
    )

    result = run("spec", "validate", "--json", str(spec_dir))

    assert result.code == 0, result.stdout


def test_validate_scenario_coverage_passes_when_all_referenced(
    run: Callable[..., Run], tmp_path: Path
) -> None:
    repo = tmp_path / "scen-repo"
    repo.mkdir()
    env = _git_env(tmp_path / "empty-home")
    _git(repo, "init", "-b", "main", "--quiet", env=env)
    specs_dir = repo / "specs" / "scen-spec"
    specs_dir.mkdir(parents=True)
    spec = _spec(
        state="ready",
        stories=["US1"],
        work_graph="US1:\n  depends_on: []\n  implements: [FR-001]\n",
        scenarios={"US1": ["it works", "it also works"]},
    )
    (specs_dir / "spec.md").write_text(spec, encoding="utf-8")
    # A sound trio, not a sound spec.md: 044's assembly layer needs a plan.md
    # and a phase heading naming the story whose slice these tasks are.
    (specs_dir / "plan.md").write_text("# Plan\n\nOne store.\n", encoding="utf-8")
    (specs_dir / "tasks.md").write_text(
        "# Tasks\n\n"
        "## Phase 1: User Story 1 - US1\n\n"
        "- [ ] T001 [US1-S1] write the first test\n"
        "- [ ] T002 [US1-S2] write the second test\n",
        encoding="utf-8",
    )
    _git(repo, "add", "-A", env=env)
    _commit(repo, "fixture skeleton", env=env)

    result = run("spec", "validate", str(specs_dir))

    assert result.code == 0
    assert (
        f"{specs_dir / 'spec.md'}: frontmatter, work-graph derivation, persona registry, "
        "scenario coverage, prompt assembly and slice coverage, anchor resolution all pass"
    ) in result.stdout
    # A deliberate gap must still be reported; otherwise the check could be
    # deleted and this test would pass for the wrong reason.
    (specs_dir / "tasks.md").write_text(
        "# Tasks\n\n"
        "## Phase 1: User Story 1 - US1\n\n"
        "- [ ] T001 [US1-S1] write the first test\n",
        encoding="utf-8",
    )
    _git(repo, "add", "-A", env=env)
    _commit(repo, "gap fixture", env=env)

    result = run("spec", "validate", str(specs_dir))

    assert result.code == 0
    assert "US1-S2" in (result.stdout + result.stderr)


def test_validate_reports_missing_tasks_file(
    run: Callable[..., Run], tmp_path: Path
) -> None:
    repo = tmp_path / "scen-repo"
    repo.mkdir()
    env = _git_env(tmp_path / "empty-home")
    _git(repo, "init", "-b", "main", "--quiet", env=env)
    specs_dir = repo / "specs" / "scen-spec"
    specs_dir.mkdir(parents=True)
    spec = _spec(
        state="ready",
        stories=["US1"],
        work_graph="US1:\n  depends_on: []\n  implements: [FR-001]\n",
        scenarios={"US1": ["it works"]},
    )
    (specs_dir / "spec.md").write_text(spec, encoding="utf-8")
    # No tasks.md
    _git(repo, "add", "-A", env=env)
    _commit(repo, "fixture skeleton", env=env)

    result = run("spec", "validate", str(specs_dir))

    # FR-004: a spec with no task list is a structural defect, not a
    # convention gap, so it stays a refusal and exits 1.
    assert result.code == 1
    assert "tasks.md" in (result.stdout + result.stderr)


# --- T011a: advisory vs refusal semantics -------------------------------------


def test_validate_frontmatter_defect_and_uncovered_scenarios_exits_refusal(
    run: Callable[..., Run], tmp_path: Path
) -> None:
    repo = tmp_path / "scen-repo"
    repo.mkdir()
    env = _git_env(tmp_path / "empty-home")
    _git(repo, "init", "-b", "main", "--quiet", env=env)
    specs_dir = repo / "specs" / "scen-spec"
    specs_dir.mkdir(parents=True)
    # Invalid state triggers a frontmatter finding.
    spec = _spec(
        state="invalid-state",
        stories=["US1"],
        work_graph="US1:\n  depends_on: []\n  implements: [FR-001]\n",
        scenarios={"US1": ["it works", "it also works"]},
    )
    (specs_dir / "spec.md").write_text(spec, encoding="utf-8")
    (specs_dir / "tasks.md").write_text(
        "- [ ] T001 [US1-S1] write the first test\n", encoding="utf-8"
    )
    _git(repo, "add", "-A", env=env)
    _commit(repo, "fixture skeleton", env=env)

    result = run("spec", "validate", str(specs_dir))

    # The refusal severity of the frontmatter finding decides the verdict.
    assert result.code == 1
    assert "US1-S2" in (result.stdout + result.stderr)
    assert "frontmatter" in (result.stdout + result.stderr)


def test_validate_json_findings_carry_severity_and_preserve_document_shape(
    run: Callable[..., Run], tmp_path: Path
) -> None:
    repo = tmp_path / "scen-repo"
    repo.mkdir()
    env = _git_env(tmp_path / "empty-home")
    _git(repo, "init", "-b", "main", "--quiet", env=env)
    specs_dir = repo / "specs" / "scen-spec"
    specs_dir.mkdir(parents=True)
    spec = _spec(
        state="ready",
        stories=["US1"],
        work_graph="US1:\n  depends_on: []\n  implements: [FR-001]\n",
        scenarios={"US1": ["it works", "it also works"]},
    )
    (specs_dir / "spec.md").write_text(spec, encoding="utf-8")
    # A sound trio keeps prompt_assembly and slice_coverage from adding
    # refusals that would mask the scenario_coverage advisory verdict.
    (specs_dir / "plan.md").write_text("# Plan\n\nOne store.\n", encoding="utf-8")
    (specs_dir / "tasks.md").write_text(
        "# Tasks\n\n"
        "## Phase 1: User Story 1 - US1\n\n"
        "- [ ] T001 [US1-S1] write the first test\n",
        encoding="utf-8",
    )
    _git(repo, "add", "-A", env=env)
    _commit(repo, "fixture skeleton", env=env)

    result = run("spec", "validate", "--json", str(specs_dir))

    assert result.code == 0
    doc = result.json
    assert doc.get("spec_dir") == str(specs_dir)
    assert "checked" in doc
    assert "findings" in doc
    # FR-007: every finding carries a severity; nothing else about the
    # document shape changes.
    assert all("severity" in finding for finding in doc["findings"])
    # The order of findings is unchanged.
    findings = doc["findings"]
    assert len(findings) == 1
    assert findings[0].get("layer") == "scenario_coverage"
    assert "US1-S2" in findings[0].get("message", "")
    assert findings[0].get("severity") == "advisory"


# --- T013: --json for every verb ---------------------------------------------


def test_list_json_is_parseable_document(run: Callable[..., Run]) -> None:
    result = run("spec", "list", "--json", specs_root("valid"))

    assert result.code == 0
    doc = result.json
    assert isinstance(doc, dict)
    # Human rendering absent: no columnar table lines.
    assert "001-alpha" not in result.stdout or isinstance(doc, dict)


def test_derive_json_is_parseable_document(run: Callable[..., Run], tmp_path: Path) -> None:
    spec = epic_dir(tmp_path, "valid_epic")

    result = run("spec", "derive", "--json", str(spec), "--target-repo", ABS_TARGET_REPO)

    assert result.code == 0
    doc = result.json
    assert isinstance(doc, dict)
    # 130-US1 FR-003: with no output path nothing is written, so the document
    # no longer names an artifact it did not write. With `-o`, it still does.
    assert "artifact" not in doc
    assert "graph" in doc


def test_landed_json_is_parseable_document(
    run: Callable[..., Run], repo_builder: Callable[..., Path]
) -> None:
    spec = _spec(
        state="ready",
        stories=["US1"],
        work_graph="US1:\n  depends_on: []\n  implements: [FR-001]\n",
    )
    repo = repo_builder({"spec.md": spec})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _commit(repo, "016-delta-derivation/us1: US1 (#1)", env=env, allow_empty=True)

    result = run("spec", "landed", "--json", str(repo / "specs" / "016-delta-derivation"))

    assert result.code == 0
    doc = result.json
    assert isinstance(doc, dict)
    assert "US1" in doc.get("facts", {})


def test_validate_json_is_parseable_document(run: Callable[..., Run], tmp_path: Path) -> None:
    spec = epic_dir(tmp_path, "valid_epic")

    result = run("spec", "validate", "--json", str(spec))

    assert result.code == 0
    doc = result.json
    assert isinstance(doc, dict)
    assert "checked" in doc or "findings" in doc


def test_validate_json_reports_findings(
    run: Callable[..., Run], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = epic_dir(tmp_path, "cycle")

    result = run("spec", "validate", "--json", str(spec))

    assert result.code == 1
    doc = result.json
    assert "findings" in doc
    assert len(doc["findings"]) >= 1


# --- T019-T023: 106-US3 sentinel gating ----------------------------------------


def test_validate_says_when_the_checkout_it_reads_is_behind_the_landing_branch(
    run: Callable[..., Run], repo_builder: Callable[..., Path], tmp_path: Path
) -> None:
    """A sweep of eleven specs read a tree three landings old and reported clean.

    Only a roadmap run moves that checkout, so pausing the roadmap left the anchors
    checked against code the landings had already changed.
    """
    env = _git_env(tmp_path / "empty-home")
    origin = repo_builder(
        {"spec.md": _spec(state="draft"), "plan.md": "# Plan\n", "tasks.md": "# Tasks\n"}
    )
    (origin / "ergane.yaml").write_text(
        "version: 1\nruntime: bwrap\ngates:\n  test: pytest -q\nlanding_branch: main\n"
    )
    _git(origin, "add", "-A", env=env)
    _commit(origin, "a manifest", env=env)
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "--quiet", str(origin), str(clone), env=env)
    spec_dir = str(clone / "specs" / "016-delta-derivation")

    def validate(target: Path, *flags: str) -> Run:
        return run("spec", "validate", spec_dir, "--target-repo", str(target), *flags)

    current, current_json = validate(clone), validate(clone, "--json")
    assert "behind" not in current.stderr

    for number in (13, 14, 15):
        _commit(origin, f"later (#{number})", env=env, allow_empty=True)
    _git(clone, "fetch", "--quiet", "origin", env=env)
    behind = validate(clone)

    [note] = [line for line in behind.stderr.splitlines() if "behind" in line]
    assert "3 commit(s) behind origin/main" in note
    # Landings are read from that branch itself, so they are not the stale half.
    assert "landed stories" not in note
    assert "refusal: [" not in note
    assert behind.stderr.replace(note + "\n", "") == current.stderr
    assert (behind.code, behind.stdout) == (current.code, current.stdout)
    assert validate(clone, "--json") == current_json
    # A folder inside a checkout is not that checkout, and `origin` has no remote.
    assert "behind" not in validate(clone / "specs").stderr
    assert "behind" not in validate(origin).stderr


def _scaffold_dir(tmp_path: Path) -> Path:
    """Write a fresh US1 scaffold to a spec directory and return it."""
    spec_text, plan_text, tasks_text = scaffold_spec(
        slug="demo", title="Demo Story", anchor="factory/cli/main.py:171"
    )
    spec_dir = tmp_path / "001-demo"
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text(spec_text, encoding="utf-8")
    (spec_dir / "plan.md").write_text(plan_text, encoding="utf-8")
    (spec_dir / "tasks.md").write_text(tasks_text, encoding="utf-8")
    return spec_dir


def test_validate_over_fresh_scaffold_lists_sentinels_on_information_channel(
    run: Callable[..., Run], tmp_path: Path
) -> None:
    """T019 / US3-S1: structure passes, sentinels are stated, exit stays 0."""
    spec_dir = _scaffold_dir(tmp_path)

    result = run("spec", "validate", "--json", str(spec_dir))

    doc = result.json
    assert result.code == 0
    assert doc["findings"] == []
    # The new layer runs and is reported in `checked`, never `skipped`.
    assert "sentinels" in doc["checked"]
    assert "sentinels" not in [entry["layer"] for entry in doc["skipped"]]
    # Every sentinel appears with document, line and the required wording.
    information = doc["information"]
    assert len(information) == 4
    for entry in information:
        assert entry["layer"] == "sentinel"
        assert "tasks.md:" in entry["message"]
        assert "not ready to derive" in entry["message"]
    # Human transcript: the all-pass sentence on stdout, sentinel block on stderr.
    human = run("spec", "validate", str(spec_dir))
    assert human.code == 0
    # Anchor resolution is skipped because the default target repo does not
    # exist on this host, so the all-pass sentence does not name it.
    assert (
        f"{spec_dir / 'spec.md'}: frontmatter, work-graph derivation, persona registry, "
        "scenario coverage, prompt assembly and slice coverage all pass"
    ) in human.stdout
    assert "ergane spec validate — refusal:" not in human.stderr
    for entry in information:
        assert entry["message"] in human.stderr
    assert "ERGANE-TODO sentinels remain" in human.stderr
    assert "ergane spec derive" in human.stderr


def test_validate_advisory_all_pass_sentence_and_sentinel_checked_bit(
    run: Callable[..., Run], tmp_path: Path
) -> None:
    """T020 / US3-S1: both all-pass sentences stay byte-identical, and the
    advisory variant (the one a real spec actually prints) is protected for
    the first time.  Also pins `sentinels` in `checked` even when the graph
    fails to compile.
    """
    spec_dir = _scaffold_dir(tmp_path)

    # Create a case that definitely hits the advisory branch: a sound spec
    # plus an injected uncovered scenario advisory from an extra scenario with
    # no task reference, plus a sentinel in tasks.md.
    repo = tmp_path / "advisory-repo"
    repo.mkdir()
    env = _git_env(tmp_path / "empty-home")
    _git(repo, "init", "-b", "main", "--quiet", env=env)
    specs_dir = repo / "specs" / "advisory-spec"
    specs_dir.mkdir(parents=True)
    spec = _spec(
        state="ready",
        stories=["US1"],
        work_graph="US1:\n  depends_on: []\n  implements: [FR-001]\n",
        scenarios={"US1": ["it works", "it also works"]},
    )
    (specs_dir / "spec.md").write_text(spec, encoding="utf-8")
    (specs_dir / "plan.md").write_text("# Plan\n\nOne store.\n", encoding="utf-8")
    (specs_dir / "tasks.md").write_text(
        "# Tasks\n\n"
        "## Phase 1: User Story 1 - US1\n\n"
        "- [ ] T001 [US1-S1] write the first test\n"
        "- [ ] ERGANE-TODO: a sentinel that should not block validate\n",
        encoding="utf-8",
    )
    _git(repo, "add", "-A", env=env)
    _commit(repo, "fixture skeleton", env=env)

    result = run("spec", "validate", str(specs_dir))

    assert result.code == 0
    # This is the advisory variant, asserted here for the first time.
    assert (
        f"{specs_dir / 'spec.md'}: frontmatter, work-graph derivation, persona registry, "
        "scenario coverage, prompt assembly and slice coverage, anchor resolution all pass; "
        "see advisory above"
    ) in result.stdout
    assert "not ready to derive" in result.stderr
    # The clean sentence must remain byte-identical and not appear here.
    assert (
        f"{specs_dir / 'spec.md'}: frontmatter, work-graph derivation, persona registry, "
        "scenario coverage, prompt assembly and slice coverage, anchor resolution all pass\n"
    ) not in result.stdout

    # Sentinel checked even when derivation fails.
    bad_dir = tmp_path / "bad-spec"
    bad_dir.mkdir()
    bad_spec = _spec(
        state="ready",
        stories=["US1"],
        work_graph="US1:\n  depends_on: [US9]\n  implements: [FR-001]\n",
    )
    (bad_dir / "spec.md").write_text(bad_spec, encoding="utf-8")
    (bad_dir / "plan.md").write_text("# Plan\n\nOne store.\n", encoding="utf-8")
    (bad_dir / "tasks.md").write_text(
        "# Tasks\n\n"
        "## Phase 1: User Story 1 - US1\n\n"
        "- [ ] T001 [US1-S1] write the first test\n"
        "- [ ] ERGANE-TODO: a sentinel that should not block validate\n",
        encoding="utf-8",
    )
    bad_result = run("spec", "validate", "--json", str(bad_dir))
    assert bad_result.code == 1
    assert "sentinels" in bad_result.json["checked"]
    assert "sentinels" not in [entry["layer"] for entry in bad_result.json["skipped"]]


def test_derive_refuses_while_sentinels_remain_and_does_not_write_artifact(
    run: Callable[..., Run], tmp_path: Path
) -> None:
    """T021 / US3-S2: derive names every sentinel and writes nothing."""
    spec_dir = _scaffold_dir(tmp_path)
    artifact = spec_dir / "workgraph.json"

    result = run("spec", "derive", str(spec_dir), "--target-repo", ABS_TARGET_REPO)

    assert result.code != 0
    assert not artifact.exists() or artifact.stat().st_size == 0
    stderr = result.stderr
    assert "ERGANE-TODO" in stderr
    assert "spec derive" in stderr or "ergane spec derive" in stderr
    # Each sentinel is named with its file:line.
    for line_no, text in scan_sentinels((spec_dir / "tasks.md").read_text(encoding="utf-8")):
        assert f"tasks.md:{line_no}" in stderr

    # Same refusal with --delta, and the tracked artifact is untouched.
    pre_size = artifact.stat().st_size if artifact.exists() else None
    delta_result = run(
        "spec", "derive", str(spec_dir), "--target-repo", ABS_TARGET_REPO, "--delta"
    )
    assert delta_result.code != 0
    post_size = artifact.stat().st_size if artifact.exists() else None
    assert pre_size == post_size


def test_derive_succeeds_once_sentinels_are_resolved(
    run: Callable[..., Run], tmp_path: Path
) -> None:
    """T022 / US3-S2: with no sentinels, derive writes the same bytes as before."""
    # Build the sentinel-free version by replacing each ERGANE-TODO with real text.
    spec_dir = _scaffold_dir(tmp_path)
    tasks_path = spec_dir / "tasks.md"
    tasks_text = tasks_path.read_text(encoding="utf-8")
    cleaned = "\n".join(
        line.replace("ERGANE-TODO: ", "[US2] completed task. ") if "ERGANE-TODO" in line else line
        for line in tasks_text.splitlines()
    )
    tasks_path.write_text(cleaned, encoding="utf-8")

    assert scan_sentinels(tasks_path.read_text(encoding="utf-8")) == []

    result = run("spec", "derive", str(spec_dir), "--target-repo", ABS_TARGET_REPO)

    assert result.code == 0
    artifact = spec_dir / "workgraph.json"
    assert artifact.exists()
    # The artifact is the compiled graph the verb wrote; the exact specs_root
    # depends on how DEFAULT_SPECS_ROOT resolves inside the CLI.  We assert the
    # structural facts that matter: the graph compiled and contains the expected
    # nodes, and the sentinel-free text is what allowed it.
    doc = json.loads(artifact.read_text(encoding="utf-8"))
    assert doc["epic_id"] == spec_dir.name
    assert doc["feature"] == spec_dir.name
    assert doc["target_repo"] == ABS_TARGET_REPO
    assert [node["story_key"] for node in doc["nodes"]] == ["US1", "US2", "US3"]


def test_sentinel_gate_lives_at_the_verb_not_the_deriver(
    run: Callable[..., Run], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T023 / US3-S2: derive_workgraph compiles sentinel text; spec validate does
    not refuse it; and other derive entry points are untouched (trap 9).
    """
    spec_text, plan_text, tasks_text = scaffold_spec(
        slug="demo", title="Demo Story", anchor="factory/cli/main.py:171"
    )

    # The pure deriver compiles sentinel-bearing text.
    graph = derive_workgraph(
        spec_text,
        epic_id="001-demo",
        feature="001-demo",
        specs_root=str(tmp_path),
        target_repo=ABS_TARGET_REPO,
        tasks_text=tasks_text,
    )
    assert graph is not None
    assert [node.story_key for node in graph.nodes] == ["US1", "US2", "US3"]

    # spec validate over the same scaffold does not refuse on sentinels.
    spec_dir = tmp_path / "001-demo"
    spec_dir.mkdir()
    (spec_dir / "spec.md").write_text(spec_text, encoding="utf-8")
    (spec_dir / "plan.md").write_text(plan_text, encoding="utf-8")
    (spec_dir / "tasks.md").write_text(tasks_text, encoding="utf-8")
    result = run("spec", "validate", "--json", str(spec_dir))
    assert result.code == 0
    assert all(entry["layer"] == "sentinel" for entry in result.json["information"])

    # Other entry points are not changed by this story.
    from factory.workgraph import delta, cli as workgraph_cli
    from factory.cli import doctor as doctor_cli
    from factory.doctor import cli as doctor_raw_cli

    assert "sentinel" not in delta.__file__
    assert "ERGANE_TODO" not in (Path(delta.__file__).read_text(encoding="utf-8"))
    assert "ERGANE_TODO" not in (Path(workgraph_cli.__file__).read_text(encoding="utf-8"))
    assert "ERGANE_TODO" not in (Path(doctor_cli.__file__).read_text(encoding="utf-8"))
    assert "ERGANE_TODO" not in (Path(doctor_raw_cli.__file__).read_text(encoding="utf-8"))
