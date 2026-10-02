"""Open directory-listing detection (recon only).

Walks up the parent paths of discovered URLs and probes each for an open
directory listing using strong/weak HTML heuristics (nginx/Apache/IIS/Tomcat
autoindex pages).
"""

from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlparse, urlunparse

from .extract import Scope
from .http import Fetcher, content_type_base, decode_text, is_html

logger = logging.getLogger("fahad0xfinder.recon.dlisting")

MAX_BODY = 262_144
_TITLE_RE = re.compile(r"<title[^>]*>([^<]+)</title>", re.IGNORECASE)

STRONG_PATTERNS = [
    re.compile(r"index of\s+/", re.IGNORECASE),
    re.compile(r"<title>\s*index of\b", re.IGNORECASE),
    re.compile(r"<h1>\s*index of\b", re.IGNORECASE),
    re.compile(r"directory listing for\s*/", re.IGNORECASE),
    re.compile(r"directory listing of\s*/", re.IGNORECASE),
    re.compile(r"\[to parent directory\]", re.IGNORECASE),
    re.compile(r"<title>\s*directory listing\b", re.IGNORECASE),
    re.compile(r'alt="\[(?:dir|folder|directory)\]"', re.IGNORECASE),
    re.compile(r'class="listing"', re.IGNORECASE),
    re.compile(r'id="listing"', re.IGNORECASE),
    re.compile(r"tomcat.*?directory listing", re.IGNORECASE | re.DOTALL),
]
WEAK_PATTERNS = [
    re.compile(r"parent directory", re.IGNORECASE),
    re.compile(r"<(?:th|td|a)[^>]*>\s*last modified\s*</(?:th|td|a)>", re.IGNORECASE),
    re.compile(r"<(?:th|td|a)[^>]*>\s*size\s*</(?:th|td|a)>", re.IGNORECASE),
    re.compile(r"\[DIR\]", re.IGNORECASE),
]


@dataclass
class ListingHit:
    url: str
    status_code: int = 0
    title: str = ""
    confidence: str = "MEDIUM"  # HIGH | MEDIUM


def detect_listing(body: str) -> str:
    """Return HIGH/MEDIUM confidence, or '' if not a listing."""
    sample = body or ""
    for pattern in STRONG_PATTERNS:
        if pattern.search(sample):
            return "HIGH"
    weak = sum(1 for pattern in WEAK_PATTERNS if pattern.search(sample))
    return "MEDIUM" if weak >= 3 else ""


def parent_paths(url: str) -> list[str]:
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return []
    segments = [seg for seg in (parts.path or "/").split("/") if seg]
    out: list[str] = []
    for i in range(1, len(segments)):
        path = "/" + "/".join(segments[:i]) + "/"
        out.append(urlunparse((parts.scheme.lower(), parts.netloc.lower(), path, "", "", "")))
    return out


def candidate_parents(urls: list[str], max_urls: int = 80, extra: list[str] | None = None) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for url in list(urls)[:max_urls] + list(extra or []):
        for parent in parent_paths(url):
            if parent not in seen:
                seen.add(parent)
                out.append(parent)
    return out


def probe(
    fetcher: Fetcher,
    scope: Scope,
    urls: list[str],
    *,
    max_urls: int = 80,
    progress: Callable[[str, dict], None] | None = None,
    stop_event: threading.Event | None = None,
) -> list[ListingHit]:
    targets = candidate_parents(urls, max_urls=max_urls)
    hits: list[ListingHit] = []
    for index, url in enumerate(targets):
        if stop_event and stop_event.is_set():
            break
        if not scope.in_scope(url):
            continue
        response = fetcher.get(urlparse(url).netloc, url)
        if response is None or response.status_code != 200:
            continue
        ctype = response.headers.get("content-type", "")
        body = decode_text(response, MAX_BODY)
        if not is_html(url, ctype, body[:512].encode()):
            continue
        confidence = detect_listing(body)
        if not confidence:
            continue
        title = _TITLE_RE.search(body)
        hits.append(
            ListingHit(
                url=str(response.url), status_code=response.status_code,
                title=(" ".join(title.group(1).split())[:200] if title else ""), confidence=confidence,
            )
        )
        if progress:
            progress("dlisting", {"found": len(hits), "url": str(response.url)})
    if progress:
        progress("dlisting", {"checked": len(targets), "found": len(hits)})
    return hits
