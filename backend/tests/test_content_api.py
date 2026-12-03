import pytest
from sqlalchemy import create_engine, text

from conftest import get_status, make_content
from database import _sync_enum_values
from models.content import ContentStatus, SourceType
from schemas.content_schema import ContentPreviewResponse
from services.content_service import content_service

WATCH_URL = "https://www.youtube.com/watch?v=abc123"
SHORT_URL = "https://youtu.be/abc123"


@pytest.fixture(autouse=True)
def fake_youtube(monkeypatch):
    """No network: every URL resolves to the same video, like youtu.be/X and watch?v=X do."""
    calls = []

    def fake_preview(url):
        calls.append(url)
        return ContentPreviewResponse(
            id="abc123", title="Test video", url=url, thumbnail_url=None,
            duration=60, source_type=SourceType.YOUTUBE,
        )

    fetcher = content_service._METADATA_FETCHERS[SourceType.YOUTUBE]
    monkeypatch.setattr(fetcher, "get_preview_content", fake_preview)
    return calls


def _process(client, url=WATCH_URL):
    return client.post("/api/v1/content/process", json={"url": url, "source_type": "youtube"})


def test_new_video_is_created_pending_and_queued_once(client, published):
    response = _process(client)

    assert response.status_code == 200
    assert response.json()["id"] == "abc123"
    assert response.json()["status"] == "pending"
    assert published == [{"id": "abc123", "url": WATCH_URL, "source_type": "youtube"}]


def test_ready_video_is_returned_without_queueing(client, published):
    make_content("abc123", ContentStatus.READY, url=WATCH_URL)

    response = _process(client)

    assert response.json()["status"] == "ready"
    assert published == []


def test_in_progress_video_is_not_queued_again(client, published):
    make_content("abc123", ContentStatus.TRANSCRIBING, url=WATCH_URL)

    assert _process(client).json()["status"] == "transcribing"
    assert published == []


def test_failed_video_is_queued_again(client, published):
    make_content("abc123", ContentStatus.FAILED, url=WATCH_URL)

    response = _process(client)

    assert response.json()["status"] == "pending"
    assert len(published) == 1


def test_same_video_under_another_url_is_recognized(client, published):
    _process(client, WATCH_URL)
    response = _process(client, SHORT_URL)

    assert response.status_code == 200
    assert response.json()["url"] == WATCH_URL  # the existing record
    assert len(published) == 1


def test_known_url_skips_the_metadata_fetch(client, fake_youtube):
    make_content("abc123", ContentStatus.READY, url=WATCH_URL)

    _process(client)

    assert fake_youtube == []


def test_queue_failure_returns_503_and_marks_failed(client, monkeypatch):
    def broken_publish(**_kwargs):
        raise ConnectionError("RabbitMQ is down")

    monkeypatch.setattr("services.content_service.content_service.publish_transcription_job", broken_publish)

    response = _process(client)

    assert response.status_code == 503
    assert get_status("abc123") == ContentStatus.FAILED


def test_get_content_and_status(client):
    make_content("abc123", ContentStatus.READY)

    assert client.get("/api/v1/content/abc123").json()["title"] == "Title abc123"
    assert client.get("/api/v1/content/abc123/status").json()["status"] == "ready"
    assert client.get("/api/v1/content/missing").status_code == 404


def test_missing_enum_labels_are_added_to_an_old_database(client):
    """An older database had only PENDING/PROCESSING/READY/FAILED; startup adds the rest."""
    from database import engine

    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("DROP DATABASE IF EXISTS enum_test"))
        conn.execute(text("CREATE DATABASE enum_test"))
    old_db = create_engine(engine.url.set(database="enum_test"))
    try:
        with old_db.begin() as conn:
            conn.execute(text("CREATE TYPE contentstatus AS ENUM ('PENDING', 'PROCESSING', 'READY', 'FAILED')"))
            conn.execute(text("CREATE TYPE sourcetype AS ENUM ('YOUTUBE')"))

        _sync_enum_values(bind=old_db)

        with old_db.connect() as conn:
            labels = set(conn.execute(text(
                "SELECT e.enumlabel FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid "
                "WHERE t.typname = 'contentstatus'"
            )).scalars())
        assert {s.name for s in ContentStatus} <= labels
    finally:
        old_db.dispose()
