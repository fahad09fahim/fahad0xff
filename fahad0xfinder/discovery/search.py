"""Search providers.

Providers are modular and degrade gracefully: a provider that requires an API
key (or is unavailable) reports itself unavailable and the engine skips it
without failing the whole run.
"""

from __future__ import annotations

import base64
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


def _b64url_decode(value: str) -> str:
    """Decode a base64url-encoded string (as used in Bing redirect params)."""
    padded = value + "=" * (-len(value) % 4)
    try:
        return base64.urlsafe_b64decode(padded).decode("utf-8", errors="ignore")
    except Exception:
        return ""

# A conservative, standard browser-ish user agent. We do not spoof crawlers.
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"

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
            headers={
                "User-Agent": USER_AGENT,
                "Accept-Language": "en-US,en;q=0.9",
            },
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
                href = self._decode_redirect(anchor.get("href", ""))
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

    @staticmethod
    def _decode_redirect(href: str) -> str:
        """Bing wraps results in /ck/a redirects with a base64url ``u`` param."""
        if "/ck/a" in href or "/ck/a?" in href:
            parsed = urlparse(href)
            query = parse_qs(parsed.query)
            target = query.get("u", [""])[0]
            if target:
                decoded = _b64url_decode(target)
                if is_valid_url(decoded):
                    return decoded
        return href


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


class HtmlSearchProvider(SearchProvider):
    """Generic HTML search provider: fetch a results page and extract links."""

    endpoint = ""
    query_param = "q"
    result_selector = "a"
    extra_params: dict = {}

    def available(self) -> bool:
        return bool(self.endpoint)

    def search(self, query: str, limit: int = 20) -> list[DiscoveryCandidate]:
        results: list[DiscoveryCandidate] = []
        try:
            params = {self.query_param: query, **self.extra_params}
            resp = self._client.get(self.endpoint, params=params)
            if resp.status_code >= 400:
                logger.warning("%s returned HTTP %s", self.name, resp.status_code)
                return []
            soup = BeautifulSoup(resp.text, "lxml")
            for anchor in soup.select(self.result_selector):
                href = self._clean_url(anchor.get("href", ""))
                if not self._filter_url(href):
                    continue
                snippet = ""
                parent = anchor.find_parent(["li", "div", "article"])
                if parent:
                    p = parent.find("p") or parent.find("span")
                    if p:
                        snippet = p.get_text(" ", strip=True)
                results.append(
                    DiscoveryCandidate(url=href, source=self.name, source_url=self.endpoint, context=snippet)
                )
                if len(results) >= limit:
                    break
        except Exception as exc:
            logger.warning("%s search failed: %s", self.name, exc)
        return results

    @staticmethod
    def _clean_url(href: str) -> str:
        if href.startswith("//"):
            return "https:" + href
        return href


class YandexProvider(HtmlSearchProvider):
    name = "yandex"
    endpoint = "https://yandex.com/search/"
    query_param = "text"
    result_selector = "a.link, li.serp-item h2 a"


class BaiduProvider(HtmlSearchProvider):
    name = "baidu"
    endpoint = "https://www.baidu.com/s"
    query_param = "wd"
    result_selector = "h3 a, .result h3 a"


class BraveProvider(HtmlSearchProvider):
    name = "brave"
    endpoint = "https://search.brave.com/search"
    result_selector = "a[data-testid='result-title'], .snippet a, #results a[href]"


class SwisscowsProvider(HtmlSearchProvider):
    name = "swisscows"
    endpoint = "https://swisscows.com/web"
    query_param = "query"
    result_selector = "a.title, .item a[href]"


class AolProvider(HtmlSearchProvider):
    name = "aol"
    endpoint = "https://search.aol.com/aol/search"
    result_selector = "h3 a, .algo a[href]"


class YepProvider(HtmlSearchProvider):
    name = "yep"
    endpoint = "https://yep.com/web"
    result_selector = "a[data-href], .result a[href]"

    @staticmethod
    def _clean_url(href: str) -> str:
        return href


class GibiruProvider(HtmlSearchProvider):
    name = "gibiru"
    endpoint = "https://gibiru.com/results.html"
    result_selector = "a.title, h2 a[href]"


