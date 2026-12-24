"""Attestation packet reads, landed CI intake, and offline verification."""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
from pathlib import Path
from typing import Mapping

from factory.activities.attestation_activities import FinalizeAttemptPacketInput, finalize_attempt_packet
from factory.attestation.journal import read_packet, read_packet_evidence, read_packets
from factory.attestation.rollup import (
    RollupError,
    SpecRollup,
    StoryRevision,
    UsageRecord,
    resolve_spec_rollup,
)

from factory.attestation.spec_rollup import roll_up_spec

from factory.attestation.archive import (
    PacketError,
    export_packet,
    export_spec_rollup,
    show_subject,
    verify_packet,
    verify_spec_rollup,
)
from factory.supervision.readiness_receipt import render_receipt_text
from factory.attestation.attachments import attach_attachment
from factory.attestation.intake import IntakeUnfinished, collect_landed_evidence, promised_evidence
from factory.cli.errors import EXIT_OK, OperatorError
from factory.cli.nouns import Noun
from factory.mergequeue.forge import ForgeError, resolve_forge_for_repo
from factory.verify.factory_yaml import load_factory_config_with_name, load_packet_policy, parse_factory_config
from factory.workgraph.landed import landed_facts
from factory.workgraph.worktree import WorktreeError, landing_branch


def add_attestation_parser(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "attestation",
        help="inspect and verify local audit packets",
        description="Read retained packets or collect landed CI evidence through the target's forge.",
    )
    verbs = parser.add_subparsers(dest="verb", required=True)

    show = verbs.add_parser("show", help="show one explicit subject")
    show.add_argument("--root", type=Path, required=True)
    show.add_argument("--subject", required=True)
    show.add_argument(
        "--revision",
        help="a launch outcome, or the tested revision of a judge's evaluation; required when the subject has "
        "several launches, and the refusal lists what it accepts. Not the packet revision `status` prints",
    )
    show.add_argument("--format", choices=("json", "text"), default="json")
    show.set_defaults(run=_show_command)

    attach = verbs.add_parser("attach", help="attach local report bytes to a subject revision")
    attach.add_argument("--root", type=Path, required=True)
    attach.add_argument("--policy", type=Path, required=True)
    attach.add_argument("--subject", required=True)
    attach.add_argument("--subject-revision", required=True)
    attach.add_argument("--tested-revision", required=True)
    attach.add_argument("--run-id", required=True)
    attach.add_argument("--delivery-id", required=True)
    attach.add_argument("--producer", required=True)
    attach.add_argument("--submitter", required=True)
    attach.add_argument("--claimed-status", required=True)
    attach.add_argument("--content-digest", required=True)
    attach.add_argument("--category", required=True)
    attach.add_argument("--relationship", required=True)
    attach.add_argument("--attempted-revision")
    attach.add_argument("--landed-revision")
    attach.add_argument("--file", type=Path, required=True)
    attach.set_defaults(run=_attach_command)

    intake = verbs.add_parser("intake", help="collect retained CI evidence for landed stories")
    intake.add_argument("spec_dir", type=Path)
    intake.add_argument("--root", type=Path, required=True)
    intake.add_argument("--target-repo", type=Path, required=True)
    intake.add_argument("--target")
    intake.add_argument("--story", action="append", default=[])
    intake.set_defaults(run=_intake_command)

    export = verbs.add_parser("export", help="export one subject as a ZIP packet")
    export.add_argument("--root", type=Path, required=True)
    export.add_argument("--subject", required=True)
    export.add_argument("--output", type=Path, required=True)
    export.add_argument(
        "--selector", action="append", default=[], metavar="GATE:PATH:DISPATCH:CAPTURE",
        help="carry only the gate artifacts named this way; without it, every one the newest verified attempt "
        "declared except the opaque ones",
    )
    export.add_argument("--strict", action="store_true")
    export.add_argument("--policy", type=Path)
    export.set_defaults(run=_export_command)

    verify = verbs.add_parser("verify", help="verify an archive without extracting it")
    verify.add_argument("archive", type=Path)
    verify.add_argument("--strict", action="store_true")
    verify.set_defaults(run=_verify_command)

    status = verbs.add_parser("status", help="show packet references")
    status.add_argument("--root", type=Path, required=True); status.add_argument("--target", required=True); status.add_argument("--epic", required=True)
    status.set_defaults(run=_status_command)

    # `--spec` would otherwise be an ambiguous abbreviation of the three
    # `--spec-*` options below, so only whole option names are accepted here.
    rollup = verbs.add_parser(
        "rollup", help="export a spec packet", allow_abbrev=False,
        description="Export a spec packet from its retained evidence (--spec), or from explicitly "
        "resolved execution rows (--input).",
    )
    source = rollup.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path, help="the execution rows to resolve, as a JSON document")
    source.add_argument("--spec", help="the spec to roll up from the evidence root, as `specs/<name>` or `<name>`")
    rollup.add_argument("--target-repo", help="with --spec: the target repository its stories landed in")
    rollup.add_argument("--root", type=Path, help="with --spec: the evidence root that holds the journal")
    rollup.add_argument("--output", type=Path, help="with --input: where to write the archive")
    rollup.add_argument("--target", help="the target; with --input it is required")
    rollup.add_argument("--spec-name")
    rollup.add_argument("--spec-revision")
    rollup.add_argument("--spec-fingerprint")
    rollup.add_argument("--selection", action="append", default=[], type=_parse_selection)
    rollup.set_defaults(run=_rollup_command)

    retry = verbs.add_parser("finalize", help="finalize retained packet evidence")
    retry.add_argument("--root", type=Path, required=True); retry.add_argument("--packet-id", required=True)
    retry.set_defaults(run=_finalize_command)
    return parser


