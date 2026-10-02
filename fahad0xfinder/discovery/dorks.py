"""Yandex dork queries for finding bounty programs.

Dorks use Yandex advanced-search operators (``mime:``, ``lang:``, ``domain:``,
``date:`` and phrase operators). The ``{recent:N}`` placeholder expands to a
Yandex date range covering the last N days, letting dorks target newly-added or
recently-changed bounty-program pages.

These are discovery queries only — they search for published bounty program
pages, not for vulnerable systems.
"""

from __future__ import annotations

import re
from datetime import timedelta

from ..config import load_dorks
from ..utils.timeutil import now_bd

_RECENT_RE = re.compile(r"\{recent:(\d+)\}")


def expand_dork(dork: str, now=None) -> str:
    """Expand ``{recent:N}`` into a Yandex ``date:YYYYMMDD..YYYYMMDD`` range."""
    reference = now or now_bd()

    def repl(match: re.Match) -> str:
        days = int(match.group(1))
        start = (reference - timedelta(days=days)).strftime("%Y%m%d")
        end = reference.strftime("%Y%m%d")
        return f"date:{start}..{end}"

    return _RECENT_RE.sub(repl, dork)


def build_dorks() -> list[str]:
    """Load and expand all configured dorks."""
    return [expand_dork(d) for d in load_dorks()]
