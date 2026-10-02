"""Recon engine: phase-based, rate-limited attack-surface mapping (recon only).

Phases: known-files (robots/sitemaps/well-known) → historical (Wayback/Common
Crawl) → crawl+JS mining → swagger/OpenAPI → directory listings → hidden
parameters → scoring flush. GET/HEAD only; robots-respecting by default;
per-target rate-limited; only the target's own scope is touched.
"""

from __future__ import annotations

import logging
import threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from ..config import Settings
from ..database.models import (
    RECON_KIND_API,
    RECON_KIND_CONFIG,
    RECON_KIND_PAGE,
    ReconEndpoint,
    ReconFinding,
    ReconParam,
    ReconSchema,
    ReconTarget,
)
from ..database.repository import Database
from ..utils.timeutil import now_iso
from ..utils.urls import extract_domain
from . import findings as findings_mod
from . import historical, params as params_mod, settings as cfg, swagger, dlisting
from .extract import (
    Endpoint,
    Scope,
    dedupe_by_signature,
    extract_from_headers,
    extract_from_html,
    extract_from_javascript,
    is_fetchable,
    is_static,
    known_file_urls,
    make_endpoint,
    normalize_url,
    parse_robots,
    parse_sitemap,
    robots_endpoints,
    well_known_endpoints,
)
from .http import Fetcher, build_client, content_type_base, decode_text, is_html, is_javascript, is_xml
from .rate_limiter import TargetRateLimiter
from .scoring import score_endpoint

logger = logging.getLogger("fahad0xfinder.recon.engine")

USER_AGENT = "Fahad0xFinder-Recon/0.1 (+local; recon-only)"
ROBOTS_UA = "Fahad0xFinder"
MAX_JS_BYTES = 2_000_000

PHASES = ("known_files", "historical", "crawl", "swagger", "dlisting", "params")


@dataclass
class ReconParams:
    seed_url: str
    domain: str = ""
    include_subdomains: bool = False
    scope_hosts: list[str] = field(default_factory=list)
    exclude_paths: list[str] = field(default_factory=list)
    max_depth: int = 3
    max_pages: int = 300
    requests_per_second: float = 1.0
    max_concurrency: int = 2
    respect_robots: bool = True
    fetch_timeout: float = 15.0
    phases: set[str] = field(default_factory=lambda: set(PHASES))


