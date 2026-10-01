"""Content hashing and normalization for change detection."""

from __future__ import annotations

import hashlib
import re

_WS_RE = re.compile(r"\s+")
_PRICE_RE = re.compile(r"(\$|€|£|USD|EUR|GBP)\s?[\d,]+")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4}")


def normalize_text(text: str | None) -> str:
    """Normalize free text: strip tags, collapse whitespace, lowercase.

    Used before hashing so trivial HTML/whitespace changes are ignored.
    """
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)  # crude tag strip
    text = re.sub(r"[^\w\s$€£%.-]", " ", text)
    text = _WS_RE.sub(" ", text)
    return text.strip().lower()


def content_hash(text: str | None) -> str:
    """Stable SHA-256 of normalized content."""
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


def semantic_hash(text: str | None) -> str:
    """A hash that ignores volatile tokens (dates, prices) so cosmetic updates
    do not register as meaningful changes."""
    if not text:
        return ""
    normalized = normalize_text(text)
    normalized = _DATE_RE.sub("<date>", normalized)
    normalized = _PRICE_RE.sub("<price>", normalized)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
