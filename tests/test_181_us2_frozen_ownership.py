"""US2: redelivery cannot rewrite a launch or a provider source identity."""

from __future__ import annotations

import dataclasses
import sqlite3
from pathlib import Path

import pytest

from factory.attestation import (
    LaunchRecord,
    RungSelection,
    link_usage,
    read_launches,
    record_launch,
    set_launch_outcome,
)
from factory.attestation import UsageObservation, record_usage_observation, read_usage_observations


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
