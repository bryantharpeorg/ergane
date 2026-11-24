"""US4 — the escalation says how long each attempt took (spec 142, FR-011, FR-012).

The escalation renderer sits on the paging path. Every elapsed figure it prints
is the difference of two stored timestamps, and every expected string below is
asserted whole. Each figure is a fixed difference of two fixed instants, so an
implementation that read the wall clock would print a different number here and
fail. The same holds for the timestamps' zone: they are the factory's whole
seconds with a `Z` suffix, as `factory/workgraph/workflow.py` writes them.
"""

from __future__ import annotations

from typing import Any

from factory.notify.messages import render_history
from factory.verify.models import (
    OutputCheck,
    OverallVerdict,
    VerificationForm,
    VerificationResult,
)


def make_result(attempt: int, started_at: str, finished_at: str) -> VerificationResult:
    """One failing attempt with no gate rows, so its rendered text is its attempt line alone."""
    fields: dict[str, Any] = {
        "epic_id": "epic-142",
        "node_id": "node-us4",
        "attempt": attempt,
        "form": VerificationForm.PHASE,
        "gate_results": [],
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
        "started_at": started_at,
        "finished_at": finished_at,
    }
    return VerificationResult(**fields)


def test_each_attempt_line_states_the_difference_of_its_stored_timestamps() -> None:
    # 10:00:00 to 10:03:07 is 187 seconds. Read from the two stored values only.
    result = make_result(1, "2026-08-04T10:00:00Z", "2026-08-04T10:03:07Z")

    assert render_history([result]) == "Attempt 1 — FAIL, elapsed 3m 07s"


def test_a_history_of_four_states_the_span_from_the_first_start_to_the_last_finish() -> None:
    # Four attempts, each two seconds long except the last, which is one. The
    # first start is 10:00:00 and the last finish 10:00:07: seven seconds across.
    results = [
        make_result(1, "2026-08-04T10:00:00Z", "2026-08-04T10:00:02Z"),
        make_result(2, "2026-08-04T10:00:02Z", "2026-08-04T10:00:04Z"),
        make_result(3, "2026-08-04T10:00:04Z", "2026-08-04T10:00:06Z"),
        make_result(4, "2026-08-04T10:00:06Z", "2026-08-04T10:00:07Z"),
    ]

    assert render_history(results) == (
        "Attempt 1 — FAIL, elapsed 2s\n\n"
        "Attempt 2 — FAIL, elapsed 2s\n\n"
        "Attempt 3 — FAIL, elapsed 2s\n\n"
        "Attempt 4 — FAIL, elapsed 1s\n\n"
        "Span across 4 attempts: 7s, from the first start to the last finish"
    )


def test_an_unreadable_timestamp_omits_its_clause_without_raising_while_its_sibling_states_its_time() -> None:
    # The first attempt's stored timestamps do not parse; the second's do. The
    # first line carries no elapsed clause, and because the span starts at the
    # first start, which cannot be read, the span line is omitted too. Nothing
    # raises: this renderer is on the paging path.
    unreadable = make_result(1, "not-a-timestamp", "also-not-a-timestamp")
    readable = make_result(2, "2026-08-04T10:00:05Z", "2026-08-04T10:03:07Z")

    assert render_history([unreadable, readable]) == (
        "Attempt 1 — FAIL\n\nAttempt 2 — FAIL, elapsed 3m 02s"
    )


def test_a_span_whose_last_finish_cannot_be_read_is_omitted() -> None:
    readable = make_result(1, "2026-08-04T10:00:00Z", "2026-08-04T10:00:05Z")
    unreadable = make_result(2, "2026-08-04T10:00:05Z", "not-a-timestamp")

    assert render_history([readable, unreadable]) == (
        "Attempt 1 — FAIL, elapsed 5s\n\nAttempt 2 — FAIL"
    )


def test_a_single_attempt_gains_no_span_line() -> None:
    # The span says nothing the attempt's own line does not, so one attempt
    # renders exactly its attempt line.
    result = make_result(1, "2026-08-04T10:00:00Z", "2026-08-04T10:00:07Z")

    assert render_history([result]) == "Attempt 1 — FAIL, elapsed 7s"


def test_a_finish_before_its_start_states_no_elapsed_time() -> None:
    # A negative span is not a duration an operator can act on, so it is
    # treated as unreadable rather than printed as a negative number.
    result = make_result(1, "2026-08-04T10:00:07Z", "2026-08-04T10:00:00Z")

    assert render_history([result]) == "Attempt 1 — FAIL"
