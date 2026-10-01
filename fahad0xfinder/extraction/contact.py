"""Contact / reporting method extraction."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..database.models import Evidence

_EMAIL_RE = re.compile(
    r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"
)

_FORM_HINTS = (
    "submission form", "submit via", "report form", "web form", "portal", "intake form", "form:",
    "submit a vulnerability", "submit vulnerability", "submit a report", "submit report",
    "report a vulnerability", "report vulnerability",
)
_EMAIL_HINTS = ("email", "report to", "send to", "contact us at", "pgp", "reporting address")
_NO_REPORT_HINTS = ("no reporting", "do not report", "not accepting", "closed", "no longer accepting")


@dataclass
class ContactInfo:
    security_email: str = ""
    submission_method: str = ""
    evidence: list[Evidence] = field(default_factory=list)


def _exclude_common_emails(email: str) -> bool:
    lower = email.lower()
    for bad in ("example.com", "yourdomain", "@sentry", "@wixpress", "noreply", "no-reply", "@github"):
        if bad in lower:
            return True
    return False


def extract_contact(text: str, source_url: str = "") -> ContactInfo:
    info = ContactInfo()
    if not text:
        return info
    lowered = text.lower()

    emails = [e for e in _EMAIL_RE.findall(text) if not _exclude_common_emails(e)]
    if emails:
        # Prefer an email near the word "security".
        chosen = emails[0]
        for e in emails:
            if "security" in e.lower():
                chosen = e
                break
        info.security_email = chosen
        info.evidence.append(
            Evidence(
                field="security_email",
                value=chosen,
                source=source_url,
                evidence_text=f"Email address found: {chosen}",
            )
        )

    if any(h in lowered for h in _FORM_HINTS):
        info.submission_method = "form"
    elif emails:
        info.submission_method = "email"
    elif any(h in lowered for h in _NO_REPORT_HINTS):
        info.submission_method = "none"
    else:
        info.submission_method = ""

    if info.submission_method:
        info.evidence.append(
            Evidence(
                field="submission_method",
                value=info.submission_method,
                source=source_url,
                evidence_text=f"Reporting method: {info.submission_method}",
            )
        )
    return info
