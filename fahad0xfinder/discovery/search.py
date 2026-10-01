"""Search providers.

Providers are modular and degrade gracefully: a provider that requires an API
key (or is unavailable) reports itself unavailable and the engine skips it
without failing the whole run.
"""

from __future__ import annotations

import logging
import re
import time
from abc import ABC, abstractmethod
from typing import Callable
from urllib.parse import urlparse, parse_qs, urljoin

import httpx
from bs4 import BeautifulSoup

from ..utils.urls import is_valid_url, normalize_url
from .sources import DiscoveryCandidate

logger = logging.getLogger("fahad0xfinder.search")

# A conservative, standard browser-ish user agent. We do not spoof crawlers.
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"

# Domains that are clearly aggregators / directories, not authoritative bounty pages.
_AGGREGATOR_HINTS = (
    "bugbountydirectory",
    "bugbounty-list",
    "bounty-list",
    "bugcrowdlist",
    "firebounty",
    "vulnerability-lab",
    "openbugbounty",
    "bugbountyforum",
    "bestbugbounty",
)


class SearchProvider(ABC):
    name: str = "base"

    def __init__(self, timeout: float = 15.0):
        self.timeout = timeout
        self._client = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            follow_redirects=True,
        )

    def close(self) -> None:
        try:
            self._client.close()
        except Exception:
            pass

    @abstractmethod
    def available(self) -> bool:
        """Whether this provider can run without extra credentials."""

    @abstractmethod
    def search(self, query: str, limit: int = 20) -> list[DiscoveryCandidate]:
        """Return discovered candidate URLs (empty list on failure)."""

    def _filter_url(self, url: str) -> bool:
        if not is_valid_url(url):
            return False
        host = (urlparse(url).hostname or "").lower()
        if not host:
            return False
        for hint in _AGGREGATOR_HINTS:
            if hint in host:
                return False
        return True


class DuckDuckGoProvider(SearchProvider):
    name = "duckduckgo"
    _ENDPOINT = "https://html.duckduckgo.com/html/"

    def available(self) -> bool:
        return True

    def search(self, query: str, limit: int = 20) -> list[DiscoveryCandidate]:
        results: list[DiscoveryCandidate] = []
        try:
            resp = self._client.get(
                self._ENDPOINT, params={"q": query}, headers={"Referer": "https://duckduckgo.com/"}
            )
            if resp.status_code >= 400:
                logger.warning("DuckDuckGo returned HTTP %s", resp.status_code)
                return []
            soup = BeautifulSoup(resp.text, "lxml")
            for anchor in soup.select("a.result__a"):
                href = anchor.get("href", "")
                url = self._decode_duckduckgo(href)
                if not self._filter_url(url):
                    continue
                snippet = ""
                snip = anchor.find_parent("div", class_="result")
                if snip and snip.find("a", class_="result__snippet"):
                    snippet = snip.find("a", class_="result__snippet").get_text(" ", strip=True)
                results.append(
                    DiscoveryCandidate(url=url, source=self.name, source_url=self._ENDPOINT, context=snippet)
                )
                if len(results) >= limit:
                    break
        except Exception as exc:  # network / parse errors must not kill the run
            logger.warning("DuckDuckGo search failed: %s", exc)
        return results

    @staticmethod
    def _decode_duckduckgo(href: str) -> str:
        if href.startswith("//"):
            href = "https:" + href
        if "uddg=" in href:
            parsed = urlparse(href)
            query = parse_qs(parsed.query)
            target = query.get("uddg", [href])[0]
            if is_valid_url(target):
                return target
        return href