def _show_command(args: argparse.Namespace) -> int:
    try:
        document = show_subject(args.root, args.subject, args.revision)
    except PacketError as error:
        raise OperatorError(str(error)) from error
    if args.format == "text":
        receipts = document["readiness_receipts"]["receipts"]
        if document["readiness_receipts"]["available"] is False:
            reason = document["readiness_receipts"]["unavailable_reason"]
            print(f"readiness receipts unavailable: {reason}")
        else:
            rendered = "\n".join(render_receipt_text(receipt) for receipt in receipts)
            print(rendered, end="")
    else:
        print(json.dumps(document, indent=2, sort_keys=True))
    return EXIT_OK


def _attach_command(args: argparse.Namespace) -> int:
    try:
        policy = parse_factory_config(args.policy.read_text(encoding="utf-8")).packet_policy
        record = attach_attachment(args.root / "attestation.db", {
            "subject": args.subject,
            "subject_revision": args.subject_revision,
            "tested_revision": args.tested_revision,
            "run_id": args.run_id,
            "delivery_id": args.delivery_id,
            "producer": args.producer,
            "submitter": args.submitter,
            "claimed_status": args.claimed_status,
            "content_digest": args.content_digest,
            "category": args.category,
            "relationship": args.relationship,
            "attempted_revision": args.attempted_revision,
            "landed_revision": args.landed_revision,
        }, args.file.read_bytes(), policy=policy)
    except (OSError, ValueError) as error:
        raise OperatorError(str(error)) from error
    print(json.dumps(record.__dict__, indent=2, sort_keys=True))
    return EXIT_OK


def _intake_command(args: argparse.Namespace) -> int:
    target_repo = Path(args.target_repo).resolve()
    target = args.target or str(target_repo)
    spec = Path(args.spec_dir).name
    try:
        policy = load_packet_policy(target_repo)
        if not policy.enabled or not policy.intake:
            raise OperatorError("packet intake requires packets enabled and intake rules declared")
        config, _ = load_factory_config_with_name(target_repo)
        facts = landed_facts(target_repo, spec, default_branch=landing_branch(target_repo), fetch=False)
        forge = resolve_forge_for_repo(repo_path=str(target_repo))
    except (OSError, ValueError, ForgeError, WorktreeError) as error:
        raise OperatorError(str(error)) from error
    selected = {story.lower() for story in args.story}
    refused = False
    for fact in sorted(facts.values(), key=lambda fact: int(fact.story_key[2:])):
        node = fact.story_key.lower()
        if selected and node not in selected:
            continue
        try:
            result = collect_landed_evidence(
                args.root, policy, forge, target=target, epic_id=spec, node_id=node,
                landed_revision=fact.commit, packet_id=f"{spec}:{node}:evidence:cli", forge_name=config.forge,
            )
            refused = refused or result.status == "refused"
            print(f"{fact.story_key}: {result.status} {result.revision or result.reason}")
        except (IntakeUnfinished, OSError, ValueError, ForgeError, PacketError) as error:
            refused = True
            print(f"{fact.story_key}: refused {error}")
    if refused:
        raise OperatorError("packet intake refused one or more stories")
    return EXIT_OK


