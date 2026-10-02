"""Multi-source endpoint extraction for recon.

Sources: HTML attributes (Katana-style), forms and ``formaction`` buttons,
``meta`` refresh, ``srcset``, SVG ``href``, nested ``iframe srcdoc``, response
headers (``Link``/``Refresh``/``Content-Location``), JavaScript strings and
inline scripts, ``robots.txt`` (Allow/Disallow/``Sitemap:``), XML sitemaps and
sitemap indexes, and a small well-known set.

Endpoints are normalized (tracking params stripped, fragment dropped, host
lower-cased) and deduplicated by ``method + host + path + sorted param names``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from xml.etree import ElementTree

from bs4 import BeautifulSoup

from ..database.models import (
    RECON_KIND_API,
    RECON_KIND_ASSET,
    RECON_KIND_CONFIG,
    RECON_KIND_DOCUMENT,
    RECON_KIND_FORM,
    RECON_KIND_FRAME,
    RECON_KIND_JS,
    RECON_KIND_OTHER,
    RECON_KIND_PAGE,
)
from ..utils.urls import extract_domain, is_valid_url, registrable_domain
from . import settings as cfg

_DOC_EXTENSIONS = (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".rtf", ".txt", ".md", ".json", ".xml")

_URL_LINESEP_TRANS = str.maketrans({c: None for c in ("\u2028", "\u2029", "\x85", "\x00")})

_JS_URL_RE = re.compile(r"""https?://[^\s"'`<>()\\]+""", re.IGNORECASE)
_JS_STRING_RE = re.compile(r"""["'`]([^"'`\r\n<>]{1,300})["'`]""")
_JS_CALL_RE = re.compile(
    r"""(?:fetch|axios(?:\.\w+)?|\.open|\.get|\.post|\.put|\.delete|url|endpoint|apiUrl|baseUrl|path|href|action|src)\s*[:(=]\s*["'`]([^"'`\r\n<>]{1,300})["'`]""",
    re.IGNORECASE,
)
_JS_SOURCEMAP_RE = re.compile(r"""sourceMappingURL=([^\s'"`)]+\.map)""", re.IGNORECASE)

_EXTRACT_ATTRS: tuple[tuple[str, str, str], ...] = (
    ("a", "href", RECON_KIND_PAGE), ("area", "href", RECON_KIND_PAGE),
    ("link", "href", RECON_KIND_ASSET), ("script", "src", RECON_KIND_JS),
    ("iframe", "src", RECON_KIND_FRAME), ("frame", "src", RECON_KIND_FRAME),
    ("embed", "src", RECON_KIND_ASSET), ("source", "src", RECON_KIND_ASSET),
    ("img", "src", RECON_KIND_ASSET), ("img", "data-src", RECON_KIND_ASSET),
    ("img", "longdesc", RECON_KIND_ASSET), ("audio", "src", RECON_KIND_ASSET),
    ("video", "src", RECON_KIND_ASSET), ("video", "poster", RECON_KIND_ASSET),
    ("track", "src", RECON_KIND_ASSET), ("object", "data", RECON_KIND_ASSET),
    ("object", "codebase", RECON_KIND_ASSET), ("input", "src", RECON_KIND_ASSET),
    ("html", "manifest", RECON_KIND_CONFIG),
    ("blockquote", "cite", RECON_KIND_PAGE), ("q", "cite", RECON_KIND_PAGE),
    ("ins", "cite", RECON_KIND_PAGE), ("del", "cite", RECON_KIND_PAGE),
    ("body", "background", RECON_KIND_ASSET), ("table", "background", RECON_KIND_ASSET),
)
_MULTI_ATTRS = (("a", "ping"), ("area", "ping"))
_SRCSET_ATTRS = (("img", "srcset"), ("source", "srcset"), ("img", "data-srcset"))
_HTMX_ATTRS = ("hx-get", "hx-post", "hx-put", "hx-patch", "hx-delete")

_FETCHABLE_KINDS = {RECON_KIND_PAGE, RECON_KIND_API, RECON_KIND_JS}


@dataclass
class Scope:
    domain: str = ""
    include_subdomains: bool = False
    hosts: set[str] = field(default_factory=set)
    exclude_paths: list[str] = field(default_factory=list)

    def in_scope(self, url: str) -> bool:
        if not is_valid_url(url):
            return False
        host = extract_domain(url)
        if not host:
            return False
        if self.include_subdomains:
            return registrable_domain(url) == self.domain or host in self.hosts
        return host == self.domain or host in self.hosts

    def excluded(self, url: str) -> bool:
        path = urlsplit(url).path or "/"
        for prefix in self.exclude_paths:
            if prefix and path.startswith(prefix):
                return True
        return False


