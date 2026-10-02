"""Time helpers.

All timestamps recorded by the tool use Bangladesh local time (Asia/Dhaka,
UTC+06:00) so dates shown in the UI and Discord match local time.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

BANGLADESH_TZ = ZoneInfo("Asia/Dhaka")


def now_bd() -> datetime:
    """Current time in Bangladesh (Asia/Dhaka)."""
    return datetime.now(BANGLADESH_TZ)


def now_iso() -> str:
    """Current Bangladesh time as ISO-8601 with offset.

    Example: ``2026-10-01T13:53:12+06:00``
    """
    return now_bd().isoformat(timespec="seconds")
