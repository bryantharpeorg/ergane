"""The workflow `ergane init --wire` writes installs what its gates run with.

Each of its jobs becomes a check the merge queue requires. A job that runs
`uv run pytest -q` on a runner without `uv` can never go green, so the queue
would hold every landing for a reason that has nothing to do with the code.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from factory.mergequeue import wiring


def job_steps(command: str, repo_root: Path, *, gate: str = "test") -> list[str]:
    """What the one job for `command` does, a word per step: the action or the command."""
    text = wiring.render_gates_workflow({gate: command}, repo_root)
    (job,) = yaml.safe_load(text)["jobs"].values()
    assert job["name"] == gate
    return [step.get("run") or step["uses"].split("@")[0] for step in job["steps"]]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository with a locked npm project in `web/` and an unlocked one in `docs/`."""
    for name in ("web/package.json", "web/package-lock.json", "docs/package.json"):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("{}", encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize(
    "command",
    ["uv run pytest -q", "uvx ruff check .", 'PYTHONPATH="a b" X=1 uv run pytest'],
)
def test_a_uv_gate_gets_uv_and_no_separate_sync(command: str, repo: Path) -> None:
    """`uv run` installs the project with the gate's own flags. A `uv sync` before
    it would fail in a repository that has no `pyproject.toml`."""
    assert job_steps(command, repo) == [
        "actions/checkout", "astral-sh/setup-uv", command,
    ]


@pytest.mark.parametrize(
    ("command", "install"),
    [
        ("npm --prefix web run lint", ["npm ci --prefix web"]),
        ("npm run lint --prefix=web", ["npm ci --prefix web"]),
        ("npx --prefix web eslint playwright", ["npm ci --prefix web"]),
        # npm's short form of the same option.
        ("npm -C web test", ["npm ci --prefix web"]),
        ("npm run -C web lint", ["npm ci --prefix web"]),
        ("npx -C web eslint .", ["npm ci --prefix web"]),
        # `npm ci` refuses a project that has no lockfile.
        ("npm --prefix docs run build", ["npm install --prefix docs"]),
        # No project at the root, so nothing to install there.
        ("npx prettier --check .", []),
        ("npm run lint && npm --prefix web test", []),
        # These are the script's arguments, not npm's.
        ("npm test -- --prefix web", []),
        ("npx eslint -C web", []),
        ("node check.js --prefix web", []),
    ],
)
def test_an_npm_gate_gets_node_and_the_projects_packages(
    command: str, install: list[str], repo: Path
) -> None:
    assert job_steps(command, repo) == [
        "actions/checkout", "actions/setup-node", *install, command,
    ]


def test_an_npm_workspace_is_installed_from_the_root_that_locks_it(repo: Path) -> None:
    """`npm install --prefix web/ui` would ask the registry for the packages beside it."""
    for name in ("web/ui/package.json", "package.json"):
        path = repo / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("{}", encoding="utf-8")
    lock = repo / "package-lock.json"
    lock.write_text('{"packages": {"": {}, "web/ui": {}}}', encoding="utf-8")

    def install(command: str) -> str:
        return job_steps(command, repo)[2]

    assert install("npm --prefix ./web/ui test") == "npm ci"
    # A project of its own beside the workspace is installed where it is.
    assert install("npm --prefix docs test") == "npm install --prefix docs"

    lock.write_text("not a lockfile", encoding="utf-8")
    assert install("npm --prefix web/ui test") == "npm install --prefix web/ui"


@pytest.mark.parametrize(
    ("command", "install"),
    [
        ("npx playwright test", "npx playwright install --with-deps"),
        (
            "npx --yes --prefix web playwright@1.50 test",
            "npx --yes --prefix web playwright@1.50 install --with-deps",
        ),
        ("npx -C web playwright test", "npx -C web playwright install --with-deps"),
        # The form the agent prompt tells a builder to write. An install without
        # the variable puts the browsers where this gate does not look.
        (
            'PLAYWRIGHT_BROWSERS_PATH="$PWD/.cache/ms-playwright" npx playwright test',
            'PLAYWRIGHT_BROWSERS_PATH="$PWD/.cache/ms-playwright" '
            "npx playwright install --with-deps",
        ),
    ],
)
def test_a_playwright_gate_gets_its_browsers_where_it_looks_for_them(
    command: str, install: str, repo: Path
) -> None:
    steps = job_steps(command, repo)
    assert steps[:2] == ["actions/checkout", "actions/setup-node"]
    assert steps[-2:] == [install, command]

    # The one install that works on a runner and not in a build is explained.
    assert "tmpfs" in wiring.render_gates_workflow({"test": command}, repo)


@pytest.mark.parametrize(
    "command",
    [
        "make check",
        'pytest -k "uv run"',
        "./scripts/npm test",
        "unbalanced 'quote",
        "X=1",
        "true && uv run pytest",
    ],
)
def test_any_other_gate_gets_nothing_and_the_file_says_so(
    command: str, repo: Path
) -> None:
    """Nothing is guessed, and the job that may need a hand is named."""
    assert job_steps(command, repo, gate="smoke") == ["actions/checkout", command]
    text = wiring.render_gates_workflow({"smoke": command}, repo)
    assert 'No setup was derived for "smoke"' in text


@pytest.mark.parametrize("lockfile", ["pnpm-lock.yaml", "yarn.lock", "bun.lock", "bun.lockb"])
@pytest.mark.parametrize(
    ("lockfile_in", "command"),
    [("docs", "npm --prefix docs test"), (".", "npm --prefix docs test"), (".", "node check.js")],
)
def test_npm_does_not_install_what_another_package_manager_locked(
    lockfile: str, lockfile_in: str, command: str, repo: Path
) -> None:
    """`npm install` fails on a `workspace:*` version, and takes down a gate that
    passes without it."""
    (repo / "package.json").write_text("{}", encoding="utf-8")
    (repo / lockfile_in / lockfile).write_text("", encoding="utf-8")

    assert job_steps(command, repo) == ["actions/checkout", "actions/setup-node", command]
    text = wiring.render_gates_workflow({"test": command}, repo)
    assert "No package install was derived" in text

    step = wiring.scaffold_gates_workflow(repo, {"test": command, "lint": "npx -C web eslint ."})
    # The project npm did lock is still installed, so only one gate is named.
    assert "no package install was derived for test:" in step.detail


def test_only_the_gates_without_setup_are_named(repo: Path) -> None:
    gates = {"test": "uv run pytest -q", "lint": "make lint"}

    text = wiring.render_gates_workflow(gates, repo)
    assert text.count("No setup was derived") == 1
    assert "TODO" not in text

    # And the report says it too: the operator reads that first.
    step = wiring.scaffold_gates_workflow(repo, gates)
    assert step.status == wiring.APPLIED
    assert "no toolchain setup was derived for lint" in step.detail

    # Written from the same facts, so an immediate re-run has nothing to do.
    again = wiring.scaffold_gates_workflow(repo, gates)
    assert again.status == wiring.ALREADY_SATISFIED
