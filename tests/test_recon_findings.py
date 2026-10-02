"""Tests for recon findings (redaction, sourcemaps, config, prefixes)."""

from fahad0xfinder.recon import findings


def test_aws_key_is_redacted():
    text = 'const k = "AKIAIOSFODNN7EXAMPLE";'
    out = findings.analyze_text(text, "https://example.com/app.js", "js")
    secrets = [f for f in out if f.type == findings.TYPE_SECRET]
    assert secrets
    raw = secrets[0].value
    assert "AKIAIOSFODNN7EXAMPLE" not in raw
    assert "AKIA" in raw  # short prefix kept for recognition


def test_sourcemap_and_config_detected():
    text = '//# sourceMappingURL=main.js.map\nconst c = "/config.js";'
    out = findings.analyze_text(text, "https://example.com/app.js", "js")
    types = {f.type for f in out}
    assert findings.TYPE_SOURCEMAP in types
    assert findings.TYPE_CONFIG in types


def test_api_prefix_and_admin_path():
    text = 'x("/api/v1/users"); fetch("/admin/settings");'
    out = findings.analyze_text(text, "https://example.com/a.js", "js")
    types = {f.type for f in out}
    assert findings.TYPE_API_PREFIX in types
    assert findings.TYPE_ADMIN_PATH in types


def test_generic_secret_redacted():
    text = 'const api_key = "abcdef0123456789abcdef";'
    out = findings.analyze_text(text, "https://example.com/a.js", "js")
    secrets = [f for f in out if f.type == findings.TYPE_SECRET]
    assert secrets
    assert all("abcdef0123456789abcdef" not in s.value for s in secrets)


def test_dedupe_findings():
    f = findings.Finding(findings.TYPE_TECH, "server", "nginx", url="https://example.com")
    out = findings.dedupe_findings([f, f])
    assert len(out) == 1


def test_detect_tech_headers():
    headers = {"server": "nginx", "x-powered-by": "PHP/8.1"}
    out = findings.detect_tech(headers, "https://example.com")
    patterns = {f.pattern for f in out}
    assert "server" in patterns
    assert "framework" in patterns
