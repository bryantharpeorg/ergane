"""US6: `ergane operator install` wires a repository's operator hooks.

Every test owns its state, registry, home and git configuration. The CLI runs
in-process; install and uninstall execute the worktree's real packaged scripts.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.metadata
import io
import json
import os
import shlex
import sqlite3
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from factory.cli import main as cli_main

REPO = Path(__file__).resolve().parents[1]
ROWS = REPO / "operator" / "rows.py"
MANIFEST = """\
version: 1
runtime: bwrap
gates:
  test: uv run pytest -q
landing_branch: {branch}
"""
PARTS = ("head", "rows", "summaries")
EVENTS = ("SessionStart", "UserPromptSubmit", "Stop", "SessionEnd")


def _hooks():
    from factory.cli import operator_hooks

    return operator_hooks


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env=os.environ.copy(),
    )
    return done.stdout.strip()


def _commit(repo: Path, message: str) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)


def _repository(root: Path, branch: str, *, rows: bool) -> Path:
    root.mkdir(parents=True)
    subprocess.run(
        ["git", "init", "-q", "-b", branch, str(root)],
        check=True,
        capture_output=True,
        text=True,
        env=os.environ.copy(),
    )
    (root / "ergane.yaml").write_text(MANIFEST.format(branch=branch), encoding="utf-8")
    (root / ".gitignore").write_text(".claude/settings.local.json\n", encoding="utf-8")
    _commit(root, "manifest")
    if rows:
        (root / "operator").mkdir()
        (root / "operator" / "rows.py").write_text(ROWS.read_text(encoding="utf-8"), encoding="utf-8")
        _commit(root, "operator")
        _git(root, "update-ref", f"refs/remotes/origin/{branch}", "HEAD")
    return root


def _executable(path: Path, *, mode: int = 0o755, status: int = 0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\nexit {status}\n", encoding="utf-8")
    path.chmod(mode)
    return path


def _invoke(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = int(cli_main.main(list(argv)))
        except SystemExit as stop:
            code = 0 if stop.code is None else int(stop.code)
    return code, out.getvalue(), err.getvalue()


def _install(path: Path) -> list[str]:
    return ["operator", "install", str(path), "--by", "X"]


def _tree(path: Path):
    """A no-follow snapshot of a path, including file modes and link targets."""
    if not os.path.lexists(path):
        return None
    if path.is_symlink():
        return ("link", os.readlink(path))
    if path.is_file():
        return ("file", path.stat().st_mode & 0o7777, path.read_bytes())
    if not path.is_dir():
        return ("other",)
    found = []
    for child in sorted(path.iterdir(), key=lambda item: item.name):
        found.append((child.name, _tree(child)))
    return ("dir", tuple(found))


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _digest(group) -> str:
    return hashlib.sha256(_canonical(group).encode("utf-8")).hexdigest()


def _command(exe: Path, checkout: Path | None, slug: str, script: str, part=None) -> str:
    mid = f" --checkout {shlex.quote(str(checkout))}" if checkout is not None else ""
    if script == "session-brief":
        return (
            f"{shlex.quote(str(exe))} operator run session-brief{mid} --repo {shlex.quote(slug)}"
            f" --part {shlex.quote(part)} || exit 1"
        )
    return f"{shlex.quote(str(exe))} operator run session-hook{mid} --repo {shlex.quote(slug)} || exit 1"


def _groups(exe: Path, checkout: Path | None, slug: str) -> list[tuple[str, str | None, dict]]:
    found = []
    for part in PARTS:
        command = _command(exe, checkout, slug, "session-brief", part)
        found.append(
            (
                "SessionStart",
                part,
                {
                    "matcher": "startup|resume|clear|compact|fork",
                    "hooks": [
                        {
                            "type": "command",
                            "command": command,
                            "timeout": 45,
                            "statusMessage": f"Building the {slug} operator brief ({part})",
                        }
                    ],
                },
            )
        )
    for event in EVENTS[1:]:
        found.append(
            (
                event,
                None,
                {
                    "hooks": [
                        {
                            "type": "command",
                            "command": _command(exe, checkout, slug, "session-hook"),
                            "timeout": 20,
                        }
                    ]
                },
            )
        )
    return found


class Box:
    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        self.tmp = tmp_path
        self.home = tmp_path / "home"
        self.ops = tmp_path / "ops"
        self.state = tmp_path / "state"
        self.e = _repository(tmp_path / "tools-checkout", "ergane-buildout", rows=True)
        self.p = _repository(tmp_path / "target", "main", rows=False)
        self.exe = _executable(tmp_path / "bin" / "ergane")
        self.hooks = _hooks()
        self.real_editable_source = self.hooks.editable_source
        monkeypatch.setattr(self.hooks, "running_executable", lambda: self.exe)
        monkeypatch.setattr(self.hooks, "editable_source", lambda: None)
        self.write_registry({"plate-solver": self.p})

    def write_registry(self, entries: dict[str, Path]) -> None:
        path = self.state / "ergane" / "repos.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        document = {
            "version": 1,
            "repos": {
                slug: {"path": str(root), "manifest": str(root / "ergane.yaml")}
                for slug, root in entries.items()
            },
        }
        path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def settings_path(self, root: Path | None = None) -> Path:
        return (root or self.p) / ".claude" / "settings.local.json"

    def make_settings(self, document=None, *, mode: int = 0o640, root: Path | None = None) -> Path:
        path = self.settings_path(root)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document if document is not None else {}, indent=2) + "\n", encoding="utf-8")
        path.chmod(mode)
        return path

    def manifest_path(self) -> Path:
        return self.state / "ergane" / "operator" / "hooks.json"

    def manifest(self):
        return json.loads(self.manifest_path().read_text(encoding="utf-8"))

    def record(self, root: Path | None = None):
        return self.manifest()["repos"][str(root or self.p)]

    @property
    def db(self) -> Path:
        return self.ops / "operator" / "operator.db"

    @property
    def log(self) -> Path:
        return self.ops / "away-log.md"

    def query(self, statement: str, params=()):
        with sqlite3.connect(self.db) as conn:
            return conn.execute(statement, params).fetchall()

    def db_dump(self):
        if not self.db.exists():
            return None
        with sqlite3.connect(self.db) as conn:
            return tuple(conn.iterdump())

    def snapshot(self):
        return tuple(
            _tree(path)
            for path in (
                self.state,
                self.ops,
                self.p / ".claude",
                self.p / ".codex",
                self.p / ".agents",
                self.e / ".claude",
                self.e / ".codex",
                self.e / ".agents",
                self.home / ".claude",
                self.home / ".codex",
                self.home / ".agents",
            )
        )

    def install(self, root: Path | None = None) -> tuple[int, str, str]:
        return _invoke(_install(root or self.p))

    def install_ok(self, root: Path | None = None) -> tuple[str, str]:
        code, out, err = self.install(root)
        assert code == 0, err
        return out, err

    def refusal(
        self,
        root: Path | None = None,
        *causes: str,
        cause: str | None = None,
    ) -> tuple[str, str]:
        if cause is not None:
            causes = (cause,)
        target = root or self.p
        extras = tuple(_tree(target / name) for name in (".claude", ".codex", ".agents"))
        before = (self.snapshot(), extras)
        code, out, err = self.install(root)
        assert code == 1, (code, out, err)
        for cause in causes:
            assert cause in err, (cause, err)
        after = (
            self.snapshot(),
            tuple(_tree(target / name) for name in (".claude", ".codex", ".agents")),
        )
        assert after == before, "a refusal changed settings, the manifest or a row"
        return out, err

    def ergane_row(self, root: Path) -> None:
        self.write_registry({"ergane": root, "plate-solver": self.p})
        self.install_ok(root)


@pytest.fixture(autouse=True)
def isolated_host(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, folder in (
        ("HOME", "home"),
        ("ERGANE_OPS_DIR", "ops"),
        ("ERGANE_STATE_HOME", "state"),
        ("XDG_STATE_HOME", "xdg-state"),
        ("XDG_RUNTIME_DIR", "runtime"),
        ("XDG_CONFIG_HOME", "xdg-config"),
    ):
        path = tmp_path / folder
        path.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(name, str(path))
    empty = tmp_path / "empty-gitconfig"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", str(empty))
    for name, value in (
        ("GIT_AUTHOR_NAME", "Fixture"),
        ("GIT_AUTHOR_EMAIL", "fixture@example.invalid"),
        ("GIT_COMMITTER_NAME", "Fixture"),
        ("GIT_COMMITTER_EMAIL", "fixture@example.invalid"),
    ):
        monkeypatch.setenv(name, value)
    for name in (
        "ERGANE_TURN_DIR",
        "ERGANE_OPERATOR_REPO",
        "ERGANE_OPERATOR_EXE",
        "FACTORY_STATE_HOME",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Box:
    return Box(tmp_path, monkeypatch)


def test_install_wires_the_repository_and_declares_no_checkout(box: Box) -> None:
    """US6-S1, the control: installed rows, six commands and a digest manifest."""
    box.ergane_row(box.e)
    assert box.query("SELECT slug, checkout, landing_branch, state FROM operator_repos") == [
        ("ergane", str(box.e), "ergane-buildout", "active")
    ]
    boxed = {"permissions": {"allow": ["Bash(echo keep)"]}, "hooks": {"SessionStart": [{"matcher": "keep", "hooks": [{"type": "command", "command": "echo keep"}]}]}}
    settings = box.make_settings(boxed)
    out, _ = box.install_ok()
    assert "unavailable" not in out

    document = json.loads(settings.read_text(encoding="utf-8"))
    assert document["permissions"] == boxed["permissions"]
    assert document["hooks"]["SessionStart"][0] == boxed["hooks"]["SessionStart"][0]
    assert settings.stat().st_mode & 0o7777 == 0o640

    expected = _groups(box.exe, box.e, "plate-solver")
    assert document["hooks"]["SessionStart"][1:] == [group for _, _, group in expected[:3]]
    for event, part, group in expected[3:]:
        assert document["hooks"][event] == [group]
    assert box.query("SELECT slug, checkout, landing_branch, state FROM operator_repos ORDER BY slug") == [
        ("ergane", str(box.e), "ergane-buildout", "active"),
        ("plate-solver", str(box.p), "main", "active"),
    ]

    manifest = box.manifest()
    record = manifest["repos"][str(box.p)]
    assert manifest["repos"][str(box.e)]["slug"] == "ergane"
    assert record["slug"] == "plate-solver"
    assert record["settings"] == str(settings)
    assert record["created_file"] is False
    assert record["executable"] == str(box.exe)
    assert record["ergane_checkout"] == str(box.e)
    assert record["landing_branch"] == "main"
    assert [(entry["event"], entry["part"]) for entry in record["entries"]] == [
        (event, part) for event, part, _ in expected
    ]
    for entry, (_, _, group) in zip(record["entries"], expected, strict=True):
        assert entry["group"] == group
        assert entry["digest"] == _digest(group)

    stub = _executable(box.tmp / "stub" / "ergane", status=2)
    for _, _, group in expected:
        command = group["hooks"][0]["command"]
        command = command.replace(shlex.quote(str(box.exe)), shlex.quote(str(stub)), 1)
        done = subprocess.run(["sh", "-c", command], capture_output=True, text=True)
        assert done.returncode == 1


def test_no_ergane_repository_means_no_checkout_and_unavailable_sections(box: Box) -> None:
    out, _ = box.install_ok()
    assert out.strip() == (
        "no Ergane checkout is installed on this host; plate-solver's brief will "
        "show its floor, findings and specs as unavailable"
    )
    record = box.record()
    assert record["ergane_checkout"] is None
    assert box.settings_path().stat().st_mode & 0o7777 == 0o600
    for entry in record["entries"]:
        assert " --checkout " not in entry["group"]["hooks"][0]["command"]
    assert box.query("SELECT slug, checkout, landing_branch FROM operator_repos") == [
        ("plate-solver", str(box.p), "main")
    ]


def test_an_unregistered_ergane_checkout_installs_as_its_carrier(box: Box) -> None:
    """US6-S3: no registry entry, but origin/ergane-buildout carries rows.py."""
    box.install_ok(box.e)
    assert box.query("SELECT slug, checkout, landing_branch, state FROM operator_repos") == [
        ("ergane", str(box.e), "ergane-buildout", "active")
    ]
    record = box.record(box.e)
    assert record["slug"] == "ergane"
    assert record["ergane_checkout"] == str(box.e)
    assert record["landing_branch"] == "ergane-buildout"
    for entry in record["entries"]:
        assert f"--checkout {shlex.quote(str(box.e))}" in entry["group"]["hooks"][0]["command"]


def test_a_registered_ergane_uses_its_own_root_as_checkout(box: Box) -> None:
    box.ergane_row(box.e)
    for entry in box.record(box.e)["entries"]:
        assert f"--checkout {shlex.quote(str(box.e))}" in entry["group"]["hooks"][0]["command"]


def test_second_install_changes_nothing_and_another_executable_replaces_current(box: Box) -> None:
    box.ergane_row(box.e)
    settings = box.make_settings({"permissions": {"allow": ["Bash(echo keep)"]}})
    box.install_ok()
    paths = (settings, box.manifest_path(), box.db, box.log)
    before = tuple((path.read_bytes(), path.stat().st_mode) for path in paths)
    dump = box.db_dump()
    box.install_ok()
    assert tuple((path.read_bytes(), path.stat().st_mode) for path in paths) == before
    assert box.db_dump() == dump

    other = _executable(box.tmp / "other" / "ergane")
    box.hooks.running_executable = lambda: other
    try:
        box.install_ok()
    finally:
        box.hooks.running_executable = lambda: box.exe
    changed = json.loads(settings.read_text(encoding="utf-8"))
    assert changed["permissions"] == {"allow": ["Bash(echo keep)"]}
    assert settings.stat().st_mode & 0o7777 == 0o640
    for entry in box.record()["entries"]:
        assert shlex.quote(str(other)) in entry["group"]["hooks"][0]["command"]
    assert all(
        shlex.quote(str(other)) in group["hooks"][0]["command"]
        for event in EVENTS
        for group in changed["hooks"][event]
    )


def test_entry_states_and_reinstall_keep_a_hand_edited_group(box: Box) -> None:
    box.ergane_row(box.e)
    box.make_settings()
    box.install_ok()
    record = box.record()
    settings = json.loads(box.settings_path().read_text(encoding="utf-8"))
    edited = copy.deepcopy(settings)
    head = edited["hooks"]["SessionStart"].pop(0)
    assert head["hooks"][0]["command"].endswith("--part head || exit 1")
    stop = edited["hooks"]["Stop"][0]
    stop["hooks"][0]["command"] += " # hand-edited"
    states = {
        (entry["event"], entry["part"]): entry["state"]
        for entry in box.hooks.entry_states(record, edited)
    }
    assert states[("SessionStart", "head")] == "missing"
    assert states[("SessionStart", "rows")] == "current"
    assert states[("Stop", None)] == "changed"
    assert states[("UserPromptSubmit", None)] == "current"

    box.settings_path().write_text(json.dumps(edited), encoding="utf-8")
    other = _executable(box.tmp / "other" / "ergane")
    box.hooks.running_executable = lambda: other
    box.install_ok()
    after = json.loads(box.settings_path().read_text(encoding="utf-8"))
    assert after["hooks"]["Stop"] == edited["hooks"]["Stop"]
    assert box.exe != other
    assert shlex.quote(str(box.exe)) in after["hooks"]["Stop"][0]["hooks"][0]["command"]
    for event in ("UserPromptSubmit", "SessionEnd"):
        assert shlex.quote(str(other)) in after["hooks"][event][0]["hooks"][0]["command"]
    assert len(after["hooks"]["SessionStart"]) == 3
    for group in after["hooks"]["SessionStart"]:
        assert shlex.quote(str(other)) in group["hooks"][0]["command"]
    assert any(
        group["hooks"][0]["command"].endswith("--part head || exit 1")
        for group in after["hooks"]["SessionStart"]
    )


def test_install_touches_no_codex_agents_or_home_claude_file(box: Box) -> None:
    for root in (box.p, box.e, box.home):
        for folder in (".codex", ".agents"):
            target = root / folder
            target.mkdir(parents=True, exist_ok=True)
            (target / "keep.txt").write_text(f"keep {root} {folder}", encoding="utf-8")
    home_claude = box.home / ".claude"
    home_claude.mkdir()
    (home_claude / "settings.json").write_text('{"keep": true}\n', encoding="utf-8")
    watched = (box.p / ".codex", box.p / ".agents", box.e / ".codex", box.e / ".agents", home_claude)
    before = tuple(_tree(path) for path in watched)
    box.install_ok()
    assert tuple(_tree(path) for path in watched) == before


# --- US6-S2: every refusal names its cause and changes nothing -----------------


def test_refuses_a_repository_with_no_manifest(box: Box) -> None:
    (box.p / "ergane.yaml").unlink()
    box.refusal(cause="join it with ergane init first")


def test_refuses_an_unregistered_repository_without_the_operator(box: Box) -> None:
    root = _repository(box.tmp / "unregistered", "main", rows=False)
    box.write_registry({"plate-solver": box.p})
    box.refusal(root, "register it with ergane init first")


def test_refuses_a_registered_ergane_without_the_operator(box: Box) -> None:
    root = _repository(box.tmp / "not-operator", "main", rows=False)
    box.write_registry({"ergane": root, "plate-solver": box.p})
    box.refusal(root, "ergane is the slug of the repository that carries the operator")


def test_refuses_a_second_ergane_checkout_while_the_manifest_names_one(box: Box) -> None:
    box.ergane_row(box.e)
    other = _repository(box.tmp / "tools-checkout-two", "ergane-buildout", rows=True)
    box.refusal(
        other,
        f"ergane is already installed at {box.e}",
        "uninstall it there first",
    )


@pytest.mark.parametrize("kind", ["relative", "wrong-name", "not-executable"])
def test_refuses_an_executable_that_is_not_an_absolute_ergane_file(box: Box, kind: str) -> None:
    box.ergane_row(box.e)
    if kind == "relative":
        box.hooks.running_executable = lambda: Path("bin/ergane")
    elif kind == "wrong-name":
        wrong = _executable(box.tmp / "bin" / "not-ergane")
        box.hooks.running_executable = lambda: wrong
    else:
        dull = _executable(box.tmp / "dull" / "ergane", mode=0o644)
        box.hooks.running_executable = lambda: dull
    box.refusal(cause="run install with the ergane executable the hooks should run")


def test_refuses_a_package_with_no_operator_scripts(box: Box, monkeypatch) -> None:
    empty = box.tmp / "empty-scripts"
    empty.mkdir()
    monkeypatch.setattr(box.hooks, "operator_scripts_root", lambda: empty)
    box.refusal(cause="this ergane carries no operator scripts at")


def test_refuses_settings_git_does_not_ignore(box: Box) -> None:
    (box.p / ".gitignore").write_text("# no local Claude settings ignored here\n", encoding="utf-8")
    box.make_settings({"hooks": {}})
    box.refusal(cause="is not ignored by git")


def test_refuses_a_symlinked_settings_file(box: Box) -> None:
    victim = box.tmp / "victim.json"
    victim.write_text('{"keep": true}\n', encoding="utf-8")
    path = box.settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(victim)
    box.refusal(cause="is a symlink")
    assert victim.read_text(encoding="utf-8") == '{"keep": true}\n'


@pytest.mark.parametrize("payload", ["[]", '"a string"', "not json"])
def test_refuses_a_settings_file_that_is_not_a_json_object(box: Box, payload: str) -> None:
    path = box.settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8")
    box.refusal(cause="is not a JSON object")


@pytest.mark.parametrize(
    ("event", "command"),
    [
        ("SessionStart", "python3 -I /elsewhere/operator/session-brief.py --checkout /x"),
        ("Stop", "python3 -I /elsewhere/operator/session-hook.py --checkout /x"),
        ("UserPromptSubmit", "ergane operator run session-brief --repo other"),
        ("SessionEnd", "/opt/ergane operator run session-hook --repo other"),
        ("PostToolUse", "python3 -I /elsewhere/operator/session-hook.py --checkout /x"),
    ],
)
def test_refuses_an_unowned_entry_that_runs_an_operator_script(
    box: Box, event: str, command: str
) -> None:
    box.ergane_row(box.e)
    box.make_settings({"hooks": {event: [{"hooks": [{"type": "command", "command": command}]}]}})
    box.refusal(cause="does not own")


def test_a_rows_refusal_writes_no_settings_manifest_or_row(box: Box) -> None:
    box.ergane_row(box.e)
    code, out, err = _invoke(
        [
            "operator",
            "run",
            "rows",
            "repo",
            "--id",
            "other",
            "--checkout",
            str(box.p),
            "--landing-branch",
            "main",
            "--by",
            "X",
        ]
    )
    assert code == 0, err
    box.refusal(cause="belongs to active repository other")


# --- US6-S7 / FR-032: only the deployed editable ergane can install -----------


class _Distribution:
    def __init__(self, direct_url):
        self.direct_url = direct_url

    def read_text(self, name):
        assert name == "direct_url.json"
        return self.direct_url


def _use_distribution(monkeypatch, direct_url) -> None:
    monkeypatch.setattr(
        importlib.metadata,
        "distribution",
        lambda name: _Distribution(direct_url),
    )


def _payload(tree: Path) -> str:
    return json.dumps({"url": tree.as_uri(), "dir_info": {"editable": True}})


def _build(box: Box, build_id: str) -> tuple[object, Path, Path, Path]:
    layout = box.hooks.resolve_layout()
    build = layout.deployments_dir / build_id
    tree = build / "tree"
    executable = _executable(tree / ".venv" / "bin" / "ergane")
    return layout, build, tree, executable


def _point(layout, build: Path) -> None:
    layout.current_link.parent.mkdir(parents=True, exist_ok=True)
    if os.path.lexists(layout.current_link):
        layout.current_link.unlink()
    layout.current_link.symlink_to(build.name, target_is_directory=True)


def _real_editable(box: Box, monkeypatch) -> None:
    monkeypatch.setattr(box.hooks, "editable_source", box.real_editable_source)


def test_real_editable_source_reads_direct_url_without_refusing_non_editable(
    box: Box, monkeypatch
) -> None:
    _real_editable(box, monkeypatch)
    tree = box.tmp / "direct" / "tree"
    tree.mkdir(parents=True)
    for direct_url in (None, '{"url": "file:///x", "dir_info": {}}'):
        _use_distribution(monkeypatch, direct_url)
        assert box.hooks.editable_source() is None
    _use_distribution(monkeypatch, _payload(tree))
    assert box.hooks.editable_source() == tree


def test_editable_install_runs_and_records_through_the_current_link(
    box: Box, monkeypatch
) -> None:
    layout, build, tree, _ = _build(box, "build-a")
    _point(layout, build)
    _real_editable(box, monkeypatch)
    _use_distribution(monkeypatch, _payload(tree))
    monkeypatch.setattr(box.hooks, "running_executable", lambda: layout.current_ergane)
    box.install_ok()
    assert box.record()["executable"] == str(layout.current_ergane)
    assert layout.current_link.is_symlink()
    assert layout.current_ergane.is_file()


def test_an_operator_checkout_editable_ergane_is_refused(box: Box, monkeypatch) -> None:
    layout, build, _, _ = _build(box, "build-a")
    _point(layout, build)
    source = box.tmp / "code" / "ergane"
    executable = _executable(source / ".venv" / "bin" / "ergane")
    _real_editable(box, monkeypatch)
    _use_distribution(monkeypatch, _payload(source))
    monkeypatch.setattr(box.hooks, "running_executable", lambda: executable)
    box.refusal(
        box.p,
        "this ergane is an editable install of",
        str(layout.current_ergane),
    )


def test_a_builds_own_path_is_refused_even_when_it_is_the_linked_build(
    box: Box, monkeypatch
) -> None:
    layout, build, tree, executable = _build(box, "build-a")
    _point(layout, build)
    _real_editable(box, monkeypatch)
    _use_distribution(monkeypatch, _payload(tree))
    monkeypatch.setattr(box.hooks, "running_executable", lambda: executable)
    box.refusal(cause=str(layout.current_ergane))


def test_editable_ergane_with_no_current_link_is_refused(box: Box, monkeypatch) -> None:
    layout, _, tree, executable = _build(box, "build-a")
    _real_editable(box, monkeypatch)
    _use_distribution(monkeypatch, _payload(tree))
    monkeypatch.setattr(box.hooks, "running_executable", lambda: executable)
    box.refusal(cause=str(layout.current_ergane))


def test_a_current_link_to_another_build_is_refused(box: Box, monkeypatch) -> None:
    layout, first, tree, _ = _build(box, "build-a")
    second = layout.deployments_dir / "build-b"
    _executable(second / "tree" / ".venv" / "bin" / "ergane")
    _point(layout, second)
    _real_editable(box, monkeypatch)
    _use_distribution(monkeypatch, _payload(tree))
    monkeypatch.setattr(box.hooks, "running_executable", lambda: layout.current_ergane)
    assert first != second
    box.refusal(cause=str(layout.current_ergane))


@pytest.mark.parametrize(
    "direct_url",
    [None, '{"url": "file:///somewhere/else", "dir_info": {}}'],
)
def test_a_non_editable_ergane_installs_from_any_absolute_path(
    box: Box, monkeypatch, direct_url
) -> None:
    executable = _executable(box.tmp / "portable" / "bin" / "ergane")
    _real_editable(box, monkeypatch)
    _use_distribution(monkeypatch, direct_url)
    monkeypatch.setattr(box.hooks, "running_executable", lambda: executable)
    box.install_ok()
    assert box.record()["executable"] == str(executable)


@pytest.mark.parametrize("direct_url", ["[]", "null", "not json"])
def test_a_direct_url_that_is_not_a_json_object_refuses(box: Box, monkeypatch, direct_url) -> None:
    _real_editable(box, monkeypatch)
    _use_distribution(monkeypatch, direct_url)
    if direct_url == "not json":
        box.refusal(cause="cannot tell how this ergane is installed")
    else:
        box.refusal(cause="direct_url.json is not a JSON object")


def test_a_running_cli_with_no_ergane_cli_distribution_refuses(box: Box, monkeypatch) -> None:
    _real_editable(box, monkeypatch)

    def missing(name):
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "distribution", missing)
    box.refusal(cause="no ergane-cli distribution")


# --- US6-S6 / FR-022: the docs carry the plan's sentences ---------------------


REPOSITORIES_SENTENCES = (
    "Each repository Ergane builds can have the same operator: its rows in the one "
    "operator.db, its own bounds, its own brief and session hooks, and the wake's "
    "events and bounded turns.",
    "`ergane operator install` records a repository and writes hooks that run the "
    "installed CLI's packaged scripts into the repository's untracked "
    "`.claude/settings.local.json`; `docs/cli/operator.md` says how they are removed.",
    "Each repository's bounds are its own `operator/bounds.yaml`, as landed on its "
    "landing branch: Bryan owns each one, a path in it is `${HOME}` or "
    "`${ERGANE_OPS_DIR}`, both of which reach turns, and the factory refuses any "
    "node diff that changes it.",
    "The hooks run the session scripts packaged with the ergane executable install "
    "recorded, which `ergane operator status` names: install accepts an editable "
    "ergane only as `deployments/current/tree/.venv/bin/ergane`, the deployed "
    "worker's, so a change reaches the hooks with each `ergane worker deploy`, or, "
    "for a non-editable ergane, when it is reinstalled.",
    "Running the install, and moving a repository's operator from a seat to rows, "
    "are Operator steps on Bryan's word.",
)
REAL_TURN_SENTENCE = (
    "That check proves that a turn's allowed commands get through, not only that "
    "its denied ones are blocked."
)
# Since 289 US4 another repository's deadline turn presses and answers as its own landed bounds allow.
DEADLINE_SENTENCE = (
    "An escalation or near-expiry question of another repository Ergane builds "
    "starts a deadline turn on the same terms while the deadline lane is on, and "
    "that turn presses or answers only as its own repository's landed bounds "
    "allow, recording an ask and deferring its event otherwise."
)
DESIGN_NOTE = (
    "Spec 286 extends this design to every repository Ergane builds; where this "
    "page scopes it to Ergane, or says other repositories' events are skipped, it "
    "describes the design before 286."
)


def test_docs_document_install_its_entries_refusals_manifest_and_bounds() -> None:
    page = (REPO / "docs" / "cli" / "operator.md").read_text(encoding="utf-8")
    flat = " ".join(page.split())
    for phrase in (
        "`ergane operator install <path> --by NAME`",
        "SessionStart",
        "UserPromptSubmit",
        "SessionEnd",
        "Stop",
        "head",
        "rows",
        "summaries",
        "` || exit 1`",
        "$ERGANE_STATE_HOME/ergane/operator/hooks.json",
        "canonical-JSON digest",
        "Every check runs before any write",
        "no Claude Code session open",
        "deployments/current/tree/.venv/bin/ergane",
        "Each repository's bounds are its own `operator/bounds.yaml`",
    ):
        assert phrase in flat


def test_readme_repositories_section_and_turns_sentences_follow_the_plan() -> None:
    readme = (REPO / "operator" / "README.md").read_text(encoding="utf-8")
    assert readme.index("## Session hooks") < readme.index("## Repositories") < readme.index("## Limits")
    section = " ".join(
        readme.split("## Repositories\n", 1)[1].split("\n## ", 1)[0].split()
    )
    for sentence in REPOSITORIES_SENTENCES:
        assert " ".join(sentence.split()) in section

    turns = " ".join(readme.split("## Turns\n", 1)[1].split("\n## ", 1)[0].split())
    release = "the real-turn release check of the template's denials and brief hook."
    # Since 289 the hard-limit sentence also states each repository's two deadline slots.
    deadline = (
        "Deadline turns have a 10-minute hard limit, never wait on the usage ceiling or an ordinary limit, "
        "and run at most 2 at a time for each repository; another waits until one of them ends."
    )
    assert f"{release} {REAL_TURN_SENTENCE}" in turns
    assert f"{deadline} {DEADLINE_SENTENCE}" in turns


def test_stateless_design_note_marks_the_ergane_only_scope_as_superseded() -> None:
    page = (REPO / "operator" / "STATELESS-DESIGN.md").read_text(encoding="utf-8")
    assert page.startswith("# A stateless operator\n\n")
    assert DESIGN_NOTE in page