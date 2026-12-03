from embeddings.embedding_base import EmbeddingProvider
import os
from openai import OpenAI

class OpenAIProvider(EmbeddingProvider):
    def __init__(self):
        self.client=OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.model = "text-embedding-3-small"

    @property
    def dimension(self) -> int:
        return 1536

    @property
    def collection_name(self) -> str:
        return "openai"

    def generate_embeddings(self,chunks:list) ->list:
        if not chunks:
            return []
        # Batch to stay well under the API's per-request input limits on long videos.
        batch_size = 100
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start:start + batch_size]
            response = self.client.embeddings.create(input=[chunk["text"] for chunk in batch], model=self.model)
            for chunk, item in zip(batch, response.data):
                chunk["embedding"] = item.embedding
        return chunks
