"""Tests for platform / hosting detection."""

from fahad0xfinder.verification.platform import detect_platform


def test_hackerone_is_third_party():
    info = detect_platform("https://hackerone.com/example")
    assert info.hosting_type == "THIRD_PARTY"
    assert info.platform == "HackerOne"


def test_bugcrowd_is_third_party():
    info = detect_platform("https://bugcrowd.com/example")
    assert info.hosting_type == "THIRD_PARTY"
    assert info.platform == "Bugcrowd"


def test_self_hosted():
    info = detect_platform("https://security.example.com/bug-bounty")
    assert info.hosting_type == "SELF_HOSTED"
    assert info.platform == ""


def test_intigriti_subdomain():
    info = detect_platform("https://app.intigriti.com/programs")
    assert info.hosting_type == "THIRD_PARTY"
    assert info.platform == "Intigriti"
