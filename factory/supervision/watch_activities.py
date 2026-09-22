"""Side-effect seams for the durable quiet-watch core."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from temporalio import activity

from factory.supervision.watch import (
    ObservationEnvelope,
    ObservationPage,
    ObservationRequest,
    ObservationSource,
    TickResult,
    run_watch_loop,
)


@dataclass(frozen=True)
class WatchTickInput:
    """The explicit identities and durable path used by one observation tick."""

    journal_path: str
    epic_id: str
    node_id: str
    target: str
    consumer_id: str
    consumer_generation: int
    work_generation: int
    observed_at: str


class EpicStatusObservationSource(ObservationSource):
    """One typed `epic_status` query; it never scans history or a bundle."""

    def __init__(self, client: Any, *, epic_id: str, node_id: str, target: str) -> None:
        self.client = client
        self.epic_id = epic_id
        self.node_id = node_id
        self.target = target
        self.source_id = f"temporal:{epic_id}:{node_id}"

    async def read(self, request: ObservationRequest) -> ObservationPage:
        try:
            status = await asyncio.wait_for(
                self.client.get_workflow_handle(self.epic_id).query("epic_status"),
                request.deadline_seconds,
            )
        except TimeoutError:
            return ObservationPage(
                (),
                request.cursor,
                False,
                False,
                f"bounded read ran past {request.deadline_seconds} seconds",
            )
        node = status.nodes.get(self.node_id)
        if node is None:
            return ObservationPage((), request.cursor, True, False, f"node {self.node_id} is absent")
        state = {
            key: value
            for key, value in {
                "status": node.state,
                "urgency": "high" if node.awaiting_operator else "normal",
                "completion": node.state == "MERGED",
            }.items()
            if value is not None
        }
        envelope = ObservationEnvelope(
            schema_version=1,
            source_id=self.source_id,
            cursor=request.cursor or self.initial_cursor,
            target=self.target,
            consumer_id=self.node_id,
            consumer_generation=1,
            work_generation=1,
            state=state,
            evidence_references=(f"status:{self.epic_id}", f"node:{self.node_id}"),
        )
        return ObservationPage((envelope,), request.cursor, True)


async def observe_watch_tick(
    request: WatchTickInput,
    *,
    source: ObservationSource,
) -> TickResult:
    """Perform one bounded tick; the source is the process-owned activity seam."""

    if source.target != request.target:
        raise ValueError("observation source target does not match the declared target")
    return await run_watch_loop(
        path=Path(request.journal_path),
        source=source,
        consumer_id=request.consumer_id,
        consumer_generation=request.consumer_generation,
        work_generation=request.work_generation,
        now=datetime.fromisoformat(request.observed_at),
    )


@activity.defn
async def observe_watch_activity(request: WatchTickInput) -> TickResult:
    """Perform the production activity through its one explicit typed query."""

    return await observe_watch_tick(
        request,
        source=EpicStatusObservationSource(
            activity.client(),
            epic_id=request.epic_id,
            node_id=request.node_id,
            target=request.target,
        ),
    )