class BingProvider(SearchProvider):
    name = "bing"
    _ENDPOINT = "https://www.bing.com/search"

    def available(self) -> bool:
        return True

    def search(self, query: str, limit: int = 20) -> list[DiscoveryCandidate]:
        results: list[DiscoveryCandidate] = []
        try:
            resp = self._client.get(self._ENDPOINT, params={"q": query, "count": limit})
            if resp.status_code >= 400:
                logger.warning("Bing returned HTTP %s", resp.status_code)
                return []
            soup = BeautifulSoup(resp.text, "lxml")
            for anchor in soup.select("li.b_algo h2 a"):
                href = anchor.get("href", "")
                if not self._filter_url(href):
                    continue
                snippet = ""
                parent = anchor.find_parent("li", class_="b_algo")
                if parent and parent.find("p"):
                    snippet = parent.find("p").get_text(" ", strip=True)
                results.append(
                    DiscoveryCandidate(url=href, source=self.name, source_url=self._ENDPOINT, context=snippet)
                )
                if len(results) >= limit:
                    break
        except Exception as exc:
            logger.warning("Bing search failed: %s", exc)
        return results


class GitHubProvider(SearchProvider):
    """Repository search via the public (unauthenticated) GitHub REST API.

    Rate limited to ~10 requests/minute without a token. We only use this as a
    supplementary signal and extract the repository ``homepage`` field when it
    looks like a program URL. On rate-limit/availability issues we return [].
    """

    name = "github"
    _ENDPOINT = "https://api.github.com/search/repositories"

    def available(self) -> bool:
        return True

    def search(self, query: str, limit: int = 20) -> list[DiscoveryCandidate]:
        results: list[DiscoveryCandidate] = []
        try:
            resp = self._client.get(
                self._ENDPOINT,
                params={"q": query, "per_page": limit},
                headers={"Accept": "application/vnd.github+json"},
            )
            if resp.status_code in (403, 429):
                logger.warning("GitHub rate limited; skipping.")
                return []
            if resp.status_code >= 400:
                return []
            data = resp.json()
            for item in data.get("items", []):
                for url in (item.get("homepage") or "", item.get("html_url") or ""):
                    if url and is_valid_url(url) and "github.com" not in urlparse(url).hostname:
                        if self._filter_url(url):
                            results.append(
                                DiscoveryCandidate(
                                    url=url,
                                    source=self.name,
                                    source_url=item.get("html_url", ""),
                                    context=item.get("description", ""),
                                )
                            )
                            break
        except Exception as exc:
            logger.warning("GitHub search failed: %s", exc)
        return results


PROVIDER_CLASSES = [DuckDuckGoProvider, BingProvider, GitHubProvider]


class SearchEngine:
    """Runs configured providers against a set of queries."""

    def __init__(self, timeout: float = 15.0, max_concurrent: int = 5, enabled: dict[str, bool] | None = None):
        self.timeout = timeout
        self.max_concurrent = max(1, max_concurrent)
        self.enabled = enabled or {}

    def active_providers(self) -> list[str]:
        return [p.name for p in self._build_providers()]

    def _build_providers(self) -> list[SearchProvider]:
        providers: list[SearchProvider] = []
        for cls in PROVIDER_CLASSES:
            if self.enabled.get(cls.name, True):
                providers.append(cls(timeout=self.timeout))
        return providers

    def run(
        self,
        queries: list[str],
        progress: Callable[[str, dict], None] | None = None,
        limit: int = 20,
    ) -> list[DiscoveryCandidate]:
        """Run all queries against all active providers. Returns deduplicated
        candidate list. Never raises for a single provider failure."""
        candidates: list[DiscoveryCandidate] = []
        seen: set[str] = set()
        providers = self._build_providers()

        if progress:
            progress("search", {"queries": len(queries), "providers": len(providers)})

        for provider in providers:
            if not provider.available():
                logger.info("Provider %s unavailable; skipping.", provider.name)
                continue
            try:
                for idx, query in enumerate(queries):
                    found = provider.search(query, limit=limit)
                    for cand in found:
                        key = normalize_url(cand.url)
                        if key not in seen:
                            seen.add(key)
                            candidates.append(cand)
                    if progress:
                        progress(
                            "search",
                            {
                                "provider": provider.name,
                                "query": query,
                                "query_index": idx,
                                "found": len(found),
                                "total": len(candidates),
                            },
                        )
                    time.sleep(1.0)  # polite pacing between queries
            except Exception as exc:
                logger.warning("Provider %s crashed: %s", provider.name, exc)
            finally:
                provider.close()

        return candidates
