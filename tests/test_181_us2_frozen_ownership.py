"""US2: redelivery cannot rewrite a launch or a provider source identity."""

from __future__ import annotations

import dataclasses
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from temporalio.testing import ActivityEnvironment

from factory.attestation import (
    LaunchRecord,
    RungSelection,
    link_usage,
    read_launches,
    read_launches,
    record_launch,
    set_launch_outcome,
)
from factory.attestation import UsageObservation, record_usage_observation, read_usage_observations
from factory.activities import usage_activities
from factory.activities.usage_activities import (
    ERGANE_LEDGER_PATH_ENV,
    IssueKeyInput,
    issue_attempt_key,
)
from factory.usage.litellm_client import LiteLLMClient
from tests.conftest import FakeLiteLLM
from tests.test_usage_activities import issue_input


LADDER = (RungSelection("implementer", "claude-code", "gateway", ("builder-a",), "rung"),)
ACTUAL_RUNG = LADDER[0]


def launch_record(**overrides: object) -> LaunchRecord:
    return LaunchRecord(
        target="library",
        spec_revision="r" * 40,
        spec_fingerprint="f" * 64,
        epic_id="181",
        epic_workflow_id="workflow-181",
        epic_run_id="run-181",
        node_id="us2",
        invocation_id="run-181:us2:launch:1",
        ladder_ordinal=1,
        launch_ordinal=1,
        phase="builder",
        form="attempt",
        scoring_job_id=None,
        scoring_call_ordinal=None,
        delivery_id="delivery-181",
        key_alias="181:us2:1:implementer",
        usage_id=None,
        actual_rung=ACTUAL_RUNG,
        ladder=LADDER,
        transition_reason="first rung",
        **overrides,
    )


def observation_record(**overrides: object) -> UsageObservation:
    fields: dict[str, object] = {
        "invocation_id": "run-181:us2:launch:1",
        "source": "gateway",
        "source_id": "request-181",
        "serving_model": "served-a",
        "model_alias": "builder-a",
        "prompt_tokens": 10,
        "completion_tokens": 1,
        "cache_read_tokens": 2,
        "cache_write_tokens": 3,
        "request_count": 1,
        "spend_usd": 0.01,
    }
    fields.update(overrides)
    return UsageObservation(**fields)


def database_bytes(path: Path) -> bytes:
    with sqlite3.connect(path) as connection:
        return connection.serialize()


