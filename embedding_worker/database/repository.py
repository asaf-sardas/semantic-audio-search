import os

import psycopg2
from pgvector.psycopg2 import register_vector
from psycopg2.extras import execute_values


class VectorDBRepository:
    def __init__(self, collection_name: str, dimension: int):
        self.table_name = f"content_embeddings_{collection_name}"
        self.connection = None

        try:
            self._connect()
            self._ensure_table_exists(dimension)
            register_vector(self.connection)
            print(f"[*] Vector DB Ready. Using table: {self.table_name}")
        except Exception as e:
            print(f"[X] CRITICAL: Failed to connect to database: {e}")
            raise

    def _connect(self):
        self.connection = psycopg2.connect(os.environ.get("DATABASE_URL"))

    def _reconnect(self):
        try:
            self.connection.close()
        except Exception:
            pass
        self._connect()
        register_vector(self.connection)

    def _ensure_table_exists(self, dimension: int):
        query = f"""
            CREATE EXTENSION IF NOT EXISTS vector;

            CREATE TABLE IF NOT EXISTS {self.table_name} (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                video_id TEXT NOT NULL,
                start_time FLOAT NOT NULL,
                end_time FLOAT NOT NULL,
                content TEXT NOT NULL,
                embedding VECTOR({dimension}) NOT NULL,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT TIMEZONE('utc'::text, NOW())
            );

            CREATE INDEX IF NOT EXISTS idx_{self.table_name}_video_id
            ON {self.table_name}(video_id);
        """
        with self.connection.cursor() as cur:
            cur.execute(query)
        self.connection.commit()

    def save_embedded_chunks(self, video_id: str, chunks: list) -> bool:
        # The worker can sit idle for a long time between videos, and the pooler may
        # close the connection meanwhile: retry once on a fresh connection.
        try:
            return self._replace_chunks(video_id, chunks)
        except (psycopg2.OperationalError, psycopg2.InterfaceError) as e:
            print(f"[!] DB connection lost ({e}), reconnecting...")
            self._reconnect()
            return self._replace_chunks(video_id, chunks)

    def _replace_chunks(self, video_id: str, chunks: list) -> bool:
        """Delete the video's old chunks and insert the new ones in one transaction,
        so reprocessing a video never leaves duplicate or half-written chunks."""
        data_to_insert = [
            (video_id, chunk["start"], chunk["end"], chunk["text"], chunk["embedding"])
            for chunk in chunks
        ]

        try:
            with self.connection.cursor() as cur:
                cur.execute(f"DELETE FROM {self.table_name} WHERE video_id = %s", (video_id,))
                if data_to_insert:
                    execute_values(
                        cur,
                        f"INSERT INTO {self.table_name} (video_id, start_time, end_time, content, embedding) VALUES %s",
                        data_to_insert,
                    )
            self.connection.commit()
            return True
        except Exception as e:
            if not self.connection.closed:
                self.connection.rollback()
            print(f"[!] Database error while saving chunks for video {video_id}: {e}")
            raise
