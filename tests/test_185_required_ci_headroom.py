"""Regression coverage for the required full-suite CI job's headroom.

These tests inspect the repository's real workflow rather than a copy of its
intent, so a change to the protected GitHub surface is visible to the suite.
"""

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
REQUIRED_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "test.yml"


def _load_required_workflow() -> dict[str, object]:
    workflow = yaml.safe_load(REQUIRED_WORKFLOW.read_text(encoding="utf-8"))
    assert isinstance(workflow, dict), f"workflow is not a mapping: {workflow!r}"
    return workflow


def test_required_test_job_declares_sixty_minute_whole_job_deadline() -> None:
    """T001: the protected suite gets a 60-minute whole-job GitHub deadline."""
    workflow = _load_required_workflow()
    job = workflow["jobs"]["test"]

    assert job["timeout-minutes"] == 60
