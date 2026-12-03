import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from models.content import ContentStatus
from models.search_history import SearchHistory
from schemas.search_schema import SearchRequest, SearchResponse, TimestampResult
from services.content_service.content_service import get_content_by_id
from services.embedding_service import embed_query, embeddings_table


def _vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(str(x) for x in vector) + "]"


def perform_search(db: Session, request: SearchRequest, user_id: uuid.UUID | None = None) -> SearchResponse:
    content = get_content_by_id(db, request.content_id)
    if content.status != ContentStatus.READY:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Content is not ready for search yet (status: {content.status.value})",
        )

    query_vector = _vector_literal(embed_query(request.query))

    # The table name comes from a fixed server-side mapping, never from user input.
    # <=> is pgvector's cosine distance; 1 - distance gives a similarity score.
    sql = text(f"""
        SELECT start_time, end_time, content,
               1 - (embedding <=> CAST(:query_vector AS vector)) AS score
        FROM {embeddings_table()}
        WHERE video_id = :content_id
        ORDER BY embedding <=> CAST(:query_vector AS vector)
        LIMIT :top_k
    """)
    rows = db.execute(sql, {
        "query_vector": query_vector,
        "content_id": request.content_id,
        "top_k": request.top_k,
    }).all()

    results = [
        TimestampResult(start_time=row.start_time, end_time=row.end_time, text=row.content, relevance_score=row.score)
        for row in rows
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
