"""105-US3: the packaged engine keeps its identity in compatibility data."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from factory.supervision.engine_identity import IMAGE_REPOSITORY


def _image_repository_from_compose(compose_path: Path) -> str:
    document = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    image = document["services"]["ergane"]["image"]
    return image.rsplit(":", 1)[0]

def test_compatibility_container_identity_is_unchanged() -> None:
    """Engine compatibility resources retain their 0.5.0 identity without a release route."""
    repo_root = Path(__file__).resolve().parents[1]
    compose_repo = _image_repository_from_compose(
        repo_root / "container" / "compose.reference.yaml"
    )
    assert compose_repo == IMAGE_REPOSITORY
    assert IMAGE_REPOSITORY == "ghcr.io/bryantharpeorg/ergane"
