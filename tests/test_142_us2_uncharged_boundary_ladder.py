"""142 US2 — the ladder does not spend a rung on a verdict that measured nothing.

An attempt whose gate boundary refused before any command started (US1's
`NEVER_STARTED`) is recorded with a reason of its own, `boundary-refused`, and
that reason — not the `pre_agent` flag, which is a claim about the agent — keeps
it out of the ordinary allowance. The same derivation's uncharged kind is bounded
by a dial of its own, so a host that can never start a gate escalates rather than
retrying forever.

These are pure unit tests over the ladder and the manifest: no workflow, no store.
The three workflow-driven appends (ladder loop, hand-back, recovery) are proven in
`tests/test_142_us2_append_sites.py`.
"""

from __future__ import annotations

import textwrap

import pytest

from factory.verify.factory_yaml import FactoryConfigError, parse_factory_config
from factory.verify.ladder import (
    _attempts_spent,
    exhausted_bound,
    next_action,
    pre_agent_failures_spent,
    uncharged_reason_for,
)
from factory.verify.models import (
    UNCHARGED_ANSWERED_QUESTION,
    UNCHARGED_BOUNDARY_REFUSED,
    AttemptRecord,
    EscalationChoice,
    GateResult,
    GateStatus,
    NextAction,
    OverallVerdict,
    VerificationConfig,
)

FAIL = OverallVerdict.FAIL
PERSONA = "implementer"
DIAL = "max_boundary_refusals"


def _never_started(name: str = "test") -> GateResult:
    """A gate the boundary refused before the command forked (US1's status)."""
    return GateResult(
        name=name,
        command="uv run pytest -q",
        status=GateStatus.NEVER_STARTED,
        exit_code=127,
        duration_s=0.0,
        output_tail="sandbox backend 'bwrap' not available on this host",
    )


def _failed(name: str = "test") -> GateResult:
    """A gate that ran and failed — a genuine, charged attempt."""
    return GateResult(
        name=name,
        command="uv run pytest -q",
        status=GateStatus.FAIL,
        exit_code=1,
        duration_s=8.0,
        output_tail="1 failed in 8.01s",
    )


def _boundary(attempt: int) -> AttemptRecord:
    """The record an attempt whose gates never ran is appended as (FR-013)."""
    return AttemptRecord(
        attempt=attempt,
        persona=PERSONA,
        verdict=FAIL,
        uncharged_reason=uncharged_reason_for([_never_started()]),
    )


def _charged(attempt: int) -> AttemptRecord:
    """An ordinary attempt the ladder charges to the allowance."""
    return AttemptRecord(attempt=attempt, persona=PERSONA, verdict=FAIL)


def _pre_agent(attempt: int) -> AttemptRecord:
    """A pre-agent failure: no agent turn ran (095's record, not this story's)."""
    return AttemptRecord(attempt=attempt, persona=PERSONA, verdict=FAIL, pre_agent=True)


def _answered(attempt: int) -> AttemptRecord:
    """An attempt the operator answered mid-run — uncharged by US3's reason."""
    return AttemptRecord(
        attempt=attempt,
        persona=PERSONA,
        verdict=FAIL,
        uncharged_reason=UNCHARGED_ANSWERED_QUESTION,
    )


# --- T012 [US2] (spec US2-S1, FR-005, FR-006, trap 1) -------------------------


def test_a_boundary_refusal_records_its_reason_and_never_sets_pre_agent() -> None:
    """The record names the boundary, leaves `pre_agent` False, and reads zero.

    `pre_agent_failures_spent` is asserted rather than a termination: it is the
    counter that fires the credential escalation trap 1 guards against, so a
    record that set the flag would move it. Reusing the flag as the reason would
    fail the `pre_agent` line below.
    """
    record = AttemptRecord(
        attempt=1,
        persona=PERSONA,
        verdict=FAIL,
        uncharged_reason=uncharged_reason_for([_never_started()]),
    )

    assert record.uncharged_reason == UNCHARGED_BOUNDARY_REFUSED
    assert record.pre_agent is False
    assert pre_agent_failures_spent([record]) == 0


def test_a_refusal_beside_a_gate_that_ran_stays_charged() -> None:
    """One gate that ran makes the whole attempt a genuine rung (FR-004).

    A boundary that refused one gate while another gate ran and failed measured
    something, so the record must not be excused. An empty gate list is missing
    evidence and is charged for the same reason.
    """
    assert uncharged_reason_for([_never_started(), _failed()]) == ""
    assert uncharged_reason_for([]) == ""
    assert uncharged_reason_for([_never_started()]) == UNCHARGED_BOUNDARY_REFUSED


# --- T013 [US2] (spec US2-S2, FR-005, trap 6) ---------------------------------


def test_three_boundary_refusals_leave_the_ordinary_allowance_unspent() -> None:
    """Three refusals under an allowance of three: unspent, and no bound named.

    `next_action` alone cannot prove the ordinary allowance was not what stopped
    the node, since it returns the same ESCALATE whichever bound fired. Asserting
    through `exhausted_bound` does, and it is also what fails a new dial defaulted
    at or below `max_attempts`: that dial would name itself here.
    """
    history = [_boundary(n) for n in (1, 2, 3)]
    config = VerificationConfig(max_attempts=3)

    assert _attempts_spent(history, config) == 0
    assert next_action(history, config) == NextAction.RETRY
    assert exhausted_bound(history, config) is None


