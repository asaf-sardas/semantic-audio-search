"""Shared test setup for the backend.

Tests run against a throwaway Postgres + pgvector container, never the real database:
DATABASE_URL is set here *before* the app is imported, and python-dotenv does not
override variables that are already set, so the root .env (Supabase) is ignored for it.
"""
import atexit
import math
import os

import pytest
from testcontainers.community.postgres import PostgresContainer

_postgres = PostgresContainer("pgvector/pgvector:pg17", driver="psycopg2")
_postgres.start()
atexit.register(_postgres.stop)

os.environ["DATABASE_URL"] = _postgres.get_connection_url()
os.environ["INTERNAL_API_KEY"] = "test-internal-key"
os.environ["EMBEDDING_ENGINE"] = "openai"
os.environ["MIN_RELEVANCE_SCORE"] = "0.3"

# Loads the remaining values (e.g. OPENAI_API_KEY for the semantic suite) without
# overriding the ones above.
from dotenv import load_dotenv  # noqa: E402

load_dotenv()

if "supabase" in os.environ["DATABASE_URL"]:
    raise RuntimeError("Refusing to run tests against the real (Supabase) database")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import app  # noqa: E402
from database import SessionLocal, engine  # noqa: E402
from models.content import Content, ContentStatus, SourceType  # noqa: E402

INTERNAL_HEADERS = {"X-Internal-API-Key": "test-internal-key"}
EMBEDDING_DIM = 1536
EMBEDDINGS_TABLE = "content_embeddings_openai"


def _create_embeddings_table():
    # Same schema the embedding worker creates (embedding_worker/database/repository.py).
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS {EMBEDDINGS_TABLE} (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                video_id TEXT NOT NULL,
                start_time FLOAT NOT NULL,
                end_time FLOAT NOT NULL,
                content TEXT NOT NULL,
                embedding VECTOR({EMBEDDING_DIM}) NOT NULL,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
            )
        """))


@pytest.fixture(scope="session")
def client():
    # Entering the TestClient runs the app lifespan: create_tables() and the enum sync.
    with TestClient(app) as test_client:
        _create_embeddings_table()
        yield test_client


@pytest.fixture(autouse=True)
def clean_db(client):
    yield
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE search_history, users, content, {EMBEDDINGS_TABLE} CASCADE"))


@pytest.fixture(autouse=True)
def published(monkeypatch):
    """Replace the RabbitMQ publisher; collects the jobs that would have been queued."""
    jobs = []

    def fake_publish(content_id, url, source_type):
        jobs.append({"id": content_id, "url": url, "source_type": source_type})

    monkeypatch.setattr("services.content_service.content_service.publish_transcription_job", fake_publish)
    return jobs


@pytest.fixture(autouse=True)
def fake_query_embedding(request, monkeypatch):
    """No real OpenAI calls outside the semantic suite. Tests set `.vector` to choose the
    query embedding the search will use."""
    if request.node.get_closest_marker("semantic"):
        return None

    class FakeEmbedding:
        vector = unit_vector(0)

    fake = FakeEmbedding()
    monkeypatch.setattr("services.search_service.embed_query", lambda _text: fake.vector)
    return fake


def unit_vector(*weights_by_index: int | tuple[int, float]) -> list[float]:
    """A normalized 1536-dim vector. unit_vector(3) is the axis 3; unit_vector((3, 0.9), (7, 0.1))
    mixes axes, which gives predictable cosine similarities."""
    vector = [0.0] * EMBEDDING_DIM
    for item in weights_by_index:
        index, weight = item if isinstance(item, tuple) else (item, 1.0)
        vector[index] = weight
    norm = math.sqrt(sum(v * v for v in vector))
    return [v / norm for v in vector]


def make_content(content_id: str = "vid1", status: ContentStatus = ContentStatus.READY,
                 url: str | None = None) -> None:
    with SessionLocal() as db:
        db.add(Content(
            id=content_id,
            title=f"Title {content_id}",
            url=url or f"https://www.youtube.com/watch?v={content_id}",
            source_type=SourceType.YOUTUBE,
            status=status,
        ))
        db.commit()


def get_status(content_id: str) -> ContentStatus:
    with SessionLocal() as db:
        return db.get(Content, content_id).status


def insert_chunks(video_id: str, chunks: list[tuple[float, float, str, list[float]]]) -> None:
    """chunks: (start, end, text, embedding)."""
    with engine.begin() as conn:
        for start, end, chunk_text, embedding in chunks:
            conn.execute(
                text(f"INSERT INTO {EMBEDDINGS_TABLE} (video_id, start_time, end_time, content, embedding) "
                     "VALUES (:video_id, :start, :end, :text, CAST(:embedding AS vector))"),
                {"video_id": video_id, "start": start, "end": end, "text": chunk_text,
                 "embedding": "[" + ",".join(map(str, embedding)) + "]"},
            )
