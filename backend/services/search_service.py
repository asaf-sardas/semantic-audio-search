import os
import uuid
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from models.content import ContentStatus
from models.search_history import SearchHistory
from schemas.search_schema import SearchRequest, SearchResponse, TimestampResult
from services.content_service.content_service import get_content_by_id
from services.embedding_service import embed_query, embeddings_table

# Candidates fetched per requested result, so there is still enough left after
# merging overlapping chunks and dropping low scores.
CANDIDATE_MULTIPLIER = 3


def min_relevance_score() -> float:
    return float(os.getenv("MIN_RELEVANCE_SCORE", "0.3"))


@dataclass
class Candidate:
    start: float
    end: float
    text: str
    score: float


def _merge_text(earlier: str, later: str) -> str:
    """Join two chunk texts, removing the part they share.

    The chunker overlaps whole segments, so the end of `earlier` is the start of
    `later`. Find the longest word-level suffix of `earlier` that is a prefix of `later`.
    """
    a, b = earlier.split(), later.split()
    for size in range(min(len(a), len(b)), 0, -1):
        if a[-size:] == b[:size]:
            return " ".join(a + b[size:])
    return " ".join(a + b)


def _overlaps(a: Candidate, b: Candidate) -> bool:
    return a.start < b.end and b.start < a.end


def _merge(a: Candidate, b: Candidate) -> Candidate:
    earlier, later = (a, b) if a.start <= b.start else (b, a)
    if later.end <= earlier.end:
        # One range contains the other: keep the containing chunk's text.
        merged_text = earlier.text
    else:
        merged_text = _merge_text(earlier.text, later.text)
    return Candidate(
        start=min(a.start, b.start),
        end=max(a.end, b.end),
        text=merged_text,
        score=max(a.score, b.score),
    )


def select_results(candidates: list[Candidate], top_k: int, min_score: float) -> list[Candidate]:
    """Turn raw nearest-chunk candidates into the final results.

    1. Drop candidates scoring below `min_score` (nothing relevant -> empty list).
    2. Merge candidates whose time ranges overlap: overlapping chunks are nearly the
       same passage, so they become one result with the union range and best score.
    3. Return the best `top_k` by score.
    """
    kept: list[Candidate] = []
    for candidate in sorted(candidates, key=lambda c: c.score, reverse=True):
        if candidate.score < min_score:
            continue
        merged = candidate
        # A merged range can grow into further kept results, so repeat until stable.
        while True:
            overlapping = next((k for k in kept if _overlaps(k, merged)), None)
            if overlapping is None:
                break
            kept.remove(overlapping)
            merged = _merge(overlapping, merged)
        kept.append(merged)
    kept.sort(key=lambda c: c.score, reverse=True)
    return kept[:top_k]


def _vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(str(x) for x in vector) + "]"


def _fetch_candidates(db: Session, content_id: str, query_vector: list[float], limit: int) -> list[Candidate]:
    # The table name comes from a fixed server-side mapping, never from user input.
    # <=> is pgvector's cosine distance; 1 - distance gives a similarity score.
    sql = text(f"""
        SELECT start_time, end_time, content,
               1 - (embedding <=> CAST(:query_vector AS vector)) AS score
        FROM {embeddings_table()}
        WHERE video_id = :content_id
        ORDER BY embedding <=> CAST(:query_vector AS vector)
        LIMIT :limit
    """)
    rows = db.execute(sql, {
        "query_vector": _vector_literal(query_vector),
        "content_id": content_id,
        "limit": limit,
    }).all()
    return [Candidate(start=r.start_time, end=r.end_time, text=r.content, score=r.score) for r in rows]


def perform_search(db: Session, request: SearchRequest, user_id: uuid.UUID | None = None) -> SearchResponse:
    content = get_content_by_id(db, request.content_id)
    if content.status != ContentStatus.READY:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Content is not ready for search yet (status: {content.status.value})",
        )

    candidates = _fetch_candidates(
        db, request.content_id, embed_query(request.query), limit=request.top_k * CANDIDATE_MULTIPLIER
    )
    selected = select_results(candidates, top_k=request.top_k, min_score=min_relevance_score())
    results = [
        TimestampResult(start_time=c.start, end_time=c.end, text=c.text, relevance_score=c.score)
        for c in selected
    ]

    content.last_searched_at = func.now()

    search_id = None
    if user_id:
        new_history = SearchHistory(
            user_id=user_id,
            content_id=request.content_id,
            search_query=request.query,
            results=[result.model_dump() for result in results],
        )
        db.add(new_history)
        db.flush()
        search_id = new_history.id

    db.commit()

    return SearchResponse(id=search_id, query=request.query, results=results)
