import json
import threading

import pytest

import main


class FakeChannel:
    def __init__(self):
        self.published, self.acked, self.nacked = [], [], []

    def basic_publish(self, exchange, routing_key, body, properties):
        self.published.append({"exchange": exchange, "routing_key": routing_key, "body": json.loads(body)})

    def basic_ack(self, delivery_tag):
        self.acked.append(delivery_tag)

    def basic_nack(self, delivery_tag, requeue):
        self.nacked.append((delivery_tag, requeue))


class FakeConnection:
    """Records callbacks handed back to the connection thread, then runs them like pika would."""

    def __init__(self):
        self.callbacks = []

    def add_callback_threadsafe(self, callback):
        self.callbacks.append(callback)

    def run_callbacks(self):
        for callback in self.callbacks:
            callback()


@pytest.fixture
def statuses(monkeypatch):
    updates = []
    monkeypatch.setattr(main, "update_status_in_db", lambda video_id, new_status: updates.append((video_id, new_status)))
    return updates


def job(content_id="vid1"):
    return json.dumps({"id": content_id, "url": "https://youtu.be/vid1", "source_type": "youtube"}).encode()


def test_importing_main_does_not_load_the_whisper_model():
    assert main._model is None


def test_success_publishes_to_embedding_and_acks(monkeypatch, statuses):
    output = {"source_type": "youtube", "id": "vid1", "message": [{"start": 0, "end": 2, "text": "hi"}]}
    monkeypatch.setattr(main, "transcribe", lambda message: output)
    connection, channel = FakeConnection(), FakeChannel()

    main.handle_job(connection, channel, 5, job())

    # Nothing touches the channel from the worker thread...
    assert channel.published == [] and channel.acked == []
    # ...it is all handed to the connection thread.
    connection.run_callbacks()
    assert channel.published == [{"exchange": main.EXCHANGE_NAME, "routing_key": main.NEXT_ROUTING_KEY, "body": output}]
    assert channel.acked == [5]
    assert channel.nacked == []


def test_failure_marks_failed_and_nacks_without_requeue(monkeypatch, statuses):
    def broken_transcribe(message):
        raise RuntimeError("yt-dlp could not download")

    monkeypatch.setattr(main, "transcribe", broken_transcribe)
    connection, channel = FakeConnection(), FakeChannel()

    main.handle_job(connection, channel, 5, job())
    connection.run_callbacks()

    assert statuses == [("vid1", "failed")]
    assert channel.nacked == [(5, False)]
    assert channel.published == [] and channel.acked == []


def test_invalid_message_is_nacked_without_status_update(statuses):
    connection, channel = FakeConnection(), FakeChannel()

    main.handle_job(connection, channel, 5, b"not json")
    connection.run_callbacks()

    assert statuses == []
    assert channel.nacked == [(5, False)]


def test_on_message_runs_the_job_in_a_background_thread(monkeypatch):
    """The consumer callback must return immediately so pika keeps answering heartbeats."""
    started, release = threading.Event(), threading.Event()
    seen_threads = []

    def slow_job(connection, ch, delivery_tag, body):
        seen_threads.append(threading.current_thread())
        started.set()
        release.wait(timeout=5)

    monkeypatch.setattr(main, "handle_job", slow_job)

    main.on_message(FakeChannel(), type("Deliver", (), {"delivery_tag": 1})(), None, job(), connection=FakeConnection())

    assert started.wait(timeout=5)  # on_message returned while the job is still running
    assert seen_threads[0] is not threading.main_thread()
    release.set()
