"""In-memory pub/sub for live experiment progress (SSE). Per-process only — fine for local MVP."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import AsyncIterator


class EventBus:
    def __init__(self) -> None:
        self._queues: dict[str, list[asyncio.Queue[dict]]] = defaultdict(list)

    async def publish(self, run_id: str, event: dict) -> None:
        for q in list(self._queues.get(run_id, [])):
            await q.put(event)

    def publish_threadsafe(self, run_id: str, event: dict) -> None:
        """Called from sync graph code via asyncio.run_coroutine_threadsafe."""
        loop = asyncio.get_event_loop_policy().get_event_loop()
        if loop.is_running():
            asyncio.run_coroutine_threadsafe(self.publish(run_id, event), loop)
        else:
            for q in list(self._queues.get(run_id, [])):
                q.put_nowait(event)

    async def subscribe(self, run_id: str) -> AsyncIterator[dict]:
        q: asyncio.Queue[dict] = asyncio.Queue()
        self._queues[run_id].append(q)
        try:
            while True:
                ev = await q.get()
                yield ev
                if ev.get("type") == "phase" and ev.get("phase") in ("done", "failed"):
                    return
        finally:
            self._queues[run_id].remove(q)


bus = EventBus()