async def test_key_issuance_keeps_ordinal_zero_explicit(
    tmp_path: Path,
    litellm_env: FakeLiteLLM,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ledger = tmp_path / "ledger.db"
    journal = tmp_path / "attestation.db"
    monkeypatch.setenv(ERGANE_LEDGER_PATH_ENV, str(ledger))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setattr(
        usage_activities,
        "open_client",
        lambda: LiteLLMClient.from_env(transport=litellm_env.transport),
    )
    request = issue_input(
        target="library",
        spec_revision="r" * 40,
        spec_fingerprint="f" * 64,
        epic_workflow_id="workflow-181",
        epic_run_id="run-181",
        invocation_id="run-181:us2:launch:1",
        launch_ordinal=1,
        ladder_ordinal=0,
        ladder=LADDER,
        transition_reason="first rung",
        agent="claude-code",
        route="gateway",
    )
    await ActivityEnvironment().run(issue_attempt_key, request)

    [launch] = read_launches(journal)
    assert launch.ladder_ordinal == 0
    assert launch.launch_ordinal == 1


async def test_key_issuance_keeps_a_later_rung_explicit(
    tmp_path: Path,
    litellm_env: FakeLiteLLM,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ledger = tmp_path / "ledger.db"
    journal = tmp_path / "attestation.db"
    monkeypatch.setenv(ERGANE_LEDGER_PATH_ENV, str(ledger))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setattr(
        usage_activities,
        "open_client",
        lambda: LiteLLMClient.from_env(transport=litellm_env.transport),
    )
    request = issue_input(
        target="library",
        spec_revision="r" * 40,
        spec_fingerprint="f" * 64,
        epic_workflow_id="workflow-181",
        epic_run_id="run-181",
        invocation_id="run-181:us2:launch:2",
        launch_ordinal=2,
        ladder_ordinal=2,
        ladder=LADDER,
        transition_reason="later rung",
        agent="claude-code",
        route="gateway",
    )
    await ActivityEnvironment().run(issue_attempt_key, request)

    [launch] = read_launches(journal)
    assert launch.ladder_ordinal == 2
    assert launch.launch_ordinal == 2


def legacy_identity_input(**overrides: Any) -> IssueKeyInput:
    request = issue_input(
        target="library",
        spec_revision="r" * 40,
        spec_fingerprint="f" * 64,
        epic_workflow_id="workflow-181",
        epic_run_id="run-181",
        invocation_id="run-181:us2:launch:1",
        launch_ordinal=1,
        ladder_ordinal=0,
        ladder=LADDER,
        transition_reason="legacy payload",
        agent="claude-code",
        route="gateway",
        **overrides,
    )
    fields = {
        field.name: getattr(request, field.name)
        for field in request.__dataclass_fields__.values()
        if field.name != "ladder_ordinal"
    }
    return IssueKeyInput(**fields)


async def test_usage_link_advances_only_from_null(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    record_launch(journal, launch_record())
    link_usage(journal, "run-181:us2:launch:1", 17)
    baseline = read_launches(journal)
    baseline_bytes = database_bytes(journal)

    link_usage(journal, "run-181:us2:launch:1", None)

    assert read_launches(journal) == baseline
    assert database_bytes(journal) == baseline_bytes

    with pytest.raises(ValueError):
        link_usage(journal, "run-181:us2:launch:1", 18)

    assert read_launches(journal) == baseline
    assert database_bytes(journal) == baseline_bytes


async def test_usage_link_is_null_to_known(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    record_launch(journal, launch_record())

    link_usage(journal, "run-181:us2:launch:1", 17)

    assert read_launches(journal)[0].usage_id == 17


async def test_launch_outcome_keeps_a_recorded_reason(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    record_launch(journal, launch_record())
    set_launch_outcome(
        journal, "run-181:us2:launch:1", "completed", "normally"
    )
    baseline = read_launches(journal)
    baseline_bytes = database_bytes(journal)

    set_launch_outcome(
        journal, "run-181:us2:launch:1", "completed", None
    )

    assert read_launches(journal) == baseline
    assert database_bytes(journal) == baseline_bytes

    with pytest.raises(ValueError):
        set_launch_outcome(
            journal, "run-181:us2:launch:1", "failed", "later"
        )

    assert read_launches(journal) == baseline
    assert database_bytes(journal) == baseline_bytes


async def test_launch_outcome_advances_from_null(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    record_launch(journal, launch_record())

    set_launch_outcome(
        journal, "run-181:us2:launch:1", "completed", None
    )
    set_launch_outcome(
        journal, "run-181:us2:launch:1", "completed", "normally"
    )

    assert read_launches(journal)[0].outcome == "completed"
    assert read_launches(journal)[0].outcome_reason == "normally"


async def test_key_issuance_falls_back_only_for_explicit_legacy_absence(
    tmp_path: Path,
    litellm_env: FakeLiteLLM,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.test_temporal_payload_shape import decode_as, payload_missing

    ledger = tmp_path / "ledger.db"
    journal = tmp_path / "attestation.db"
    monkeypatch.setenv(ERGANE_LEDGER_PATH_ENV, str(ledger))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setattr(
        usage_activities,
        "open_client",
        lambda: LiteLLMClient.from_env(transport=litellm_env.transport),
    )
    legacy = decode_as(
        payload_missing(legacy_identity_input(), "ladder_ordinal"),
        IssueKeyInput,
    )

    assert legacy.ladder_ordinal is None
    await ActivityEnvironment().run(issue_attempt_key, legacy)

    [launch] = read_launches(journal)
    assert launch.ladder_ordinal == issue_input().attempt


def test_temporal_payloads_round_trip_ladder_ordinals() -> None:
    from tests.test_temporal_payload_shape import decode_as, payload_of

    zero = issue_input(ladder_ordinal=0)
    later = issue_input(ladder_ordinal=2)

    zero_round_trip = decode_as(
        payload_of(zero),
        IssueKeyInput,
    )
    later_round_trip = decode_as(
        payload_of(later),
        IssueKeyInput,
    )

    assert zero_round_trip.ladder_ordinal == 0
    assert later_round_trip.ladder_ordinal == 2


async def test_identical_launch_redelivery_is_idempotent(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    record = record_launch(journal, launch_record())
    link_usage(journal, record.invocation_id, 17)
    set_launch_outcome(journal, record.invocation_id, "completed", "normally")
    baseline = read_launches(journal)
    baseline_bytes = database_bytes(journal)

    redelivered = record_launch(journal, launch_record())

    assert redelivered == baseline[0]
    assert read_launches(journal) == baseline
    assert database_bytes(journal) == baseline_bytes


FROZEN_FIELDS = (
    "target",
    "spec_revision",
    "spec_fingerprint",
    "epic_id",
    "epic_workflow_id",
    "epic_run_id",
    "node_id",
    "ladder_ordinal",
    "launch_ordinal",
    "phase",
    "form",
    "scoring_job_id",
    "scoring_call_ordinal",
    "delivery_id",
    "key_alias",
    "actual_rung",
    "ladder",
    "transition_reason",
)


@pytest.mark.parametrize("field_name", FROZEN_FIELDS)
async def test_a_frozen_launch_drift_refuses_atomically(
    tmp_path: Path, field_name: str
) -> None:
    journal = tmp_path / "attestation.db"
    record = record_launch(journal, launch_record())
    link_usage(journal, record.invocation_id, 17)
    set_launch_outcome(journal, record.invocation_id, "completed", "normally")
    baseline = read_launches(journal)[0]
    baseline_bytes = database_bytes(journal)

    alternative = LADDER[0]
    changed = {
        field_name: {
            "target": "other",
            "spec_revision": "x" * 40,
            "spec_fingerprint": "x" * 64,
            "epic_id": "other",
            "epic_workflow_id": "other-workflow",
            "epic_run_id": "other-run",
            "node_id": "other-node",
            "ladder_ordinal": 2,
            "launch_ordinal": 2,
            "phase": "judge",
            "form": "score",
            "scoring_job_id": "score-a",
            "scoring_call_ordinal": 1,
            "delivery_id": "other-delivery",
            "key_alias": "other-alias",
            "actual_rung": dataclasses.replace(alternative, persona="debugger"),
            "ladder": (dataclasses.replace(alternative, persona="debugger"),),
            "transition_reason": "other",
        }[field_name]
    }

    with pytest.raises(ValueError):
        record_launch(journal, dataclasses.replace(record, **changed))

    assert read_launches(journal) == (baseline,)
    assert database_bytes(journal) == baseline_bytes


async def test_identical_observation_redelivery_is_idempotent(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    first = record_usage_observation(journal, observation_record())
    baseline = read_usage_observations(journal)
    baseline_bytes = database_bytes(journal)

    second = record_usage_observation(journal, observation_record())

    assert second == first
    assert read_usage_observations(journal) == baseline
    assert database_bytes(journal) == baseline_bytes


@pytest.mark.parametrize(
    ("field_name", "other"),
    (
        ("invocation_id", "other-run:launch:1"),
        ("source", "codex_cli"),
    ),
)
async def test_an_observation_cannot_change_owners(
    tmp_path: Path, field_name: str, other: str
) -> None:
    journal = tmp_path / "attestation.db"
    baseline = record_usage_observation(journal, observation_record())
    baseline_bytes = database_bytes(journal)

    with pytest.raises(ValueError):
        record_usage_observation(
            journal, observation_record(**{field_name: other})
        )

    assert read_usage_observations(journal) == (baseline,)
    assert database_bytes(journal) == baseline_bytes


OBSERVATION_FACTS = (
    "serving_model",
    "model_alias",
    "prompt_tokens",
    "completion_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "request_count",
    "spend_usd",
)
OTHER_FACTS = {
    "serving_model": "served-b",
    "model_alias": "builder-b",
    "prompt_tokens": 11,
    "completion_tokens": 2,
    "cache_read_tokens": 4,
    "cache_write_tokens": 5,
    "request_count": 2,
    "spend_usd": 0.02,
}


@pytest.mark.parametrize("field_name", OBSERVATION_FACTS)
async def test_a_same_owner_observation_fills_only_an_absent_fact(
    tmp_path: Path, field_name: str
) -> None:
    journal = tmp_path / "attestation.db"
    record_usage_observation(
        journal,
        observation_record(
            **{name: None for name in OBSERVATION_FACTS},
        ),
    )
    enriched = record_usage_observation(
        journal, observation_record(**{field_name: OTHER_FACTS[field_name]})
    )

    baseline = observation_record()
    assert enriched == record_usage_observation(
        journal,
        dataclasses.replace(
            baseline,
            **{
                name: getattr(enriched, name)
                for name in OBSERVATION_FACTS
                if getattr(enriched, name) is not None
            },
        ),
    )
    assert getattr(enriched, field_name) == OTHER_FACTS[field_name]


@pytest.mark.parametrize("field_name", OBSERVATION_FACTS)
async def test_a_same_owner_observation_cannot_replace_a_known_fact(
    tmp_path: Path, field_name: str
) -> None:
    journal = tmp_path / "attestation.db"
    baseline = record_usage_observation(journal, observation_record())
    baseline_bytes = database_bytes(journal)

    with pytest.raises(ValueError):
        record_usage_observation(
            journal, observation_record(**{field_name: OTHER_FACTS[field_name]})
        )

    assert read_usage_observations(journal) == (baseline,)
    assert database_bytes(journal) == baseline_bytes