@dataclass
class Endpoint:
    url: str
    kind: str = RECON_KIND_OTHER
    source: str = "crawl"
    method: str = "GET"
    rel: str = ""
    text: str = ""
    in_scope: bool = True
    status_code: int = 0
    content_type: str = ""
    title: str = ""
    size: int = 0
    depth: int = 0
    # derived
    host: str = ""
    path: str = ""
    query: str = ""
    signature: str = ""
    has_params: bool = False
    param_names: list[str] = field(default_factory=list)
    score: int = 0
    reasons: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- normalize
def _strip_tracking(query: str) -> str:
    if not query:
        return ""
    tracking = cfg.cfg_set("tracking_params")
    kept = [
        (k, v) for k, v in parse_qsl(query, keep_blank_values=True)
        if k.lower() not in tracking and not k.lower().startswith("utm_")
    ]
    return urlencode(kept, doseq=True)


def normalize_url(raw: str, base: str = "") -> str | None:
    if not raw:
        return None
    try:
        cleaned = raw.translate(_URL_LINESEP_TRANS).strip()
        joined = urljoin(base, cleaned) if base else cleaned
        parts = urlsplit(joined)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    try:
        host = (parts.hostname or "").lower()
        port = parts.port
    except ValueError:
        return None
    if not host:
        return None
    netloc = host
    if port and not ((parts.scheme == "http" and port == 80) or (parts.scheme == "https" and port == 443)):
        netloc = f"{host}:{port}"
    path = parts.path or "/"
    return urlunsplit((parts.scheme.lower(), netloc, path, _strip_tracking(parts.query), ""))


def is_static(url: str) -> bool:
    path = (urlsplit(url).path or "").lower().rstrip("/")
    name = path.rsplit("/", 1)[-1]
    if "." not in name:
        return False
    ext = "." + name.rsplit(".", 1)[-1]
    return ext in cfg.cfg_set("static_extensions")


def _clean(raw: str, base: str) -> str | None:
    if not raw:
        return None
    raw = raw.strip()
    if not raw or raw.startswith(("mailto:", "tel:", "javascript:", "data:", "blob:", "#")):
        return None
    return normalize_url(raw, base)


def finalize(ep: Endpoint, scope: Scope) -> Endpoint | None:
    url = ep.url
    if not url or not is_valid_url(url):
        return None
    ep.url = url
    parts = urlsplit(url)
    ep.host = (parts.hostname or "").lower()
    ep.path = parts.path or "/"
    ep.query = parts.query
    ep.param_names = sorted({k for k, _ in parse_qsl(parts.query, keep_blank_values=True)})
    ep.has_params = bool(parts.query)
    ep.in_scope = scope.in_scope(url)
    ep.signature = f"{ep.method.upper()} {ep.host}{ep.path}?{'&'.join(ep.param_names)}"
    return ep


def make_endpoint(raw: str, base: str, scope: Scope, kind: str, source: str, method: str = "GET",
                  rel: str = "", text: str = "") -> Endpoint | None:
    url = _clean(raw, base)
    if not url or scope.excluded(url):
        return None
    return finalize(Endpoint(url=url, kind=kind, source=source, method=method, rel=rel, text=text[:200]), scope)


def is_fetchable(ep: Endpoint) -> bool:
    return ep.kind in _FETCHABLE_KINDS and ep.method.upper() in ("GET", "HEAD")


