"""The `engine` noun: `ergane engine install` and `ergane engine upgrade`.

Thin on purpose. `install` is the second half of `ergane install`, and lives
beside it in `factory.cli.install`. For `upgrade`, the drain decision, the
project resolution and the docker orchestration live in
`factory.supervision.engine_upgrade`, so they can be tested without a CLI
boundary and without a docker daemon.  Noun discovery re-executes this file, so
it holds no state.

Ordered after `worker`: both verbs manage the engine, but `worker` is the
native systemd tier and `engine` is the container tier.
"""

from __future__ import annotations

import argparse
from typing import Any

from factory.cli.errors import EXIT_OK, EXIT_USER, OperatorError, run_cli
from factory.cli.nouns import Noun
from factory.supervision.engine_upgrade import UpgradeReport, upgrade


def _install(args: argparse.Namespace) -> int:
    from factory.cli.install import engine_install_command

    return engine_install_command(args.engine_image)


def _upgrade(args: argparse.Namespace) -> int:
    try:
        report = upgrade(force=args.force)
    except OperatorError:
        raise
    for note in report.notes:
        print(note)
    if report.findings:
        from factory.controlplane.verify import render_findings

        print("")
        print("verification of the new engine:")
        print(render_findings(list(report.findings)))
    return EXIT_USER if report.degraded else EXIT_OK


def add_parser(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "engine",
        help="manage the engine container",
        description=(
            "Commands for the container-tier engine. "
            "`install` brings it up from the answers `ergane install` saved. "
            "`upgrade` drains the running engine, starts the pinned CLI image, "
            "and verifies through it."
        ),
    )
    verbs = parser.add_subparsers(dest="verb", required=True)

    installer = verbs.add_parser(
        "install",
        help="bring the engine container up from the answers already saved",
        description=(
            "Generate the engine container's project from the control-plane config "
            "and persona registry `ergane install` saved, bring it up, and verify "
            "through it, without asking the interview again. For an install that "
            "saved its answers and then stopped. Refused, with nothing written, "
            "when either file is missing or unusable, when the container cannot run "
            "on this host, or when the engine is already running."
        ),
    )
    installer.add_argument(
        "--engine-image",
        metavar="REF",
        help=(
            "run this image, one you built from the engine's own, instead of "
            "building that; an image the project already names is kept without it"
        ),
    )
    installer.set_defaults(run=lambda args: run_cli(lambda: _install(args)))

    upgrader = verbs.add_parser(
        "upgrade",
        help="upgrade the engine container to this CLI's pinned image version",
        description=(
            "Stop the running engine container, start the image that matches this "
            "CLI version, and run the install --verify battery through it. Refused "
            "while any epic is in flight unless `--force` is passed, because "
            "stopping the engine mid-epic strands the attempt it is running."
        ),
    )
    upgrader.add_argument(
        "--force",
        action="store_true",
        help="proceed even when an epic is in flight",
    )
    upgrader.set_defaults(run=lambda args: run_cli(lambda: _upgrade(args)))


NOUN = Noun(
    name="engine",
    summary="manage the engine container",
    order=7,
    add_parser=add_parser,
)
