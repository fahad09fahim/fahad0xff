"""HTTP helpers for the recon engine: client factory, limited reads, and a
rate-limit-aware :class:`Fetcher`.

Only ``GET`` and ``HEAD`` are ever issued. The fetcher records response status
back into the :class:`~fahad0xfinder.recon.rate_limiter.TargetRateLimiter` so
429/``Retry-After`` responses trigger adaptive backoff.
"""

from __future__ import annotations

import httpx

from .rate_limiter import TargetRateLimiter

USER_AGENT = "Fahad0xFinder-Recon/0.1 (+local; recon-only)"
MAX_BODY_BYTES = 2_000_000
_ALLOWED_METHODS = ("GET", "HEAD")


def build_client(timeout: float = 15.0, user_agent: str = USER_AGENT) -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": user_agent, "Accept": "*/*"},
        timeout=timeout,
        follow_redirects=True,
    )


def content_type_base(content_type: str) -> str:
    return (content_type or "").split(";")[0].strip().lower()


def is_html(url: str = "", content_type: str = "", head: bytes = b"") -> bool:
    ctype = content_type_base(content_type)
    if ctype in ("text/html", "application/xhtml+xml", "application/xhtml"):
        return True
    sample = head[:512].lstrip().lower()
    return sample.startswith(b"<!doctype html") or sample.startswith(b"<html")


def is_javascript(url: str = "", content_type: str = "", head: bytes = b"") -> bool:
    ctype = content_type_base(content_type)
    if "javascript" in ctype or "ecmascript" in ctype:
        return True
    if url.split("?")[0].lower().endswith((".js", ".mjs", ".cjs")):
        return True
    sample = head[:64].lstrip()
    return sample.startswith((b"(function", b"!function", b"import ", b"const ", b"var "))


def is_xml(content_type: str = "", head: bytes = b"") -> bool:
    ctype = content_type_base(content_type)
    if ctype in ("application/xml", "text/xml") or ctype.endswith("+xml"):
        return True
    sample = head[:256].lstrip().lower()
    return sample.startswith((b"<?xml", b"<urlset", b"<sitemapindex"))


def is_json(content_type: str = "", head: bytes = b"") -> bool:
    ctype = content_type_base(content_type)
    if "json" in ctype:
        return True
    return head[:64].lstrip().startswith((b"{", b"["))


def parse_retry_after(value: str | None, default: float | None = None) -> float | None:
    """Parse a ``Retry-After`` header (seconds form only)."""
    if not value:
        return default
    try:
        return max(0.0, min(float(value), 300.0))
    except (TypeError, ValueError):
        return default


def decode_text(response: httpx.Response, limit: int = MAX_BODY_BYTES) -> str:
    try:
        data = response.content or b""
        if len(data) > limit:
            data = data[:limit]
        return data.decode(response.encoding or "utf-8", errors="ignore")
    except Exception:
        return ""


class Fetcher:
    """Client + limiter wrapper that only issues GET/HEAD."""

    def __init__(self, client: httpx.Client, limiter: TargetRateLimiter, timeout: float = 15.0):
        self.client = client
        self.limiter = limiter
        self.timeout = timeout

    def request(self, target: str, url: str, method: str = "GET") -> httpx.Response | None:
        method = method.upper()
        if method not in _ALLOWED_METHODS:
            return None
        with self.limiter.acquire(target):
            try:
                response = self.client.request(method, url, timeout=self.timeout)
            except Exception:
                self.limiter.record(target, 0)
                return None
            self.limiter.record(
                target, response.status_code, parse_retry_after(response.headers.get("retry-after"))
            )
            return response

    def get(self, target: str, url: str) -> httpx.Response | None:
        return self.request(target, url, "GET")

    def text(self, target: str, url: str, limit: int = MAX_BODY_BYTES) -> str:
        response = self.get(target, url)
        if response is None or response.status_code >= 400:
            return ""
        return decode_text(response, limit)
