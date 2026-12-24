"""The implementer's output preflight is the production check, not a replica."""

from __future__ import annotations

import json
import subprocess
from dataclasses import asdict
from pathlib import Path

from factory.cli.main import main
from factory.config import WriteScope
from factory.verify.diffcheck import check_output


def git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def repo_at_base(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.name", "Output Preflight Test")
    git(repo, "config", "user.email", "output-preflight@example.invalid")
    (repo / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
    git(repo, "add", "module.py")
    git(repo, "commit", "-m", "base")
    return repo, git(repo, "rev-parse", "HEAD")


def test_cli_returns_the_production_measurement(
    tmp_path: Path, capsys
) -> None:
    repo, base = repo_at_base(tmp_path)
    (repo / "module.py").write_text("VALUE = 2\n", encoding="utf-8")
    (repo / "test_module.py").write_text("def test_value():\n    assert True\n", encoding="utf-8")
    expected = check_output(
        repo,
        WriteScope.WORKTREE,
        base_ref=base,
        diff_size_limit=100_000,
    )

    code = main(
        [
            "check",
            "output",
            str(repo),
            "--base-ref",
            base,
            "--write-scope",
            "worktree",
            "--diff-size-limit",
            "100000",
            "--json",
        ]
    )

    document = json.loads(capsys.readouterr().out)
    assert code == 0
    assert document["base_ref"] == base
    assert document["diff_size_limit"] == 100_000
    assert document["result"] == asdict(expected)


def test_cli_names_an_oversize_refusal(tmp_path: Path, capsys) -> None:
    repo, base = repo_at_base(tmp_path)
    (repo / "module.py").write_text("VALUE = 2\n", encoding="utf-8")

    code = main(
        [
            "check",
            "output",
            str(repo),
            "--base-ref",
            base,
            "--write-scope",
            "worktree",
            "--diff-size-limit",
            "1",
        ]
    )

    shown = capsys.readouterr().out
    assert code == 1
    assert "output: FAIL" in shown
    assert "size_refusal:" in shown
    assert f"measured_from_base: {base}" in shown.splitlines()
    assert "limit_bytes: 1" in shown
    assert "module.py" in shown


def test_cli_names_hygiene_refusals(tmp_path: Path, capsys) -> None:
    repo, base = repo_at_base(tmp_path)
    generated = repo / ".ergane" / "homes" / "attempt.log"
    generated.parent.mkdir(parents=True)
    generated.write_text("not product output\n", encoding="utf-8")

    code = main(
        [
            "check",
            "output",
            str(repo),
            "--base-ref",
            base,
            "--write-scope",
            "worktree",
            "--diff-size-limit",
            "100000",
        ]
    )

    shown = capsys.readouterr().out
    assert code == 1
    assert "hygiene_refusals:" in shown
    assert ".ergane/homes/attempt.log" in shown
    assert "runtime root: .ergane/" in shown
