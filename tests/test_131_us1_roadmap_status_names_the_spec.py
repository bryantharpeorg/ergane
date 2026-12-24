"""US1 renders `ergane roadmap status` parked findings verbatim."""

from __future__ import annotations

from dataclasses import asdict, replace

import pytest

from factory.cli import roadmap as roadmap_cli
from factory.roadmap.models import LandedKind, SpecState
from factory.roadmap.workflow import ParkedFinding, RoadmapSpecStatus, RoadmapStatus


def _status() -> RoadmapStatus:
    return RoadmapStatus(
        specs=[],
        running=[],
        parked=[
            ParkedFinding(
                spec_dir="077-onboarding",
                check="onboarding",
                detail="the target repository refused onboarding",
            ),
            ParkedFinding(
                spec_dir="078-empty-delta",
                check="derive",
                detail="delta is empty: all stories are satisfied",
            ),
        ],
    )


def test_render_status_names_each_parked_finding_under_the_count() -> None:
    lines = roadmap_cli._render_status(_status()).splitlines()
    parked_index = lines.index("parked: 2")

    assert lines[parked_index + 1 :] == [
        "  077-onboarding — check: onboarding",
        "    the target repository refused onboarding",
        "  078-empty-delta — check: derive",
        "    delta is empty: all stories are satisfied",
    ]


def test_status_json_payload_still_contains_the_query_answer_verbatim() -> None:
    payload = asdict(_status())

    assert payload["parked"] == [
        {
            "spec_dir": "077-onboarding",
            "check": "onboarding",
            "detail": "the target repository refused onboarding",
        },
        {
            "spec_dir": "078-empty-delta",
            "check": "derive",
            "detail": "delta is empty: all stories are satisfied",
        },
    ]


def test_render_status_names_the_epics_holding_every_slot() -> None:
    status = _status()
    idle = roadmap_cli._render_status(status).splitlines()

    held = roadmap_cli._render_status(
        replace(status, held_by=["epic-042-old", "epic-043-older"])
    ).splitlines()

    line = "no free slot: held by epic-042-old, epic-043-older"
    assert held[idle.index("running: -") + 1] == line
    # The line is the only difference, so an unblocked roadmap reads as before.
    assert [entry for entry in held if entry != line] == idle


def _spec(spec_dir: str, **dials: object) -> RoadmapSpecStatus:
    fields: dict[str, object] = dict(
        spec_dir=spec_dir,
        state=SpecState.READY,
        dispatchable=True,
        blockers=[],
        landed=False,
        unlanded=[],
    )
    return RoadmapSpecStatus(**{**fields, **dials})  # type: ignore[arg-type]


def _board(status: RoadmapStatus, **dials: object) -> dict[str, str]:
    """Each spec's line on the board, by spec directory."""
    lines = roadmap_cli._render_status(status, **dials).splitlines()  # type: ignore[arg-type]
    return {
        line[6:].split(":")[0]: line for line in lines[lines.index("specs:") + 1 :]
    }


def test_only_a_spec_the_run_would_take_is_marked_dispatchable() -> None:
    """105's epic ended with two stories unlanded, and the board went on calling it
    dispatchable while the roadmap dispatched 106 and 107 past it."""
    status = replace(
        _status(),
        specs=[
            _spec("077-onboarding"),
            _spec("105-shared-version", landed_kind=LandedKind.OBSERVED),
            _spec("106-next"),
        ],
    )

    board = _board(status)

    assert board == {
        "077-onboarding": (
            "  [ ] 077-onboarding: ready (landed=False, promoted=False) — parked"
        ),
        "105-shared-version": (
            "  [!] 105-shared-version: ready (landed=False, promoted=False) — its "
            "epic ended without landing; this run will not dispatch it again"
        ),
        "106-next": "  [*] 106-next: ready (landed=False, promoted=False)",
    }


@pytest.mark.parametrize(
    "state", [SpecState.LANDED, SpecState.DEFERRED, SpecState.DRAFT]
)
def test_a_spec_that_is_no_longer_ready_is_not_said_to_be_stranded(
    state: SpecState,
) -> None:
    """105 was finished by hand and marked landed. The run remembers its epic for as
    long as it lives, and the mark sent the operator to finish it a second time."""
    spec = _spec(
        "105-shared-version",
        state=state,
        dispatchable=False,
        rendered_state=state.value,
        landed_kind=LandedKind.OBSERVED,
    )

    line = _board(replace(_status(), specs=[spec]))["105-shared-version"]

    assert line == (
        f"  [ ] 105-shared-version: {state.value} (landed=False, promoted=False)"
    )


@pytest.mark.parametrize("run_status", ["COMPLETED", "FAILED"])
def test_a_run_that_has_ended_forgets_which_epics_ended(run_status: str) -> None:
    """The next run dispatches the spec again, so "this run" says nothing useful."""
    status = replace(
        _status(),
        specs=[_spec("105-shared-version", landed_kind=LandedKind.OBSERVED)],
    )

    line = _board(status, run_status=run_status)["105-shared-version"]

    assert line.startswith("  [!] ")
    assert line.endswith("its epic ended without landing; the next run may dispatch it again")


def test_a_healthy_board_reads_as_it_always_did() -> None:
    status = replace(
        _status(),
        parked=[],
        running=["011-running"],
        specs=[
            _spec("010-landed", dispatchable=False, landed=True, landed_kind=LandedKind.OBSERVED),
            _spec("011-running"),
            _spec("012-draft", state=SpecState.DRAFT, dispatchable=False),
        ],
    )

    assert list(_board(status).values()) == [
        "  [ ] 010-landed: ready (landed=True, promoted=False)",
        "  [*] 011-running: ready (landed=False, promoted=False)",
        "  [ ] 012-draft: draft (landed=False, promoted=False)",
    ]
