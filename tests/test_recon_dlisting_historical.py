"""Tests for directory-listing detection and historical URL parsing."""

import httpx

from fahad0xfinder.recon import dlisting, historical


def test_detect_strong_listing():
    assert dlisting.detect_listing("<html><title>Index of /</title><h1>Index of /files/</h1></html>") == "HIGH"


def test_detect_weak_listing_needs_three():
    body = "<html><a>Parent Directory</a><th>Size</th><th>Last Modified</th></html>"
    assert dlisting.detect_listing(body) == "MEDIUM"
    assert dlisting.detect_listing("<html>Welcome</html>") == ""


def test_parent_paths():
    paths = dlisting.parent_paths("https://example.com/a/b/c")
    assert "https://example.com/a/" in paths
    assert "https://example.com/a/b/" in paths


def test_candidate_parents_dedupes():
    urls = ["https://example.com/a/b", "https://example.com/a/c"]
    parents = dlisting.candidate_parents(urls, max_urls=10)
    assert parents.count("https://example.com/a/") == 1


def test_wayback_urls_parsing_and_cap():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        text = "https://example.com/a\nhttps://example.com/b\nhttps://example.com/a\n"
        return httpx.Response(200, text=text)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    urls = historical.wayback_urls(client, "example.com", max_urls=10, max_pages=3, min_interval=0.0)
    assert urls == ["https://example.com/a", "https://example.com/b"]
    assert calls["n"] == 1  # stops when a page returns fewer rows than page_size


def test_wayback_empty_on_error():
    def handler(request):
        return httpx.Response(500)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert historical.wayback_urls(client, "example.com", min_interval=0.0) == []
