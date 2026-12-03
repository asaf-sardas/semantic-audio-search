import asyncio
import json

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.params import Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from database import SessionLocal, get_db
from models.content import Content, ContentStatus
from services.status_events import status_broadcaster
from api.internal_auth import require_internal_api_key
from schemas.content_schema import ContentCreate, ContentRead, ContentStatusRead, ContentStatusUpdate, ContentPreviewResponse
from services.content_service.content_service import get_content_by_id, process_content, preview_content, update_content_status

router = APIRouter(prefix="/api/v1/content", tags=["Content"])

@router.get("/{id}/status", response_model=ContentStatusRead)
def get_status(id: str, db: Session = Depends(get_db)):
    content = get_content_by_id(db, id)
    return content

@router.patch(
    "/{id}/status",
    response_model=ContentStatusRead,
    dependencies=[Depends(require_internal_api_key)],
    include_in_schema=False,
)
def update_status(id: str, payload: ContentStatusUpdate, db: Session = Depends(get_db)):
    """Internal: called by the workers to report processing progress."""
    content = update_content_status(db, id, payload.status)
    status_broadcaster.publish(id, payload.status.value)
    return content


KEEPALIVE_SECONDS = 15
_FINAL_STATUSES = {ContentStatus.READY.value, ContentStatus.FAILED.value}


def _read_status(content_id: str) -> str | None:
    # A short-lived session: a Depends(get_db) session would stay open (holding a pooled
    # connection) for the whole life of the stream.
    with SessionLocal() as db:
        content = db.get(Content, content_id)
        return content.status.value if content else None


def _sse_event(status: str) -> str:
    return f"event: status\ndata: {json.dumps({'status': status})}\n\n"


@router.get("/{id}/events")
async def status_events(id: str):
    """Server-Sent Events stream of the content's status.

    Sends the current status right away, then every change, and closes after
    `ready` or `failed`. Browser: `new EventSource(url)` and listen for "status" events.
    """
    # Subscribe before reading the current status, so a change in between is not lost.
    queue = status_broadcaster.subscribe(id)
    try:
        current = await run_in_threadpool(_read_status, id)
    except Exception:
        status_broadcaster.unsubscribe(id, queue)
        raise
    if current is None:
        status_broadcaster.unsubscribe(id, queue)
        raise HTTPException(status_code=404, detail="Content not found")

    async def stream():
        try:
            yield _sse_event(current)
            if current in _FINAL_STATUSES:
                return
            last_sent = current
            while True:
                try:
                    status = await asyncio.wait_for(queue.get(), timeout=KEEPALIVE_SECONDS)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                # A change published between subscribing and reading `current` arrives again
                # here; don't send the same status twice.
                if status == last_sent:
                    continue
                last_sent = status
                yield _sse_event(status)
                if status in _FINAL_STATUSES:
                    return
        finally:
            status_broadcaster.unsubscribe(id, queue)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

@router.get("/{id}", response_model=ContentRead)
def get_content(id: str, db: Session = Depends(get_db)):
    content = get_content_by_id(db, id)
    return content

@router.post("/preview", response_model=ContentPreviewResponse)
def preview(payload: ContentCreate):
    result = preview_content(payload)
    return result

@router.post("/process", response_model=ContentRead)
def process(payload: ContentCreate, db: Session = Depends(get_db)):
    result = process_content(db, payload)
    return result