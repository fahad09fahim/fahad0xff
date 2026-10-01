"""Reward extraction and classification.

Determines whether a page describes a PAID bounty, a VDP (no monetary reward),
a Hall of Fame, a swag program, or something unknown. Never fabricates values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..database.models import (
    Evidence,
    REWARD_HALL_OF_FAME,
    REWARD_NONE,
    REWARD_PAID,
    REWARD_SWAG,
    REWARD_UNKNOWN,
    REWARD_VDP,
)

_CURRENCY_SYMBOL = {"$": "USD", "€": "EUR", "£": "GBP"}
_CURRENCY_CODE = {"USD", "EUR", "GBP", "AUD", "CAD", "INR", "SGD", "CHF", "JPY", "BRL"}

# A number that may use comma grouping ("10,000") or plain digits ("5000").
_AMT = r"(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"

# A single amount with an optional currency, e.g. "$5,000", "USD 500", "€1,000".
_AMOUNT_RE = re.compile(
    rf"(?:(?P<sym>\$|€|£)\s?(?P<amt_sym>{_AMT}))"
    rf"|(?:\b(?P<code>USD|EUR|GBP|AUD|CAD|INR|SGD|CHF|JPY|BRL)\s?(?P<amt_code>{_AMT}))",
    re.IGNORECASE,
)

# "up to $10,000", "from $500", "as high as $25,000"
_MODIFIER_RE = re.compile(
    rf"(up\s?to|from|as\s?high\s?as|starting\s?at|minimum\s?of|at\s?least)\s*"
    rf"(?P<sym>\$|€|£)?\s?(?P<amt>{_AMT})",
    re.IGNORECASE,
)

# "Low: $100", "Medium: $500", "Critical: $10,000", "P1: $5000"
_SEVERITY_RE = re.compile(
    rf"(?P<sev>low|medium|high|critical|p[0-4])\s*[:>-]?\s*"
    rf"(?P<sym>\$|€|£)?\s?(?P<amt>{_AMT})",
    re.IGNORECASE,
)

# Range "X - Y" that may share a currency across both ends.
_RANGE_RE = re.compile(
    rf"(?P<sym>\$|€|£)?\s?(?P<lo>{_AMT})\s*(?:-|–|—|to)\s*"
    rf"(?P<sym2>\$|€|£)?\s?(?P<hi>{_AMT})",
    re.IGNORECASE,
)

_NO_REWARD_HINTS = (
    "no monetary reward",
    "no bounty",
    "no financial reward",
    "no cash reward",
    "do not offer rewards",
    "does not offer rewards",
    "no monetary compensation",
    "no rewards are offered",
    "not offer monetary",
)
_HALL_OF_FAME_HINTS = ("hall of fame", "acknowledgment", "acknowledgement", "recognition", "thank you page")
_SWAG_HINTS = ("swag", "t-shirt", "tshirt", "merchandise", "stickers", "merch")
_BOUNTY_HINTS = ("bounty", "reward", "payout", "compensation", "monetary")


@dataclass
class RewardInfo:
    reward_type: str = REWARD_UNKNOWN
    minimum_reward: int | None = None
    maximum_reward: int | None = None
    currency: str = ""
    evidence: list[Evidence] = field(default_factory=list)
    severity_rewards: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "reward_type": self.reward_type,
            "minimum_reward": self.minimum_reward,
            "maximum_reward": self.maximum_reward,
            "currency": self.currency,
            "severity_rewards": self.severity_rewards,
            "evidence": [e.to_dict() for e in self.evidence],
        }


def _to_int(value: str) -> int:
    cleaned = value.replace(",", "")
    return int(float(cleaned))


def _currency_from(sym: str | None, code: str | None) -> str:
    if sym:
        return _CURRENCY_SYMBOL.get(sym, "")
    if code:
        return code.upper()
    return ""


def extract_rewards(text: str, source_url: str = "") -> RewardInfo:
    info = RewardInfo()
    if not text:
        return info

    lowered = text.lower()

    amounts: list[int] = []
    currencies: set[str] = set()
    evidence_snippets: list[str] = []

    # 1. Simple amounts anywhere.
    for m in _AMOUNT_RE.finditer(text):
        sym = m.group("sym")
        code = m.group("code")
        amt = m.group("amt_sym") or m.group("amt_code")
        if not amt:
            continue
        amounts.append(_to_int(amt))
        cur = _currency_from(sym, code)
        if cur:
            currencies.add(cur)
        evidence_snippets.append(m.group(0).strip())

    # 2. Modifiers ("up to", "from").
    for m in _MODIFIER_RE.finditer(text):
        amt = m.group("amt")
        amounts.append(_to_int(amt))
        cur = _currency_from(m.group("sym"), None)
        if cur:
            currencies.add(cur)
        evidence_snippets.append(m.group(0).strip())

    # 3. Ranges (only when a currency is present, to avoid matching bare numbers).
    for m in _RANGE_RE.finditer(text):
        cur = _currency_from(m.group("sym") or m.group("sym2"), None)
        if not cur:
            continue
        lo = _to_int(m.group("lo"))
        hi = _to_int(m.group("hi"))
        currencies.add(cur)
        if lo and hi:
            amounts.append(lo)
            amounts.append(hi)
            evidence_snippets.append(m.group(0).strip())

    # 4. Severity-based rewards.
    for m in _SEVERITY_RE.finditer(text):
        sev = m.group("sev").lower()
        amt = _to_int(m.group("amt"))
        cur = _currency_from(m.group("sym"), None)
        if cur:
            currencies.add(cur)
        normalized_sev = sev.upper() if sev.startswith("p") else sev.capitalize()
        if normalized_sev not in info.severity_rewards:
            info.severity_rewards[normalized_sev] = amt
        amounts.append(amt)
        evidence_snippets.append(m.group(0).strip())

    if amounts:
        info.reward_type = REWARD_PAID
        info.minimum_reward = min(amounts)
        info.maximum_reward = max(amounts)
        if not currencies:
            info.currency = "USD"
        elif len(currencies) == 1:
            info.currency = currencies.pop()
        elif "USD" in currencies:
            info.currency = "USD"
        else:
            info.currency = sorted(currencies)[0]
        # Evidence
        snippet = " ; ".join(dict.fromkeys(evidence_snippets[:5]))
        info.evidence.append(
            Evidence(
                field="reward",
                value=f"{info.minimum_reward}-{info.maximum_reward}",
                source=source_url,
                evidence_text=snippet,
                currency=info.currency,
            )
        )
        return info

    # No monetary amounts: classify non-paid categories.
    if any(h in lowered for h in _NO_REWARD_HINTS):
        info.reward_type = REWARD_VDP
    elif any(h in lowered for h in _HALL_OF_FAME_HINTS) and not any(b in lowered for b in _BOUNTY_HINTS):
        info.reward_type = REWARD_HALL_OF_FAME
    elif any(h in lowered for h in _SWAG_HINTS):
        info.reward_type = REWARD_SWAG
    else:
        info.reward_type = REWARD_UNKNOWN
    return info
