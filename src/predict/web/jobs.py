"""Prediction jobs: one background thread per run, its step events fanned out to SSE subscribers.

Events are published from the worker thread onto the server's event loop; every subscriber first gets the
events so far (a late or reconnecting stream misses nothing), then new ones until a terminal event.
"""

import asyncio
import json
import uuid
from collections import OrderedDict
from collections.abc import AsyncIterator
from typing import Any

Event = dict[str, Any]
MAX_JOBS = 200  # oldest finished jobs are forgotten beyond this


def is_terminal(event: Event) -> bool:
    return event.get("step") in ("saved", "error")


class Job:
    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.id = uuid.uuid4().hex
        self._loop = loop
        self._events: list[Event] = []
        self._subscribers: set[asyncio.Queue[Event]] = set()

    @property
    def done(self) -> bool:
        return bool(self._events) and is_terminal(self._events[-1])

    def publish(self, event: Event) -> None:
        """Thread-safe: callable from the worker thread."""
        self._loop.call_soon_threadsafe(self._publish, event)

    def _publish(self, event: Event) -> None:
        if self.done:
            return
        self._events.append(event)
        for q in self._subscribers:
            q.put_nowait(event)

    async def stream(self) -> AsyncIterator[Event]:
        queue: asyncio.Queue[Event] = asyncio.Queue()
        for event in self._events:  # replay and subscribe with no await between: nothing slips through
            queue.put_nowait(event)
        self._subscribers.add(queue)
        try:
            while True:
                event = await queue.get()
                yield event
                if is_terminal(event):
                    return
        finally:
            self._subscribers.discard(queue)


class Jobs:
    def __init__(self) -> None:
        self._jobs: OrderedDict[str, Job] = OrderedDict()

    def create(self, loop: asyncio.AbstractEventLoop) -> Job:
        job = Job(loop)
        self._jobs[job.id] = job
        while len(self._jobs) > MAX_JOBS:
            oldest = next((j for j in self._jobs.values() if j.done), None)
            if oldest is None:
                break
            del self._jobs[oldest.id]
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)


def sse(event: Event) -> str:
    return f"data: {json.dumps(event)}\n\n"
