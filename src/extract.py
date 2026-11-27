"""Text extraction from PDF and DOCX files, plus text cleaning."""

import logging
import re
import unicodedata
from pathlib import Path

from docx import Document
from pypdf import PdfReader

from src.errors import ExtractionError

SUPPORTED_EXTENSIONS = (".pdf", ".docx")

# pypdf logs harmless warnings about malformed-but-readable PDFs (e.g. "Ignoring wrong
# pointing object"); hide them so CLI output stays clean.
logging.getLogger("pypdf").setLevel(logging.ERROR)


def extract_text(file_path: str) -> str:
    """Extract and clean the text of a PDF or DOCX file.

    Args:
        file_path: Path to the input file.
    Returns:
        Cleaned text, with paragraphs separated by a blank line ("\\n\\n").
    Raises:
        ExtractionError: if the file is missing, has an unsupported type, cannot be
        read, or contains no extractable text (e.g. a scanned PDF).
    """
    path = Path(file_path)
    if not path.is_file():
        raise ExtractionError(f"File not found: {file_path}")

    ext = path.suffix.lower()
    if ext == ".pdf":
        raw = _extract_pdf(path)
    elif ext == ".docx":
        raw = _extract_docx(path)
    else:
        raise ExtractionError(
            f"Unsupported file type '{ext or '(none)'}'. Supported types: {', '.join(SUPPORTED_EXTENSIONS)}"
        )

    text = clean_text(raw)
    if not text:
        hint = " It may be a scanned (image-only) PDF, which needs OCR (not supported)." if ext == ".pdf" else ""
        raise ExtractionError(f"No extractable text found in {path.name}.{hint}")
    return text


def _extract_pdf(path: Path) -> str:
    """Return the raw text of all pages of a PDF.

    Uses pypdf's "layout" mode because it keeps the vertical gaps between paragraphs
    as blank lines; the default mode returns every line separated by a single
    newline, which would make paragraph boundaries undetectable.
    """
    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            raise ExtractionError(f"{path.name} is password-protected and cannot be read.")
        pages = [page.extract_text(extraction_mode="layout") or "" for page in reader.pages]
    except ExtractionError:
        raise
    except Exception:
        # Any parser failure (corrupt file, not really a PDF, ...) becomes one clear message.
        raise ExtractionError(f"Could not read {path.name} as a PDF (the file may be corrupted).") from None
    # Single newline between pages so a paragraph that continues onto the next page stays whole.
    return "\n".join(pages)


def _extract_docx(path: Path) -> str:
    """Return the text of a DOCX file, one Word paragraph per block, separated by blank lines.

    Only body paragraphs are read (not tables, headers or footers), which covers
    normal prose documents.
    """
    try:
        doc = Document(str(path))
    except Exception:
        raise ExtractionError(f"Could not read {path.name} as a DOCX (the file may be corrupted).") from None
    return "\n\n".join(p.text for p in doc.paragraphs)


def clean_text(text: str) -> str:
    """Normalize extracted text while keeping paragraph breaks.

    Steps:
      1. Unicode NFKC normalization (e.g. the single "ﬁ" ligature character -> "fi",
         non-breaking space -> normal space).
      2. Unify line endings; remove control characters, zero-width characters and soft hyphens.
      3. Re-join words hyphenated across a line break ("authenti-\\ncation" -> "authentication").
      4. Split into paragraphs on blank lines; inside each paragraph, join lines and
         collapse repeated spaces/tabs into a single space.

    Args:
        text: Raw extracted text.
    Returns:
        Clean text with paragraphs separated by "\\n\\n" (empty string if nothing is left).
    """
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f­​-‍﻿]", "", text)
    # Only when the next line starts with a lowercase letter, so "COVID-\n19" style
    # tokens and list dashes are left alone.
    text = re.sub(r"(\w)-\n[ \t]*([a-z])", r"\1\2", text)

    paragraphs = []
    for block in re.split(r"\n[ \t]*\n", text):
        para = re.sub(r"\s+", " ", block).strip()
        if para:
            paragraphs.append(para)
    return "\n\n".join(paragraphs)
