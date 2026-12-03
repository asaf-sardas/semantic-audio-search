"""VectorDBRepository against a throwaway Postgres + pgvector container."""
import pytest
from testcontainers.community.postgres import PostgresContainer

from database.repository import VectorDBRepository

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def database_url():
    with PostgresContainer("pgvector/pgvector:pg17", driver=None) as postgres:
        yield postgres.get_connection_url()


@pytest.fixture
def repository(database_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", database_url)
    repo = VectorDBRepository(collection_name="test", dimension=3)
    yield repo
    with repo.connection.cursor() as cur:
        cur.execute(f"TRUNCATE {repo.table_name}")
    repo.connection.commit()
    repo.connection.close()


def chunk(start, text, embedding=(0.1, 0.2, 0.3)):
    return {"start": start, "end": start + 5, "text": text, "embedding": list(embedding)}


def rows(repo, video_id):
    with repo.connection.cursor() as cur:
        cur.execute(f"SELECT start_time, content FROM {repo.table_name} WHERE video_id = %s ORDER BY start_time",
                    (video_id,))
        return cur.fetchall()


def test_creates_table_and_saves_chunks(repository):
    repository.save_embedded_chunks("vid1", [chunk(0, "a"), chunk(5, "b")])

    assert rows(repository, "vid1") == [(0.0, "a"), (5.0, "b")]


def test_saving_again_replaces_instead_of_duplicating(repository):
    repository.save_embedded_chunks("vid1", [chunk(0, "old a"), chunk(5, "old b")])
    repository.save_embedded_chunks("vid1", [chunk(0, "new a")])

    assert rows(repository, "vid1") == [(0.0, "new a")]


def test_other_videos_are_untouched(repository):
    repository.save_embedded_chunks("vid1", [chunk(0, "one")])
    repository.save_embedded_chunks("vid2", [chunk(0, "two")])
    repository.save_embedded_chunks("vid1", [chunk(0, "one again")])

    assert rows(repository, "vid2") == [(0.0, "two")]


def test_reconnects_after_the_connection_is_closed(repository):
    repository.connection.close()  # e.g. the pooler dropped an idle connection

    repository.save_embedded_chunks("vid1", [chunk(0, "after reconnect")])

    assert rows(repository, "vid1") == [(0.0, "after reconnect")]


def test_failed_insert_keeps_the_previous_chunks(repository):
    repository.save_embedded_chunks("vid1", [chunk(0, "keep me")])

    with pytest.raises(Exception):
        repository.save_embedded_chunks("vid1", [chunk(0, "bad", embedding=(1.0, 2.0))])  # wrong dimension

    assert rows(repository, "vid1") == [(0.0, "keep me")]
