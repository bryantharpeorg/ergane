"""The `operator` noun: run the session scripts the installed ergane carries."""

from __future__ import annotations

import argparse
from typing import Any

from factory.cli.nouns import Noun
from factory.cli.operator_hooks import install_command
from factory.cli.operator_run import SCRIPTS, run_command


def add_parser(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "operator",
        help="run the operator's packaged session scripts",
        description=(
            "Run the brief, the session hook or rows.py packaged with this "
            "ergane, so a repository's hooks need no Ergane checkout."
        ),
    )
    verbs = parser.add_subparsers(dest="verb", required=True)
    runner = verbs.add_parser(
        "run",
        help="run one packaged operator script as isolated source",
        description=(
            "Run one of rows, session-brief or session-hook from the installed "
            "package, or from operator/ beside it in an editable install, under "
            "this CLI's own interpreter."
        ),
    )
    runner.add_argument("script", help=f"one of {', '.join(SCRIPTS)}")
    runner.add_argument("script_args", nargs=argparse.REMAINDER, metavar="ARGS")
    runner.set_defaults(run=run_command)
    installer = verbs.add_parser(
        "install",
        help="record a repository and write its operator hooks",
        description=(
            "Record a repository as an operator repository and write the six "
            "SessionStart, UserPromptSubmit, Stop and SessionEnd hooks that run "
            "this ergane's packaged operator scripts."
        ),
    )
    installer.add_argument("path", help="the repository to wire")
    installer.add_argument("--by", required=True, help="who runs the install")
    installer.set_defaults(run=install_command)


NOUN = Noun(
    name="operator",
    summary="run the packaged operator scripts, or wire a repository to them",
    order=46,
    add_parser=add_parser,
)