import asyncio
from collections import defaultdict


class StatusBroadcaster:
    """In-memory pub/sub of content status changes, for the SSE /events stream.

    Each open stream subscribes with its own asyncio.Queue. publish() is called from the
    sync PATCH /status handler, which FastAPI runs in a worker thread, so delivery is
    handed to the event loop with call_soon_threadsafe.

    Works within a single backend process. With several backend instances, status
    changes would need a shared channel (Postgres LISTEN/NOTIFY or a RabbitMQ queue).
    """

    def __init__(self):
        self._subscribers: dict[str, set[asyncio.Queue]] = defaultdict(set)
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self, content_id: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        self._subscribers[content_id].add(queue)
        return queue

    def unsubscribe(self, content_id: str, queue: asyncio.Queue) -> None:
        subscribers = self._subscribers.get(content_id)
        if subscribers is None:
            return
        subscribers.discard(queue)
        if not subscribers:
            del self._subscribers[content_id]

    def publish(self, content_id: str, status: str) -> None:
        if self._loop is None:
            return
        for queue in list(self._subscribers.get(content_id, ())):
            self._loop.call_soon_threadsafe(queue.put_nowait, status)


status_broadcaster = StatusBroadcaster()
