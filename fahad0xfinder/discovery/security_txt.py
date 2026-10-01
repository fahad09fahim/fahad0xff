"""security.txt discovery and parsing."""

from __future__ import annotations

import logging
from typing import Callable

import httpx

from ..utils.urls import is_valid_url, extract_domain
from .sources import DiscoveryCandidate, SecurityTxtResult

logger = logging.getLogger("fahad0xfinder.security_txt")

_PATHS = ("/.well-known/security.txt", "/security.txt")


def _parse(content: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip().lower()
        value = value.strip()
        if key and value and key not in fields:
            fields[key] = value
    return fields


def fetch_security_txt(domain: str, client: httpx.Client | None = None) -> SecurityTxtResult:
    """Attempt to fetch and parse security.txt for a domain."""
    own_client = client is None
    if own_client:
        client = httpx.Client(
            headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"},
            timeout=10.0,
            follow_redirects=True,
        )
    result = SecurityTxtResult(domain=domain)
    try:
        for path in _PATHS:
            url = f"https://{domain}{path}"
            try:
                resp = client.get(url)
                if resp.status_code == 200 and "text/plain" in resp.headers.get("content-type", "") or (
                    resp.status_code == 200 and resp.text and "contact:" in resp.text.lower()
                ):
                    fields = _parse(resp.text)
                    result.url = url
                    result.contact = fields.get("contact", "")
                    result.policy = fields.get("policy", "")
                    result.preferred_languages = fields.get("preferred-languages", "")
                    result.canonical = fields.get("canonical", "")
                    result.encryption = fields.get("encryption", "")
                    result.acknowledges = fields.get("acknowledgments", fields.get("acknowledgements", ""))
                    result.expires = fields.get("expires", "")
                    break
            except Exception:
                continue
    finally:
        if own_client:
            client.close()
    return result


def discover_from_domains(
    domains: list[str],
    client: httpx.Client,
    progress: Callable[[str, dict], None] | None = None,
) -> list[DiscoveryCandidate]:
    """Check security.txt for each domain and yield candidate policy URLs that
    point at security/bounty disclosure pages."""
    candidates: list[DiscoveryCandidate] = []
    for idx, domain in enumerate(domains):
        result = fetch_security_txt(domain, client=client)
        if progress:
            progress("security_txt", {"domain": domain, "index": idx, "found": bool(result.url)})
        if result.policy and is_valid_url(result.policy):
            candidates.append(
                DiscoveryCandidate(
                    url=result.policy,
                    source="security_txt",
                    source_url=result.url or f"https://{domain}",
                    context=result.contact or "",
                )
            )
    return candidates
