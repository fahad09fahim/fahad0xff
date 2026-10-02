"""Passive historical URL sources (read-only).

Wayback Machine CDX is the primary source; Common Crawl index is optional.
Both are third-party services queried in bounded pages with polite pacing.
Nothing is fetched from the target here — only URL lists.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Callable

import httpx

from ..utils.urls import is_valid_url

logger = logging.getLogger("fahad0xfinder.recon.historical")

WAYBACK_CDX = "https://web.archive.org/cdx/search/cdx"
COLLINFO_URL = "https://index.commoncrawl.org/collinfo.json"
USER_AGENT = "Fahad0xFinder-Recon/0.1 (+local; recon-only)"


def _pacer(min_interval: float):
    state = {"last": 0.0}
    lock = threading.Lock()

    def wait() -> None:
        with lock:
            gap = min_interval - (time.monotonic() - state["last"])
            if gap > 0:
                time.sleep(gap)
            state["last"] = time.monotonic()

    return wait


def wayback_urls(
    client: httpx.Client,
    domain: str,
    *,
    max_urls: int = 5000,
    max_pages: int = 20,
    start_year: int = 2016,
    page_size: int = 500,
    min_interval: float = 1.0,
    progress: Callable[[str, dict], None] | None = None,
    stop_event: threading.Event | None = None,
) -> list[str]:
    """Collect distinct historical URLs for ``*.domain`` from the Wayback CDX API."""
    if not domain:
        return []
    wait = _pacer(min_interval)
    found: list[str] = []
    seen: set[str] = set()
    for page in range(max_pages):
        if stop_event and stop_event.is_set():
            break
        if len(found) >= max_urls:
            break
        params = {
            "url": f"*.{domain}",
            "output": "text",
            "fl": "original",
            "collapse": "urlkey",
            "filter": "statuscode:200",
            "from": str(start_year),
            "page": str(page),
            "pageSize": str(page_size),
        }
        wait()
        try:
            resp = client.get(WAYBACK_CDX, params=params)
        except Exception as exc:
            logger.debug("Wayback request failed: %s", exc)
            break
        if resp.status_code != 200 or not resp.text.strip():
            break
        rows = [line.strip() for line in resp.text.splitlines() if line.strip()]
        new = 0
        for url in rows:
            if url in seen or not is_valid_url(url):
                continue
            seen.add(url)
            found.append(url)
            new += 1
            if len(found) >= max_urls:
                break
        if progress:
            progress("historical", {"source": "wayback", "page": page + 1, "collected": len(found)})
        if new == 0 or len(rows) < page_size:
            break
    return found


def commoncrawl_urls(
    client: httpx.Client,
    domain: str,
    *,
    max_urls: int = 5000,
    min_interval: float = 1.0,
    progress: Callable[[str, dict], None] | None = None,
    stop_event: threading.Event | None = None,
) -> list[str]:
    """Collect URLs for ``*.domain`` from the latest Common Crawl index."""
    if not domain:
        return []
    wait = _pacer(min_interval)
    wait()
    try:
        collinfo = client.get(COLLINFO_URL).json()
    except Exception as exc:
        logger.debug("Common Crawl collinfo failed: %s", exc)
        return []
    if not isinstance(collinfo, list) or not collinfo:
        return []
    index_api = collinfo[0].get("cdx-api") or ""
    if not index_api:
        return []

    found: list[str] = []
    seen: set[str] = set()
    page = 0
    while len(found) < max_urls and page < 20:
        if stop_event and stop_event.is_set():
            break
        params = {"url": f"*.{domain}/*", "output": "json", "fl": "url", "collapse": "urlkey", "pageSize": "500", "page": str(page)}
        wait()
        try:
            resp = client.get(index_api, params=params)
        except Exception:
            break
        if resp.status_code != 200 or not resp.text.strip():
            break
        rows = resp.text.splitlines()
        new = 0
        for line in rows:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            url = record.get("url") or ""
            if url and url not in seen and is_valid_url(url):
                seen.add(url)
                found.append(url)
                new += 1
                if len(found) >= max_urls:
                    break
        if progress:
            progress("historical", {"source": "commoncrawl", "page": page + 1, "collected": len(found)})
        if new == 0:
            break
        page += 1
    return found
