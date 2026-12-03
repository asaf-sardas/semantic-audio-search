"""Search-quality suite: real OpenAI embeddings over a realistic talk transcript.

Run with:  uv run pytest -m semantic -s      (-s shows the per-question report)
Needs OPENAI_API_KEY (from the environment or the root .env). Costs a fraction of a cent.

The transcript is chunked with the embedding worker's real chunker and settings, the chunks
are embedded and stored in pgvector, and every question goes through the real /search endpoint.
"""
import importlib.util
import json
import os
from pathlib import Path

import pytest

from conftest import insert_chunks, make_content
from models.content import ContentStatus
from services.embedding_service import _client, _engine_config

pytestmark = [
    pytest.mark.semantic,
    pytest.mark.skipif(not os.getenv("OPENAI_API_KEY"), reason="needs OPENAI_API_KEY"),
]

FIXTURES = Path(__file__).parent / "fixtures"
CHUNKER_PATH = Path(__file__).parents[2] / "embedding_worker" / "chunker.py"
# Must match embedding_worker/main.py
CHUNKER_SETTINGS = {"min_words": 15, "max_words": 60, "max_time_sec": 40, "overlap_segments": 2}
WORDS_PER_SECOND = 2.6
VIDEO_ID = "heat_talk"

MIN_TOP1_HIT_RATE = 0.7
MIN_TOP3_HIT_RATE = 0.9


def _load_chunker():
    spec = importlib.util.spec_from_file_location("worker_chunker", CHUNKER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.chunker


def _build_segments(talk: dict) -> tuple[list[dict], dict[str, tuple[float, float]]]:
    """Give every sentence a realistic speaking duration, like Whisper segments."""
    segments, topic_ranges, clock = [], {}, 0.0
    for section in talk["sections"]:
        section_start = clock
        for sentence in section["sentences"]:
            duration = round(len(sentence.split()) / WORDS_PER_SECOND, 2)
            segments.append({"start": clock, "end": round(clock + duration, 2), "text": sentence})
            clock = round(clock + duration + 0.4, 2)
        topic_ranges[section["topic"]] = (section_start, segments[-1]["end"])
    return segments, topic_ranges


@pytest.fixture(scope="module")
def embedded_talk():
    talk = json.loads((FIXTURES / "heat_talk.json").read_text(encoding="utf-8"))
    segments, topic_ranges = _build_segments(talk)
    chunks = _load_chunker()(segments=segments, **CHUNKER_SETTINGS)
    response = _client().embeddings.create(input=[c["text"] for c in chunks], model=_engine_config()["model"])
    rows = [(c["start"], c["end"], c["text"], item.embedding) for c, item in zip(chunks, response.data)]
    return rows, topic_ranges


@pytest.fixture
def talk_video(client, embedded_talk):
    rows, topic_ranges = embedded_talk
    make_content(VIDEO_ID, ContentStatus.READY)
    insert_chunks(VIDEO_ID, rows)
    return topic_ranges


@pytest.fixture(scope="module")
def questions():
    return json.loads((FIXTURES / "heat_talk_questions.json").read_text(encoding="utf-8"))


def _search(client, query: str) -> list[dict]:
    response = client.post("/api/v1/search/", json={"query": query, "content_id": VIDEO_ID, "top_k": 3})
    assert response.status_code == 200, response.text
    return response.json()["results"]


def _overlaps(result: dict, time_range: tuple[float, float]) -> bool:
    return result["start_time"] < time_range[1] and time_range[0] < result["end_time"]


def test_questions_find_the_right_moment(client, talk_video, questions):
    report, top1_hits, top3_hits = [], 0, 0

    for item in questions["on_topic"]:
        results = _search(client, item["question"])
        expected = talk_video[item["topic"]]
        rank = next((i + 1 for i, r in enumerate(results) if _overlaps(r, expected)), None)
        top1_hits += rank == 1
        top3_hits += rank is not None
        best = f"{results[0]['relevance_score']:.2f}" if results else "-"
        report.append(f"  rank={rank or 'miss':>4}  best={best}  [{item['topic']}] {item['question']}")

        for i, a in enumerate(results):  # merged results never overlap each other
            for b in results[i + 1:]:
                assert a["end_time"] <= b["start_time"] or b["end_time"] <= a["start_time"]

    total = len(questions["on_topic"])
    summary = (f"top-1: {top1_hits}/{total} ({top1_hits / total:.0%}), "
               f"top-3: {top3_hits}/{total} ({top3_hits / total:.0%})")
    print("\n" + "\n".join(report) + "\n  " + summary)

    assert top1_hits / total >= MIN_TOP1_HIT_RATE, summary + "\n" + "\n".join(report)
    assert top3_hits / total >= MIN_TOP3_HIT_RATE, summary + "\n" + "\n".join(report)


def test_off_topic_questions_return_nothing(client, talk_video, questions):
    leaked = {}
    for question in questions["off_topic"]:
        results = _search(client, question)
        if results:
            leaked[question] = round(results[0]["relevance_score"], 3)

    assert leaked == {}, f"off-topic questions returned results (best scores): {leaked}"
