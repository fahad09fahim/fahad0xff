"""Extract program launch date and last-updated date from page content.

These are the program's *own* dates (when it launched and when the page/policy
was last updated), extracted only when explicitly present. They are left empty
when the page does not state them.
"""

from __future__ import annotations

import re
from datetime import datetime

from bs4 import BeautifulSoup

_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8,
    "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}

# Ordered date patterns; the first that matches wins.
_DATE_PATTERNS = [
    r"\d{4}-\d{2}-\d{2}",                                    # 2024-05-01
    r"\d{4}-\d{2}",                                          # 2024-05
    r"(?P<d1>\d{1,2})/(?P<d2>\d{1,2})/(?P<y>\d{4})",        # 05/01/2024 or 01/05/2024
    r"(?P<d1b>\d{1,2})-(?P<d2b>\d{1,2})-(?P<yb>\d{4})",     # 05-01-2024
    r"(?P<dd>\d{1,2})\s+(?P<mn>[A-Za-z]+)\s+(?P<yy>\d{4})",  # 15 January 2024
    r"(?P<mn2>[A-Za-z]+)\s+(?P<dd2>\d{1,2}),?\s+(?P<yy2>\d{4})",  # January 15, 2024
    r"(?P<mn3>[A-Za-z]+)\s+(?P<yy3>\d{4})",                  # January 2024
]

_UPDATED_HINTS = (
    "last updated", "last modified", "last reviewed", "last revised", "updated on",
    "updated:", "date modified", "revision date",
)
_LAUNCH_HINTS = (
    "launched on", "launched:", "launch date", "program launched", "program start",
    "start date", "started on", "effective date", "effective:", "active since",
    "running since", "established in", "established:", "since:", "published on",
    "published:",
)


def _parse_month(word: str) -> int:
    return _MONTHS.get(word.lower(), 0)


def _to_iso(text: str) -> str:
    text = text.strip()
    for i, pattern in enumerate(_DATE_PATTERNS):
        m = re.search(pattern, text)
        if not m:
            continue
        g = m.groupdict()
        try:
            if i == 0:
                return datetime.strptime(m.group(0), "%Y-%m-%d").strftime("%Y-%m-%d")
            if i == 1:
                return m.group(0) + "-01"
            if i == 2:
                d1, d2, y = int(g["d1"]), int(g["d2"]), int(g["y"])
                # Heuristic: if first number > 12 it must be the day (dd/mm/yyyy).
                if d1 > 12 and d2 <= 12:
                    month, day = d2, d1
                else:
                    month, day = d1, d2
                return _fmt(y, month, day)
            if i == 3:
                d1, d2, y = int(g["d1b"]), int(g["d2b"]), int(g["yb"])
                if d1 > 12 and d2 <= 12:
                    month, day = d2, d1
                else:
                    month, day = d1, d2
                return _fmt(y, month, day)
            if i == 4:
                day, month, year = int(g["dd"]), _parse_month(g["mn"]), int(g["yy"])
                if month:
                    return _fmt(year, month, day)
            if i == 5:
                month, day, year = _parse_month(g["mn2"]), int(g["dd2"]), int(g["yy2"])
                if month:
                    return _fmt(year, month, day)
            if i == 6:
                month, year = _parse_month(g["mn3"]), int(g["yy3"])
                if month:
                    return _fmt(year, month, 1)
        except (ValueError, TypeError):
            continue
    return ""


def _fmt(year: int, month: int, day: int) -> str:
    if not (1 <= month <= 12 and 1 <= day <= 31 and 1900 <= year <= 2100):
        return ""
    try:
        return datetime(year, month, day).strftime("%Y-%m-%d")
    except ValueError:
        return ""


def _find_near(text: str, hints: tuple[str, ...]) -> str:
    lowered = text.lower()
    for hint in hints:
        for m in re.finditer(re.escape(hint), lowered):
            window = text[m.end():m.end() + 80]
            iso = _to_iso(window)
            if iso:
                return iso
    return ""


def _meta_dates(html: str) -> tuple[str, str]:
    """Extract published/modified dates from HTML meta tags and <time> elements."""
    if not html:
        return "", ""
    soup = BeautifulSoup(html, "lxml")
    published = ""
    modified = ""

    prop_map = {
        "article:published_time": "published",
        "og:article:published_time": "published",
        "article:modified_time": "modified",
        "og:updated_time": "modified",
    }
    for meta in soup.find_all("meta"):
        prop = (meta.get("property") or meta.get("name") or "").lower()
        content = meta.get("content") or ""
        if prop in prop_map and content:
            iso = _to_iso(content)
            if iso:
                if prop_map[prop] == "published" and not published:
                    published = iso
                elif prop_map[prop] == "modified" and not modified:
                    modified = iso

    for i, t in enumerate(soup.find_all("time")):
        dt = t.get("datetime") or ""
        iso = _to_iso(dt) if dt else ""
        if iso:
            if i == 0 and not published:
                published = iso
            elif not modified:
                modified = iso

    return published, modified


def extract_dates(html: str, text: str) -> tuple[str, str]:
    """Return (launch_date, updated_date) as ISO strings, or empty strings."""
    meta_published, meta_modified = _meta_dates(html)
    launch = meta_published
    updated = meta_modified

    if not updated:
        updated = _find_near(text, _UPDATED_HINTS)
    if not launch:
        launch = _find_near(text, _LAUNCH_HINTS)
    # If nothing else, an explicit "published" meta may also serve as launch.
    if not launch:
        launch = meta_published

    return launch, updated
