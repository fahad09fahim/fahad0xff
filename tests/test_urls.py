"""Tests for URL normalization and domain helpers."""

from fahad0xfinder.utils.urls import (
    canonical_url,
    extract_domain,
    is_valid_url,
    normalize_url,
    registrable_domain,
)


def test_normalize_trailing_slash():
    assert normalize_url("https://example.com/bounty/") == "https://example.com/bounty"
    assert normalize_url("https://example.com/bounty") == "https://example.com/bounty"


def test_normalize_case_and_scheme():
    assert normalize_url("HTTP://EXAMPLE.COM/Bounty") == "http://example.com/Bounty"


def test_normalize_strips_fragment():
    assert normalize_url("https://example.com/bounty#section") == "https://example.com/bounty"


def test_normalize_www_kept_in_path_but_host_lowercased():
    assert normalize_url("https://www.Example.com") == "https://www.example.com"


def test_canonical_sorts_query():
    a = canonical_url("https://example.com/x?a=1&b=2")
    b = canonical_url("https://example.com/x?b=2&a=1")
    assert a == b


def test_extract_domain_strips_www():
    assert extract_domain("https://www.example.com/security") == "example.com"


def test_registrable_domain_subdomain():
    assert registrable_domain("https://security.example.com/bug-bounty") == "example.com"


def test_registrable_domain_two_part_tld():
    assert registrable_domain("https://security.example.co.uk/bounty") == "example.co.uk"


def test_is_valid_url():
    assert is_valid_url("https://example.com")
    assert not is_valid_url("example.com")
    assert not is_valid_url("mailto:security@example.com")