def _parse_selector(value: str) -> tuple[str, str, str, str]:
    fields = value.split(":", 3)
    if len(fields) != 4 or any(not field for field in fields):
        raise argparse.ArgumentTypeError("selector must be GATE:PATH:DISPATCH:CAPTURE")
    return tuple(fields)


def _parse_selection(value: str) -> tuple[str, str]:
    fields = value.split("=", 1)
    if len(fields) != 2 or any(not field for field in fields):
        raise argparse.ArgumentTypeError("selection must be NODE=REVISION")
    return tuple(fields)


def _story(value: Mapping[str, object]) -> StoryRevision:
    fields = dict(value)
    packet_base64 = fields.pop("packet_base64", None)
    packet_bytes = None
    if packet_base64 is not None:
        try:
            packet_bytes = base64.b64decode(str(packet_base64), validate=True)
        except (ValueError, TypeError) as error:
            raise RollupError("packet_base64 is invalid") from error
        digest = fields.get("packet_digest")
        if digest and hashlib.sha256(packet_bytes).hexdigest() != str(digest):
            raise RollupError("packet digest mismatch")
    return StoryRevision(
        node_id=str(fields["node_id"]),
        revision_id=str(fields["revision_id"]),
        content_fingerprint=str(fields["content_fingerprint"]),
        provenance=str(fields["provenance"]),
        execution_id=str(fields["execution_id"]),
        packet_id=fields.get("packet_id"),
        packet_revision=fields.get("packet_revision"),
        packet_digest=fields.get("packet_digest"),
        packet_bytes=packet_bytes,
        packet_status=str(fields.get("packet_status", "included")),
    )


def _usage(value: Mapping[str, object]) -> UsageRecord:
    return UsageRecord(
        invocation_id=str(value["invocation_id"]),
        source_id=str(value["source_id"]),
        source=str(value["source"]),
        builder_or_judge=str(value["builder_or_judge"]),
        metrics=dict(value["metrics"]),
        metrics_complete=bool(value.get("metrics_complete", False)),
    )


def _rollup_summary(rollup: SpecRollup) -> dict[str, object]:
    return {
        "included_executions": list(rollup.included_executions),
        "excluded_executions": [list(item) for item in rollup.excluded_executions],
        "selection_policy": dict(rollup.selections),
        "selected_content": [
            {
                "node_id": story.node_id,
                "revision_id": story.revision_id,
                "content_fingerprint": story.content_fingerprint,
                "provenance": story.provenance,
            }
            for story in rollup.selected_content
        ],
        "predecessor_content": [
            {
                "node_id": story.node_id,
                "revision_id": story.revision_id,
                "content_fingerprint": story.content_fingerprint,
                "provenance": story.provenance,
            }
            for story in rollup.predecessor_content
        ],
        "usage_history": [
            {
                "invocation_id": record.invocation_id,
                "source_id": record.source_id,
                "source": record.source,
                "builder_or_judge": record.builder_or_judge,
                "metrics": dict(record.metrics),
                "metrics_complete": record.metrics_complete,
            }
            for record in rollup.usage_history
        ],
        "known_totals": rollup.known_totals,
        "unknown_usage_contributors": rollup.unknown_usage_contributors,
        "totals_complete": rollup.totals_complete,
    }


def _export_command(args: argparse.Namespace) -> int:
    selectors = [
        value if isinstance(value, tuple) else _parse_selector(value)
        for value in args.selector
    ]
    try:
        policy = (
            parse_factory_config(args.policy.read_text(encoding="utf-8")).packet_policy
            if args.policy else None
        )
        result = export_packet(
            args.root,
            args.subject,
            output=args.output,
            selectors=selectors or None,
            required_categories=policy.categories if policy and policy.require_complete else (),
            required_relationships=promised_evidence(policy) if policy and policy.require_complete else (),
            strict=args.strict or bool(policy and policy.require_complete),
        )
    except (OSError, PacketError, ValueError) as error:
        raise OperatorError(str(error)) from error
    print(json.dumps(result._asdict(), indent=2, sort_keys=True, default=lambda value: getattr(value, "_asdict", lambda: str(value))()))
    return EXIT_OK


