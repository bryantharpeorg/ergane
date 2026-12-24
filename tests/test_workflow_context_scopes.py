"""Every live workflow uses only the contexts GitHub offers where it uses them.

GitHub evaluates workflow- and job-level keys before a runner or a step exists. An
expression that reads `steps` or `runner` there is refused before any job is created, so
the pull request gets no `test` check at all and nothing local has failed. The rows below
are GitHub's "Context availability" table:
https://docs.github.com/en/actions/reference/workflows-and-actions/contexts
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
LIVE = sorted((ROOT / ".github/workflows").glob("*.y*ml")) + [ROOT / "docs/ci/activation-template.yml"]


def _contexts(names: str) -> frozenset[str]:
    return frozenset(names.split())


_BEFORE_THE_RUN = _contexts("github inputs vars")
_BEFORE_THE_JOB = _BEFORE_THE_RUN | _contexts("needs strategy matrix")
_IN_A_STEP = _BEFORE_THE_JOB | _contexts("job runner env secrets steps")

WORKFLOW_KEYS = {
    "run-name": _BEFORE_THE_RUN,
    "concurrency": _BEFORE_THE_RUN,
    "env": _BEFORE_THE_RUN | {"secrets"},
}
JOB_KEYS = {
    "if": _BEFORE_THE_RUN | {"needs"},
    "strategy": _BEFORE_THE_RUN | {"needs"},
    "name": _BEFORE_THE_JOB,
    "runs-on": _BEFORE_THE_JOB,
    "timeout-minutes": _BEFORE_THE_JOB,
    "continue-on-error": _BEFORE_THE_JOB,
    "concurrency": _BEFORE_THE_JOB,
    "with": _BEFORE_THE_JOB,
    "env": _BEFORE_THE_JOB | {"secrets"},
    "secrets": _BEFORE_THE_JOB | {"secrets"},
    "defaults": _BEFORE_THE_JOB | {"env"},
    "outputs": _IN_A_STEP,
}

_EXPRESSION = re.compile(r"\$\{\{(.*?)\}\}", re.S)
_QUOTED = re.compile(r"'(?:[^']|'')*'")
#: A name that is neither a property (`.name`) nor a function (`name(`).
_NAME = re.compile(r"(?<![\w.-])([A-Za-z_][\w-]*)(?![\w-]*\s*\()")
_LITERALS = _contexts("true false null NaN Infinity")


def _strings(value: object) -> Iterator[str]:
    if isinstance(value, dict):
        for child in value.values():
            yield from _strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from _strings(child)
    elif isinstance(value, str):
        yield value


def _used(key: str, value: object) -> set[str]:
    names: set[str] = set()
    for text in _strings(value):
        # `if:` is an expression with or without its braces.
        expressions = _EXPRESSION.findall(text) or ([text] if key == "if" else [])
        for expression in expressions:
            names.update(_NAME.findall(_QUOTED.sub("", expression)))
    return names - _LITERALS


def misplaced_contexts(workflow: dict) -> list[str]:
    """Every use of a context where GitHub does not offer it, as `where: context`."""
    found: list[str] = []

    def check(where: str, key: str, value: object, allowed: frozenset[str] | None) -> None:
        used = _used(key, value)
        if allowed is None:
            if used:
                found.append(f"{where}: no context-availability row here; add GitHub's")
            return
        found.extend(f"{where}: {name}" for name in sorted(used - allowed))

    for key, value in workflow.items():
        if key not in ("jobs", "on", True):  # YAML 1.1 reads a bare `on:` as True.
            check(str(key), str(key), value, WORKFLOW_KEYS.get(key))
    for job_id, job in workflow["jobs"].items():
        for key, value in job.items():
            if key != "steps":
                check(f"jobs.{job_id}.{key}", key, value, JOB_KEYS.get(key))
        for index, step in enumerate(job.get("steps", [])):
            for key, value in step.items():
                allowed = _IN_A_STEP - {"secrets"} if key == "if" else _IN_A_STEP
                check(f"jobs.{job_id}.steps[{index}].{key}", key, value, allowed)
    return found


@pytest.mark.parametrize("key,value,context", [
    ("env", {"X": "${{ steps.checkout.outputs.commit }}"}, "steps"),
    ("env", {"X": "${{ runner.name || runner.os }}"}, "runner"),
    ("runs-on", "${{ env.LABEL }}", "env"),
    ("if", "always() && env.LABEL == 'x'", "env"),
    ("if", "${{ matrix.partition == 1 }}", "matrix"),
    ("strategy", {"matrix": {"part": "${{ fromJSON(steps.plan.outputs.matrix) }}"}}, "steps"),
])
def test_a_context_a_job_key_does_not_have_is_refused(key: str, value: object, context: str) -> None:
    assert misplaced_contexts({"jobs": {"build": {key: value}}}) == [f"jobs.build.{key}: {context}"]


def test_a_context_the_workflow_env_does_not_have_is_refused() -> None:
    assert misplaced_contexts({"env": {"X": "${{ needs.a.result }}"}, "jobs": {}}) == ["env: needs"]


def test_a_job_key_without_a_row_is_reported_rather_than_skipped() -> None:
    [problem] = misplaced_contexts({"jobs": {"build": {"container": "${{ env.IMAGE }}"}}})
    assert problem.startswith("jobs.build.container: ")


def test_the_same_expressions_are_accepted_where_github_offers_them() -> None:
    assert misplaced_contexts({
        "on": {"push": None},
        "env": {"TOKEN": "${{ secrets.TOKEN }}"},
        "jobs": {"build": {
            "if": "always() && needs.route.result == 'steps.runner' && github.event_name != 'it''s env'",
            "runs-on": "${{ matrix.os }}",
            "outputs": {"matrix": "${{ steps.plan.outputs.matrix }}"},
            "strategy": {"matrix": {"part": "${{ fromJSON(needs.collect.outputs.matrix) }}"}},
            "steps": [{
                "if": "failure() || steps.plan.outcome == 'failure'",
                "env": {"X": "${{ steps.checkout.outputs.commit }}", "Y": "${{ runner.name || runner.os }}"},
                "run": "echo ${{ toJSON(github) }} ${{ true }}; steps.not.an.expression",
            }],
        }},
    }) == []


@pytest.mark.parametrize("path", LIVE, ids=lambda path: path.name)
def test_every_live_workflow_uses_contexts_github_offers_there(path: Path) -> None:
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert misplaced_contexts(workflow) == [], f"GitHub refuses {path.name} before any job starts"


def test_the_sweep_reads_the_required_workflow() -> None:
    assert ROOT / ".github/workflows/test.yml" in LIVE
