from __future__ import annotations

import json
from pathlib import Path

from factory.workgraph.qualification import (
    QualificationPacket,
    QualificationStatus,
    evaluate_qualification_packet,
)


ROOT = Path(__file__).resolve().parents[1]
PACKET_PATH = ROOT / "docs" / "qualification" / "190" / "composite-packet.json"


def test_redacted_composite_packet_holds_until_private_evidence_exists() -> None:
    raw = json.loads(PACKET_PATH.read_text())
    packet = QualificationPacket(
        private_execution=raw["private_execution"],
        matrix=raw["matrix"],
        ladder=raw["ladder"],
        event_fixture=raw["event_fixture"],
        public_landing=raw["public_landing"],
        future_default_unchanged=raw["future_default_unchanged"],
    )
    evaluation = evaluate_qualification_packet(packet)

    assert evaluation.status is QualificationStatus.HELD
    assert {
        "missing private account",
        "missing private target",
        "missing private confinement",
        "missing private refresh",
        "missing private stop",
        "missing independent judge identity",
        "missing model identity",
        "missing attempt identity",
        "missing story identity",
        "missing worker identity",
        "missing codex CLI identity",
        "private target is not bryantharpeorg/paperpelican",
        "private run did not stop at PASSED",
        "missing pilot matrix evidence",
    }.issubset(evaluation.reasons)
    assert raw["private_execution"]["evidence_status"] == "missing"
    assert raw["future_default_unchanged"] is True
