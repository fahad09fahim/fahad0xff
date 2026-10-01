"""Program status determination using multiple signals."""

from __future__ import annotations

from ..database.models import (
    STATUS_ACTIVE,
    STATUS_CLOSED,
    STATUS_PAUSED,
    STATUS_UNKNOWN,
    Evidence,
)
from ..extraction.program import ProgramExtraction


def determine_status(
    extraction: ProgramExtraction,
    http_status: int = 200,
) -> tuple[str, list[Evidence]]:
    """Return (status, evidence). Never marks CLOSED on a single HTTP failure."""
    evidence: list[Evidence] = []

    if extraction.status_hint == "CLOSED":
        evidence.append(Evidence(field="status", value=STATUS_CLOSED, evidence_text="Page text indicates the program is closed"))
        return STATUS_CLOSED, evidence
    if extraction.status_hint == "PAUSED":
        evidence.append(Evidence(field="status", value=STATUS_PAUSED, evidence_text="Page text indicates the program is paused"))
        return STATUS_PAUSED, evidence

    if http_status == 200 and extraction.text:
        # Active signals: page loads, content references bounty/security, and
        # there is either a reward or a reporting method.
        lowered = extraction.text.lower()
        is_security_page = any(
            kw in lowered
            for kw in ("bug bounty", "responsible disclosure", "vulnerability disclosure", "security", "bounty", "reward")
        )
        if is_security_page and (extraction.reward_type != "" or extraction.submission_method or extraction.security_email):
            if extraction.status_hint == "ACTIVE" or extraction.reward_type == "PAID" or extraction.submission_method:
                evidence.append(
                    Evidence(field="status", value=STATUS_ACTIVE, evidence_text="Page loads and shows an active program (rewards/reporting present)")
                )
                return STATUS_ACTIVE, evidence
        # Page exists but no strong active signal.
        if is_security_page:
            evidence.append(Evidence(field="status", value=STATUS_UNKNOWN, evidence_text="Page exists but active status could not be confirmed"))
            return STATUS_UNKNOWN, evidence

    # HTTP failure alone is not proof of closure.
    evidence.append(Evidence(field="status", value=STATUS_UNKNOWN, evidence_text="Insufficient signals to confirm active status"))
    return STATUS_UNKNOWN, evidence
