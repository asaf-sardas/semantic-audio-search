import json
from types import SimpleNamespace

import pytest

import main
from main import EmbeddingWorker


class FakeChannel:
    def __init__(self):
        self.acked, self.nacked = [], []

    def basic_ack(self, delivery_tag):
        self.acked.append(delivery_tag)

    def basic_nack(self, delivery_tag, requeue):
        self.nacked.append((delivery_tag, requeue))


class FakeProvider:
    def generate_embeddings(self, chunks):
        for chunk in chunks:
            chunk["embedding"] = [0.1, 0.2, 0.3]
        return chunks


class FakeRepository:
    def __init__(self, fail=False):
        self.fail = fail
        self.saved = {}

    def save_embedded_chunks(self, video_id, chunks):
        if self.fail:
            raise RuntimeError("database is down")
        self.saved[video_id] = chunks


@pytest.fixture
def statuses(monkeypatch):
    updates = []
    monkeypatch.setattr(main, "update_status_in_db", lambda video_id, new_status: updates.append((video_id, new_status)))
    return updates


def make_worker(repository):
    # Skip __init__: it would connect to OpenAI and the real database.
    worker = EmbeddingWorker.__new__(EmbeddingWorker)
    worker.provider = FakeProvider()
    worker.db = repository
    return worker


def message(content_id="vid1"):
    body = {"id": content_id, "source_type": "youtube", "message": [
        {"start": 0.0, "end": 5.0, "text": "This is the first sentence of the talk, it is long enough to chunk."},
        {"start": 5.0, "end": 9.0, "text": "And here is a second sentence."},
    ]}
    return json.dumps(body).encode("utf-8")


def deliver(worker, body):
    channel = FakeChannel()
    worker.process_message(channel, SimpleNamespace(delivery_tag=7), None, body)
    return channel


def test_success_saves_chunks_reports_status_and_acks(statuses):
    repository = FakeRepository()

    channel = deliver(make_worker(repository), message())

    assert channel.acked == [7] and channel.nacked == []
    assert repository.saved["vid1"] and all("embedding" in c for c in repository.saved["vid1"])
    assert statuses == [("vid1", "generating_vectors"), ("vid1", "ready")]


def test_failure_marks_failed_and_does_not_requeue(statuses):
    channel = deliver(make_worker(FakeRepository(fail=True)), message())

    assert channel.nacked == [(7, False)] and channel.acked == []
    assert statuses[-1] == ("vid1", "failed")


def test_invalid_message_is_dropped_without_status_update(statuses):
    channel = deliver(make_worker(FakeRepository()), b"not json")

    assert channel.nacked == [(7, False)]
    assert statuses == []


def test_failing_status_update_still_nacks(monkeypatch):
    def broken_update(video_id, new_status):
        raise ConnectionError("backend is down")

    monkeypatch.setattr(main, "update_status_in_db", broken_update)

    channel = deliver(make_worker(FakeRepository()), message())

    assert channel.nacked == [(7, False)]
