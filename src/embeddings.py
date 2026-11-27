"""Gemini embeddings: batching, retry with backoff, L2 normalization."""

import math
import time

from google import genai
from google.genai import errors, types

from src.config import EMBEDDING_DIM, get_setting
from src.errors import EmbeddingError

MODEL = "gemini-embedding-001"
BATCH_SIZE = 100          # max number of texts per embed_content request
MAX_ATTEMPTS = 3          # 1 try + 2 retries
BACKOFF_SECONDS = 2       # wait 2s, then 4s between attempts

# HTTP status codes worth retrying: rate limit / quota (429) and server-side errors (5xx).
# Anything else (400 bad request, 401/403 bad key) will fail the same way again, so we stop at once.
_RETRYABLE_CODES = {429, 500, 502, 503, 504}

_client = None


def _get_client() -> genai.Client:
    """Create the Gemini client once, using GEMINI_API_KEY from .env."""
    global _client
    if _client is None:
        _client = genai.Client(api_key=get_setting("GEMINI_API_KEY"))
    return _client


def embed_documents(texts: list[str]) -> list[list[float]]:
    """Embed document chunks for storage (task_type RETRIEVAL_DOCUMENT).

    Args:
        texts: Chunk texts.
    Returns:
        One normalized EMBEDDING_DIM-dimensional vector per text, in the same order.
    Raises:
        EmbeddingError: if the API call fails after all retries.
    """
    vectors = []
    for start in range(0, len(texts), BATCH_SIZE):
        vectors.extend(_embed_batch(texts[start:start + BATCH_SIZE], "RETRIEVAL_DOCUMENT"))
    return vectors


def embed_query(text: str) -> list[float]:
    """Embed a search query (task_type RETRIEVAL_QUERY).

    The model embeds questions and documents slightly differently so that a short
    question lands close to the passage that answers it.

    Args:
        text: The user's search query.
    Returns:
        A normalized EMBEDDING_DIM-dimensional vector.
    Raises:
        EmbeddingError: if the API call fails after all retries.
    """
    return _embed_batch([text], "RETRIEVAL_QUERY")[0]


def _embed_batch(texts: list[str], task_type: str) -> list[list[float]]:
    """Send one embed_content request, retrying transient failures with exponential backoff."""
    client = _get_client()
    config = types.EmbedContentConfig(task_type=task_type, output_dimensionality=EMBEDDING_DIM)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = client.models.embed_content(model=MODEL, contents=texts, config=config)
            vectors = [_normalize(e.values) for e in response.embeddings]
            if len(vectors) != len(texts):
                raise EmbeddingError("Embedding failed: Gemini returned a different number of vectors than requested.")
            return vectors
        except errors.APIError as e:
            if e.code not in _RETRYABLE_CODES:
                raise EmbeddingError(_describe_api_error(e)) from None
            reason = _describe_api_error(e)
        except EmbeddingError:
            raise
        except Exception as e:
            # Network problems (DNS, connection refused, timeout) surface as httpx errors.
            reason = f"Embedding failed: could not reach the Gemini API ({type(e).__name__})."
        if attempt < MAX_ATTEMPTS:
            time.sleep(BACKOFF_SECONDS * 2 ** (attempt - 1))
    raise EmbeddingError(f"{reason} Gave up after {MAX_ATTEMPTS} attempts.")


def _describe_api_error(e: errors.APIError) -> str:
    """Turn a Gemini API error into a short, user-facing message (never includes the key)."""
    if e.code in (400, 401, 403) and "API key" in (e.message or ""):
        return "Embedding failed: Gemini rejected the API key. Check GEMINI_API_KEY in .env."
    if e.code == 429:
        return "Embedding failed: Gemini rate limit or quota exceeded (HTTP 429)."
    return f"Embedding failed: Gemini API returned HTTP {e.code} ({e.status})."


def _normalize(values: list[float]) -> list[float]:
    """Scale a vector to length 1.

    Gemini only returns normalized vectors at the full 3072 dimensions; truncated
    outputs (like 768) must be normalized by the caller, per the Gemini docs.
    Cosine distance itself ignores length, but unit vectors keep scores consistent
    and make cosine similarity equal to the plain dot product.
    """
    norm = math.sqrt(sum(v * v for v in values))
    if norm == 0:
        raise EmbeddingError("Embedding failed: Gemini returned an all-zero vector.")
    return [v / norm for v in values]