class ReconEngine:
    def __init__(
        self,
        db: Database,
        target: ReconTarget,
        run_id: int,
        limiter: TargetRateLimiter,
        params: ReconParams,
        progress_cb: Callable[[str, dict], None] | None = None,
        stop_event: threading.Event | None = None,
        client: httpx.Client | None = None,
    ):
        self.db = db
        self.target = target
        self.run_id = run_id
        self.limiter = limiter
        self.params = params
        self.progress_cb = progress_cb or (lambda stage, data: None)
        self.stop_event = stop_event or threading.Event()
        self.scope = Scope(
            domain=target.domain,
            include_subdomains=bool(target.include_subdomains),
            hosts={h.lower() for h in (target.scope_hosts or [])} | {extract_domain(params.seed_url)},
            exclude_paths=list(params.exclude_paths or []),
        )
        self._own_client = client is None
        self.client = client or build_client(params.fetch_timeout)
        self.fetcher = Fetcher(self.client, limiter, params.fetch_timeout)

        self._all: dict[str, Endpoint] = {}
        self._pending: dict[str, Endpoint] = {}
        self._finding_all: list[findings_mod.Finding] = []
        self._finding_pending: list[findings_mod.Finding] = []
        self._param_all: list[params_mod.ParamHit] = []
        self._param_pending: list[params_mod.ParamHit] = []
        self._lock = threading.Lock()
        self._scheduled: set[str] = set()
        self._scheduled_count = 0
        self._seed_urls: list[str] = []
        self._robots: RobotFileParser | None = None
        self._rate_limited_hosts: set[str] = set()

        self.stats: dict = {
            "pages_crawled": 0,
            "endpoints_discovered": 0,
            "new_endpoints": 0,
            "findings": 0,
            "params": 0,
            "sitemaps": 0,
            "swagger": 0,
            "dirlistings": 0,
            "historical": 0,
            "errors": 0,
            "current_url": "",
        }

    # ------------------------------------------------------------------ lifecycle
    def close(self) -> None:
        if self._own_client:
            try:
                self.client.close()
            except Exception:
                pass

    def run(self) -> dict:
        try:
            self._add([self._seed_endpoint()])
            if self._enabled("known_files"):
                self._phase_known_files()
            if self._enabled("historical"):
                self._phase_historical()
            if self._enabled("crawl"):
                self._phase_crawl()
            if self._enabled("swagger"):
                self._phase_swagger()
            if self._enabled("dlisting"):
                self._phase_dlisting()
            if self._enabled("params"):
                self._phase_params()
            self._flush()
        finally:
            self.close()
        self._progress("done", {"status": "Recon complete"})
        return dict(self.stats)

    def _enabled(self, phase: str) -> bool:
        return phase in self.params.phases and cfg.phase_enabled(phase)

    def _progress(self, stage: str, data: dict) -> None:
        for key, value in data.items():
            if key in self.stats and isinstance(value, int):
                self.stats[key] = value
        if data.get("url"):
            self.stats["current_url"] = data["url"]
        try:
            self.progress_cb(stage, {**data, **self._public_stats()})
        except Exception:
            pass

    def _public_stats(self) -> dict:
        return {
            "pages_crawled": self.stats["pages_crawled"],
            "endpoints_discovered": self.stats["endpoints_discovered"],
            "findings": self.stats["findings"],
            "params": self.stats["params"],
            "sitemaps": self.stats["sitemaps"],
            "swagger": self.stats["swagger"],
            "dirlistings": self.stats["dirlistings"],
            "historical": self.stats["historical"],
            "errors": self.stats["errors"],
        }

    # ------------------------------------------------------------------ buffer
    def _seed_endpoint(self) -> Endpoint:
        url = normalize_url(self.params.seed_url) or self.params.seed_url
        ep = make_endpoint(url, url, self.scope, RECON_KIND_PAGE, "seed")
        if ep is None:
            ep = Endpoint(url=url, kind=RECON_KIND_PAGE, source="seed")
            ep.host = extract_domain(url)
            ep.path = urlparse(url).path or "/"
            ep.signature = f"GET {ep.host}{ep.path}?"
            ep.in_scope = True
        return ep

    def _add(self, endpoints: list[Endpoint] | Endpoint) -> None:
        if isinstance(endpoints, Endpoint):
            endpoints = [endpoints]
        with self._lock:
            for ep in dedupe_by_signature(endpoints):
                if not ep.signature:
                    continue
                ep.score, ep.reasons = score_endpoint(ep)
                existing = self._all.get(ep.signature)
                if existing is not None:
                    # Enrich with status/title when the same URL is fetched, and
                    # re-queue so the enrichment is persisted.
                    if ep.status_code:
                        existing.status_code = ep.status_code
                        existing.content_type = ep.content_type or existing.content_type
                        existing.title = ep.title or existing.title
                        existing.size = ep.size or existing.size
                        existing.depth = min(existing.depth, ep.depth) if existing.depth else ep.depth
                        self._pending[existing.signature] = existing
                    existing.score = max(existing.score, ep.score)
                    continue
                self._all[ep.signature] = ep
                self._pending[ep.signature] = ep
                self.stats["endpoints_discovered"] = len(self._all)

    def _add_findings(self, items: list[findings_mod.Finding]) -> None:
        with self._lock:
            existing_keys = {(x.type, x.pattern, x.value) for x in self._finding_all}
            for f in findings_mod.dedupe_findings(items):
                key = (f.type, f.pattern, f.value)
                if key in existing_keys:
                    continue
                existing_keys.add(key)
                self._finding_all.append(f)
                self._finding_pending.append(f)

    def _add_params(self, items: list[params_mod.ParamHit]) -> None:
        with self._lock:
            seen = {(p.name, p.location) for p in self._param_all}
            for p in items:
                if (p.name, p.location) in seen:
                    continue
                seen.add((p.name, p.location))
                self._param_all.append(p)
                self._param_pending.append(p)

    def _flush(self) -> None:
        with self._lock:
            if self._pending:
                rows = [self._to_recon_endpoint(ep) for ep in self._pending.values()]
                inserted = self.db.upsert_recon_endpoints(rows)
                self.stats["new_endpoints"] += inserted
                self._pending = {}
            if self._finding_pending:
                rows = [
                    ReconFinding(
                        target_id=self.target.id or 0, run_id=self.run_id, type=f.type,
                        severity=f.severity, pattern=f.pattern, value=f.value, url=f.url,
                        source=f.source, note=f.note, created_at=now_iso(),
                    )
                    for f in self._finding_pending
                ]
                self.db.add_recon_findings(rows)
                self.stats["findings"] = len(self._finding_all)
                self._finding_pending = []
            if self._param_pending:
                rows = [
                    ReconParam(
                        target_id=self.target.id or 0, name=p.name, location=p.location,
                        source=p.source, confidence=p.confidence, sample_value=p.sample_value,
                    )
                    for p in self._param_pending
                ]
                self.db.upsert_recon_params(rows)
                self.stats["params"] = len(self._param_all)
                self._param_pending = []
        self.db.set_recon_run_phase(self.run_id, "running")
        self.db.touch_recon_target_scan(self.target.id or 0)

    def _to_recon_endpoint(self, ep: Endpoint) -> ReconEndpoint:
        return ReconEndpoint(
            target_id=self.target.id or 0, run_id=self.run_id, url=ep.url, method=ep.method,
            host=ep.host, path=ep.path, query=ep.query, signature=ep.signature,
            source=ep.source, kind=ep.kind, status_code=ep.status_code,
            content_type=ep.content_type, title=ep.title, size=ep.size, depth=ep.depth,
            has_params=ep.has_params, param_names=ep.param_names, score=ep.score,
            reasons=ep.reasons, in_scope=ep.in_scope, first_seen=now_iso(), last_seen=now_iso(),
        )

    # ------------------------------------------------------------------ fetch
    def _allowed(self, url: str) -> bool:
        if not self.params.respect_robots or self._robots is None:
            return True
        try:
            return self._robots.can_fetch(ROBOTS_UA, url)
        except Exception:
            return True

    def _fetch(self, url: str, method: str = "GET") -> httpx.Response | None:
        host = extract_domain(url)
        response = self.fetcher.request(host, url, method)
        if response is not None and response.status_code in (429, 503):
            self._note_rate_limit(url, host, response)
        return response

    def _note_rate_limit(self, url: str, host: str, response: httpx.Response) -> None:
        with self._lock:
            if host in self._rate_limited_hosts:
                return
            self._rate_limited_hosts.add(host)
        retry_after = None
        try:
            from .http import parse_retry_after

            retry_after = parse_retry_after(response.headers.get("retry-after"))
        except Exception:
            pass
        self._add_findings([findings_mod.rate_limit_finding(url, host, retry_after)])

    # ------------------------------------------------------------------ known files
    def _phase_known_files(self) -> None:
        self._progress("known_files", {"status": "Checking robots/sitemaps/well-known"})
        base = self.params.seed_url
        host = extract_domain(base)
        robots_url = urljoin(base, "/robots.txt")
        robots_text = ""
        response = self._fetch(robots_url)
        if response is not None and response.status_code == 200:
            robots_text = decode_text(response, 200_000)
        if robots_text:
            rules = parse_robots(robots_text)
            if rules.crawl_delay:
                self.limiter.set_min_interval(host, rules.crawl_delay)
            self._robots = RobotFileParser()
            self._robots.set_url(robots_url)
            try:
                self._robots.parse(robots_text.splitlines())
            except Exception:
                self._robots = None
            self._add(robots_endpoints(rules, base, self.scope))
            sitemaps = rules.sitemaps or [urljoin(base, "/sitemap.xml")]
        else:
            sitemaps = [urljoin(base, "/sitemap.xml")]

        seen: set[str] = set()
        queue = deque(sitemaps[: cfg.limit("sitemap_max_docs", 25)])
        while queue and not self.stop_event.is_set() and len(seen) < cfg.limit("sitemap_max_docs", 25):
            sitemap_url = normalize_url(queue.popleft())
            if not sitemap_url or sitemap_url in seen or not self.scope.in_scope(sitemap_url):
                continue
            seen.add(sitemap_url)
            response = self._fetch(sitemap_url)
            if response is None or response.status_code >= 400:
                continue
            pages, nested = parse_sitemap(decode_text(response, MAX_JS_BYTES), limit=cfg.limit("sitemap_max_urls", 3000))
            if not pages and not nested:
                continue
            self.stats["sitemaps"] += 1
            eps = []
            for url in pages:
                ep = make_endpoint(url, sitemap_url, self.scope, RECON_KIND_PAGE, "sitemap")
                if ep:
                    eps.append(ep)
                    self._seed_urls.append(ep.url)
            self._add(eps)
            for nested_url in nested[:20]:
                resolved = normalize_url(urljoin(sitemap_url, nested_url))
                if resolved:
                    queue.append(resolved)
        self._add(well_known_endpoints(base, self.scope))
        self._add(self._known_file_endpoints())
        self._flush()

    def _known_file_endpoints(self) -> list[Endpoint]:
        out: list[Endpoint] = []
        for url in known_file_urls(self.params.seed_url, self.scope):
            ep = make_endpoint(url, self.params.seed_url, self.scope, RECON_KIND_CONFIG, "knownfile")
            if ep:
                out.append(ep)
        return out

    # ------------------------------------------------------------------ historical
    def _phase_historical(self) -> None:
        self._progress("historical", {"status": "Collecting historical URLs"})
        domain = self.target.domain
        if not domain:
            return
        urls: list[str] = []
        try:
            urls = historical.wayback_urls(
                self.client, domain,
                max_urls=cfg.limit("historical_max_urls", 5000),
                max_pages=cfg.limit("historical_max_pages", 20),
                start_year=cfg.limit("history_start_year", 2016),
                stop_event=self.stop_event, progress=self._progress,
            )
        except Exception as exc:
            logger.warning("Wayback failed: %s", exc)
        eps: list[Endpoint] = []
        for url in urls:
            if self.stop_event.is_set():
                break
            if is_static(url):
                continue
            ep = make_endpoint(url, url, self.scope, RECON_KIND_PAGE, "wayback")
            if ep and ep.in_scope:
                eps.append(ep)
        self._add(eps)
        self.stats["historical"] = len(eps)
        self._seed_urls.extend(ep.url for ep in eps[: self.params.max_pages])
        self._flush()

    # ------------------------------------------------------------------ crawl
    def _phase_crawl(self) -> None:
        self._progress("crawl", {"status": "Crawling"})
        frontier: deque[tuple[str, int]] = deque()
        seed = normalize_url(self.params.seed_url) or self.params.seed_url
        frontier.append((seed, 0))
        for url in self._seed_urls:
            frontier.append((url, 0))

        concurrency = max(1, min(int(self.params.max_concurrency), 16))
        while frontier and not self.stop_event.is_set():
            batch: list[tuple[str, int]] = []
            while frontier and len(batch) < max(concurrency * 4, 8):
                url, depth = frontier.popleft()
                if depth > self.params.max_depth:
                    continue
                norm = normalize_url(url)
                if not norm or norm in self._scheduled:
                    continue
                if self._scheduled_count >= self.params.max_pages:
                    break
                if not self.scope.in_scope(norm) and norm != seed:
                    continue
                if not self._allowed(norm):
                    continue
                self._scheduled.add(norm)
                self._scheduled_count += 1
                batch.append((norm, depth))
            if not batch:
                if self._scheduled_count >= self.params.max_pages:
                    break
                continue
            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                futures = [pool.submit(self._process_page, url, depth) for url, depth in batch]
                for future in futures:
                    try:
                        children = future.result()
                    except Exception as exc:
                        logger.debug("crawl error: %s", exc)
                        self.stats["errors"] += 1
                        children = []
                    frontier.extend(children)
            if len(self._pending) >= 200:
                self._flush()
        self._flush()

    def _process_page(self, url: str, depth: int) -> list[tuple[str, int]]:
        if self.stop_event.is_set():
            return []
        response = self._fetch(url)
        if response is None:
            with self._lock:
                self.stats["current_url"] = url
                self.stats["errors"] += 1
            return []
        final_url = str(response.url)
        ctype = response.headers.get("content-type", "")
        body_bytes = (response.content or b"")[:MAX_JS_BYTES]
        body = decode_text(response, MAX_JS_BYTES)
        title = _title(body) if is_html(final_url, ctype, body_bytes[:512]) else ""
        with self._lock:
            self.stats["current_url"] = final_url
            self.stats["pages_crawled"] += 1

        self._add(
            Endpoint(
                url=final_url, kind=RECON_KIND_PAGE, source="crawl", method="GET",
                status_code=response.status_code, content_type=ctype, title=title,
                size=len(response.content or b""), depth=depth,
            )
        )

        discovered: list[Endpoint] = []
        if is_html(final_url, ctype, body_bytes[:512]):
            discovered.extend(extract_from_html(body, final_url, self.scope))
            discovered.extend(extract_from_headers(response.headers, final_url, self.scope))
            discovered.extend(self._inline_js(body, final_url))
            self._add_params(params_mod.extract_params_from_html(body, final_url))
            self._add_findings(findings_mod.analyze_text(body, final_url, "crawl"))
            self._add_findings(findings_mod.detect_tech(response.headers, final_url))
        elif is_javascript(final_url, ctype, body_bytes[:64]):
            discovered.extend(extract_from_javascript(body, final_url, self.scope))
            self._add_findings(findings_mod.analyze_text(body, final_url, "js"))
        elif is_xml(ctype, body_bytes[:256]) and "sitemap" in final_url.lower():
            pages, _nested = parse_sitemap(body, limit=cfg.limit("sitemap_max_urls", 3000))
            for page_url in pages:
                ep = make_endpoint(page_url, final_url, self.scope, RECON_KIND_PAGE, "sitemap")
                if ep:
                    discovered.append(ep)

        self._add(discovered)
        # Query params of this page become part of the parameter inventory.
        if "?" in final_url:
            self._add_params(params_mod.extract_params_from_html(f"<a href='{final_url}'></a>", final_url))

        children: list[tuple[str, int]] = []
        for ep in discovered:
            if ep.in_scope and is_fetchable(ep):
                children.append((ep.url, depth + 1))
        return children

    def _inline_js(self, html: str, base_url: str) -> list[Endpoint]:
        try:
            from bs4 import BeautifulSoup

            soup = BeautifulSoup(html, "lxml")
            out: list[Endpoint] = []
            for index, script in enumerate(soup.find_all("script")):
                if script.get("src"):
                    continue
                body = script.string or script.get_text() or ""
                if body.strip():
                    out.extend(extract_from_javascript(body, base_url, self.scope, max_chars=500_000))
                if index > 200:
                    break
            return out
        except Exception:
            return []

    # ------------------------------------------------------------------ swagger
    def _phase_swagger(self) -> None:
        bases = self._origins()
        if not bases:
            return
        self._progress("swagger", {"status": "Probing Swagger/OpenAPI", "bases": len(bases)})
        try:
            hits = swagger.probe_bases(
                self.fetcher, self.limiter, self.scope, bases,
                max_bases=cfg.limit("swagger_max_bases", 60),
                progress=self._progress, stop_event=self.stop_event,
            )
        except Exception as exc:
            logger.warning("Swagger probe failed: %s", exc)
            return
        for hit in hits:
            self.stats["swagger"] += 1
            self.db.upsert_recon_schema(
                ReconSchema(
                    target_id=self.target.id or 0, url=hit.url, spec_kind=hit.spec_kind,
                    title=hit.title, paths_count=len(hit.paths), fetched_at=now_iso(),
                )
            )
            self._add_findings([
                findings_mod.Finding(
                    findings_mod.TYPE_CONFIG if not hit.spec_kind else "schema",
                    "api-docs", hit.url, findings_mod.SEV_MEDIUM, hit.base_url, "swagger",
                    f"{hit.spec_kind} discovered",
                )
            ])
            self._add(swagger.spec_endpoints(hit, self.scope))
        self._flush()

    def _origins(self) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for ep in self._all.values():
            if not ep.in_scope or not ep.host:
                continue
            parts = urlparse(ep.url)
            origin = f"{parts.scheme}://{parts.netloc}"
            if origin not in seen:
                seen.add(origin)
                out.append(origin)
        return out

    # ------------------------------------------------------------------ dlisting
    def _phase_dlisting(self) -> None:
        urls = [ep.url for ep in self._all.values() if ep.in_scope and ep.kind == RECON_KIND_PAGE]
        if not urls:
            return
        self._progress("dlisting", {"status": "Checking directory listings"})
        try:
            hits = dlisting.probe(
                self.fetcher, self.scope, urls,
                max_urls=cfg.limit("dlisting_max_urls", 80),
                progress=self._progress, stop_event=self.stop_event,
            )
        except Exception as exc:
            logger.warning("Directory listing probe failed: %s", exc)
            return
        for hit in hits:
            self.stats["dirlistings"] += 1
            self._add_findings([
                findings_mod.Finding(
                    "dirlist", hit.confidence, hit.url,
                    findings_mod.SEV_MEDIUM, hit.url, "dlisting",
                    f"Open directory listing ({hit.confidence})",
                )
            ])
        self._flush()

    # ------------------------------------------------------------------ params
    def _phase_params(self) -> None:
        candidates = [
            ep.url for ep in self._all.values()
            if ep.in_scope and ep.method.upper() in ("GET", "HEAD")
            and ep.kind in (RECON_KIND_PAGE, RECON_KIND_API) and not is_static(ep.url)
        ]
        if not candidates:
            return
        self._progress("params", {"status": "Probing hidden parameters", "candidates": len(candidates)})
        try:
            hits = params_mod.probe_query_params(
                self.fetcher, self.scope, candidates,
                max_jobs=cfg.limit("params_max_jobs", 20),
                max_names=cfg.limit("params_max_names", 40),
                progress=self._progress, stop_event=self.stop_event,
            )
        except Exception as exc:
            logger.warning("Parameter probe failed: %s", exc)
            return
        self._add_params(hits)
        self._flush()


def build_params(target: ReconTarget, settings: Settings, phases: set[str] | None = None) -> ReconParams:
    from .targets import effective_settings, scope_for

    effective = effective_settings(target, settings)
    scope = scope_for(target)
    return ReconParams(
        seed_url=target.seed_url,
        domain=target.domain,
        include_subdomains=bool(target.include_subdomains),
        scope_hosts=sorted(scope.hosts),
        exclude_paths=list(target.exclude_paths or []),
        max_depth=int(effective["max_depth"]),
        max_pages=int(effective["max_pages"]),
        requests_per_second=float(effective["requests_per_second"]),
        max_concurrency=int(effective["max_concurrency"]),
        respect_robots=bool(effective["respect_robots"]),
        fetch_timeout=float(effective.get("fetch_timeout", 15.0)),
        phases=set(phases) if phases else {p for p in PHASES if cfg.phase_enabled(p)},
    )


def _title(html: str) -> str:
    try:
        from bs4 import BeautifulSoup

        tag = BeautifulSoup(html, "lxml").find("title")
        return tag.get_text(" ", strip=True)[:300] if tag else ""
    except Exception:
        return ""
