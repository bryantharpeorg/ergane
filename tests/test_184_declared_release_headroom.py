"""184-US1: the real manifest pins the release gate's measured headroom.

This repository's full pytest gate has outgrown the 900-second deadline it
inherited from the release-era measurement. The manifest is the authority, so
these tests read the checked-in declaration through the production readers and
follow it into the same immutable dispatch input and Temporal scheduling seam
that spec 163 already established.
"""

from __future__ import annotations

from pathlib import Path

from factory.verify.factory_yaml import MANIFEST_NAME, load_factory_config, load_loop_config


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[1]


def test_the_active_manifest_declares_release_headroom() -> None:
    """The checked-in manifest reaches the exact gate and dispatch pin.

    A fixture holding only the desired numbers would prove nothing about this
    repository. `load_factory_config` reads the active declaration, and
    `load_loop_config` is the same production read both dispatch paths use to
    freeze it into `EpicInput`.
    """
    root = _repository_root()
    config = load_factory_config(root / MANIFEST_NAME)

    assert config.gates["test"] == "uv run pytest -q"
    assert config.timeouts["test"] == 1800

    loop_config, _, _ = load_loop_config(root)
    assert loop_config.gate_timeout_s == 1800
