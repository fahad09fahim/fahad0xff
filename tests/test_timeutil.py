"""Tests for Bangladesh local-time timestamps."""

from datetime import datetime

from fahad0xfinder.utils.timeutil import BANGLADESH_TZ, now_bd, now_iso


def test_now_bd_offset():
    now = now_bd()
    assert now.utcoffset().total_seconds() == 6 * 3600
    assert now.tzinfo is not None


def test_now_iso_format_and_offset():
    iso = now_iso()
    # ISO-8601 with +06:00 offset.
    assert iso.endswith("+06:00")
    parsed = datetime.fromisoformat(iso)
    assert parsed.utcoffset().total_seconds() == 6 * 3600


def test_now_iso_is_bangladesh_date():
    # The date component should match Bangladesh's current date.
    assert now_iso()[:10] == datetime.now(BANGLADESH_TZ).strftime("%Y-%m-%d")
