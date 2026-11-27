"""PostgreSQL + pgvector access: connection and idempotent schema setup."""

import psycopg
from pgvector.psycopg import register_vector

from src.config import EMBEDDING_DIM, get_setting
from src.errors import DatabaseError

SCHEMA_SQL = f"""
CREATE TABLE IF NOT EXISTS document_chunks (
    id             SERIAL PRIMARY KEY,
    chunk_text     TEXT NOT NULL,
    embedding      vector({EMBEDDING_DIM}) NOT NULL,
    filename       TEXT NOT NULL,
    split_strategy TEXT NOT NULL,
    chunk_index    INT NOT NULL,
    file_hash      TEXT NOT NULL,
    created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (file_hash, split_strategy, chunk_index)
);
CREATE INDEX IF NOT EXISTS document_chunks_embedding_idx
    ON document_chunks USING hnsw (embedding vector_cosine_ops);
"""


def get_connection() -> psycopg.Connection:
    """Open a connection to PostgreSQL and make sure the schema exists.

    Returns:
        An open psycopg connection with the pgvector type registered, so Python
        lists/arrays can be passed directly as `vector` values.
    Raises:
        DatabaseError: if the connection or setup fails. The message deliberately
        does not include the URL or the driver's error text, because those can
        reveal the host, user, or password.
    """
    url = get_setting("POSTGRES_URL")
    try:
        conn = psycopg.connect(url, connect_timeout=5)
    except psycopg.Error:
        raise DatabaseError(
            "Could not connect to PostgreSQL. Is the database running (docker compose up -d) "
            "and is POSTGRES_URL in .env correct?"
        ) from None
    try:
        setup_schema(conn)
        register_vector(conn)
    except psycopg.Error as e:
        conn.close()
        raise DatabaseError(f"Database setup failed: {type(e).__name__}") from None
    return conn


def setup_schema(conn: psycopg.Connection) -> None:
    """Create the pgvector extension, the document_chunks table and its HNSW index if missing.

    Safe to run on every start (all statements use IF NOT EXISTS).

    Args:
        conn: An open psycopg connection.
    """
    # The extension must exist before register_vector() can look up the `vector` type.
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    conn.execute(SCHEMA_SQL)
    conn.commit()
