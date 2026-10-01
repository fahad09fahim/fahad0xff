"""Tests for program launch/update date extraction."""

from fahad0xfinder.extraction.dates import extract_dates


def test_updated_date():
    html = "<html><body>Policy</body></html>"
    text = "Bug bounty program. Last updated: 2024-05-01. Rewards available."
    launch, updated = extract_dates(html, text)
    assert updated == "2024-05-01"


def test_launch_date():
    html = ""
    text = "Our program was launched on 2022-03-15 and is still active."
    launch, updated = extract_dates(html, text)
    assert launch == "2022-03-15"


def test_meta_published_and_modified():
    html = (
        '<html><head>'
        '<meta property="article:published_time" content="2023-01-10" />'
        '<meta property="article:modified_time" content="2024-06-20" />'
        '</head><body></body></html>'
    )
    launch, updated = extract_dates(html, "")
    assert launch == "2023-01-10"
    assert updated == "2024-06-20"


def test_word_month_date():
    html = ""
    text = "Last revised: January 15, 2024"
    launch, updated = extract_dates(html, text)
    assert updated == "2024-01-15"


def test_no_dates():
    html = ""
    text = "We reward researchers who report vulnerabilities."
    launch, updated = extract_dates(html, text)
    assert launch == ""
    assert updated == ""
