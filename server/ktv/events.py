import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse


class EventBus:
    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.subscribers: dict[asyncio.Event, set[str]] = {}
        self.router = APIRouter()
        self.router.add_api_route("/api/events", self.events, methods=["GET"])

    def notify(self, *topics: str) -> None:
        loop = self.loop
        if loop is not None:
            try:
                loop.call_soon_threadsafe(self.broadcast, topics)
            except RuntimeError:
                if not loop.is_closed():
                    raise

    def broadcast(self, topics: tuple[str, ...]) -> None:
        for wake, pending in self.subscribers.items():
            pending.update(topics)
            wake.set()

    async def stream(self) -> AsyncIterator[str]:
        wake = asyncio.Event()
        pending: set[str] = set()
        self.subscribers[wake] = pending
        try:
            yield "retry: 2000\nevent: sync\ndata: {}\n\n"
            while True:
                try:
                    await asyncio.wait_for(wake.wait(), timeout=15)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                chunk = "".join(f"event: {topic}\ndata: {{}}\n\n" for topic in sorted(pending))
                pending.clear()
                wake.clear()
                yield chunk
        finally:
            self.subscribers.pop(wake, None)

    async def events(self) -> StreamingResponse:
        return StreamingResponse(self.stream(), media_type="text/event-stream", headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        })
