"""URL normalization and domain helpers."""

from __future__ import annotations

import re
from urllib.parse import urlsplit, urlunsplit, urljoin

# Common two-part public suffixes. A fuller list lives in the `tld` package, but
# we avoid the dependency and keep this small for the common cases.
_TWO_PART_SUFFIXES = {
    "co.uk", "org.uk", "ac.uk", "gov.uk", "me.uk", "net.uk",
    "com.au", "net.au", "org.au", "com.br", "com.cn", "com.mx",
    "co.jp", "ne.jp", "or.jp", "co.nz", "com.sg", "com.tr",
    "co.in", "co.za", "com.ar", "com.tw", "co.kr", "com.hk",
}

_SCHEME_RE = re.compile(r"^https?://", re.IGNORECASE)
_HOST_RE = re.compile(r"^[a-z0-9.\-]+$", re.IGNORECASE)


def is_valid_url(url: str) -> bool:
    if not url or not isinstance(url, str):
        return False
    url = url.strip()
    if not _SCHEME_RE.match(url):
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return bool(parts.scheme in ("http", "https") and parts.netloc)


def ensure_absolute(url: str, base: str | None) -> str | None:
    """Resolve a possibly-relative URL against a base. Returns None if invalid."""
    if not url:
        return None
    url = url.strip()
    if not url or url.startswith(("mailto:", "tel:", "javascript:", "data:")):
        return None
    if base and not _SCHEME_RE.match(url):
        url = urljoin(base, url)
    return url if is_valid_url(url) else None


def normalize_url(url: str) -> str:
    """Normalize a URL for storage/dedup: lowercase host, default port removal,
    trailing slash removed, fragment stripped, query kept."""
    if not url:
        return ""
    url = url.strip()
    if not _SCHEME_RE.match(url):
        url = "https://" + url
    try:
        parts = urlsplit(url)
    except ValueError:
        return url

    scheme = parts.scheme.lower() or "https"
    hostname = (parts.hostname or "").lower()
    if not hostname:
        return url
    try:
        port = parts.port
    except ValueError:
        port = None
    netloc = hostname
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = f"{hostname}:{port}"

    path = parts.path or "/"
    while len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    if path == "/":
        path = ""
    query = parts.query
    normalized = urlunsplit((scheme, netloc, path, query, ""))
    return normalized


def canonical_url(url: str) -> str:
    """Canonical form used for deduplication. Equivalent to normalize_url plus
    sorting query parameters so ``?a=1&b=2`` equals ``?b=2&a=1``."""
    url = normalize_url(url)
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    if parts.query:
        pairs = sorted(parts.query.split("&"))
        query = "&".join(pairs)
    else:
        query = ""
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))


def extract_domain(url: str) -> str:
    """Return the full hostname lowercased, without a leading ``www.``."""
    try:
        parts = urlsplit(normalize_url(url))
        host = (parts.hostname or "").lower()
    except ValueError:
        return ""
    if host.startswith("www."):
        host = host[4:]
    return host


def registrable_domain(url: str) -> str:
    """Best-effort registrable domain (e.g. ``security.example.co.uk`` -> ``example.co.uk``)."""
    host = extract_domain(url)
    if not host:
        return ""
    labels = host.split(".")
    if len(labels) <= 2:
        return host
    # Try the last two labels; if that pair is a known public suffix, take three.
    last_two = ".".join(labels[-2:])
    if last_two in _TWO_PART_SUFFIXES and len(labels) >= 3:
        return ".".join(labels[-3:])
    return last_two


def is_same_site(a: str, b: str) -> bool:
    """Whether two URLs belong to the same registrable domain."""
    return registrable_domain(a) == registrable_domain(b)


def url_to_program_url(url: str) -> str:
    return normalize_url(url)
