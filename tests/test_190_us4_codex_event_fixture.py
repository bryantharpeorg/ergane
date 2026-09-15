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

    assert evidence.thread_id == "01a0a532-1f26-72c0-9f7b-bebcb6069047"
    assert evidence.turn_started is True
    assert evidence.turn_outcome.value == "completed"
    assert evidence.final_message is not None
    assert evidence.final_message.text == "Pilot stopped at PASSED."
    assert evidence.completeness.value == "complete"
    assert len(evidence.agent_messages) == 4
    assert len(evidence.command_outputs) == 6
    assert len(evidence.file_changes) == 2
    assert all(command.exit_code == 0 for command in evidence.command_outputs)
    assert evidence.fatal_events == ()
    assert evidence.diagnostic_items == ()
    assert not evidence.reasons

    usage = normalize_codex_usage(evidence)
    assert usage.complete is True
    assert (usage.input_tokens, usage.cached_input_tokens) == (74363, 69376)
    assert (usage.output_tokens, usage.reasoning_output_tokens) == (739, 70)
    assert stderr == b""
    assert b"credential" not in stdout.lower()
    assert b"api-key-shaped" not in stdout.lower()
