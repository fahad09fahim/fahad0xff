"""Tests for recon parameter inventory and hidden-parameter discovery."""

import httpx

from fahad0xfinder.recon.extract import Scope
from fahad0xfinder.recon.http import Fetcher
from fahad0xfinder.recon.params import (
    ParamHit,
    build_param_url,
    extract_params_from_html,
    probe_body_params,
    probe_query_params,
)
from fahad0xfinder.recon.rate_limiter import TargetLimit, TargetRateLimiter


def fast_fetcher(handler):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    limiter = TargetRateLimiter(limit_provider=lambda _t: TargetLimit(requests_per_second=1000, max_concurrency=4))
    return Fetcher(client, limiter, timeout=5.0)


def scope():
    return Scope(domain="example.com", hosts={"example.com"})


def test_build_param_url_appends_once():
    url = build_param_url("https://example.com/x?a=1", "b", "2")
    assert "a=1" in url and "b=2" in url
    assert build_param_url(url, "b", "9") == url


def test_extract_params_from_html():
    html = """
    <a href="/search?q=test&page=2">s</a>
    <form action="/login" method="post"><input name="username"><input name="password"></form>
    <form action="/filter" method="get"><input name="sort"></form>
    """
    hits = extract_params_from_html(html, "https://example.com/")
    found = {(h.name, h.location) for h in hits}
    assert ("q", "query") in found
    assert ("page", "query") in found
    assert ("username", "body") in found
    assert ("password", "body") in found
    assert ("sort", "query") in found


def test_probe_body_params_is_empty_by_design():
    assert probe_body_params() == []


def test_probe_query_params_detects_changes_and_reflection():
    def handler(request):
        params = dict(request.url.params)
        body = "<html><body>base</body></html>"
        if "len" in params:
            body = "<html><body>" + ("x" * 600) + "</body></html>"
        if "refl" in params:
            body = f"<html><body>{params['refl']}</body></html>"
        return httpx.Response(200, headers={"content-type": "text/html"}, text=body)

    fetcher = fast_fetcher(handler)
    hits = probe_query_params(
        fetcher, scope(), ["https://example.com/page"],
        names=["len", "refl", "nope"], max_jobs=1, max_names=3,
    )
    names = {h.name: h for h in hits}
    assert "len" in names
    assert names["len"].confidence == "MEDIUM"
    assert "refl" in names
    assert names["refl"].confidence == "HIGH"
    assert "nope" not in names


def test_probe_skips_static_and_out_of_scope():
    def handler(request):
        return httpx.Response(200, headers={"content-type": "text/html"}, text="<html>ok</html>")

    fetcher = fast_fetcher(handler)
    hits = probe_query_params(
        fetcher, scope(),
        ["https://example.com/app.js", "https://other.test/page"],
        names=["id"], max_jobs=5, max_names=1,
    )
    assert hits == []


def test_param_hit_dataclass():
    hit = ParamHit(url="https://example.com/x", name="id", location="query")
    assert hit.confidence == "LOW"
