"""Search against real pgvector with hand-made embeddings: tests the SQL, ranking,
filtering and API behavior without calling OpenAI."""
from conftest import insert_chunks, make_content, unit_vector
from database import SessionLocal
from models.content import Content, ContentStatus


def _search(client, query="where is the topic", content_id="vid1", top_k=5, user_id=None):
    params = {"user_id": str(user_id)} if user_id else None
    return client.post("/api/v1/search/", params=params,
                       json={"query": query, "content_id": content_id, "top_k": top_k})


def _three_topic_video(video_id="vid1"):
    make_content(video_id, ContentStatus.READY)
    insert_chunks(video_id, [
        (0.0, 10.0, "intro about the speaker", unit_vector(0)),
        (30.0, 40.0, "the part about elephants", unit_vector(1)),
        (60.0, 70.0, "the part about giraffes", unit_vector(2)),
    ])


def test_closest_chunk_ranks_first_with_its_text_and_timestamps(client, fake_query_embedding):
    _three_topic_video()
    fake_query_embedding.vector = unit_vector((1, 0.9), (2, 0.4))

    response = _search(client)

    assert response.status_code == 200
    results = response.json()["results"]
    assert results[0]["text"] == "the part about elephants"
    assert (results[0]["start_time"], results[0]["end_time"]) == (30.0, 40.0)
    assert 0.9 < results[0]["relevance_score"] <= 1.0
    scores = [r["relevance_score"] for r in results]
    assert scores == sorted(scores, reverse=True)


def test_unrelated_chunks_are_filtered_by_min_score(client, fake_query_embedding):
    _three_topic_video()
    fake_query_embedding.vector = unit_vector((1, 0.9), (2, 0.4))  # ~0.91 and ~0.41 similarity

    texts = [r["text"] for r in _search(client).json()["results"]]

    assert "intro about the speaker" not in texts  # similarity 0
    assert texts == ["the part about elephants", "the part about giraffes"]


def test_nothing_relevant_returns_empty_results(client, fake_query_embedding):
    _three_topic_video()
    fake_query_embedding.vector = unit_vector(42)  # orthogonal to every chunk

    assert _search(client).json()["results"] == []


def test_only_the_requested_video_is_searched(client, fake_query_embedding):
    _three_topic_video("vid1")
    make_content("vid2", ContentStatus.READY)
    insert_chunks("vid2", [(0.0, 5.0, "other video, perfect match", unit_vector(7))])
    fake_query_embedding.vector = unit_vector(7)

    texts = [r["text"] for r in _search(client, content_id="vid1").json()["results"]]

    assert "other video, perfect match" not in texts


def test_overlapping_chunks_come_back_merged(client, fake_query_embedding):
    make_content("vid1", ContentStatus.READY)
    insert_chunks("vid1", [
        (0.0, 12.0, "here we are at the elephants they have long trunks", unit_vector((1, 1.0), (2, 0.2))),
        (4.0, 14.0, "they have long trunks and that is cool", unit_vector((1, 1.0), (2, 0.4))),
    ])
    fake_query_embedding.vector = unit_vector(1)

    results = _search(client).json()["results"]

    assert len(results) == 1
    assert (results[0]["start_time"], results[0]["end_time"]) == (0.0, 14.0)
    assert results[0]["text"] == "here we are at the elephants they have long trunks and that is cool"


def test_top_k_limits_the_results(client, fake_query_embedding):
    make_content("vid1", ContentStatus.READY)
    insert_chunks("vid1", [(i * 20.0, i * 20.0 + 10, f"chunk {i}", unit_vector((0, 1.0), (i + 1, 0.5)))
                           for i in range(6)])
    fake_query_embedding.vector = unit_vector(0)

    assert len(_search(client, top_k=2).json()["results"]) == 2


def test_search_before_ready_is_409(client):
    make_content("vid1", ContentStatus.TRANSCRIBING)

    response = _search(client)

    assert response.status_code == 409
    assert "transcribing" in response.json()["detail"]


def test_search_unknown_content_is_404(client):
    assert _search(client, content_id="missing").status_code == 404


def test_search_sets_last_searched_at(client):
    _three_topic_video()

    _search(client)

    with SessionLocal() as db:
        assert db.get(Content, "vid1").last_searched_at is not None


def test_search_with_user_is_saved_to_history(client, fake_query_embedding):
    _three_topic_video()
    fake_query_embedding.vector = unit_vector(1)
    user = client.post("/api/v1/auth/register", json={"email": "test@example.com", "password": "password123"}).json()

    response = _search(client, query="find the elephants", user_id=user["id"])

    assert response.json()["id"] is not None
    history = client.get("/api/v1/users/history", params={"user_id": user["id"]}).json()
    assert len(history) == 1
    assert history[0]["search_query"] == "find the elephants"
    assert history[0]["results"][0]["text"] == "the part about elephants"


def test_search_without_user_is_not_saved(client):
    _three_topic_video()

    assert _search(client).json()["id"] is None
