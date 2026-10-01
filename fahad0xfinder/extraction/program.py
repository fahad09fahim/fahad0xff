"""High-level program information extraction from an HTML page."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..database.models import Evidence
from ..utils.urls import is_valid_url
from .contact import extract_contact
from .dates import extract_dates
from .policy import extract_eligibility, extract_policy
from .rewards import extract_rewards
from .scope import extract_scope

_BOUNTY_TITLE_HINTS = (
    "bug bounty", "bounty program", "responsible disclosure", "vulnerability disclosure",
    "security policy", "security.txt", "vulnerability reward", "reward program",
    "security researchers", "coordinated disclosure",
)


@dataclass
class ProgramExtraction:
    title: str = ""
    program_name: str = ""
    text: str = ""
    hall_of_fame_url: str = ""
    program_launch_date: str = ""
    program_updated_date: str = ""
    eligibility_summary: str = ""
    policy_summary: str = ""
    status_hint: str = ""  # ACTIVE | CLOSED | PAUSED | UNKNOWN
    reward_type: str = ""
    minimum_reward: int | None = None
    maximum_reward: int | None = None
    currency: str = ""
    scope_summary: str = ""
    security_email: str = ""
    submission_method: str = ""
    evidence: list[Evidence] = field(default_factory=list)


def _page_text(soup: BeautifulSoup) -> str:
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup.get_text(" ", strip=True)


def _extract_hall_of_fame(soup: BeautifulSoup, base: str) -> str:
    for a in soup.find_all("a", href=True):
        href = a["href"]
        label = (a.get_text(" ", strip=True) or "").lower()
        joined = f"{label} {href}".lower()
        if "hall of fame" in joined or "hall-of-fame" in joined:
            resolved = urljoin(base, href)
            if is_valid_url(resolved):
                return resolved
    return ""


def _status_hint(text: str) -> str:
    lower = text.lower()
    closed_hints = ("program is closed", "no longer accepting", "this program is closed", "discontinued")
    paused_hints = ("temporarily paused", "program is paused", "on pause")
    active_hints = ("active", "open for", "accepting reports", "we welcome", "invite you to report")
    if any(h in lower for h in closed_hints):
        return "CLOSED"
    if any(h in lower for h in paused_hints):
        return "PAUSED"
    if any(h in lower for h in active_hints):
        return "ACTIVE"
    return "UNKNOWN"


def _guess_program_name(title: str) -> str:
    if not title:
        return ""
    lower = title.lower()
    for hint in _BOUNTY_TITLE_HINTS:
        if hint in lower:
            return title.strip()
    return title.strip()


def extract_program(url: str, html: str) -> ProgramExtraction:
    ex = ProgramExtraction()
    if not html:
        return ex
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    ex.title = title
    ex.text = _page_text(soup)
    ex.program_name = _guess_program_name(title)
    ex.hall_of_fame_url = _extract_hall_of_fame(soup, url)
    ex.status_hint = _status_hint(ex.text)
    ex.program_launch_date, ex.program_updated_date = extract_dates(html, ex.text)

    reward = extract_rewards(ex.text, source_url=url)
    ex.reward_type = reward.reward_type
    ex.minimum_reward = reward.minimum_reward
    ex.maximum_reward = reward.maximum_reward
    ex.currency = reward.currency
    ex.evidence.extend(reward.evidence)

    scope = extract_scope(ex.text, source_url=url)
    ex.scope_summary = scope.scope_summary
    ex.evidence.extend(scope.evidence)

    contact = extract_contact(ex.text, source_url=url)
    ex.security_email = contact.security_email
    ex.submission_method = contact.submission_method
    ex.evidence.extend(contact.evidence)

    eligibility, eligibility_evidence = extract_eligibility(ex.text, source_url=url)
    ex.eligibility_summary = eligibility
    ex.evidence.extend(eligibility_evidence)

    policy, policy_evidence = extract_policy(ex.text, source_url=url)
    ex.policy_summary = policy
    ex.evidence.extend(policy_evidence)

    if ex.program_name and not ex.title:
        ex.program_name = ex.title
    return ex
