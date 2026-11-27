"""Semantic search over indexed document chunks.

Usage:
    python search.py --query "login issue" [--top-k 5] [--strategy paragraph|fixed|sentence|all] [--min-score 0.5]
"""

import argparse
import sys
import textwrap

from src.chunking import STRATEGIES
from src.db import count_chunks, get_connection, search_chunks
from src.embeddings import embed_query
from src.errors import AppError, NoResultsError

DEFAULT_TOP_K = 5
# paragraph performed best in our comparison, and searching one strategy avoids the same
# passage showing up three times (once per strategy). "all" searches every strategy.
DEFAULT_STRATEGY = "paragraph"
# Chosen by measurement (scripts/measure_threshold.py): relevant queries scored >= 0.6300,
# irrelevant ones <= 0.5320, so the default sits at the midpoint (0.581, rounded).
DEFAULT_MIN_SCORE = 0.58
PREVIEW_CHARS = 300


def search(query: str, top_k: int, strategy: str | None, min_score: float) -> list[tuple]:
    """Embed the query and return matching chunks with similarity >= min_score.

    The empty-table check runs before the Gemini call, so searching an empty
    index never spends API quota.

    Args:
        query: Free-text search query.
        top_k: Maximum number of results.
        strategy: Only search chunks of this strategy (None = all strategies).
        min_score: Minimum cosine similarity (0-1) for a result to be shown.
    Returns:
        Rows of (similarity, filename, split_strategy, chunk_index, chunk_text), best first.
    Raises:
        NoResultsError: if nothing is indexed, or nothing scores above min_score.
        AppError: for embedding / database failures.
    """
    if not query.strip():
        raise AppError("The query is empty. Pass some text with --query.")

    conn = get_connection()
    try:
        if count_chunks(conn, strategy) == 0:
            scope = f" with strategy '{strategy}'" if strategy else ""
            raise NoResultsError(f"No documents are indexed{scope} yet. Run index_documents.py first.")
        rows = search_chunks(conn, embed_query(query), top_k, strategy)
    finally:
        conn.close()

    results = [r for r in rows if r[0] >= min_score]
    if not results:
        raise NoResultsError(
            f"No results with similarity >= {min_score:.2f} (best match scored {rows[0][0]:.4f}). "
            "Try rephrasing the query or lowering --min-score."
        )
    return results


def print_results(query: str, results: list[tuple], strategy: str | None, min_score: float) -> None:
    """Print results best-first: score, source, strategy, chunk position and a text preview."""
    scope = f"strategy: {strategy}" if strategy else "all strategies"
    print(f'Query: "{query}"  ({scope}, min score {min_score:.2f})')
    print(f"{len(results)} result(s), best first:\n")
    for rank, (score, filename, strat, idx, text) in enumerate(results, start=1):
        print(f"{rank}. score {score:.4f} | {filename} | {strat} | chunk #{idx}")
        preview = " ".join(text.split())
        if len(preview) > PREVIEW_CHARS:
            preview = preview[:PREVIEW_CHARS].rsplit(" ", 1)[0] + " …"
        print(textwrap.indent(textwrap.fill(preview, width=100), "   "))
        print()


def _positive_int(value: str) -> int:
    """argparse type: an integer >= 1."""
    try:
        n = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"must be a whole number, got '{value}'") from None
    if n < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return n


def _score(value: str) -> float:
    """argparse type: a float between 0 and 1."""
    try:
        x = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"must be a number between 0 and 1, got '{value}'") from None
    if not 0.0 <= x <= 1.0:
        raise argparse.ArgumentTypeError("must be between 0 and 1")
    return x


def main() -> None:
    """Parse command-line arguments and run the search; exit 1 with a clear message on failure."""
    parser = argparse.ArgumentParser(description="Semantic search over indexed documents.")
    parser.add_argument("--query", required=True, help="Text to search for")
    parser.add_argument("--top-k", type=_positive_int, default=DEFAULT_TOP_K,
                        help=f"Number of results (default: {DEFAULT_TOP_K})")
    parser.add_argument("--strategy", choices=[*STRATEGIES, "all"], default=DEFAULT_STRATEGY,
                        help=f"Chunking strategy to search, or 'all' (default: {DEFAULT_STRATEGY})")
    parser.add_argument("--min-score", type=_score, default=DEFAULT_MIN_SCORE,
                        help=f"Minimum similarity 0-1 (default: {DEFAULT_MIN_SCORE})")
    args = parser.parse_args()

    strategy = None if args.strategy == "all" else args.strategy

    try:
        results = search(args.query, args.top_k, strategy, args.min_score)
    except AppError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    print_results(args.query, results, strategy, args.min_score)


if __name__ == "__main__":
    main()
