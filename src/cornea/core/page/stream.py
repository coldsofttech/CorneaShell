"""The Server-Sent Events route that carries the event bus to the page."""

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from cornea.core.events import EventBus
from cornea.core.window.window import EVENT_NAME

KEEPALIVE = 15.0
"""Seconds of silence before a comment is sent, so an idle connection is not cut."""

router = APIRouter(tags=["events"])


@router.get("/events", include_in_schema=False)
async def events(
    request: Request, topic: Annotated[list[str] | None, Query(max_length=32)] = None
) -> StreamingResponse:
    """Stream published events: one ``event: <topic>`` and ``data: <json>`` frame each.

    ``?topic=a&topic=b`` limits it to those topics; without it every topic is sent.
    """
    names = frozenset(topic) if topic else None
    if names and not all(EVENT_NAME.match(name) and len(name) <= 100 for name in names):
        raise HTTPException(status_code=422, detail="topic names look like 'export-progress'")
    bus: EventBus = request.app.state.events
    subscription = bus.subscribe(names)

    async def frames() -> AsyncIterator[bytes]:
        try:
            yield b"retry: 2000\n: connected\n\n"
            while True:
                try:
                    name, payload = await asyncio.wait_for(subscription.get(), KEEPALIVE)
                except TimeoutError:
                    yield b": keepalive\n\n"
                    continue
                yield b"event: " + name.encode() + b"\ndata: " + payload + b"\n\n"
        finally:
            subscription.close()

    return StreamingResponse(
        frames(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
