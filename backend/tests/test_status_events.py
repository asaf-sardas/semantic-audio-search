import asyncio
import threading

import httpx
import pytest

from app import app
from conftest import INTERNAL_HEADERS, make_content
from models.content import ContentStatus
from services.status_events import StatusBroadcaster, status_broadcaster


# --- Broadcaster -----------------------------------------------------------------

@pytest.mark.asyncio
async def test_subscriber_receives_published_status():
    broadcaster = StatusBroadcaster()
    broadcaster.bind_loop(asyncio.get_running_loop())
    queue = broadcaster.subscribe("vid1")

    broadcaster.publish("vid1", "transcribing")

    assert await asyncio.wait_for(queue.get(), timeout=1) == "transcribing"


@pytest.mark.asyncio
async def test_publish_from_another_thread_is_delivered():
    # PATCH /status runs in FastAPI's threadpool, not on the event loop.
    broadcaster = StatusBroadcaster()
    broadcaster.bind_loop(asyncio.get_running_loop())
    queue = broadcaster.subscribe("vid1")

    thread = threading.Thread(target=broadcaster.publish, args=("vid1", "ready"))
    thread.start()
    thread.join()

    assert await asyncio.wait_for(queue.get(), timeout=1) == "ready"


@pytest.mark.asyncio
async def test_unsubscribed_and_other_ids_receive_nothing():
    broadcaster = StatusBroadcaster()
    broadcaster.bind_loop(asyncio.get_running_loop())
    left = broadcaster.subscribe("vid1")
    other = broadcaster.subscribe("vid2")
    broadcaster.unsubscribe("vid1", left)

    broadcaster.publish("vid1", "ready")
    await asyncio.sleep(0.05)

    assert left.empty()
    assert other.empty()


def test_publish_with_no_subscribers_or_loop_is_a_no_op():
    broadcaster = StatusBroadcaster()
    broadcaster.publish("vid1", "ready")  # no loop bound yet
    broadcaster.bind_loop(asyncio.new_event_loop())
    broadcaster.publish("nobody-listens", "ready")


# --- GET /content/{id}/events --------------------------------------------------------

def _parse_events(body: str) -> list[str]:
    statuses = []
    for block in body.strip().split("\n\n"):
        for line in block.splitlines():
            if line.startswith("data: "):
                statuses.append(line.removeprefix("data: "))
    return statuses


def test_events_for_ready_content_sends_status_and_closes(client):
    make_content("vid1", ContentStatus.READY)

    response = client.get("/api/v1/content/vid1/events")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.text == 'event: status\ndata: {"status": "ready"}\n\n'


def test_events_for_unknown_content_is_404(client):
    assert client.get("/api/v1/content/nope/events").status_code == 404
    assert "nope" not in status_broadcaster._subscribers


@pytest.mark.asyncio
async def test_events_stream_pushes_changes_until_ready(client):
    make_content("vid1", ContentStatus.PENDING)
    status_broadcaster.bind_loop(asyncio.get_running_loop())

    async def publish_when_subscribed():
        while "vid1" not in status_broadcaster._subscribers:
            await asyncio.sleep(0.01)
        status_broadcaster.publish("vid1", "transcribing")
        status_broadcaster.publish("vid1", "ready")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as async_client:
        publisher = asyncio.create_task(publish_when_subscribed())
        response = await asyncio.wait_for(async_client.get("/api/v1/content/vid1/events"), timeout=10)
        await publisher

    assert _parse_events(response.text) == [
        '{"status": "pending"}',
        '{"status": "transcribing"}',
        '{"status": "ready"}',
    ]
    assert "vid1" not in status_broadcaster._subscribers  # cleaned up after closing


@pytest.mark.asyncio
async def test_events_stream_does_not_repeat_a_status(client):
    """Seen live: a change published between subscribing and reading the current status
    arrived twice. The stream must send each status once."""
    make_content("vid1", ContentStatus.EXTRACTING_MEDIA)
    status_broadcaster.bind_loop(asyncio.get_running_loop())

    async def publish_when_subscribed():
        while "vid1" not in status_broadcaster._subscribers:
            await asyncio.sleep(0.01)
        status_broadcaster.publish("vid1", "extracting_media")  # same as the current status
        status_broadcaster.publish("vid1", "ready")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as async_client:
        publisher = asyncio.create_task(publish_when_subscribed())
        response = await asyncio.wait_for(async_client.get("/api/v1/content/vid1/events"), timeout=10)
        await publisher

    assert _parse_events(response.text) == ['{"status": "extracting_media"}', '{"status": "ready"}']


# --- PATCH /content/{id}/status ------------------------------------------------------

@pytest.mark.parametrize("headers", [{}, {"X-Internal-API-Key": "wrong"}])
def test_status_update_requires_internal_key(client, headers):
    make_content("vid1", ContentStatus.PENDING)

    response = client.patch("/api/v1/content/vid1/status", json={"status": "ready"}, headers=headers)

    assert response.status_code == 403


def test_status_update_saves_and_publishes(client, monkeypatch):
    make_content("vid1", ContentStatus.PENDING)
    published = []
    monkeypatch.setattr(status_broadcaster, "publish", lambda cid, status: published.append((cid, status)))

    response = client.patch("/api/v1/content/vid1/status", json={"status": "transcribing"}, headers=INTERNAL_HEADERS)

    assert response.status_code == 200
    assert response.json()["status"] == "transcribing"
    assert response.json()["last_searched_at"] is None  # a status change is not a search
    assert published == [("vid1", "transcribing")]