def _verify_command(args: argparse.Namespace) -> int:
    try:
        manifest = verify_spec_rollup(args.archive, strict=args.strict)
    except (PacketError, RollupError) as error:
        raise OperatorError(str(error)) from error
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return EXIT_OK


def _status_command(args: argparse.Namespace) -> int:
    from factory.cli.nouns.build import stored_epic_id

    targeted = [packet for packet in read_packets(args.root / "attestation.db") if packet.target == args.target]
    # Packets are keyed on the bare spec name; `build status` prints `epic-` before it.
    epic_id = stored_epic_id(args.epic, lambda name: any(packet.epic_id == name for packet in targeted))
    packets = [packet for packet in targeted if packet.epic_id == epic_id]
    print(json.dumps([packet.__dict__ for packet in packets], indent=2, sort_keys=True))
    return EXIT_OK


def _finalize_command(args: argparse.Namespace) -> int:
    record = read_packet(args.root / "attestation.db", args.packet_id)
    if record is None:
        raise OperatorError(f"no packet {args.packet_id}")
    if record.status == "completed" or record.node_id == "_epic":
        print(json.dumps(record.__dict__, indent=2, sort_keys=True))
        return EXIT_OK
    evidence = read_packet_evidence(args.root / "attestation.db", record.evidence_id)
    # Without evidence there is no attempt to name, and finalizing reports exactly that gap.
    request = FinalizeAttemptPacketInput(record.packet_id, record.evidence_id, record.target, record.epic_id,
        record.node_id, evidence.attempt if evidence else 1, record.outcome, record.reason, root=str(args.root))
    published = asyncio.run(finalize_attempt_packet(request))
    record = published.record or record
    print(json.dumps(record.__dict__, indent=2, sort_keys=True))
    return EXIT_OK


def _rollup_command(args: argparse.Namespace) -> int:
    if args.spec is not None:
        return _rollup_from_evidence(args)
    if args.output is None or args.target is None:
        raise OperatorError("--input requires --output and --target")
    try:
        document = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(document, dict):
            raise RollupError("rollup input must be a JSON object")
        executions = [
            {
                **execution,
                "stories": tuple(_story(story) for story in execution.get("stories", ())),
                "usage": tuple(_usage(record) for record in execution.get("usage", ())),
            }
            for execution in document.get("executions", ())
        ]
        resolved = resolve_spec_rollup(
            target=args.target,
            spec_name=args.spec_name,
            spec_revision=args.spec_revision,
            spec_fingerprint=args.spec_fingerprint,
            executions=executions,
            selections=dict(args.selection),
        )
        result = export_spec_rollup(resolved, output=args.output)
    except (OSError, ValueError, KeyError, TypeError, PacketError, RollupError) as error:
        raise OperatorError(str(error)) from error
    print(json.dumps({
        "archive": str(result.archive),
        "revision": result.revision,
        "content_digest": result.content_digest,
        "complete": result.complete,
        "manifest": result.manifest,
        "rollup": _rollup_summary(resolved),
    }, indent=2, sort_keys=True))
    return EXIT_OK


def _rollup_from_evidence(args: argparse.Namespace) -> int:
    """The `--spec` branch of `rollup`: build the input from retained evidence."""
    if args.target_repo is None or args.root is None:
        raise OperatorError("--spec requires --target-repo and --root")
    if args.output is not None:
        raise OperatorError("--output does not apply to --spec: the archive is written under the evidence root")
    spec_dir = args.spec.removeprefix("specs/")
    try:
        rolled = roll_up_spec(args.root, args.target_repo, spec_dir, target=args.target)
    except (OSError, ValueError, KeyError, TypeError, PacketError, RollupError) as error:
        raise OperatorError(str(error)) from error
    print(json.dumps({
        "archive": str(rolled.export.archive),
        "revision": rolled.export.revision,
        "content_digest": rolled.export.content_digest,
        "complete": rolled.export.complete,
        "manifest": rolled.export.manifest,
        "rollup": _rollup_summary(rolled.rollup),
    }, indent=2, sort_keys=True))
    return EXIT_OK


NOUN = Noun(
    name="attestation",
    summary="attach, read, export, and verify audit packets",
    order=44,
    add_parser=add_attestation_parser,
)
