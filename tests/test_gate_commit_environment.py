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
