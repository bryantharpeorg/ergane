"""The `questions` noun: what agents have asked and nobody has answered.

`ergane build answer <epic>` lists one epic's questions, and the same verb with
an id and a text answers one. A permission rule that matches how a command
starts therefore cannot allow the read alone. This noun is the read: it has one
verb, it takes no question id, and it signals nothing.

It starts from the running workflows rather than from the pending rows, as
`escalations` does and for the reason given there.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
from datetime import datetime, timezone
from typing import Any, Sequence

from factory.cli.errors import EXIT_OK
from factory.cli.expiry import expiry_phrase, seconds_left
from factory.cli.nouns import Noun
from factory.cli.verification_store import verification_store_path
from factory.escalation import client as question_reader
from factory.escalation.client import OpenQuestion


def render(open_now: Sequence[OpenQuestion], now: datetime) -> str:
    """Each question's own line, then its whole text indented under it."""
    if not open_now:
        return "no open questions"

    lines: list[str] = []
    for item in open_now:
        if item.question is None:
            lines.append(item.question_id)
        else:
            lines.append(
                f"{item.question_id}  {item.epic_id}/{item.node_id}  "
                f"attempt {item.attempt}  "
                f"expires {expiry_phrase(item.expires_at or '', now)}"
            )
            lines += [f"  {line}" for line in item.question.splitlines()]
        if item.note is not None:
            lines.append(f"  {item.note}")
    return "\n".join(lines)


def list_command(args: argparse.Namespace) -> int:
    """Read every question a running workflow is waiting on."""
    return asyncio.run(_list(as_json=args.as_json))


async def _list(*, as_json: bool) -> int:
    # Resolved through the package seam rather than an import of its own: the
    # dispatcher `exec_module`s this file on every invocation, so a patch on the
    # module a test imported would never reach the function argparse calls.
    from factory.cli.nouns import _open_client

    client = await _open_client()
    open_now = await question_reader.open_questions(client, verification_store_path())

    now = datetime.now(timezone.utc)
    if as_json:
        print(
            json.dumps(
                [
                    {
                        **dataclasses.asdict(item),
                        "seconds_left": seconds_left(item.expires_at or "", now),
                    }
                    for item in open_now
                ],
                indent=2,
            )
        )
    else:
        print(render(open_now, now))
    return EXIT_OK


def add_parser(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "questions",
        help="what agents have asked and nobody has answered",
        description=(
            "Read the questions agents are parked on, across every epic. "
            "Read-only: answer one with `ergane answer` or `ergane build answer`."
        ),
    )
    commands = parser.add_subparsers(dest="command", required=True)

    listing = commands.add_parser(
        "list", help="every open question, with its text and its deadline"
    )
    listing.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="print the questions as JSON instead of the human view",
    )
    listing.set_defaults(run=list_command)


NOUN = Noun(
    name="questions",
    summary="what agents have asked and nobody has answered",
    order=36,
    add_parser=add_parser,
)
