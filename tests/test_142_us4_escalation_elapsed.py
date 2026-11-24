"""142-US4: the escalation says how long each attempt took.

FR-011: each attempt's line states its elapsed time, computed from the result's
two stored timestamps (`started_at`, `finished_at`) and from no clock read.
FR-012: a history of more than one attempt also states the span from the first
attempt's start to the last attempt's finish, and a timestamp the renderer cannot
read omits the line rather than raising. This renderer sits on the paging path,
so an exception here is a page that never arrives.
"""

from __future__ import annotations

from typing import Any

from factory.notify.messages import render_history
from factory.verify.models import (
    GateResult,
    GateStatus,
    OutputCheck,
    OverallVerdict,
    VerificationForm,
    VerificationResult,
)


def make_result(**overrides: Any) -> VerificationResult:
    fields: dict[str, Any] = {
        "epic_id": "epic-142",
        "node_id": "us4",
        "attempt": 1,
        "form": VerificationForm.PHASE,
        "gate_results": [
            GateResult(
                name="test",
                command="uv run pytest -q",
                status=GateStatus.FAIL,
                exit_code=1,
                duration_s=1.0,
                output_tail="1 failed",
            )
        ],
        "output_check": OutputCheck(
            write_scope="worktree",
            has_diff=True,
            expected_artifacts=[],
            artifacts_present=None,
            passed=True,
        ),
        "judge": None,
        "verdict": OverallVerdict.FAIL,
        "judge_unavailable": False,
        "criteria_drift": False,
        "criteria_sha256": "a" * 64,
        "spec_ref": "142-an-attempt-the-story-never-got-is-not-charged-to-it/US4",
        "started_at": "2026-11-24T10:00:00Z",
        "finished_at": "2026-11-24T10:03:00Z",
    }
    fields.update(overrides)
    return VerificationResult(**fields)


def attempt_lines(rendered: str) -> list[str]:
    return [line for line in rendered.splitlines() if line.startswith("Attempt ")]


def test_each_attempt_states_the_difference_of_its_stored_timestamps() -> None:
    # 10:00:00 -> 10:03:00 is exactly three minutes; the rendered number must be
    # that difference, which no clock read at render time could reproduce.
    rendered = render_history([make_result()])

    assert attempt_lines(rendered) == ["Attempt 1 — FAIL (elapsed 3m 0s)"]


def test_four_attempts_spanning_seven_seconds_carry_one_span_line() -> None:
    results = [
        make_result(
            attempt=1,
            started_at="2026-11-24T10:00:00Z",
            finished_at="2026-11-24T10:00:02Z",
        ),
        make_result(
            attempt=2,
            started_at="2026-11-24T10:00:02Z",
            finished_at="2026-11-24T10:00:04Z",
        ),
        make_result(
            attempt=3,
            started_at="2026-11-24T10:00:04Z",
            finished_at="2026-11-24T10:00:06Z",
        ),
        make_result(
            attempt=4,
            started_at="2026-11-24T10:00:05Z",
            finished_at="2026-11-24T10:00:07Z",
        ),
    ]

    rendered = render_history(results)

    span_lines = [
        line for line in rendered.splitlines() if line.startswith("Span across ")
    ]
    assert span_lines == [
        "Span across 4 attempts, first start to last finish: 7s"
    ]
    assert attempt_lines(rendered) == [
        "Attempt 1 — FAIL (elapsed 2s)",
        "Attempt 2 — FAIL (elapsed 2s)",
        "Attempt 3 — FAIL (elapsed 2s)",
        "Attempt 4 — FAIL (elapsed 2s)",
    ]


def test_a_single_attempt_gains_no_span_line() -> None:
    rendered = render_history([make_result()])

    assert "Span across" not in rendered


def test_an_unreadable_timestamp_omits_its_clause_without_raising() -> None:
    # One result whose timestamps cannot be parsed, beside one whose can. The
    # first attempt's line carries no elapsed clause and the span line is
    # omitted (its start is unreadable); the second states its elapsed time.
    # Both live in one test so the omission cannot pass a renderer that drops
    # elapsed time everywhere.
    unreadable = make_result(
        attempt=1,
        started_at="not-a-timestamp",
        finished_at="2026-11-24T10:03:00Z",
    )
    readable = make_result(
        attempt=2,
        started_at="2026-11-24T10:00:00Z",
        finished_at="2026-11-24T10:00:40Z",
    )

    rendered = render_history([unreadable, readable])

    assert attempt_lines(rendered) == [
        "Attempt 1 — FAIL",
        "Attempt 2 — FAIL (elapsed 40s)",
    ]
    assert "Span across" not in rendered
