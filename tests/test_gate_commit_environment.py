"""`scripts/gate-commit` does not hand the caller's live environment to the gate.

An operator shell that has eval'd `scripts/ergane-env.sh` holds what the live
tiers look for. The gate used to inherit it, so gating a commit from that shell
quietly ran the live tests against the production namespace. These tests run the
real script on a tiny repository whose gate writes down the environment it got.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from factory.verify.gates import SCRUBBED_ENV_ALLOWLIST

GATE_COMMIT = Path(__file__).resolve().parents[1] / "scripts" / "gate-commit"

#: What an operator shell holds, with values no real one has.
LIVE = {
    "LITELLM_PROXY_URL": "http://live-value-1.invalid",
    "LITELLM_MASTER_KEY": "live-value-2",
    "TEMPORAL_ADDRESS": "live-value-3.invalid:7233",
    "TEMPORAL_NAMESPACE": "live-value-4",
    "TELEGRAM_BOT_TOKEN": "live-value-5",
    "TELEGRAM_CHAT_ID": "live-value-6",
    "FACTORY_SAMPLE_REPO": "live-value-7",
    "CLAUDE_CODE_OAUTH_TOKEN": "live-value-8",
    "ERGANE_LIVE_CAPACITY_NAMESPACE": "live-value-9",
    "ERGANE_ONRAMP_ORG": "live-value-10",
}
UV = ("UV_CACHE_DIR", "UV_PYTHON", "UV_PYTHON_INSTALL_DIR")
#: What bash itself adds to any command it runs.
BASH_ADDS = {"PWD", "OLDPWD", "SHLVL", "_"}


class Gated:
    """One run of the script, and the environment its gate wrote down."""

    def __init__(self, tmp_path: Path, **variables: str) -> None:
        repo, seen = tmp_path / "repo", tmp_path / "seen"
        home, scratch = tmp_path / "home", tmp_path / "scratch"
        for folder in (repo, home, scratch):
            folder.mkdir()
        (repo / "factory.yaml").write_text(
            f'version: 1\ngates:\n  test: "env -0 > {seen}"\n', encoding="utf-8"
        )
        self.given = {
            "PATH": os.environ["PATH"],
            "HOME": str(home),
            "TMPDIR": str(scratch),
            **variables,
        }
        self._git(repo, "init", "-q")
        self._git(repo, "add", "-A")
        identity = ("-c", "user.name=gate", "-c", "user.email=gate@example.invalid")
        self._git(repo, *identity, "commit", "-qm", "gated")
        self.sha = self._git(repo, "rev-parse", "HEAD").strip()
        self.done = subprocess.run(
            [str(GATE_COMMIT)], cwd=repo, env=self.given, capture_output=True, text=True, timeout=60
        )
        self.output = self.done.stdout + self.done.stderr
        assert self.done.returncode == 0, self.output
        self.recorded = (repo / ".git" / "ergane-gate-passed").read_text(encoding="utf-8")
        pairs = seen.read_text(encoding="utf-8").rstrip("\0").split("\0")
        self.environment = dict(pair.split("=", 1) for pair in pairs)

    def _git(self, repo: Path, *arguments: str) -> str:
        return subprocess.run(
            ["git", "-C", str(repo), *arguments],
            env=self.given, capture_output=True, text=True, check=True, timeout=60,
        ).stdout


def test_live_variables_are_withheld_and_named_without_their_values(tmp_path: Path) -> None:
    gated = Gated(tmp_path, **LIVE, SOMETHING_NEW="live-value-10")
    assert not gated.environment.keys() & {*LIVE, "SOMETHING_NEW"}
    assert gated.environment["PATH"] == gated.given["PATH"]
    assert gated.environment["HOME"] == gated.given["HOME"]
    assert [name for name in LIVE if name not in gated.output] == []
    assert "live-value" not in gated.output
    assert gated.recorded.split() == [gated.sha]


def test_an_ordinary_shell_is_told_nothing_was_withheld(tmp_path: Path) -> None:
    assert "withheld" not in Gated(tmp_path).output


def test_live_tiers_are_an_explicit_and_loud_choice(tmp_path: Path) -> None:
    gated = Gated(tmp_path, **LIVE, ERGANE_GATE_LIVE_TIERS="1")
    assert LIVE.items() <= gated.environment.items()
    assert "WARNING" in gated.done.stderr
    assert "live-value" not in gated.output


def test_the_script_names_what_the_factorys_own_gate_gets_and_uvs_folders() -> None:
    """The script repeats the allowlist, so this is what keeps the two the same.

    Both ways: a credential added to the script's list would reach the gate, and
    no run of the script could show it to a test that did not know its name.
    """
    script = GATE_COMMIT.read_text(encoding="utf-8").replace("\\\n", " ")
    [names] = re.findall(r"^ *for name in (.*); do$", script, re.MULTILINE)
    assert sorted(names.split()) == sorted([*SCRUBBED_ENV_ALLOWLIST, *UV])


def test_every_name_the_script_lists_reaches_the_gate(tmp_path: Path) -> None:
    fixed = {"PATH", "HOME", "TMPDIR"}
    given = {name: "C" for name in (*SCRUBBED_ENV_ALLOWLIST, *UV) if name not in fixed}
    gated = Gated(tmp_path, **given)
    assert gated.given.items() <= gated.environment.items()
    assert gated.environment.keys() - gated.given.keys() <= BASH_ADDS


def _gate(repo: Path, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    environment = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "TMPDIR": str(tmp_path)}
    return subprocess.run(
        [str(GATE_COMMIT)], cwd=repo, env=environment, capture_output=True, text=True, timeout=60
    )


def _repository(tmp_path: Path, **manifests: str) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    for name, command in manifests.items():
        (repo / f"{name}.yaml").write_text(
            f'version: 1\ngates:\n  # why\n  test: "{command}"\nstandards: S.md\n', encoding="utf-8"
        )
    for arguments in (("init", "-q"), ("add", "-A"), ("commit", "-qm", "gated", "--allow-empty")):
        subprocess.run(
            ["git", "-c", "user.name=gate", "-c", "user.email=gate@example.invalid", *arguments],
            cwd=repo, capture_output=True, check=True, timeout=60,
        )
    return repo


def test_the_active_manifest_decides_the_gate_and_the_legacy_one_is_the_fallback(
    tmp_path: Path,
) -> None:
    """The script read `factory.yaml` long after `ergane.yaml` replaced it, so it
    proved a different command from the one every node is held to."""
    for name, manifests, runs in (
        ("both", {"ergane": "echo from-ergane", "factory": "echo from-factory"}, "from-ergane"),
        ("legacy", {"factory": "echo from-factory"}, "from-factory"),
    ):
        folder = tmp_path / name
        folder.mkdir()
        done = _gate(_repository(folder, **manifests), folder)
        assert done.returncode == 0, done.stderr
        assert [line for line in done.stdout.splitlines() if line.startswith("from-")] == [runs]


def test_the_gate_command_comes_from_the_commit_and_not_the_checkout(tmp_path: Path) -> None:
    repo = _repository(tmp_path, ergane="exit 3")
    (repo / "ergane.yaml").write_text('gates:\n  test: "true"\n', encoding="utf-8")
    done = _gate(repo, tmp_path)
    assert done.returncode == 1 and "not recorded" in done.stderr
    assert not (repo / ".git" / "ergane-gate-passed").exists()


def test_a_commit_that_declares_no_gate_is_refused(tmp_path: Path) -> None:
    done = _gate(_repository(tmp_path), tmp_path)
    assert done.returncode == 1 and "could not read a gate command" in done.stderr


def test_this_repositorys_own_gate_is_read_whole() -> None:
    """The script reads the manifest with a pattern, so hold it to the real parser."""
    from factory.verify.factory_yaml import load_factory_config

    root = GATE_COMMIT.parents[1]
    [pattern] = re.findall(r"python3 -c '\n(.*?)\n'\)", GATE_COMMIT.read_text(encoding="utf-8"), re.S)
    with (root / "ergane.yaml").open(encoding="utf-8") as manifest:
        read = subprocess.run(
            ["python3", "-c", pattern], stdin=manifest, capture_output=True, text=True, check=True
        ).stdout.strip()
    assert [read] == list(load_factory_config(root / "ergane.yaml").gates.values())