# --------------------------------------------------------------------------- HTML
def extract_from_html(html: str, base_url: str, scope: Scope) -> list[Endpoint]:
    soup = BeautifulSoup(html or "", "lxml")
    base_tag = soup.find("base", href=True)
    if base_tag:
        base_url = urljoin(base_url, base_tag["href"]) or base_url

    out: list[Endpoint] = []

    def add(raw: str, kind: str, rel: str = "", text: str = "") -> None:
        ep = make_endpoint(raw, base_url, scope, kind, "crawl", rel=rel, text=text)
        if ep:
            out.append(ep)

    for tag, attr, kind in _EXTRACT_ATTRS:
        for node in soup.find_all(tag, **{attr: True}):
            rel = " ".join(node.get("rel") or [])
            add(node.get(attr) or "", _refine_kind(node.get(attr) or "", kind, rel), rel, node.get_text(" ", strip=True))
    for tag, attr in _MULTI_ATTRS:
        for node in soup.find_all(tag, **{attr: True}):
            for part in re.split(r"[\s,]+", node.get(attr) or ""):
                if part:
                    add(part, RECON_KIND_PAGE)
    for tag, attr in _SRCSET_ATTRS:
        for node in soup.find_all(tag, **{attr: True}):
            for part in (node.get(attr) or "").split(","):
                token = part.strip().split(None, 1)[0] if part.strip() else ""
                if token:
                    add(token, RECON_KIND_ASSET)
    for node in soup.find_all(["image"]):
        for attr in ("href", "xlink:href"):
            if node.get(attr):
                add(node.get(attr), RECON_KIND_ASSET)
    for node in soup.find_all(True):
        for attr in _HTMX_ATTRS:
            if node.get(attr):
                add(node.get(attr), RECON_KIND_PAGE)
    for node in soup.find_all("meta", attrs={"content": True}):
        content = node.get("content") or ""
        if (node.get("http-equiv") or "").lower() == "refresh" or "url=" in content.lower():
            match = re.search(r"(?i)url\s*=\s*['\"]?([^'\"\s;]+)", content)
            if match:
                add(match.group(1), RECON_KIND_PAGE)

    for form in soup.find_all("form"):
        action = form.get("action") or base_url
        method = (form.get("method") or "GET").upper()
        add(action, RECON_KIND_FORM)
        ep = out[-1] if out else None
        if ep is not None:
            ep.method = method
    for el in soup.find_all(["input", "button"]):
        if el.get("formaction"):
            add(el["formaction"], RECON_KIND_FORM)
            if out:
                out[-1].method = (el.get("formmethod") or "POST").upper()

    # Nested HTML in iframe srcdoc (bounded).
    for node in soup.find_all("iframe", attrs={"srcdoc": True})[:20]:
        srcdoc = node.get("srcdoc") or ""
        if srcdoc.strip():
            out.extend(extract_from_html(srcdoc, base_url, scope))

    return out


def _refine_kind(raw: str, default_kind: str, rel: str) -> str:
    lower = raw.lower().split("?")[0]
    if lower.endswith(_DOC_EXTENSIONS):
        return RECON_KIND_DOCUMENT
    if lower.endswith((".js", ".mjs", ".cjs")):
        return RECON_KIND_JS
    if lower.endswith((".css",)):
        return RECON_KIND_ASSET
    if "stylesheet" in rel.lower():
        return RECON_KIND_ASSET
    if any(k in lower for k in ("/api", "/graphql", "/rest", "/v1/", "/v2/", "/v3/")):
        return RECON_KIND_API
    if lower.endswith((".json", ".yaml", ".yml")) or "config" in lower or ".env" in lower:
        return RECON_KIND_CONFIG
    return default_kind


# --------------------------------------------------------------------------- JS
def extract_from_javascript(js: str, base_url: str, scope: Scope, max_chars: int = 2_000_000) -> list[Endpoint]:
    out: list[Endpoint] = []
    seen: set[str] = set()
    if not js:
        return out
    text = js[:max_chars]

    candidates: list[str] = []
    candidates.extend(m.group(0) for m in _JS_URL_RE.finditer(text))
    candidates.extend(m.group(0) for m in _JS_SOURCEMAP_RE.finditer(text))
    candidates.extend(m.group(1) for m in _JS_CALL_RE.finditer(text))
    for m in _JS_STRING_RE.finditer(text):
        value = m.group(1)
        if _looks_like_path(value):
            candidates.append(value)

    for raw in candidates:
        value = raw
        if value.startswith("sourceMappingURL="):
            value = value.split("=", 1)[1]
        url = _clean(value, base_url)
        if not url or url in seen or scope.excluded(url):
            continue
        seen.add(url)
        kind = RECON_KIND_API if _looks_like_api(value) else RECON_KIND_JS
        ep = finalize(Endpoint(url=url, kind=kind, source="js"), scope)
        if ep:
            out.append(ep)
    return out


def _looks_like_path(value: str) -> bool:
    if not value or " " in value or "\\" in value:
        return False
    if value.startswith(("http://", "https://", "//", "/", "./", "../")):
        return True
    return False


def _looks_like_api(value: str) -> bool:
    lowered = value.lower()
    return any(k in lowered for k in ("/api", "graphql", "/rest", "/v1", "/v2", "/v3", "/ajax", "/json"))


