"""Tests for Yandex dork loading and expansion."""

from datetime import datetime

from fahad0xfinder.config import load_dorks
from fahad0xfinder.discovery.dorks import build_dorks, expand_dork


def test_expand_recent_placeholder():
    now = datetime(2026, 10, 1, 12, 0, 0)
    out = expand_dork('"bug bounty" "reward" lang:en {recent:30}', now=now)
    assert "date:20260901..20261001" in out
    assert "{recent:30}" not in out


def test_expand_leaves_plain_dork():
    out = expand_dork('"bug bounty" lang:en', now=datetime(2026, 10, 1))
    assert out == '"bug bounty" lang:en'


def test_load_dorks_non_empty():
    dorks = load_dorks()
    assert len(dorks) > 0
    assert any("lang:" in d for d in dorks)


def test_build_dorks_expands_all():
    dorks = build_dorks()
    assert dorks
    assert not any("{recent:" in d for d in dorks)
