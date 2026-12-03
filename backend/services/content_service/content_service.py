from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from models.content import Content, ContentStatus, SourceType
from schemas.content_schema import ContentCreate, ContentPreviewResponse, ContentRead
from services.content_service.fetchers.base_content_fetcher import BaseContentFetcher
from services.content_service.fetchers.youtube_fetcher import YoutubeFetcher
from services.messaging import publish_transcription_job

def _fetch_podcast_metadata(url: str) -> dict:
    raise HTTPException(status_code=501, detail="Podcast processing is not implemented yet.")


_METADATA_FETCHERS: dict[SourceType, BaseContentFetcher] = {
    SourceType.YOUTUBE: YoutubeFetcher(),

}


def _get_fetcher(source_type: SourceType) -> BaseContentFetcher:
    fetcher: BaseContentFetcher = _METADATA_FETCHERS.get(source_type)
    if not fetcher:
        raise HTTPException(status_code=400, detail=f"Source type {source_type} is not supported.")

    return fetcher


def preview_content(payload: ContentCreate) -> ContentPreviewResponse:
    fetcher: BaseContentFetcher = _get_fetcher(source_type=payload.source_type)
    metadata: ContentPreviewResponse = fetcher.get_preview_content(url=payload.url)

    return metadata


def _start_processing(db: Session, content: Content) -> Content:
    """Mark content as pending and send it to the transcription worker."""
    content.status = ContentStatus.PENDING
    db.commit()
    try:
        publish_transcription_job(content_id=content.id, url=content.url, source_type=content.source_type.value)
    except Exception as e:
        content.status = ContentStatus.FAILED
        db.commit()
        raise HTTPException(status_code=503, detail=f"Could not queue content for processing: {e}")
    db.refresh(content)
    return content


def _handle_existing(db: Session, content: Content) -> Content:
    # READY: embeddings exist, the user can search right away.
    # PENDING / in progress: a worker already has it, the client keeps polling the status.
    # FAILED: retry.
    if content.status == ContentStatus.FAILED:
        return _start_processing(db, content)
    return content


def process_content(db: Session, payload: ContentCreate) -> Content:
    fetcher: BaseContentFetcher = _get_fetcher(source_type=payload.source_type)

    # Cheap check first, to skip the metadata fetch for a URL we already know.
    existing_content = db.query(Content).filter(Content.url == payload.url).first()
    if existing_content:
        return _handle_existing(db, existing_content)

    metadata: ContentPreviewResponse = fetcher.get_preview_content(url=payload.url)
    content_id = metadata.id

    # Same video under a different URL (youtu.be/X vs youtube.com/watch?v=X).
    existing_content = db.get(Content, content_id)
    if existing_content:
        return _handle_existing(db, existing_content)

    new_content = Content(
        id=content_id,
        title=metadata.title,
        url=payload.url,
        thumbnail_url=metadata.thumbnail_url,
        duration=metadata.duration,
        source_type=payload.source_type,
        status=ContentStatus.PENDING,
    )

    try:
        db.add(new_content)
        db.commit()
    except IntegrityError:
        # Another request created it at the same moment.
        db.rollback()
        existing_content = db.get(Content, content_id)
        if existing_content:
            return existing_content
        raise HTTPException(status_code=500, detail="Database error occurred.")

    return _start_processing(db, new_content)


def update_content_status(db: Session, content_id: str, new_status: ContentStatus) -> Content:
    content = get_content_by_id(db, content_id)
    content.status = new_status
    db.commit()
    db.refresh(content)
    return content


def get_content_by_id(db: Session, content_id: str) -> Content:
    content= db.query(Content).filter(Content.id == content_id).first()
    if not content:
        raise HTTPException(status_code=404, detail="Content not found")
    return content