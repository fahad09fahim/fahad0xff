"""Tests for recon endpoint extraction (HTML/JS/robots/sitemap)."""

from fahad0xfinder.recon.extract import (
    Endpoint,
    Scope,
    dedupe_by_signature,
    extract_from_html,
    extract_from_javascript,
    is_static,
    normalize_url,
    parse_robots,
    parse_sitemap,
    robots_endpoints,
)


def scope():
    return Scope(domain="example.com", include_subdomains=False, hosts={"example.com"})


def test_normalize_strips_tracking_and_fragment():
    assert normalize_url("https://Example.com/Path?utm_source=x&a=1#frag") == "https://example.com/Path?a=1"


def test_normalize_rejects_non_http():
    assert normalize_url("mailto:security@example.com") is None
    assert normalize_url("javascript:alert(1)") is None


def test_is_static():
    # JS bundles are not "static" — they are fetched and mined for endpoints.
    assert is_static("https://example.com/img/logo.png")
    assert is_static("https://example.com/style.css")
    assert not is_static("https://example.com/app.js")
    assert not is_static("https://example.com/api/users")


def test_extract_from_html_attrs_and_forms():
    html = """
    <html><head>
      <link rel="stylesheet" href="/style.css">
      <script src="/app.js"></script>
    </head><body>
      <a href="/about">About</a>
      <img src="/img/logo.png">
      <form action="/login" method="post"><input name="user"><input type="submit"></form>
      <button formaction="/do" formmethod="post">Go</button>
      <div hx-get="/htmx/thing"></div>
      <meta http-equiv="refresh" content="0;url=/refresh">
      <img srcset="/a.png 1x, /b.png 2x">
    </body></html>
    """
    eps = extract_from_html(html, "https://example.com/", scope())
    by_path = {e.path: e for e in eps}
    assert "/about" in by_path
    assert "/app.js" in by_path and by_path["/app.js"].kind == "js"
    assert by_path["/style.css"].kind == "asset"
    assert by_path["/img/logo.png"].kind == "asset"
    assert by_path["/login"].kind == "form" and by_path["/login"].method == "POST"
    assert by_path["/do"].kind == "form" and by_path["/do"].method == "POST"
    assert "/htmx/thing" in by_path
    assert "/refresh" in by_path
    assert "/a.png" in by_path and "/b.png" in by_path


def test_extract_from_html_dedupes_scope():
    html = '<a href="https://other.test/x">ext</a><a href="/in">in</a>'
    eps = extract_from_html(html, "https://example.com/", scope())
    urls = {e.url for e in eps}
    assert "https://example.com/in" in urls
    external = [e for e in eps if not e.in_scope]
    assert any("other.test" in e.url for e in external)


def test_extract_from_javascript_strings_and_sourcemap():
    js = """
    const api = "/api/v1/users";
    fetch("/api/v1/login", {method: "POST"});
    axios.get("https://example.com/data.json");
    //# sourceMappingURL=app.js.map
    """
    eps = extract_from_javascript(js, "https://example.com/static/main.js", scope())
    paths = {e.path for e in eps}
    assert "/api/v1/users" in paths
    assert "/api/v1/login" in paths
    assert "/data.json" in paths
    assert any(e.path.endswith("app.js.map") for e in eps)


def test_parse_robots_and_endpoints():
    text = """
    User-agent: *
    Disallow: /admin
    Allow: /public
    Sitemap: https://example.com/sitemap.xml
    Crawl-delay: 2
    """
    rules = parse_robots(text)
    assert "/admin" in rules.paths
    assert "/public" in rules.paths
    assert rules.sitemaps == ["https://example.com/sitemap.xml"]
    assert rules.crawl_delay == 2.0
    eps = robots_endpoints(rules, "https://example.com/", scope())
    kinds = {e.path: e.kind for e in eps}
    assert kinds["/sitemap.xml"] == "config"
    assert kinds["/admin"] == "page"


def test_parse_sitemap_urlset_and_index():
    urlset = '<?xml version="1.0"?><urlset><url><loc>https://example.com/a</loc></url><url><loc>https://example.com/b</loc></url></urlset>'
    pages, nested = parse_sitemap(urlset)
    assert pages == ["https://example.com/a", "https://example.com/b"]
    assert nested == []

    index = '<?xml version="1.0"?><sitemapindex><sitemap><loc>https://example.com/s1.xml</loc></sitemap></sitemapindex>'
    pages, nested = parse_sitemap(index)
    assert pages == []
    assert nested == ["https://example.com/s1.xml"]


def test_dedupe_by_signature_keeps_kind_rank():
    a = Endpoint(url="https://example.com/x", kind="asset", signature="GET example.com/x?")
    b = Endpoint(url="https://example.com/x", kind="api", signature="GET example.com/x?")
    out = dedupe_by_signature([a, b])
    assert len(out) == 1
    assert out[0].kind == "api"


def test_signature_sorts_param_names():
    from fahad0xfinder.recon.extract import finalize

    ep = finalize(Endpoint(url="https://example.com/x?b=2&a=1"), scope())
    assert ep.signature == "GET example.com/x?a&b"
    assert ep.param_names == ["a", "b"]
