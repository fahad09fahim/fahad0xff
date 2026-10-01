"""Eligibility and disclosure-policy extraction.

Produces short, deterministic summaries (joined signal labels) so change
detection compares stable strings rather than raw, volatile page text. Nothing
is invented — a summary is only emitted when the corresponding signal is
explicitly present in the page text.
"""

from __future__ import annotations

import re

from ..database.models import Evidence

_WORLDWIDE_HINTS = (
    "worldwide", "global", "any country", "all countries", "no geographical",
    "no geographic restrictions", "around the world",
)
_RESTRICTION_HINTS = (
    "residents of", "not open to", "excluded countries", "country restrictions",
    "sanctioned countries", "not eligible in", "excluding residents",
)
_AGE_RE = re.compile(
    r"\b(?:at least|aged?|age of|must be|over)\s+(18|16|21)\b|\b(18|16|21)\s*\+",
    re.IGNORECASE,
)

_SAFE_HARBOR_HINTS = (
    "safe harbor", "good faith", "no legal action", "will not pursue",
    "won't pursue", "no lawsuits", "authorization",
)
_DISCLOSURE_HINTS = (
    "coordinated disclosure", "responsible disclosure", "disclosure timeline",
    "90 days", "90-day", "public disclosure", "do not disclose", "embargo",
    "disclosure policy",
)
_EXCLUSION_HINTS = ("out of scope", "out-of-scope", "excluded", "exclusions", "not covered", "ineligible")


def _signals_from(text: str, groups: dict[str, tuple[str, ...]]) -> list[str]:
    lowered = text.lower()
    found: list[str] = []
    for label, hints in groups.items():
        if any(h in lowered for h in hints):
            found.append(label)
    if _AGE_RE.search(text):
        found.append("Age requirement")
    return found


_ELIGIBILITY_GROUPS = {
    "Worldwide": _WORLDWIDE_HINTS,
    "Country restrictions": _RESTRICTION_HINTS,
}

_POLICY_GROUPS = {
    "Safe harbor": _SAFE_HARBOR_HINTS,
    "Disclosure terms": _DISCLOSURE_HINTS,
    "Exclusions defined": _EXCLUSION_HINTS,
}


def extract_eligibility(text: str, source_url: str = "") -> tuple[str, list[Evidence]]:
    """Return (summary, evidence) for researcher eligibility."""
    signals = _signals_from(text, _ELIGIBILITY_GROUPS)
    # A page may state eligibility without one of the specific signals above.
    if not signals and "eligib" in text.lower():
        signals = ["Eligibility defined"]
    summary = "; ".join(signals)
    evidence: list[Evidence] = []
    if summary:
        evidence.append(
            Evidence(field="eligibility", value=summary, source=source_url, evidence_text=summary)
        )
    return summary, evidence


def extract_policy(text: str, source_url: str = "") -> tuple[str, list[Evidence]]:
    """Return (summary, evidence) for disclosure/safe-harbor policy terms."""
    signals = _signals_from(text, _POLICY_GROUPS)
    summary = "; ".join(signals)
    evidence: list[Evidence] = []
    if summary:
        evidence.append(
            Evidence(field="policy", value=summary, source=source_url, evidence_text=summary)
        )
    return summary, evidence
