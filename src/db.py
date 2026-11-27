"""PostgreSQL + pgvector access: connection, idempotent schema setup, insert and search."""

import psycopg
from pgvector import Vector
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
        # autocommit: each statement commits on its own; multi-statement writes use an
        # explicit `with conn.transaction()` block (see insert_chunks).
        conn = psycopg.connect(url, connect_timeout=5, autocommit=True)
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


def is_indexed(conn: psycopg.Connection, file_hash: str, strategy: str) -> bool:
    """Return True if this exact file content was already indexed with this strategy.

    Args:
        conn: Open connection.
        file_hash: SHA-256 of the file's bytes.
        strategy: Chunking strategy name.
    """
    row = conn.execute(
        "SELECT 1 FROM document_chunks WHERE file_hash = %s AND split_strategy = %s LIMIT 1",
        (file_hash, strategy),
    ).fetchone()
    return row is not None


def insert_chunks(conn: psycopg.Connection, filename: str, strategy: str, file_hash: str,
                  chunks: list[str], embeddings: list[list[float]]) -> int:
    """Store all chunks of one document in a single transaction.

    Either every chunk is stored or none is, so a failure halfway never leaves a
    half-indexed document behind (which the duplicate check would then skip forever).

    Args:
        conn: Open connection.
        filename: Base name of the source file.
        strategy: Chunking strategy used.
        file_hash: SHA-256 of the file's bytes.
        chunks: Chunk texts, in document order.
        embeddings: One vector per chunk, same order.
    Returns:
        Number of rows actually inserted (rows skipped by ON CONFLICT are not counted).
    Raises:
        DatabaseError: if the insert fails.
    """
    rows = [
        (text, Vector(vec), filename, strategy, i, file_hash)
        for i, (text, vec) in enumerate(zip(chunks, embeddings))
    ]
    try:
        with conn.transaction(), conn.cursor() as cur:
            # ON CONFLICT: the UNIQUE (file_hash, split_strategy, chunk_index) constraint is
            # the last line of defense against duplicates, e.g. two runs started at once.
            cur.executemany(
                """INSERT INTO document_chunks
                       (chunk_text, embedding, filename, split_strategy, chunk_index, file_hash)
                   VALUES (%s, %s, %s, %s, %s, %s)
                   ON CONFLICT (file_hash, split_strategy, chunk_index) DO NOTHING""",
                rows,
            )
            # After executemany, psycopg 3 rowcount is the total across all statements, so
            # rows skipped by ON CONFLICT are not counted.
            inserted = cur.rowcount
    except psycopg.Error as e:
        raise DatabaseError(f"Failed to store chunks: {type(e).__name__}") from None
    return inserted


def search_chunks(conn: psycopg.Connection, query_embedding: list[float], top_k: int,
                  strategy: str | None = None) -> list[tuple]:
    """Return the top_k chunks closest to the query by cosine distance.

    Args:
        conn: Open connection.
        query_embedding: Normalized query vector.
        top_k: Number of results.
        strategy: If given, only search chunks made with this strategy.
    Returns:
        Rows of (similarity, filename, split_strategy, chunk_index, chunk_text),
        best first. similarity = 1 - cosine distance.
    Raises:
        DatabaseError: if the query fails.
    """
    where = "WHERE split_strategy = %(strategy)s" if strategy else ""
    sql = f"""
        SELECT 1 - (embedding <=> %(q)s) AS similarity,
               filename, split_strategy, chunk_index, chunk_text
        FROM document_chunks
        {where}
        ORDER BY embedding <=> %(q)s
        LIMIT %(k)s
    """
    try:
        # With a WHERE filter, a plain HNSW scan could return fewer than top_k rows
        # (it filters *after* picking nearest candidates). pgvector >= 0.8 iterative
        # scans keep searching until enough rows match the filter.
        conn.execute("SET hnsw.iterative_scan = strict_order")
        return conn.execute(sql, {"q": Vector(query_embedding), "k": top_k, "strategy": strategy}).fetchall()
    except psycopg.Error as e:
        raise DatabaseError(f"Search query failed: {type(e).__name__}") from None


def count_chunks(conn: psycopg.Connection, strategy: str | None = None) -> int:
    """Return how many chunks are stored (optionally for one strategy)."""
    if strategy:
        return conn.execute("SELECT count(*) FROM document_chunks WHERE split_strategy = %s", (strategy,)).fetchone()[0]
    return conn.execute("SELECT count(*) FROM document_chunks").fetchone()[0]
