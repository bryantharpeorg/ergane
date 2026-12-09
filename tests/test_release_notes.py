"""Public 0.9.0 release notes and the package onboarding support boundary."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPO_ROOT / "pyproject.toml"
RELEASE_INDEX = REPO_ROOT / "docs" / "releases" / "README.md"
RELEASE_NOTES = REPO_ROOT / "docs" / "releases" / "0.9.0.md"
APPROVED_NOTES = (
    REPO_ROOT / "specs" / "283-the-0-9-0-release-reaches-pypi-only-when-asked"
    / "artifacts" / "release-notes-0.9.0.md"
)
README = REPO_ROOT / "README.md"
ONRAMP = REPO_ROOT / "docs" / "onramp.html"


def test_release_note_index_lists_the_070_notes_before_060_history() -> None:
    index = RELEASE_INDEX.read_text(encoding="utf-8")
    assert "## v0.9.0" in index
    assert "[0.9.0](0.9.0.md)" in index
    assert "## v0.8.0" in index
    assert "[0.8.0](0.8.0.md)" in index
    assert "## v0.7.0" in index
    assert "[0.7.0](0.7.0.md)" in index
    assert "## v0.6.0" in index
    assert "[0.6.0](0.6.0.md)" in index
    assert (
        index.index("## v0.9.0") < index.index("## v0.8.0")
        < index.index("## v0.7.0") < index.index("## v0.6.0")
    )


def test_release_notes_are_byte_identical_to_the_approved_artifact() -> None:
    assert RELEASE_NOTES.read_bytes() == APPROVED_NOTES.read_bytes()


def test_notes_summarize_the_verified_delta_and_upgrade_path() -> None:
    notes = RELEASE_NOTES.read_text(encoding="utf-8")
    assert "# Ergane 0.9.0" in notes
    assert "from 0.8.0" in notes
    assert "## What changed since 0.8.0" in notes
    assert "## Install" in notes
    assert "**Subscription builders launch without friction.**" in notes
    assert "**The builder sandbox reaches declared caches.**" in notes
    assert "**An Antigravity builder.**" in notes
    assert "**A builder needs no factory CLI.**" in notes
    assert "**A builder leaves the full suite to the factory.**" in notes
    assert "**A target brings its own personas.**" in notes
    assert "**A work graph fans out unless an edge carries something.**" in notes
    assert "**An attempt is handed only its own story's record.**" in notes
    assert "**An attempt the story never got is not charged to it.**" in notes
    assert "**An internal repository can land.**" in notes
    assert "**A landed story collects its own evidence.**" in notes
    assert "**A roadmap run replays on any worker build.**" in notes
    assert "**Gate tests fail only on what they check.**" in notes
    assert "**PyPI publication is a switch.**" in notes
    assert "**The Operator, phases 0 to 2.**" in notes
    assert "**Test reliability.**" in notes
    assert "## Release scope" in notes
    assert "## Known issues" in notes
    assert 'uv tool install --force "git+https://github.com/bryantharpeorg/ergane@v0.9.0"' in notes
    assert "[operator setup](../getting-started.md)" in notes
    assert "[installation reference](../cli/install.md)" in notes


def test_release_metadata_points_at_the_note_index() -> None:
    metadata = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    assert metadata["project"]["version"] == "0.9.0"
    assert metadata["project"]["urls"]["Changelog"] == (
        "https://github.com/bryantharpeorg/ergane/blob/main/docs/releases/README.md"
    )


def test_changed_links_and_documented_commands_resolve() -> None:
    public_paths = (RELEASE_INDEX, RELEASE_NOTES, README)
    for source_path in public_paths:
        source = source_path.read_text(encoding="utf-8")
        for label, target in re.findall(r"\[([^]]+)\]\(([^)]+)\)", source):
            if target.startswith(("http://", "https://", "#")):
                continue
            assert not target.startswith("/"), f"{source_path}: absolute {target}"
            resolved = (source_path.parent / target).resolve()
            assert resolved.exists(), f"{source_path}: {target} does not resolve"

    notes = RELEASE_NOTES.read_text(encoding="utf-8")
    commands = [
        command.strip()
        for block in re.findall(r"```bash\n(.*?)```", notes, flags=re.DOTALL)
        for command in block.splitlines()
        if command.strip() and not command.strip().startswith("#")
    ]
    assert commands == [
        'uv tool install --force "git+https://github.com/bryantharpeorg/ergane@v0.9.0"'
    ]


def test_support_boundary_is_explicit_and_deferral_is_named() -> None:
    notes = RELEASE_NOTES.read_text(encoding="utf-8")
    boundary = re.sub(r"\s+", " ", notes)
    assert "Docker/container support is not included in 0.9.0." in boundary
    assert "No 0.9.0 GHCR image or Compose release asset is published." in boundary
    assert "Deferred specs 178 and 179" in notes
    assert "future release" in notes

    readme = README.read_text(encoding="utf-8")
    assert "0.9.0 does not include Docker/container support." in readme
    assert "experimental and compatibility context" in readme

    onboarding = ONRAMP.read_text(encoding="utf-8")
    rendered = re.sub(r"<[^>]+>", " ", onboarding)
    assert "historical v0.5.0 record" in rendered
    assert "0.9.0 does not include Docker/container support" in rendered
    assert "Deferred specs 178 and 179" in rendered


def test_public_bytes_have_no_private_or_unsupported_release_claims() -> None:
    public_bytes = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (RELEASE_INDEX, RELEASE_NOTES, README, ONRAMP)
    ).lower()
    forbidden = (
        "ghcr.io/bryantharpeorg/ergane:0.9.0",
        "releases/0.9.0/download/compose.yaml",
        "supported container",
        "supported docker",
        "operator-home path",
        "/home/admin",
        "sk-",
        "gh_token=",
    )
    for claim in forbidden:
        assert claim not in public_bytes, claim


def test_current_onboarding_examples_and_commands_are_reconciled() -> None:
    readme = README.read_text(encoding="utf-8")
    getting_started = (REPO_ROOT / "docs" / "getting-started.md").read_text(
        encoding="utf-8"
    )
    cli_readme = (REPO_ROOT / "docs" / "cli" / "README.md").read_text(
        encoding="utf-8"
    )

    assert "uv tool install ergane-cli" in readme
    assert "uv tool install ergane-cli" in getting_started
    assert "[docs/releases/0.9.0.md](docs/releases/0.9.0.md)" in readme
    assert "0.9.0 is not published to PyPI" in re.sub(r"\s+", " ", readme)
    assert "not a supported runtime for 0.9.0" in readme
    assert "In 0.9.0, a package-only installation" in re.sub(r"\s+", " ", getting_started)
    assert "ergane 0.9.0 (" in cli_readme
    assert "ergane 0.8.0 (" not in cli_readme
    assert "ergane 0.7.0 (" not in cli_readme
    assert "ergane 0.6.0 (" not in cli_readme
    assert "ergane 0.5.0 (" not in cli_readme
    assert "historical v0.5.0 record" in re.sub(r"<[^>]+>", " ", ONRAMP.read_text(encoding="utf-8"))
