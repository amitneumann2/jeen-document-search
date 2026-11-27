"""Index a PDF or DOCX file: extract text, chunk it, embed the chunks with Gemini, store them in pgvector.

Usage:
    python index_documents.py --file ./docs/example.pdf [--strategy fixed|sentence|paragraph]
"""

import argparse
import hashlib
import sys
import time
from pathlib import Path

from src.chunking import STRATEGIES, chunk_text
from src.config import EMBEDDING_DIM
from src.db import get_connection, insert_chunks, is_indexed
from src.embeddings import embed_documents
from src.errors import AppError
from src.extract import extract_text


def file_sha256(path: str) -> str:
    """Return the SHA-256 hex digest of a file's bytes (used to detect re-indexing the same content)."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            digest.update(block)
    return digest.hexdigest()


def index_file(file_path: str, strategy: str) -> None:
    """Run the full indexing pipeline for one file and print a summary.

    Order matters: extraction (cheap, validates the file) and the duplicate check
    run before any Gemini call, so a bad file or a re-run never costs API quota.

    Args:
        file_path: Path to a .pdf or .docx file.
        strategy: Chunking strategy name.
    Raises:
        AppError: on any expected failure (bad file, DB down, embedding failed).
    """
    started = time.time()
    text = extract_text(file_path)
    filename = Path(file_path).name
    file_hash = file_sha256(file_path)

    conn = get_connection()
    try:
        if is_indexed(conn, file_hash, strategy):
            print(f"Skipped: {filename} is already indexed with strategy '{strategy}' "
                  f"(same content, sha256 {file_hash[:12]}…). Nothing was stored.")
            return

        chunks = chunk_text(text, strategy)
        print(f"Extracted {len(text):,} characters from {filename}")
        print(f"Split into {len(chunks)} chunks (strategy: {strategy})")

        embeddings = embed_documents(chunks)
        print(f"Created {len(embeddings)} embeddings with Gemini ({EMBEDDING_DIM} dimensions)")

        stored = insert_chunks(conn, filename, strategy, file_hash, chunks, embeddings)
        print(f"Stored {stored} chunks in PostgreSQL in {time.time() - started:.1f}s")
    finally:
        conn.close()


def main() -> None:
    """Parse command-line arguments and run indexing; exit 1 with a clear message on failure."""
    parser = argparse.ArgumentParser(description="Index a PDF or DOCX document for semantic search.")
    parser.add_argument("--file", required=True, help="Path to a .pdf or .docx file")
    parser.add_argument("--strategy", default="paragraph", choices=list(STRATEGIES),
                        help="Chunking strategy (default: paragraph)")
    args = parser.parse_args()

    try:
        index_file(args.file, args.strategy)
    except AppError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
