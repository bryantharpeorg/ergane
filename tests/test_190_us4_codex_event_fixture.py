from __future__ import annotations

from pathlib import Path

from factory.usage.codex_evidence import normalize_codex_usage
from factory.workgraph.adapter import decode_codex_events


ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ROOT = ROOT / "docs" / "qualification" / "190"


def test_supported_codex_fixture_decodes_current_redacted_attempt() -> None:
    assert (FIXTURE_ROOT / "codex-version.txt").read_text().strip() == "0.154.0"
    stdout = (FIXTURE_ROOT / "codex-events.jsonl").read_bytes()
    stderr = (FIXTURE_ROOT / "codex-stderr.log").read_bytes()
    evidence = decode_codex_events(stdout.splitlines(keepends=True))

    assert evidence.thread_id == "thread-redacted-190-us4-attempt-1"
    assert evidence.turn_started is True
    assert evidence.turn_outcome.value == "completed"
    assert evidence.final_message is not None
    assert evidence.final_message.text == "Pilot stopped at PASSED."
    assert evidence.completeness.value == "complete"
    assert any(item.kind.value == "reasoning" for item in evidence.items)
    assert any(item.kind.value == "command_execution" for item in evidence.items)
    assert any(item.kind.value == "file_change" for item in evidence.items)
    assert any(event.source.value == "error" for event in evidence.fatal_events)
    assert any(item.message.startswith("question:") for item in evidence.diagnostic_items)

    usage = normalize_codex_usage(evidence)
    assert usage.complete is True
    assert (usage.input_tokens, usage.cached_input_tokens) == (42, 7)
    assert (usage.output_tokens, usage.reasoning_output_tokens) == (23, 5)
    assert b"ordinary stderr diagnostic [redacted]" not in stdout
    assert b"ordinary stderr diagnostic [redacted]" in stderr