class GoogleProvider(SearchProvider):
    """Google web search.

    Google frequently serves a consent/challenge page to non-browser clients,
    so results may be empty. Result links are wrapped in ``/url?q=`` redirects
    which we decode to the real target.
    """

    name = "google"
    _ENDPOINT = "https://www.google.com/search"

    def available(self) -> bool:
        return True

    def search(self, query: str, limit: int = 20) -> list[DiscoveryCandidate]:
        results: list[DiscoveryCandidate] = []
        try:
            resp = self._client.get(self._ENDPOINT, params={"q": query, "num": limit})
            if resp.status_code >= 400:
                return []
            soup = BeautifulSoup(resp.text, "lxml")
            for anchor in soup.select("a[href^='/url?q='], div.g a[href^='http']"):
                href = self._decode(anchor.get("href", ""))
                if not self._filter_url(href):
                    continue
                results.append(
                    DiscoveryCandidate(url=href, source=self.name, source_url=self._ENDPOINT)
                )
                if len(results) >= limit:
                    break
        except Exception as exc:
            logger.warning("Google search failed: %s", exc)
        return results

    @staticmethod
    def _decode(href: str) -> str:
        if href.startswith("/url?q="):
            parsed = urlparse("https://www.google.com" + href)
            target = parse_qs(parsed.query).get("q", [""])[0]
            if is_valid_url(target):
                return target
        return href


class StractProvider(SearchProvider):
    """Stract is an open-source search engine with a free, no-key JSON API."""

    name = "stract"
    _ENDPOINT = "https://stract.com/api/search"

    def available(self) -> bool:
        return True

    def search(self, query: str, limit: int = 20) -> list[DiscoveryCandidate]:
        results: list[DiscoveryCandidate] = []
        try:
            resp = self._client.get(self._ENDPOINT, params={"q": query, "num": limit})
            if resp.status_code >= 400:
                return []
            data = resp.json()
            pages = data.get("webpages") or data.get("results") or []
            for item in pages:
                url = item.get("url") or ""
                if not self._filter_url(url):
                    continue
                results.append(
                    DiscoveryCandidate(url=url, source=self.name, source_url=self._ENDPOINT, context=item.get("title", ""))
                )
                if len(results) >= limit:
                    break
        except Exception as exc:
            logger.warning("Stract search failed: %s", exc)
        return results


class SearXNGProvider(SearchProvider):
    """Meta-search via public SearXNG instances (JSON when available)."""

    name = "searxng"
    _INSTANCES = [
        "https://searx.be",
        "https://searx.tiekoetter.com",
        "https://search.bus-hit.me",
    ]

    def available(self) -> bool:
        return True

    def search(self, query: str, limit: int = 20) -> list[DiscoveryCandidate]:
        results: list[DiscoveryCandidate] = []
        for instance in self._INSTANCES:
            try:
                # JSON API first.
                resp = self._client.get(
                    f"{instance}/search",
                    params={"q": query, "format": "json"},
                )
                if resp.status_code == 200 and resp.text.lstrip().startswith(("{", "[")):
                    data = resp.json()
                    for item in data.get("results", []):
                        url = item.get("url") or ""
                        if not self._filter_url(url):
                            continue
                        results.append(
                            DiscoveryCandidate(url=url, source=self.name, source_url=instance, context=item.get("title", ""))
                        )
                        if len(results) >= limit:
                            return results
                # HTML fallback.
                soup = BeautifulSoup(resp.text, "lxml")
                for anchor in soup.select("article.result a[href], a.url_header"):
                    href = anchor.get("href", "")
                    if not self._filter_url(href):
                        continue
                    results.append(
                        DiscoveryCandidate(url=href, source=self.name, source_url=instance)
                    )
                    if len(results) >= limit:
                        return results
            except Exception as exc:
                logger.warning("SearXNG instance %s failed: %s", instance, exc)
                continue
            if results:
                break
        return results


class KagiProvider(SearchProvider):
    """Kagi requires an account / API token — reported unavailable."""

    name = "kagi"

    def available(self) -> bool:
        return False

    def search(self, query: str, limit: int = 20) -> list[DiscoveryCandidate]:
        return []


class ExaleadProvider(SearchProvider):
    """Exalead's public web search was discontinued — reported unavailable."""

    name = "exalead"

    def available(self) -> bool:
        return False

    def search(self, query: str, limit: int = 20) -> list[DiscoveryCandidate]:
        return []


PROVIDER_CLASSES = [
    DuckDuckGoProvider,
    BingProvider,
    GoogleProvider,
    GitHubProvider,
    StractProvider,
    SearXNGProvider,
    YandexProvider,
    BaiduProvider,
    BraveProvider,
    SwisscowsProvider,
    AolProvider,
    YepProvider,
    GibiruProvider,
    KagiProvider,
    ExaleadProvider,
]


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
        only_providers: list[str] | None = None,
    ) -> list[DiscoveryCandidate]:
        """Run all queries against all active providers. Returns deduplicated
        candidate list. Never raises for a single provider failure.

        ``only_providers`` restricts the run to the named providers (used for
        Yandex-operator dorks, which only Yandex understands).
        """
        candidates: list[DiscoveryCandidate] = []
        seen: set[str] = set()
        providers = self._build_providers()
        if only_providers:
            providers = [p for p in providers if p.name in only_providers]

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
                    time.sleep(0.4)  # polite pacing between queries
            except Exception as exc:
                logger.warning("Provider %s crashed: %s", provider.name, exc)
            finally:
                provider.close()

        return candidates