# --- T014 [US2] (spec US2-S3, FR-005) -----------------------------------------


def test_the_exclusion_is_a_property_of_each_record_not_of_the_run() -> None:
    """Refusal, charged FAIL, refusal: the ordinary allowance counts exactly one."""
    history = [_boundary(1), _charged(2), _boundary(3)]

    assert _attempts_spent(history) == 1


# --- T015 [US2] (spec US2-S4, FR-007, traps 5 and 17) -------------------------


def test_consecutive_refusals_escalate_on_their_own_dial_with_or_without_pre_agent_failures() -> None:
    """Four answers over two histories, all of them naming the new dial.

    The first history is the starvation case: consecutive refusals with nothing
    between them, which must stop rather than retry forever. The second is the
    alternating case: a copy of `pre_agent_failures_spent` reads a tail of one on
    both counters and loops, so the boundary counter has to step over the
    pre-agent records. The controls keep the test from passing on a bound that
    always escalates: one refusal short of the limit still retries, and a granted
    retry lifts the bound by one, as it does every other.
    """
    config = VerificationConfig()
    limit = config.max_boundary_refusals

    consecutive = [_boundary(n) for n in range(1, limit + 1)]
    interleaved: list[AttemptRecord] = []
    for n in range(1, limit + 1):
        if n > 1:
            interleaved.append(_pre_agent(n))
        interleaved.append(_boundary(n))

    for history in (consecutive, interleaved):
        assert next_action(history, config) == NextAction.ESCALATE
        bound = exhausted_bound(history, config)
        assert bound is not None
        assert bound.dial == DIAL

    assert next_action(consecutive[:-1], config) == NextAction.RETRY
    assert next_action(consecutive, config, escalations=[EscalationChoice.RETRY]) == NextAction.RETRY


def test_an_answered_question_between_refusals_does_not_break_the_run() -> None:
    """Only a charged record ends the boundary tail; every uncharged kind is passed.

    US3's answered-question record is uncharged, and each answer costs an
    operator's time, not a rung. Counting only refusals and stopping on any other
    uncharged record would let the two uncharged kinds break each other's run, so
    the tail must walk past it, as it walks past pre-agent records.
    """
    config = VerificationConfig()
    history = [_boundary(1), _answered(2), _boundary(3), _answered(4)]
    history += [_boundary(n) for n in range(5, 5 + config.max_boundary_refusals - 2)]

    assert next_action(history, config) == NextAction.ESCALATE
    bound = exhausted_bound(history, config)
    assert bound is not None and bound.dial == DIAL


# --- T016 [US2] (spec US2-S5, FR-008, trap 1) ---------------------------------


def test_the_escalation_names_the_dial_and_the_boundary_and_neither_the_credential_nor_the_pre_agent_dial() -> None:
    """The composed sentence names the new dial and the boundary, nothing else.

    It must not attribute the stop to the credential or to `max_pre_agent_failures`:
    the host's sandbox is what is broken, and the pre-agent sentence's remedy
    (re-authenticate) would send the operator to fix the wrong thing. The
    fail-safe default is asserted over the call in the append-sites module, not
    here, because it is not part of this string.
    """
    config = VerificationConfig()
    history = [_boundary(n) for n in range(1, config.max_boundary_refusals + 1)]

    bound = exhausted_bound(history, config)
    assert bound is not None
    sentence = bound.describe()

    assert f"{DIAL} = {config.max_boundary_refusals}" in sentence
    assert "boundary" in sentence
    assert "sandbox" in sentence
    assert "credential" not in sentence
    assert "max_pre_agent_failures" not in sentence


# --- T017 [US2] (spec US2-S6, FR-007, trap 6) ---------------------------------


def _manifest(ladder: str = "") -> str:
    """A minimal v2 manifest, with an optional `ladder:` block appended."""
    return textwrap.dedent(
        """\
        version: 2
        runtime: bwrap
        gates:
          test: "uv run pytest -q"
        """
    ) + ladder


def test_a_manifest_declaring_the_dial_carries_it_and_one_declaring_none_reads_the_default() -> None:
    """Both halves in one test: the dial is real in the manifest, not only the dataclass.

    The undeclared half pins the shipped default: 4, above the default
    `max_attempts` of 3, for the reason `max_pre_agent_failures` gives. A dial
    added to the dataclass and to no registration would pass the second half and
    be refused as an unknown key by the first.
    """
    declared = parse_factory_config(_manifest("ladder:\n  max_boundary_refusals: 6\n"))
    undeclared = parse_factory_config(_manifest())

    assert declared.ladder.max_boundary_refusals == 6
    assert undeclared.ladder.max_boundary_refusals == VerificationConfig().max_boundary_refusals
    assert VerificationConfig().max_boundary_refusals == 4
    assert VerificationConfig().max_boundary_refusals > VerificationConfig().max_attempts


def test_the_boundary_dial_is_refused_outside_its_range_by_name() -> None:
    """A declared value outside the dial's bounds is refused under its own rule name."""
    with pytest.raises(FactoryConfigError) as below:
        parse_factory_config(_manifest("ladder:\n  max_boundary_refusals: 0\n"))
    assert below.value.rule == "ladder_max_boundary_refusals_min"
