"""Swagger / OpenAPI / ReDoc discovery and spec parsing (recon only).

Probes a curated set of documentation paths per origin, classifies what comes
back, and (for real specs) extracts the declared paths — turning an API doc into
a list of endpoints. Login/SSO redirects are rejected as false positives.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import urlparse, urlunparse

import yaml

from ..utils.urls import is_valid_url
from . import settings as cfg
from .extract import Scope, make_endpoint
from .http import Fetcher, content_type_base, decode_text, parse_retry_after
from .rate_limiter import TargetRateLimiter

logger = logging.getLogger("fahad0xfinder.recon.swagger")

OK_STATUSES = frozenset({200, 201, 203})
MAX_BODY = 262_144

_TITLE_RE = re.compile(r"<title[^>]*>([^<]+)</title>", re.IGNORECASE)
_UI_RE = re.compile(
    r"SwaggerUIBundle|swagger-ui-bundle(?:\.min)?\.js|id=[\"']swagger-ui[\"']|<redoc[\s/>]|ReDoc\.init|redoc\.standalone",
    re.IGNORECASE,
)
_OPENAPI_KEY_RE = re.compile(r'["\'](?:openapi|swagger)["\']\s*:', re.IGNORECASE)
_YAML_KEY_RE = re.compile(r"(?m)^(openapi|swagger)\s*:", re.IGNORECASE)
_PASSWORD_RE = re.compile(r"""type\s*=\s*["']password["']""", re.IGNORECASE)
_LOGIN_FORM_RE = re.compile(r"""<form[^>]{0,300}(?:login|signin|sign-in|auth|sso)""", re.IGNORECASE)
_LOGIN_PATH_RE = re.compile(r"(?:^|/)(?:login|signin|sign-in|sso|oauth2?|saml2?|cas|auth)(?:\.|/|$)", re.IGNORECASE)


@dataclass
class SwaggerHit:
    url: str
    base_url: str
    status_code: int = 0
    content_type: str = ""
    title: str = ""
    spec_kind: str = ""
    paths: list[str] = field(default_factory=list)


def _origin(url: str) -> str:
    parts = urlparse(url or "")
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return ""
    return urlunparse((parts.scheme.lower(), parts.netloc.lower(), "", "", "", ""))


def _title(body: str) -> str:
    match = _TITLE_RE.search(body or "")
    return " ".join(match.group(1).split())[:200] if match else ""


def _looks_like_login(body: str) -> bool:
    sample = body or ""
    if _PASSWORD_RE.search(sample) or _LOGIN_FORM_RE.search(sample):
        return True
    lower = sample[:8192].lower()
    return ("goto=" in lower or "sourceurl=" in lower) and ("password" in lower or "login" in lower)


def classify(body: str, content_type: str, url: str) -> str:
    if not body:
        return ""
    sample = body[:MAX_BODY]
    ctype = content_type_base(content_type)
    path = urlparse(url).path.lower()

    if "json" in ctype or sample.lstrip().startswith(("{", "[")):
        try:
            data = json.loads(sample)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            if "openapi" in data:
                return "openapi-json"
            if "swagger" in data:
                return "swagger-json"
            if "paths" in data and ("info" in data or "components" in data):
                return "openapi-json"
        if _OPENAPI_KEY_RE.search(sample) and "<html" not in sample[:500].lower():
            return "openapi-json"
    if "yaml" in ctype or path.endswith((".yaml", ".yml")):
        if _YAML_KEY_RE.search(sample[:2000]):
            return "openapi-yaml"
    if _UI_RE.search(sample):
        return "swagger-ui" if "redoc" not in sample[:4000].lower() or "swagger" in sample.lower() else "redoc"
    title = _title(sample)
    if title and re.search(r"swagger|openapi|api\s*docs|redoc", title, re.IGNORECASE):
        return "api-docs-ui"
    return ""


def is_spec_kind(kind: str) -> bool:
    return kind in ("openapi-json", "swagger-json", "openapi-yaml")


def parse_spec_paths(body: str, kind: str, max_paths: int = 1000) -> list[str]:
    """Extract declared API paths from an OpenAPI/Swagger spec."""
    paths: list[str] = []
    data = None
    if kind.endswith("json"):
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            data = None
    elif kind == "openapi-yaml":
        try:
            data = yaml.safe_load(body)
        except yaml.YAMLError:
            data = None
    if isinstance(data, dict):
        for path in (data.get("paths") or {}):
            if isinstance(path, str):
                paths.append(path)
                if len(paths) >= max_paths:
                    break
    return paths


def probe_bases(
    fetcher: Fetcher,
    limiter: TargetRateLimiter,
    scope: Scope,
    bases: list[str],
    *,
    max_bases: int = 60,
    progress: Callable[[str, dict], None] | None = None,
    stop_event: threading.Event | None = None,
) -> list[SwaggerHit]:
    hits: list[SwaggerHit] = []
    paths = cfg.cfg_list("swagger_paths")
    for index, base in enumerate(bases[:max_bases]):
        if stop_event and stop_event.is_set():
            break
        origin = _origin(base)
        if not origin or not scope.in_scope(origin + "/"):
            continue
        for path in paths:
            if stop_event and stop_event.is_set():
                break
            target_url = origin + path
            response = fetcher.get(origin, target_url)
            if response is None or response.status_code not in OK_STATUSES:
                continue
            ctype = response.headers.get("content-type", "")
            body = decode_text(response, MAX_BODY)
            kind = classify(body, ctype, str(response.url))
            if not kind:
                continue
            final_url = str(response.url)
            if not is_spec_kind(kind):
                if _looks_like_login(body) or _LOGIN_PATH_RE.search(urlparse(final_url).path):
                    continue
                if urlparse(final_url).hostname != urlparse(target_url).hostname:
                    continue
            spec_paths = parse_spec_paths(body, kind) if is_spec_kind(kind) else []
            hits.append(
                SwaggerHit(
                    url=final_url, base_url=origin, status_code=response.status_code,
                    content_type=ctype[:200], title=_title(body), spec_kind=kind, paths=spec_paths,
                )
            )
            if progress:
                progress("swagger", {"base": origin, "found": len(hits), "kind": kind})
            break  # one hit per origin is enough
        if progress:
            progress("swagger", {"index": index + 1, "total": min(len(bases), max_bases), "found": len(hits)})
    return hits


def spec_endpoints(hit: SwaggerHit, scope: Scope):
    """Yield endpoints declared by a spec hit (paths joined to the spec origin)."""
    out = []
    for path in hit.paths:
        ep = make_endpoint(path, hit.base_url, scope, "api", "swagger")
        if ep:
            out.append(ep)
    return out
