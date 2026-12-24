"""Spec-revision rollup behavior over explicit, controlled source rows."""

from __future__ import annotations

import base64
import dataclasses
import hashlib
import io
import json
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from factory.attestation.rollup import (
    RollupError,
    StoryRevision,
    UsageRecord,
    resolve_spec_rollup,
)
from factory.attestation.archive import (
    PacketError,
    export_spec_rollup,
    verify_packet,
    verify_spec_rollup,
)
from factory.cli.main import main


TARGET_A = "org/one"
TARGET_B = "org/two"
SPEC_NAME = "packet"
SPEC_REVISION = "spec-1"
SPEC_FINGERPRINT = "f" * 64


def _run(*args: str) -> tuple[int, str, str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = main(list(args))
    return code, stdout.getvalue(), stderr.getvalue()


def _usage(
    source_id: str,
    invocation: str,
    *,
    tokens: int,
    spend: float | None = None,
    complete: bool = True,
) -> UsageRecord:
    return UsageRecord(
        invocation_id=invocation,
        source_id=source_id,
        source="gateway",
        builder_or_judge="builder",
        metrics={
            "prompt_tokens": tokens,
            "completion_tokens": 2,
            "cache_read_tokens": 1,
            "cache_write_tokens": 0,
            "request_count": 1,
            "spend_usd": spend,
        },
        metrics_complete=complete,
    )


def _story(
    node_id: str,
    revision: str,
    fingerprint: str,
    *,
    provenance: str,
    execution: str,
) -> StoryRevision:
    return StoryRevision(
        node_id=node_id,
        revision_id=revision,
        content_fingerprint=fingerprint,
        provenance=provenance,
        execution_id=execution,
        packet_id=f"packet-{node_id}-{revision}",
    )


def _packet_bytes(
    subject: str,
    content_revision: str = "attempt-1",
    *,
    complete: bool = True,
) -> bytes:
    report = f"# Packet for {subject}\n".encode("utf-8")
    completeness = {"report.md": {"status": "included", "reason": "synthetic"}}
    if not complete:
        completeness["gates"] = {"status": "missing", "reason": "gate evidence absent"}
    manifest = {
        "schema_version": 1,
        "format": "ergane-attestation-story",
        "subject": subject,
        "spec_revision": SPEC_REVISION,
        "spec_fingerprint": SPEC_FINGERPRINT,
        "content_revision": content_revision,
        "content_digest": hashlib.sha256(report).hexdigest(),
        "completeness": completeness,
        "entries": {
            "report.md": {
                "size": len(report),
                "sha256": hashlib.sha256(report).hexdigest(),
            },
        },
    }
    manifest_bytes = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as packet:
        for name, payload in (
            ("manifest.json", manifest_bytes),
            ("manifest.sha256", hashlib.sha256(manifest_bytes).hexdigest().encode("ascii")),
            ("report.md", report),
        ):
            packet.writestr(name, payload)
    return buffer.getvalue()


def test_two_partial_epics_select_each_story_once_and_count_all_usage_once() -> None:
    first = {
        "execution_id": "epic-1",
        "target": TARGET_A,
        "spec_name": SPEC_NAME,
        "spec_revision": SPEC_REVISION,
        "spec_fingerprint": SPEC_FINGERPRINT,
        "stories": (
            _story("US1", "landed-1", "a" * 64, provenance="observed", execution="epic-1"),
            _story("US2", "attempt-1", "b" * 64, provenance="observed", execution="epic-1"),
        ),
        "usage": (_usage("gateway:row-1", "launch-1", tokens=10, spend=0.01),),
    }
    second = {
        "execution_id": "epic-2",
        "target": TARGET_A,
        "spec_name": SPEC_NAME,
        "spec_revision": SPEC_REVISION,
        "spec_fingerprint": SPEC_FINGERPRINT,
        "stories": (
            _story("US2", "landed-2", "c" * 64, provenance="observed", execution="epic-2"),
        ),
        "usage": (
            _usage("gateway:row-2", "launch-2", tokens=20, spend=0.02),
            _usage("gateway:row-3", "judge-2", tokens=7, spend=0.0),
            _usage("gateway:row-2", "launch-2", tokens=20, spend=0.02),
        ),
    }
    rollup = resolve_spec_rollup(
        target=TARGET_A,
        spec_name=SPEC_NAME,
        spec_revision=SPEC_REVISION,
        spec_fingerprint=SPEC_FINGERPRINT,
        executions=(first, second),
        selections={"US2": "landed-2"},
    )
    assert rollup.included_executions == ("epic-1", "epic-2")
    assert [item.revision_id for item in rollup.selected_content] == ["landed-1", "landed-2"]
    assert all(item.provenance == "observed" for item in rollup.selected_content)
    assert [item.revision_id for item in rollup.predecessor_content] == ["attempt-1"]
    assert [item.source_id for item in rollup.usage_history] == [
        "gateway:row-1",
        "gateway:row-2",
        "gateway:row-3",
    ]
    assert rollup.known_totals["gateway"]["prompt_tokens"] == 37
    assert rollup.known_totals["gateway"]["completion_tokens"] == 6
    assert rollup.known_totals["gateway"]["spend_usd"] == 0.03
    assert rollup.unknown_usage_contributors == 0
    assert rollup.totals_complete is True


def test_amended_story_retains_old_spend_and_attested_baseline_invents_nothing() -> None:
    baseline = {
        "execution_id": "epic-baseline",
        "target": TARGET_A,
        "spec_name": SPEC_NAME,
        "spec_revision": SPEC_REVISION,
        "spec_fingerprint": SPEC_FINGERPRINT,
        "stories": (
            _story("US1", "baseline", "a" * 64, provenance="attested", execution="epic-baseline"),
        ),
        "usage": (),
    }
    amended = {
        "execution_id": "epic-amended",
        "target": TARGET_A,
        "spec_name": SPEC_NAME,
        "spec_revision": SPEC_REVISION,
        "spec_fingerprint": SPEC_FINGERPRINT,
        "stories": (
            _story("US1", "attempt-1", "a" * 64, provenance="observed", execution="epic-amended"),
            _story("US1", "landed-2", "d" * 64, provenance="observed", execution="epic-amended"),
        ),
        "usage": (_usage("gateway:row-1", "failed-builder", tokens=13, complete=False),),
    }
    rollup = resolve_spec_rollup(
        target=TARGET_A,
        spec_name=SPEC_NAME,
        spec_revision=SPEC_REVISION,
        spec_fingerprint=SPEC_FINGERPRINT,
        executions=(baseline, amended),
        selections={"US1": "landed-2"},
    )
    selected = rollup.selected_content[0]
    assert selected.revision_id == "landed-2"
    assert selected.content_fingerprint == "d" * 64
    assert selected.provenance == "observed"
    assert [item.revision_id for item in rollup.predecessor_content] == ["baseline", "attempt-1"]
    assert rollup.predecessor_content[0].provenance == "attested"
    assert rollup.predecessor_content[0].packet_bytes is None
    assert rollup.predecessor_content[0].packet_digest is None
    assert rollup.predecessor_content[0].packet_revision is None
    assert len(rollup.usage_history) == 1
    assert rollup.known_totals["gateway"]["prompt_tokens"] == 13
    assert rollup.unknown_usage_contributors == 1
    assert rollup.totals_complete is False


def test_no_usage_history_is_a_false_flag_not_an_empty_tuple(tmp_path: Path) -> None:
    """`is False`, not falsy: an empty tuple crosses Temporal as a list and jams the roadmap."""
    packet = _packet_bytes("US1", "landed-1")
    story = dataclasses.replace(
        _story("US1", "landed-1", "a" * 64, provenance="observed", execution="epic-1"),
        packet_status="included",
        packet_bytes=packet,
        packet_digest=hashlib.sha256(packet).hexdigest(),
        packet_revision="landed-1",
    )
    rollup = resolve_spec_rollup(
        target=TARGET_A,
        spec_name=SPEC_NAME,
        spec_revision=SPEC_REVISION,
        spec_fingerprint=SPEC_FINGERPRINT,
        executions=({
            "execution_id": "epic-1",
            "target": TARGET_A,
            "spec_name": SPEC_NAME,
            "spec_revision": SPEC_REVISION,
            "spec_fingerprint": SPEC_FINGERPRINT,
            "stories": (story,),
            "usage": (),
        },),
    )
    assert rollup.usage_history == ()
    assert rollup.totals_complete is False

    result = export_spec_rollup(rollup, output=tmp_path / "rollup.zip")
    manifest = verify_spec_rollup(result.archive)
    assert {item["status"] for item in manifest["completeness"].values()} == {"included"}
    assert result.complete is False
    with zipfile.ZipFile(result.archive) as archive:
        assert json.loads(archive.read("report.md"))["totals_complete"] is False


@pytest.mark.parametrize("target, label", [("/home/private/alice/one", "one"), (TARGET_A, TARGET_A)])
def test_a_rollup_names_its_target_and_never_a_host_path(tmp_path: Path, target: str, label: str) -> None:
    rollup = resolve_spec_rollup(
        target=target,
        spec_name=SPEC_NAME,
        spec_revision=SPEC_REVISION,
        spec_fingerprint=SPEC_FINGERPRINT,
        executions=({
            "execution_id": "epic-1",
            "target": target,
            "spec_name": SPEC_NAME,
            "spec_revision": SPEC_REVISION,
            "spec_fingerprint": SPEC_FINGERPRINT,
            "stories": (_story("US1", "landed-1", "a" * 64, provenance="observed", execution="epic-1"),),
        },),
    )
    result = export_spec_rollup(rollup, output=tmp_path / "rollup.zip")
    assert result.manifest["target"] == verify_spec_rollup(result.archive)["target"] == label
    with zipfile.ZipFile(result.archive) as archive:
        assert all(b"/home/" not in archive.read(name) for name in archive.namelist())


def test_cross_target_same_spec_name_is_excluded_and_ambiguous_selection_refused() -> None:
    target_a = {
        "execution_id": "epic-a",
        "target": TARGET_A,
        "spec_name": SPEC_NAME,
        "spec_revision": SPEC_REVISION,
        "spec_fingerprint": SPEC_FINGERPRINT,
        "stories": (_story("US1", "one-a", "a" * 64, provenance="observed", execution="epic-a"),),
        "usage": (),
    }
    target_b = {
        "execution_id": "epic-b",
        "target": TARGET_B,
        "spec_name": SPEC_NAME,
        "spec_revision": SPEC_REVISION,
        "spec_fingerprint": SPEC_FINGERPRINT,
        "stories": (_story("US1", "one-b", "b" * 64, provenance="observed", execution="epic-b"),),
        "usage": (),
    }
    rollup = resolve_spec_rollup(
        target=TARGET_A,
        spec_name=SPEC_NAME,
        spec_revision=SPEC_REVISION,
        spec_fingerprint=SPEC_FINGERPRINT,
        executions=(target_a, target_b),
        selections={"US1": "one-a"},
    )
    assert rollup.included_executions == ("epic-a",)
    assert rollup.excluded_executions == (("epic-b", "target-mismatch"),)

    with pytest.raises(RollupError, match="ambiguous US1 selection"):
        resolve_spec_rollup(
            target=TARGET_A,
            spec_name=SPEC_NAME,
            spec_revision=SPEC_REVISION,
            spec_fingerprint=SPEC_FINGERPRINT,
            executions=(
                target_a,
                {
                    **target_a,
                    "execution_id": "epic-a2",
                    "stories": (
                        _story(
                            "US1", "one-a2", "c" * 64, provenance="observed", execution="epic-a2"
                        ),
                    ),
                },
            ),
        )


def test_missing_child_packet_propagates_a_named_gap_while_complete_content_verifies(
    tmp_path: Path,
) -> None:
    complete = _packet_bytes("org/one:packet/US1", "landed")
    partial = _packet_bytes("org/one:packet/US2", "partial", complete=False)
    story0 = _story("US1", "landed", "a" * 64, provenance="observed", execution="epic-1")
    story1 = _story("US2", "partial", "b" * 64, provenance="observed", execution="epic-1")
    story2 = _story("US3", "missing", "c" * 64, provenance="observed", execution="epic-1")
    story0 = dataclasses.replace(
        story0,
        packet_bytes=complete,
        packet_digest=hashlib.sha256(complete).hexdigest(),
        packet_revision="landed",
        packet_status="included",
    )
    story1 = dataclasses.replace(
        story1,
        packet_bytes=partial,
        packet_digest=hashlib.sha256(partial).hexdigest(),
        packet_revision="partial",
        packet_status="included",
    )
    story2 = dataclasses.replace(story2, packet_status="missing")
    rollup = resolve_spec_rollup(
        target=TARGET_A,
        spec_name=SPEC_NAME,
        spec_revision=SPEC_REVISION,
        spec_fingerprint=SPEC_FINGERPRINT,
        executions=({
            "execution_id": "epic-1",
            "target": TARGET_A,
            "spec_name": SPEC_NAME,
            "spec_revision": SPEC_REVISION,
            "spec_fingerprint": SPEC_FINGERPRINT,
            "stories": (story0, story1, story2),
            "usage": (),
        },),
    )
    output = tmp_path / "spec.zip"
    result = export_spec_rollup(rollup, output=output)
    assert result.complete is False
    completeness = result.manifest["completeness"]
    assert completeness["stories/US1.zip"]["status"] == "included"
    assert completeness["stories/US2.zip"]["status"] == "partial"
    assert completeness["stories/US3.zip"]["status"] == "missing"
    assert "stories/US3.zip" not in result.manifest["entries"]


def test_selection_for_an_absent_story_is_named_rather_than_inferred(tmp_path: Path) -> None:
    executions = ({
        "execution_id": "epic-1",
        "target": TARGET_A,
        "spec_name": SPEC_NAME,
        "spec_revision": SPEC_REVISION,
        "spec_fingerprint": SPEC_FINGERPRINT,
        "stories": (_story("US1", "landed", "a" * 64, provenance="observed", execution="epic-1"),),
        "usage": (),
    },)
    with pytest.raises(RollupError, match="unknown selection target: US2"):
        resolve_spec_rollup(
            target=TARGET_A,
            spec_name=SPEC_NAME,
            spec_revision=SPEC_REVISION,
            spec_fingerprint=SPEC_FINGERPRINT,
            executions=executions,
            selections={"US2": "missing"},
        )


def test_nested_packets_are_portable_and_checked_without_factory_state(tmp_path: Path) -> None:
    subject = "org/one:packet/US1"
    packet = _packet_bytes(subject, "landed")
    story = _story("US1", "landed", "a" * 64, provenance="observed", execution="epic-1")
    story = dataclasses.replace(
        story,
        packet_bytes=packet,
        packet_digest=hashlib.sha256(packet).hexdigest(),
        packet_revision="landed",
        packet_status="included",
    )
    rollup = resolve_spec_rollup(
        target=TARGET_A,
        spec_name=SPEC_NAME,
        spec_revision=SPEC_REVISION,
        spec_fingerprint=SPEC_FINGERPRINT,
        executions=({
            "execution_id": "epic-1",
            "target": TARGET_A,
            "spec_name": SPEC_NAME,
            "spec_revision": SPEC_REVISION,
            "spec_fingerprint": SPEC_FINGERPRINT,
            "stories": (story,),
            "usage": (),
        },),
    )
    output = tmp_path / "spec.zip"
    result = export_spec_rollup(rollup, output=output)
    repeated = tmp_path / "repeated.zip"
    repeated_result = export_spec_rollup(rollup, output=repeated)
    assert repeated_result.content_digest == result.content_digest
    assert output.read_bytes() == repeated.read_bytes()
    manifest = verify_spec_rollup(output)
    nested_name = "stories/US1.zip"
    nested = output.parent / "US1.zip"
    nested.write_bytes(result.nested_bytes[nested_name])
    assert verify_packet(nested)["subject"] == subject
    assert manifest["selected_revisions"]["US1"] == "landed"
    assert manifest["entries"][nested_name]["sha256"] == hashlib.sha256(packet).hexdigest()


def test_child_packet_revision_is_checked_offline(tmp_path: Path) -> None:
    packet = _packet_bytes("org/one:packet/US1", "other")
    story = dataclasses.replace(
        _story("US1", "landed", "a" * 64, provenance="observed", execution="epic-1"),
        packet_bytes=packet,
        packet_digest=hashlib.sha256(packet).hexdigest(),
        packet_revision="landed",
    )
    rollup = resolve_spec_rollup(
        target=TARGET_A,
        spec_name=SPEC_NAME,
        spec_revision=SPEC_REVISION,
        spec_fingerprint=SPEC_FINGERPRINT,
        executions=({
            "execution_id": "epic-1",
            "target": TARGET_A,
            "spec_name": SPEC_NAME,
            "spec_revision": SPEC_REVISION,
            "spec_fingerprint": SPEC_FINGERPRINT,
            "stories": (story,),
            "usage": (),
        },),
    )
    output = tmp_path / "spec.zip"
    with pytest.raises(PacketError, match="nested packet revision mismatch: US1"):
        export_spec_rollup(rollup, output=output)
    assert not output.exists()


def test_cli_builds_a_spec_rollup_from_explicit_rows_without_head_or_clock(
    tmp_path: Path,
) -> None:
    packet = _packet_bytes("org/one:packet/US1", "landed")
    source = {
        "executions": [
            {
                "execution_id": "epic-1",
                "target": TARGET_A,
                "spec_name": SPEC_NAME,
                "spec_revision": SPEC_REVISION,
                "spec_fingerprint": SPEC_FINGERPRINT,
                "stories": [
                    {
                        "node_id": "US1",
                        "revision_id": "landed",
                        "content_fingerprint": "a" * 64,
                        "provenance": "observed",
                        "execution_id": "epic-1",
                        "packet_id": "packet-US1",
                        "packet_revision": "landed",
                        "packet_digest": hashlib.sha256(packet).hexdigest(),
                        "packet_status": "included",
                        "packet_base64": base64.b64encode(packet).decode("ascii"),
                    }
                ],
                "usage": [
                    {
                        "invocation_id": "failed-builder",
                        "source_id": "gateway:row-1",
                        "source": "gateway",
                        "builder_or_judge": "builder",
                        "metrics": {
                            "prompt_tokens": 13,
                            "completion_tokens": None,
                            "request_count": None,
                            "spend_usd": None,
                        },
                        "metrics_complete": False,
                    }
                ],
            }
        ]
    }
    input_path = tmp_path / "rollup.json"
    input_path.write_text(json.dumps(source), encoding="utf-8")
    output = tmp_path / "spec.zip"
    code, stdout, error = _run(
        "attestation", "rollup", "--input", str(input_path), "--output", str(output),
        "--target", TARGET_A, "--spec-name", SPEC_NAME,
        "--spec-revision", SPEC_REVISION, "--spec-fingerprint", SPEC_FINGERPRINT,
        "--selection", "US1=landed",
    )
    assert code == 0, error
    document = json.loads(stdout)
    assert document["rollup"]["selected_content"][0]["revision_id"] == "landed"
    assert document["rollup"]["totals_complete"] is False
    assert document["rollup"]["unknown_usage_contributors"] == 1
    manifest = verify_spec_rollup(output)
    assert manifest["target"] == TARGET_A
    assert manifest["selected_revisions"] == {"US1": "landed"}