# --------------------------------------------------------------------------- headers
def extract_from_headers(headers, page_url: str, scope: Scope) -> list[Endpoint]:
    out: list[Endpoint] = []
    try:
        content_location = headers.get("content-location") or headers.get("Content-Location") or ""
        if content_location:
            ep = make_endpoint(content_location, page_url, scope, RECON_KIND_PAGE, "header")
            if ep:
                out.append(ep)
        link_header = headers.get("link") or headers.get("Link") or ""
        for part in link_header.split(","):
            part = part.strip()
            if part.startswith("<") and ">" in part:
                ep = make_endpoint(part[1:part.index(">")].strip(), page_url, scope, RECON_KIND_PAGE, "header")
                if ep:
                    out.append(ep)
        refresh = headers.get("refresh") or headers.get("Refresh") or ""
        if refresh:
            match = re.search(r"(?i)url\s*=\s*['\"]?([^'\"\s;]+)", refresh)
            if match:
                ep = make_endpoint(match.group(1), page_url, scope, RECON_KIND_PAGE, "header")
                if ep:
                    out.append(ep)
    except Exception:
        pass
    return out


# --------------------------------------------------------------------------- robots
@dataclass
class RobotsRules:
    sitemaps: list[str] = field(default_factory=list)
    paths: list[str] = field(default_factory=list)
    crawl_delay: float = 0.0

    @property
    def can_fetch(self) -> bool:
        return True


def parse_robots(text: str) -> RobotsRules:
    rules = RobotsRules()
    for raw in (text or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip().lower()
        value = value.strip()
        if not value:
            continue
        if key == "sitemap":
            rules.sitemaps.append(value)
        elif key == "crawl-delay":
            try:
                rules.crawl_delay = max(rules.crawl_delay, float(value))
            except ValueError:
                pass
        elif key in ("allow", "disallow") and value not in ("/", "") and not value.startswith("*"):
            rules.paths.append(value)
    return rules


def robots_endpoints(rules: RobotsRules, base_url: str, scope: Scope) -> list[Endpoint]:
    out: list[Endpoint] = []
    for sitemap in rules.sitemaps:
        ep = make_endpoint(sitemap, base_url, scope, RECON_KIND_CONFIG, "robots")
        if ep:
            out.append(ep)
    for path in rules.paths:
        ep = make_endpoint(path, base_url, scope, RECON_KIND_PAGE, "robots")
        if ep:
            out.append(ep)
    return out


# --------------------------------------------------------------------------- sitemaps
def parse_sitemap(xml_text: str, limit: int = 3000) -> tuple[list[str], list[str]]:
    pages: list[str] = []
    sitemaps: list[str] = []
    if not xml_text or "<" not in xml_text:
        return pages, sitemaps
    try:
        root = ElementTree.fromstring(xml_text)
    except ElementTree.ParseError:
        return pages, sitemaps
    root_tag = root.tag.split("}")[-1].lower()
    for node in root.iter():
        if node.tag.split("}")[-1].lower() != "loc" or not node.text:
            continue
        value = node.text.strip()
        if not value:
            continue
        if root_tag == "sitemapindex":
            sitemaps.append(value)
        elif len(pages) < limit:
            pages.append(value)
    return pages, sitemaps


def well_known_endpoints(base_url: str, scope: Scope) -> list[Endpoint]:
    out: list[Endpoint] = []
    for path in cfg.cfg_list("well_known_paths"):
        ep = make_endpoint(urljoin(base_url, path), base_url, scope, RECON_KIND_CONFIG, "wellknown")
        if ep:
            out.append(ep)
    return out


def known_file_urls(base_url: str, scope: Scope) -> list[str]:
    out: list[str] = []
    for path in cfg.cfg_list("common_files"):
        url = normalize_url(urljoin(base_url, path))
        if url and scope.in_scope(url):
            out.append(url)
    return out


# --------------------------------------------------------------------------- dedupe
def dedupe_by_signature(endpoints: list[Endpoint]) -> list[Endpoint]:
    best: dict[str, Endpoint] = {}
    for ep in endpoints:
        key = ep.signature or ep.url
        current = best.get(key)
        if current is None or _kind_rank(ep.kind) > _kind_rank(current.kind):
            best[key] = ep
    return list(best.values())


def _kind_rank(kind: str) -> int:
    order = {
        RECON_KIND_API: 6, RECON_KIND_FORM: 5, RECON_KIND_PAGE: 4,
        RECON_KIND_CONFIG: 3, RECON_KIND_JS: 3, RECON_KIND_DOCUMENT: 2,
        RECON_KIND_FRAME: 1, RECON_KIND_ASSET: 0, RECON_KIND_OTHER: 0,
    }
    return order.get(kind, 0)
