"""The image-extension guide says what a gate's home directory does not keep.

A gate runs with a new, empty `HOME`, so a browser or SDK that an image build,
an agent or an earlier gate installed there is missing when the gate runs. The
person extending the image has to be told, and the manifest the guide prints as
one way out has to be one the parser accepts. They also have to be told that the
sandbox shows no `/opt`, and that no `ENV` line of the image reaches a gate.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from factory.verify.factory_yaml import parse_factory_config
from factory.verify.toolchain import system_tree_argv
from tests.page_holds_true import REPO_ROOT


def _section() -> str:
    text = (REPO_ROOT / "docs" / "container.md").read_text(encoding="utf-8")
    heading = "## Extending the image for target toolchains\n"
    assert heading in text
    return text.partition(heading)[2].partition("\n## ")[0]


def test_the_guide_says_a_gate_home_is_new_and_empty() -> None:
    section = _section()
    assert "`HOME`" in section
    assert "tmpfs" in section
    assert "`caches:`" in section


def test_the_guide_says_where_an_add_on_is_visible_and_how_a_gate_is_told() -> None:
    """The usual place for an SDK is /opt, and the usual pointer an `ENV` line."""
    section = _section()
    blocks = dict(re.findall(r"^```(\w+)\n(.*?)^```", section, re.MULTILINE | re.DOTALL))
    [directory] = set(re.findall(r"PLAYWRIGHT_BROWSERS_PATH=(\S+)", blocks["dockerfile"]))

    assert directory.startswith("/usr/")
    # The image ends as an unprivileged user, who can install nothing there.
    users = re.findall(r"^USER (\S+)", blocks["dockerfile"], re.MULTILINE)
    shipped = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert users == ["root", re.findall(r"^USER (\S+)", shipped, re.MULTILINE)[-1]]
    assert f"PLAYWRIGHT_BROWSERS_PATH={directory} npx playwright test" in section
    assert re.search(r"nothing under `/opt`", section, re.IGNORECASE)
    assert "`ENV`" in section


def test_opt_really_is_not_in_the_sandbox(tmp_path: Path) -> None:
    for name in ("usr", "opt"):
        (tmp_path / name).mkdir()
    argv = system_tree_argv(tmp_path)
    assert "/usr" in argv
    assert not [token for token in argv if "/opt" in token.removeprefix(str(tmp_path))]


def test_the_printed_manifest_parses_and_declares_the_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    manifest = re.search(r"^```yaml\n(.*?)^```", _section(), re.MULTILINE | re.DOTALL)
    assert manifest, "the section prints no ergane.yaml example"
    config = parse_factory_config(manifest.group(1), source="docs/container.md")
    assert [(cache.path, cache.env) for cache in config.caches] == [
        (str(tmp_path / ".cache" / "ms-playwright"), "PLAYWRIGHT_BROWSERS_PATH")
    ]
