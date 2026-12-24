"""Usage corroboration: current Codex counts stay separate from gateway spend."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Iterator

import pytest
from temporalio.testing import ActivityEnvironment

from factory.attestation.journal import record_scoring_evaluation
from factory.attestation.models import JudgeEvaluationRecord
from factory.usage.ledger import (
    connect,
    rollup,
    upsert_codex_usage,
    upsert_record,
)
from factory.usage.codex_evidence import normalize_codex_usage
from factory.usage.models import CodexUsageEvidence, CodexUsageRecord
from factory.workgraph.codex_events import decode_codex_events
from factory.activities.usage_activities import (
    IssueKeyInput,
    TeardownInput,
    issue_attempt_key,
    teardown_attempt,
)
from factory.usage.models import KeyLease, Termination
from factory.workgraph.adapter import CODEX_EVENTS_NAME, transcript_dir
from factory.usage.litellm_client import LiteLLMClient
from factory.env import ERGANE_ROOT_ENV
from tests.conftest import FakeLiteLLM
from tests.test_usage_activities import (
    ATTEMPT,
    EPIC,
    NODE,
    SPEC_REF,
    spend_rows_for,
)
from tests.test_ledger_schema import make_record


GATEWAY_PERSONA = "gateway-CHANGEME"
SUBSCRIPTION_PERSONA = "subscription-CHANGEME"
JUDGE_PERSONA = "judge-CHANGEME"


def completed_stream() -> list[str]:
    return [
        '{"type":"thread.started","thread_id":"thread-current"}',
        '{"type":"turn.started"}',
        '{"type":"turn.completed","usage":{"input_tokens":17,'
        '"cached_input_tokens":5,"output_tokens":23,'
        '"reasoning_output_tokens":7}}',
    ]


def decode(lines: list[str]):
    raw = ("\n".join(lines) + "\n").encode()
    return decode_codex_events(raw.splitlines(keepends=True))


def normalize(lines: list[str]):
    return normalize_codex_usage(decode(lines))


def test_completed_turn_maps_each_supported_count() -> None:
    evidence = decode(completed_stream())

    usage = normalize_codex_usage(evidence)

    assert usage.source == "codex_cli"
    assert usage.complete is True
    assert usage.input_tokens == 17
    assert usage.cached_input_tokens == 5
    assert usage.output_tokens == 23
    assert usage.reasoning_output_tokens == 7


def test_boolean_is_not_a_token_count() -> None:
    lines = completed_stream()
    lines[-1] = lines[-1].replace('"input_tokens":17', '"input_tokens":true')

    usage = normalize(lines)

    assert usage.input_tokens is None
    assert usage.cached_input_tokens == 5
    assert usage.output_tokens == 23
    assert usage.reasoning_output_tokens == 7
    assert usage.complete is False
    assert usage.reason == "malformed-usage"


@pytest.mark.parametrize(
    ("lines", "reason"),
    [
        (
            [
                '{"type":"thread.started","thread_id":"thread-current"}',
                '{"type":"turn.started"}',
            ],
            None,
        ),
        (
            [
                '{"type":"thread.started","thread_id":"thread-current"}',
                '{"type":"turn.started"}',
                '{"type":"turn.completed","usage":{"input_tokens":17}}',
            ],
            "partial-usage",
        ),
        (
            [
                '{"type":"thread.started","thread_id":"thread-current"}',
                '{"type":"turn.started"}',
                '{"type":"turn.failed","error":{"message":"provider error"}}',
            ],
            "turn-failed",
        ),
        (
            [
                '{"type":"thread.started","thread_id":"thread-current"}',
                '{"type":"turn.started"}',
                '{"type":"turn.failed","error":{"message":"provider error"}}',
                '{"type":"turn.completed","usage":{"input_tokens":17,'
                '"output_tokens":23}}',
            ],
            "duplicate-terminal",
        ),
    ],
)
def test_unobserved_usage_stays_unknown_and_not_complete(
    lines: list[str], reason: str | None
) -> None:
    usage = normalize(lines)

    assert usage.complete is False
    assert usage.source == "codex_cli"
    assert usage.input_tokens == (17 if reason == "partial-usage" else None)
    assert usage.cached_input_tokens is None
    assert usage.output_tokens is None
    assert usage.reasoning_output_tokens is None
    assert usage.reason == reason


def test_gateway_rollup_does_not_add_codex_corroboration(
    tmp_path: Path,
) -> None:
    ledger = connect(tmp_path / "ledger.db")
    try:
        gateway = upsert_record(
            ledger,
            make_record(
                prompt_tokens=120,
                completion_tokens=34,
                spend_usd=0.4212,
                usage_source="gateway",
                usage_status="complete",
            ),
        )
        cli = upsert_codex_usage(
            ledger,
            CodexUsageRecord(
                key_alias=gateway.key_alias,
                input_tokens=17,
                cached_input_tokens=5,
                output_tokens=23,
                reasoning_output_tokens=7,
                source="codex_cli",
                complete=True,
            ),
        )

        totals = rollup(ledger, by="persona")["totals"]
        stored = ledger.execute(
            "SELECT input_tokens, cached_input_tokens, output_tokens,"
            " reasoning_output_tokens, complete FROM codex_usage_evidence"
            " WHERE key_alias = ?",
            (gateway.key_alias,),
        ).fetchone()

        assert cli.id is not None
        assert stored is not None
        assert stored[-5:] == (17, 5, 23, 7, 1)
        assert totals["prompt_tokens"] == 120
        assert totals["completion_tokens"] == 34
        assert totals["spend_usd"] == pytest.approx(0.4212)
    finally:
        ledger.close()


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (
            [
                '{"type":"thread.started","thread_id":"thread-current"}',
                '{"type":"turn.started"}',
            ],
            (None, None, None, None, 0, None),
        ),
        (
            [
                '{"type":"thread.started","thread_id":"thread-current"}',
                '{"type":"turn.started"}',
                '{"type":"turn.completed","usage":{"input_tokens":17}}',
            ],
            (17, None, None, None, 0, "partial-usage"),
        ),
        (
            [
                '{"type":"thread.started","thread_id":"thread-current"}',
                '{"type":"turn.started"}',
                '{"type":"turn.failed","error":{"message":"provider error"}}',
            ],
            (None, None, None, None, 0, "turn-failed"),
        ),
        (
            [
                '{"type":"thread.started","thread_id":"thread-current"}',
                '{"type":"turn.started"}',
                '{"type":"turn.failed","error":{"message":"provider error"}}',
                '{"type":"turn.completed","usage":{"input_tokens":17,'
                '"output_tokens":23}}',
            ],
            (None, None, None, None, 0, "duplicate-terminal"),
        ),
    ],
)
def test_codex_usage_ledger_keeps_unknowns_not_complete(
    lines: list[str], expected: tuple[int | None, int | None, int | None, int | None, int, str | None]
) -> None:
    usage = normalize_codex_usage(decode(lines))
    record = CodexUsageRecord(
        key_alias="epic-7:node-3:2:codex",
        input_tokens=usage.input_tokens,
        cached_input_tokens=usage.cached_input_tokens,
        output_tokens=usage.output_tokens,
        reasoning_output_tokens=usage.reasoning_output_tokens,
        source=usage.source,
        complete=usage.complete,
        reason=usage.reason,
    )

    with connect(":memory:") as ledger:
        stored = upsert_codex_usage(ledger, record)
        row = ledger.execute(
            "SELECT input_tokens, cached_input_tokens, output_tokens,"
            " reasoning_output_tokens, complete, reason"
            " FROM codex_usage_evidence WHERE key_alias = ?",
            (record.key_alias,),
        ).fetchone()

    assert stored.id is not None
    assert row == expected


def test_a_repeated_incomplete_codex_write_preserves_complete_evidence() -> None:
    with connect(":memory:") as ledger:
        complete = upsert_codex_usage(
            ledger,
            CodexUsageRecord(
                key_alias="epic-7:node-3:2:codex",
                input_tokens=17,
                cached_input_tokens=5,
                output_tokens=23,
                reasoning_output_tokens=7,
                source="codex_cli",
                complete=True,
                reason=None,
            ),
        )
        later = upsert_codex_usage(
            ledger,
            CodexUsageRecord(
                key_alias="epic-7:node-3:2:codex",
                input_tokens=None,
                cached_input_tokens=None,
                output_tokens=None,
                reasoning_output_tokens=None,
                source="codex_cli",
                complete=False,
                reason="partial-usage",
            ),
        )
        stored = ledger.execute(
            "SELECT input_tokens, cached_input_tokens, output_tokens,"
            " reasoning_output_tokens, complete, reason FROM codex_usage_evidence"
            " WHERE key_alias = ?",
            (complete.key_alias,),
        ).fetchone()

    assert stored == (17, 5, 23, 7, 1, None)
    assert type(later.complete) is bool
    assert later.complete is True
    assert later.id == complete.id
    assert (later.input_tokens, later.cached_input_tokens) == (17, 5)
    assert (later.output_tokens, later.reasoning_output_tokens) == (23, 7)
    assert later.reason is None


@pytest.fixture
def ledger_path(tmp_path: Path) -> Path:
    return tmp_path / "ledger.db"


@pytest.fixture
def proxy(
    litellm_env: FakeLiteLLM, ledger_path: Path, monkeypatch: pytest.MonkeyPatch
) -> FakeLiteLLM:
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(ledger_path))
    monkeypatch.setattr(
        "factory.activities.usage_activities.open_client",
        lambda: LiteLLMClient.from_env(transport=litellm_env.transport),
    )
    return litellm_env


@pytest.fixture
def activity_env() -> ActivityEnvironment:
    return ActivityEnvironment()


@pytest.fixture
def archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Path]:
    monkeypatch.setenv("FACTORY_ROOT", str(tmp_path))
    monkeypatch.setenv(ERGANE_ROOT_ENV, str(tmp_path))
    path = transcript_dir(tmp_path, EPIC, NODE, ATTEMPT)
    path.mkdir(parents=True)
    yield path


def write_usage(archive: Path) -> None:
    raw = ("\n".join(completed_stream()) + "\n").encode()
    (archive / CODEX_EVENTS_NAME).write_bytes(raw)
    (archive / CODEX_EVENTS_NAME).chmod(0o600)


async def issue(env: ActivityEnvironment, persona: str, route: str) -> KeyLease:
    return await env.run(
        issue_attempt_key,
        IssueKeyInput(
            node_id=NODE,
            epic_id=EPIC,
            attempt=ATTEMPT,
            persona=persona,
            spec_ref=SPEC_REF,
            route=route,
        ),
    )


async def test_gateway_keeps_litellm_authoritative_and_stores_codex_separately(
    activity_env: ActivityEnvironment,
    proxy: FakeLiteLLM,
    ledger_path: Path,
    archive: Path,
) -> None:
    lease = await issue(activity_env, GATEWAY_PERSONA, "gateway")
    spend_rows_for(proxy, lease.key)
    write_usage(archive)

    record = await activity_env.run(
        teardown_attempt,
        TeardownInput(lease=lease, termination=Termination.COMPLETED),
    )

    ledger = connect(ledger_path)
    try:
        main = ledger.execute("SELECT * FROM usage_records").fetchone()
        corroboration = ledger.execute(
            "SELECT input_tokens, cached_input_tokens, output_tokens,"
            " reasoning_output_tokens, complete FROM codex_usage_evidence"
            " WHERE key_alias = ?",
            (lease.key_alias,),
        ).fetchone()
    finally:
        ledger.close()

    assert record.prompt_tokens == 600
    assert record.completion_tokens == 60
    assert record.spend_usd == pytest.approx(0.06)
    assert record.usage_source == "gateway"
    assert record.final_usage_confirmed is True
    assert main is not None
    assert corroboration == (17, 5, 23, 7, 1)


async def test_subscription_records_codex_cli_and_no_spend(
    activity_env: ActivityEnvironment,
    ledger_path: Path,
    archive: Path,
) -> None:
    lease = await issue(activity_env, SUBSCRIPTION_PERSONA, "subscription")
    write_usage(archive)

    record = await activity_env.run(
        teardown_attempt,
        TeardownInput(lease=lease, termination=Termination.COMPLETED),
    )

    assert record.prompt_tokens == 17
    assert record.completion_tokens == 23
    assert record.cache_read_tokens == 5
    assert record.request_count is None
    assert record.spend_usd is None
    assert record.usage_source == "codex_cli"
    assert record.final_usage_confirmed is True


# --- the judge's own usage, scored beside the builder's archive --------------


CLAUDE_BACKEND = "claude-code-subscription"


@pytest.fixture
def journal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "attestation.db"
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(path))
    return path


async def issue_judge(env: ActivityEnvironment, route: str, *, run: str = "run-1") -> KeyLease:
    """The judge's lease on the builder's own attempt."""
    return await env.run(issue_attempt_key, IssueKeyInput(
        node_id=NODE, epic_id=EPIC, attempt=ATTEMPT, persona=JUDGE_PERSONA, spec_ref=SPEC_REF, route=route,
        target="org/repo", spec_revision="rev", spec_fingerprint="f" * 64, epic_workflow_id="wf", epic_run_id=run,
        invocation_id=f"{run}:{NODE}:judge:score:{ATTEMPT}", launch_ordinal=1, scoring_job_id=f"{NODE}:{ATTEMPT}:score",
    ))


def score(journal: Path, lease: KeyLease, ordinal: int, prompt: int | None, completion: int | None, cached: int | None = None) -> None:
    """Journal one scoring call, as the judge activity does before the lease is torn down."""
    record_scoring_evaluation(journal, JudgeEvaluationRecord(
        evaluation_id=f"{lease.invocation_id}:valid:{ordinal}", scoring_job_id=lease.scoring_job_id, scoring_call_ordinal=ordinal,
        invocation_id=lease.invocation_id, key_alias=lease.key_alias, criteria_fingerprint="c" * 64, tested_revision="tree",
        status="valid", model_alias="judge-CHANGEME", route="subscription", backend=CLAUDE_BACKEND,
        prompt_tokens=prompt, completion_tokens=completion, cached_input_tokens=cached,
    ))


def corroborations(ledger_path: Path) -> list[str]:
    with connect(ledger_path) as ledger:
        return [row[0] for row in ledger.execute("SELECT key_alias FROM codex_usage_evidence")]


@pytest.mark.parametrize("builder_ran_codex", [True, False])
async def test_a_subscription_judge_is_charged_its_own_tokens_and_not_the_builders(
    activity_env: ActivityEnvironment, ledger_path: Path, archive: Path, journal: Path,
    monkeypatch: pytest.MonkeyPatch, builder_ran_codex: bool,
) -> None:
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(ledger_path))
    if builder_ran_codex:
        write_usage(archive)
    lease = await issue_judge(activity_env, "subscription")
    another = await issue_judge(activity_env, "subscription", run="run-2")
    score(journal, lease, 1, 100, 20, 40)
    score(journal, lease, 2, 7, 3)
    score(journal, another, 1, 9000, 900)

    record = await activity_env.run(teardown_attempt, TeardownInput(lease=lease, termination=Termination.COMPLETED))

    assert (record.prompt_tokens, record.completion_tokens, record.cache_read_tokens) == (107, 23, 40)
    assert (record.usage_status, record.usage_source) == ("partial", CLAUDE_BACKEND)
    assert (record.request_count, record.spend_usd, record.final_usage_confirmed) == (None, None, False)
    assert corroborations(ledger_path) == []


@pytest.mark.parametrize("scored", [True, False], ids=("scored-without-counts", "never-scored"))
async def test_a_judge_that_reported_no_tokens_is_unknown_not_the_builders(
    activity_env: ActivityEnvironment, ledger_path: Path, archive: Path, journal: Path,
    monkeypatch: pytest.MonkeyPatch, scored: bool,
) -> None:
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(ledger_path))
    write_usage(archive)
    lease = await issue_judge(activity_env, "subscription")
    (archive / "usage-session.json").write_text(json.dumps({
        "epic_id": EPIC, "node_id": NODE, "attempt": ATTEMPT, "route": "subscription", "source": "claude-code",
        "started_at": "2999-01-01T00:00:00Z", "status": "complete", "aggregate": {"prompt_tokens": 5, "completion_tokens": 5},
    }))
    if scored:
        score(journal, lease, 1, None, None)

    record = await activity_env.run(teardown_attempt, TeardownInput(lease=lease, termination=Termination.COMPLETED))

    assert (record.prompt_tokens, record.completion_tokens, record.usage_status) == (None, None, "unknown")


async def test_a_judge_lease_without_a_scoring_job_is_still_not_charged_the_builders_tokens(
    activity_env: ActivityEnvironment, ledger_path: Path, archive: Path, journal: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A lease a running epic was handed before `scoring_job_id` existed."""
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(ledger_path))
    write_usage(archive)
    lease = replace(await issue_judge(activity_env, "subscription"), persona="judge", scoring_job_id="")

    record = await activity_env.run(teardown_attempt, TeardownInput(lease=lease, termination=Termination.COMPLETED))

    assert (record.prompt_tokens, record.completion_tokens, record.usage_status) == (None, None, "unknown")


async def test_only_the_builders_lease_stores_the_builders_codex_evidence(
    activity_env: ActivityEnvironment, proxy: FakeLiteLLM, ledger_path: Path, archive: Path, journal: Path,
) -> None:
    write_usage(archive)
    judge = await issue_judge(activity_env, "gateway")
    builder = await issue(activity_env, GATEWAY_PERSONA, "gateway")
    for lease in (judge, builder):
        spend_rows_for(proxy, lease.key)
        record = await activity_env.run(teardown_attempt, TeardownInput(lease=lease, termination=Termination.COMPLETED))
        assert record.prompt_tokens == 600
    assert corroborations(ledger_path) == [builder.key_alias]
