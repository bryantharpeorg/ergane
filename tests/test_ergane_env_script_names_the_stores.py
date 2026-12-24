"""`scripts/ergane-env.sh` points the CLI at the stores the worker writes.

The script exported `ERGANE_ROOT` and neither store, so every read from a shell
it had set up still fell back to the working directory's own empty copy. It runs
here for real, against a home, a secrets tree and a `sops` this test owns; no
host file is read and no credential exists.
"""

from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ergane-env.sh"
#: Both names of each. A process that reads only the legacy one, as the Telegram
#: bridge has, is split from the worker's store by a shell that exports one name.
STORES = {
    "ERGANE_VERIFICATION_DB_PATH": "verification.db",
    "FACTORY_VERIFICATION_DB_PATH": "verification.db",
    "ERGANE_LEDGER_PATH": "ledger.db",
    "FACTORY_LEDGER_PATH": "ledger.db",
}


@pytest.fixture
def home(tmp_path: Path) -> Path:
    home = tmp_path / "home"
    secrets = home / "code/homelab/stacks/llm/secrets.enc.env"
    secrets.parent.mkdir(parents=True)
    secrets.write_text("LITELLM_MASTER_KEY=not-a-credential\n", encoding="utf-8")
    age_key = home / ".config/sops/age/keys.txt"
    age_key.parent.mkdir(parents=True)
    age_key.write_text("", encoding="utf-8")
    sops = home / "bin/sops"
    sops.parent.mkdir()
    sops.write_text('#!/bin/sh\ncat "$2"\n', encoding="utf-8")
    sops.chmod(0o755)
    return home


def exported(home: Path, **caller: str) -> dict[str, str]:
    completed = subprocess.run(
        ["bash", str(SCRIPT)],
        env={"HOME": str(home), "PATH": f"{home / 'bin'}:{os.environ['PATH']}", **caller},
        capture_output=True,
        text=True,
        check=True,
    )
    words = shlex.split(completed.stdout)
    return dict(word.split("=", 1) for word in words if word != "export")


def write_shared_stores(home: Path) -> Path:
    runtime = home / ".local/state/ergane/runtime"
    runtime.mkdir(parents=True)
    for name in STORES.values():
        (runtime / name).touch()
    return runtime


def test_the_shared_stores_are_exported_when_they_exist(home: Path) -> None:
    runtime = write_shared_stores(home)

    env = exported(home)

    assert {name: env.get(name) for name in STORES} == {
        name: str(runtime / file) for name, file in STORES.items()
    }


def test_a_store_that_does_not_exist_is_not_claimed(home: Path) -> None:
    env = exported(home)

    assert "ERGANE_ROOT" in env, "the script ran"
    assert not set(STORES) & set(env)


@pytest.mark.parametrize("prefix", ["ERGANE_", "FACTORY_"])
def test_the_callers_own_store_wins(home: Path, prefix: str) -> None:
    write_shared_stores(home)
    caller = {
        name: f"/srv/own stores/{file}"
        for name, file in STORES.items()
        if name.startswith(prefix)
    }

    env = exported(home, **caller)

    assert {name: env.get(name) for name in STORES} == {
        name: f"/srv/own stores/{file}" for name, file in STORES.items()
    }


def test_the_modern_name_wins_over_the_legacy_one(home: Path) -> None:
    env = exported(
        home,
        ERGANE_VERIFICATION_DB_PATH="/srv/modern.db",
        FACTORY_VERIFICATION_DB_PATH="/srv/legacy.db",
    )

    assert env["ERGANE_VERIFICATION_DB_PATH"] == "/srv/modern.db"
    assert env["FACTORY_VERIFICATION_DB_PATH"] == "/srv/modern.db"
