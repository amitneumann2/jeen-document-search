"""Three text chunking strategies: fixed, sentence and paragraph.

All sizes are in characters. The same MAX_CHUNK_CHARS is used by every strategy, so
when comparing strategies the difference comes from *where* chunks are cut, not
from how big they are.
"""

import re

# Maximum chunk size for all strategies. ~1000 chars is about 200-250 tokens: big enough
# to hold a complete answer, small enough that one chunk stays on one topic.
# (gemini-embedding-001 accepts up to 2048 tokens, so this is far below the limit.)
MAX_CHUNK_CHARS = 1000

# fixed: each window starts FIXED_CHUNK_SIZE - FIXED_OVERLAP chars after the previous one,
# so text cut at a window edge also appears whole in the next window.
FIXED_CHUNK_SIZE = MAX_CHUNK_CHARS
FIXED_OVERLAP = 200

# paragraph: paragraphs shorter than this (headings, one-liners) are merged with a neighbour.
PARAGRAPH_MIN_CHARS = 200

# Sentence boundary: whitespace after . ! or ? — but not after a numbered heading like
# "1." or "1.1." (a digit followed by a period), so "1. Login Issues" stays together.
_SENTENCE_END = re.compile(r"(?<=[.!?])(?<!\d\.)\s+")


def chunk_fixed(text: str, size: int = FIXED_CHUNK_SIZE, overlap: int = FIXED_OVERLAP) -> list[str]:
    """Split text into fixed-size character windows that overlap.

    Ignores sentence and paragraph boundaries, so a chunk may start or end
    mid-word; the overlap makes sure text at a cut also appears in the next chunk.

    Args:
        text: Clean document text.
        size: Window length in characters.
        overlap: Characters shared by consecutive windows (must be < size).
    Returns:
        List of chunk strings.
    """
    if not 0 <= overlap < size:
        raise ValueError("overlap must be >= 0 and smaller than size")
    chunks = []
    start = 0
    while True:
        chunk = text[start:start + size].strip()
        if chunk:
            chunks.append(chunk)
        if start + size >= len(text):
            break
        start += size - overlap
    return chunks


def chunk_sentence(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    """Split text into sentences and group consecutive sentences up to max_chars.

    Never cuts inside a sentence, but ignores paragraph/section boundaries, so one
    chunk can contain the end of one section and the start of the next.

    Args:
        text: Clean document text.
        max_chars: Maximum chunk length.
    Returns:
        List of chunk strings.
    """
    return _pack(split_sentences(text), max_chars, sep=" ")


def chunk_paragraph(text: str, max_chars: int = MAX_CHUNK_CHARS,
                    min_chars: int = PARAGRAPH_MIN_CHARS) -> list[str]:
    """Split text on blank lines, merge very short paragraphs, split overly long ones.

    Follows the author's own structure, so chunks usually match one topic.
    A paragraph shorter than min_chars (e.g. a heading) is glued to the
    paragraph after it; anything still longer than max_chars is then split
    at sentence boundaries.

    Args:
        text: Clean document text (paragraphs separated by "\\n\\n").
        max_chars: Maximum chunk length.
        min_chars: Paragraphs shorter than this get merged.
    Returns:
        List of chunk strings.
    """
    # 1) Glue short paragraphs (headings, one-liners) onto the paragraph that FOLLOWS them,
    #    so a heading always stays with the section it introduces.
    units: list[str] = []
    pending = ""
    for para in text.split("\n\n"):
        para = para.strip()
        if not para:
            continue
        unit = f"{pending}\n\n{para}" if pending else para
        if len(para) < min_chars:
            pending = unit
        else:
            units.append(unit)
            pending = ""
    if pending:  # short text at the very end has nothing after it: attach it backward
        if units:
            units[-1] += "\n\n" + pending
        else:
            units.append(pending)

    # 2) Split anything over max_chars at sentence boundaries. Done after gluing, so a
    #    heading ends up at the start of the first chunk, never alone at the end of one.
    chunks: list[str] = []
    for unit in units:
        if len(unit) > max_chars:
            chunks.extend(_pack(split_sentences(unit), max_chars, sep=" "))
        else:
            chunks.append(unit)
    return chunks


STRATEGIES = {
    "fixed": chunk_fixed,
    "sentence": chunk_sentence,
    "paragraph": chunk_paragraph,
}


def chunk_text(text: str, strategy: str) -> list[str]:
    """Split text with the named strategy.

    Args:
        text: Clean document text.
        strategy: One of "fixed", "sentence", "paragraph".
    Returns:
        List of chunk strings.
    Raises:
        ValueError: if the strategy name is unknown (the message lists valid options).
    """
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy '{strategy}'. Valid options: {', '.join(STRATEGIES)}")
    return STRATEGIES[strategy](text)


def split_sentences(text: str) -> list[str]:
    """Split text into sentences with a simple regex (no NLP library).

    Paragraph breaks always end a sentence, so headings become their own unit.

    Args:
        text: Text to split.
    Returns:
        List of sentences (whitespace-trimmed, empty ones removed).
    """
    sentences = []
    for para in text.split("\n\n"):
        sentences.extend(s.strip() for s in _SENTENCE_END.split(para) if s.strip())
    return sentences


def _pack(units: list[str], max_chars: int, sep: str) -> list[str]:
    """Greedily join consecutive units into chunks of at most max_chars.

    A single unit longer than max_chars (e.g. a huge sentence) is split on
    spaces (or hard-cut if it has none) so the size limit always holds.
    """
    chunks: list[str] = []
    current = ""
    for unit in units:
        if len(unit) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            if " " in unit:
                chunks.extend(_pack(unit.split(" "), max_chars, sep=" "))
            else:  # one giant "word" (e.g. a long URL): hard-cut it
                chunks.extend(unit[i:i + max_chars] for i in range(0, len(unit), max_chars))
            continue
        candidate = f"{current}{sep}{unit}" if current else unit
        if len(candidate) <= max_chars:
            current = candidate
        else:
            chunks.append(current)
            current = unit
    if current:
        chunks.append(current)
    return chunks
