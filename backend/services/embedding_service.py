import os
from functools import lru_cache

from openai import OpenAI

# Must match the embedding_worker's provider: same model, and the table it writes
# to (content_embeddings_<collection_name>). Otherwise query and chunk vectors
# are not comparable.
_ENGINES = {
    "openai": {"model": "text-embedding-3-small", "table": "content_embeddings_openai"},
}


def _engine_config() -> dict:
    engine = os.getenv("EMBEDDING_ENGINE", "openai").lower()
    if engine not in _ENGINES:
        raise ValueError(f"Unsupported embedding engine: {engine}")
    return _ENGINES[engine]


@lru_cache
def _client() -> OpenAI:
    return OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def embeddings_table() -> str:
    return _engine_config()["table"]


def embed_query(text: str) -> list[float]:
    response = _client().embeddings.create(input=[text], model=_engine_config()["model"])
    return response.data[0].embedding
