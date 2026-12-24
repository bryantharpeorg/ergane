"""The `escalations` noun: what is waiting on the operator, across every epic.

041-US2, FR-008. `ergane build resolve <epic>` already lists one epic's pending
*rows*; this is the other question — "what is waiting on me" — and it is
deliberately not the same read. It asks Temporal which `EscalationWorkflow`s are
running and asks each one what it wants, because an escalation is a workflow now
and a row is only its evidence.

The difference is not academic. A store scrape gets it wrong in both directions
against the live store: it lists fourteen rows whose nodes finished over a week
ago, and it hides an escalation a human is still waiting on whenever some
channel settled its row out of band.

`show` reads one row all the same, because what it prints is the page: what
failed, and what each button does. That is written once, when the escalation is
raised, and a workflow does not carry it.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from typing import Any, Sequence

from factory.cli.errors import EXIT_OK, EXIT_TRANSPORT, OperatorError
from factory.cli.expiry import expiry_phrase, seconds_left
from factory.cli.nouns import Noun
from factory.cli.verification_store import existing_verification_store, store_reading
from factory.escalation import client as escalation_reader
from factory.escalation.workflow import OpenEscalation
from factory.notify.messages import escalation_message
from factory.verify.models import EscalationRecord
from factory.verify.store import connect_readonly, get_escalation


def render(open_now: Sequence[OpenEscalation], now: datetime) -> str:
    """Two lines per escalation: what is asked, and what not answering does.

    The first says what to answer, about what, and until when. The second says
    what may be pressed, that the node waits for it, and what silence applies.

    A renderer, so the clock is the caller's: `now` is what the time left is
    measured from.
    """
    if not open_now:
        return "no open escalations"

    id_width = max(len(item.escalation_id) for item in open_now)
    where_width = max(len(f"{item.epic_id}/{item.node_id}") for item in open_now)
    return "\n".join(
        f"{item.escalation_id.ljust(id_width)}  "
        f"{f'{item.epic_id}/{item.node_id}'.ljust(where_width)}  "
        f"expires {expiry_phrase(item.expires_at, now)}  {item.question}\n"
        f"  {_standing(item)}"
        for item in open_now
    )


def _standing(item: OpenEscalation) -> str:
    """What one page waits for. An older worker leaves out what it does not know."""
    standing = "the node waits for the answer"
    if item.default_choice:
        standing += f", and silence applies {item.default_choice}"
    if item.choices:
        standing = f"choices: {', '.join(item.choices)}; {standing}"
    return standing


def list_command(args: argparse.Namespace) -> int:
    """Read every open escalation from the workflows that are holding them."""
    return asyncio.run(_list(as_json=args.as_json))


async def _list(*, as_json: bool) -> int:
    # Resolved through the package seam rather than an import of its own: the
    # dispatcher `exec_module`s this file on every invocation, so a patch on the
    # module a test imported would never reach the function argparse calls.
    from factory.cli.nouns import _open_client

    client = await _open_client()
    open_now = await escalation_reader.open_escalations(client)

    now = datetime.now(timezone.utc)
    if as_json:
        print(
            json.dumps(
                [
                    {
                        **dataclasses.asdict(item),
                        "seconds_left": seconds_left(item.expires_at, now),
                    }
                    for item in open_now
                ],
                indent=2,
            )
        )
    else:
        print(render(open_now, now))
    return EXIT_OK


def show_command(args: argparse.Namespace) -> int:
    """Print one escalation as its page words it, and whether it was answered."""
    path = existing_verification_store()
    try:
        with closing(connect_readonly(path)) as conn:
            record = get_escalation(conn, args.escalation_id)
    except sqlite3.Error as error:
        raise OperatorError(
            f"cannot read escalation '{args.escalation_id}' from {path}: {error}",
            EXIT_TRANSPORT,
        ) from error
    if record is None:
        raise OperatorError(
            f"escalation '{args.escalation_id}' is not on record ({store_reading(path)})"
        )
    print(f"{escalation_message(record)}\n\n{_answer_line(record)} ({store_reading(path)})")
    return EXIT_OK


def _answer_line(record: EscalationRecord) -> str:
    """Last, so that a finished escalation does not end on its buttons."""
    if record.resolution is None:
        return (
            "no answer is recorded; `ergane escalations list` says whether one is "
            "still waited for"
        )
    settled = getattr(record.resolution, "value", record.resolution)
    return f"already settled as {settled} at {record.resolved_at}; pressing changes nothing"


def add_parser(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "escalations",
        help="what is waiting on you",
        description=(
            "Read the escalations a human still has to answer, sourced from "
            "the workflows holding them open rather than from the store, or one "
            "escalation's page, from the store."
        ),
    )
    commands = parser.add_subparsers(dest="command", required=True)

    listing = commands.add_parser(
        "list", help="every open escalation, with its question and its deadline"
    )
    listing.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="print the escalations as JSON instead of the human view",
    )
    listing.set_defaults(run=list_command)

    show = commands.add_parser(
        "show", help="one escalation as it was paged, with what each choice does"
    )
    show.add_argument("escalation_id", help="the id `ergane escalations list` prints")
    show.set_defaults(run=show_command)


NOUN = Noun(
    name="escalations",
    summary="what is waiting on you",
    order=35,
    add_parser=add_parser,
)
