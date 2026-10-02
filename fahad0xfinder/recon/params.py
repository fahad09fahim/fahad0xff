"""Hidden-parameter discovery and parameter inventory (recon only).

Two things happen here:

* **Inventory** — parameters inferred from links, forms, and fields in HTML are
  recorded (name, location, where seen). No requests are sent for this.
* **Discovery** — a bounded list of candidate names is appended to GET endpoints
  and compared against a baseline. A change in status, body length, or a
  reflected marker is a hit. Only ``GET`` is used: forms are never submitted,
  which keeps this strictly observation-only.
"""

from __future__ import annotations

import logging
import secrets
import threading
from dataclasses import dataclass
from typing import Callable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from ..config import load_param_wordlist
from .extract import Scope, is_static
from .http import Fetcher, decode_text, is_html
from . import settings as cfg

logger = logging.getLogger("fahad0xfinder.recon.params")

MAX_BODY = 262_144
# Body-length delta (bytes) that counts as a behavioural change.
LENGTH_DELTA = 24


@dataclass
class ParamHit:
    url: str
    name: str
    location: str = "query"
    source: str = "probe"
    confidence: str = "LOW"
    sample_value: str = ""


def wordlist() -> list[str]:
    names = load_param_wordlist()
    if not names:
        names = ["id", "user", "user_id", "account", "token", "url", "redirect", "file", "path", "debug", "page", "q"]
    return names


def build_param_url(url: str, name: str, value: str) -> str:
    parts = urlsplit(url)
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    if any(k == name for k, _ in pairs):
        return url
    pairs.append((name, value))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(pairs), ""))


def extract_params_from_html(html: str, base_url: str) -> list[ParamHit]:
    """Inventory query/body parameters without sending any requests."""
    soup = BeautifulSoup(html or "", "lxml")
    hits: list[ParamHit] = []
    seen: set[tuple[str, str, str]] = set()

    def add(url: str, name: str, location: str, sample: str = "") -> None:
        key = (url, name, location)
        if not name or key in seen:
            return
        seen.add(key)
        hits.append(ParamHit(url=url, name=name, location=location, source="infer", confidence="HIGH", sample_value=sample[:80]))

    for anchor in soup.find_all("a", href=True):
        query = urlsplit(anchor["href"]).query
        for key, value in parse_qsl(query, keep_blank_values=True):
            add(anchor["href"], key, "query", value)
    for form in soup.find_all("form"):
        action = form.get("action") or base_url
        method = (form.get("method") or "GET").upper()
        location = "body" if method == "POST" else "query"
        for field in form.find_all(["input", "textarea", "select", "button"]):
            name = (field.get("name") or "").strip()
            if not name:
                continue
            ftype = (field.get("type") or "text").lower()
            if ftype in ("submit", "image", "reset", "button"):
                continue
            add(action, name, location, field.get("value") or "")
    return hits


def probe_query_params(
    fetcher: Fetcher,
    scope: Scope,
    endpoints: list[str],
    *,
    names: list[str] | None = None,
    max_jobs: int = 20,
    max_names: int = 40,
    progress: Callable[[str, dict], None] | None = None,
    stop_event: threading.Event | None = None,
) -> list[ParamHit]:
    names = names or wordlist()
    hits: list[ParamHit] = []
    candidates = [u for u in endpoints if scope.in_scope(u) and not is_static(u)][:max_jobs]
    for index, url in enumerate(candidates):
        if stop_event and stop_event.is_set():
            break
        existing = {k for k, _ in parse_qsl(urlsplit(url).query, keep_blank_values=True)}
        baseline = fetcher.get(urlsplit(url).netloc, url)
        if baseline is None or baseline.status_code >= 400:
            continue
        base_ctype = baseline.headers.get("content-type", "")
        base_body = decode_text(baseline, MAX_BODY)
        if not is_html(url, base_ctype, base_body[:512].encode()):
            continue
        base_len = len(base_body)
        base_status = baseline.status_code

        for name in names[:max_names]:
            if stop_event and stop_event.is_set():
                break
            if name in existing or len(name) < 2:
                continue
            marker = "recon" + secrets.token_hex(4)
            probe_url = build_param_url(url, name, marker)
            response = fetcher.get(urlsplit(url).netloc, probe_url)
            if response is None:
                continue
            body = decode_text(response, MAX_BODY)
            reflected = marker in body
            changed_status = response.status_code != base_status
            changed_length = abs(len(body) - base_len) > LENGTH_DELTA
            if reflected or changed_status or changed_length:
                confidence = "HIGH" if reflected else "MEDIUM"
                hits.append(ParamHit(url=url, name=name, location="query", source="probe",
                                     confidence=confidence, sample_value=marker))
                if progress:
                    progress("params", {"url": url, "param": name, "found": len(hits), "confidence": confidence})
        if progress:
            progress("params", {"index": index + 1, "total": len(candidates), "found": len(hits)})
    return hits


def probe_body_params(*_args, **_kwargs) -> list[ParamHit]:
    """Intentionally empty: forms are never submitted during recon.

    Body parameters are inventoried from form markup (see
    :func:`extract_params_from_html`) instead of being fuzzed.
    """
    return []
