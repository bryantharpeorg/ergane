"""Local, read-only factory preflights.

``ergane check output`` is intentionally a thin CLI over the production output
check.  Its inputs are explicit because an implementer must measure the pinned
base, write scope, and refusal threshold the workflow will use, not values
re-derived from a moving checkout or a locally edited manifest.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from factory.cli.errors import EXIT_OK, EXIT_USER, OperatorError
from factory.config import WriteScope
from factory.verify.diffcheck import WorktreeMissingError, check_output
from factory.verify.models import OutputCheck


def _positive_bytes(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("must be an integer") from error
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return parsed


def add_check_parser(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "check",
        help="run local factory preflights",
        description="Run read-only checks with the factory's exact inputs.",
    )
    verbs = parser.add_subparsers(dest="verb", required=True)
    output = verbs.add_parser(
        "output",
        help="measure output size, hygiene, and proof of work",
        description=(
            "Run the same output check as verification. Base ref, write scope, "
            "and refusal limit are required so no input is inferred differently. "
            "One difference: this counts every file whole, also those the landing "
            "branch lists under `generated_paths`."
        ),
    )
    output.add_argument(
        "worktree",
        nargs="?",
        default=".",
        help="worktree to inspect (default: current directory)",
    )
    output.add_argument("--base-ref", required=True, help="pinned attempt base ref")
    output.add_argument(
        "--write-scope",
        required=True,
        choices=[scope.value for scope in WriteScope],
        help="attempt write scope",
    )
    output.add_argument(
        "--diff-size-limit",
        required=True,
        type=_positive_bytes,
        metavar="BYTES",
        help="pinned hard refusal threshold in bytes",
    )
    output.add_argument(
        "--expected-artifact",
        action="append",
        default=[],
        metavar="PATH",
        help="expected artifact path (repeatable; read scope)",
    )
    output.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="emit machine-readable evidence",
    )
    output.set_defaults(run=output_check_command)
    return parser


def output_check_command(args: argparse.Namespace) -> int:
    worktree = Path(args.worktree).resolve()
    try:
        result = check_output(
            worktree,
            WriteScope(args.write_scope),
            expected_artifacts=list(args.expected_artifact),
            base_ref=args.base_ref,
            diff_size_limit=args.diff_size_limit,
        )
    except WorktreeMissingError as error:
        raise OperatorError(str(error), code=EXIT_USER) from error

    if args.as_json:
        document = {
            "worktree": str(worktree),
            "base_ref": args.base_ref,
            "diff_size_limit": args.diff_size_limit,
            "result": asdict(result),
        }
        print(json.dumps(document, indent=2, sort_keys=True))
    else:
        print(_render_output(result, diff_size_limit=args.diff_size_limit))
    return EXIT_OK if result.passed else EXIT_USER


def _render_output(result: OutputCheck, *, diff_size_limit: int) -> str:
    lines = [
        f"output: {'PASS' if result.passed else 'FAIL'}",
        f"has_diff: {'yes' if result.has_diff else 'no'}",
        "patch_bytes: "
        + (
            str(result.abridgement.total_bytes)
            if result.abridgement is not None
            else "not measured"
        ),
        f"limit_bytes: {diff_size_limit}",
    ]
    if result.artifacts_present is not None:
        lines.append(
            f"artifacts_present: {'yes' if result.artifacts_present else 'no'}"
        )
    if result.hygiene_violations:
        lines.append("hygiene_refusals:")
        lines.extend(
            f"  {violation.path}: {violation.rule}"
            for violation in result.hygiene_violations
        )
    if result.size_warning is not None:
        warning = result.size_warning
        lines.append(
            f"size_warning: {warning.total_bytes} > {warning.preferred_bytes} preferred bytes"
        )
        lines.append("largest_files:")
        lines.extend(
            f"  {entry.path}: {entry.size_bytes} bytes"
            for entry in warning.largest_files
        )
    if result.size_refusal is not None:
        refusal = result.size_refusal
        lines.append(
            f"size_refusal: {refusal.total_bytes} > {refusal.limit_bytes} bytes"
        )
        lines.append(f"measured_from_base: {refusal.base_sha or 'not recorded'}")
        lines.append("largest_files:")
        lines.extend(
            f"  {entry.path}: {entry.size_bytes} bytes"
            for entry in refusal.largest_files
        )
    if not result.passed and not result.has_diff and result.write_scope != "read":
        lines.append("reason: no diff from the pinned base")
    if (
        not result.passed
        and result.write_scope == "read"
        and result.artifacts_present is not True
    ):
        lines.append("reason: expected artifacts are absent or empty")
    return "\n".join(lines)
