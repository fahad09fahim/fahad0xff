"""Organization and official-domain verification."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from ..database.models import Evidence, THIRD_PARTY_PLATFORMS
from ..utils.urls import registrable_domain

_META_OG_SITE = ("og:site_name", "twitter:site", "application-name")
_PLATFORM_NAMES = set(THIRD_PARTY_PLATFORMS.values())


@dataclass
class OrganizationInfo:
    company_name: str = ""
    official_domain: str = ""
    verified: bool = False
    evidence: list[Evidence] = field(default_factory=list)


_GENERIC_NAME_HINTS = (
    "bug bounty", "bounty program", "security", "vulnerability", "responsible disclosure",
    "disclosure", "reward program", "hall of fame", "researchers",
)


def _is_generic_name(name: str) -> bool:
    lowered = name.lower()
    return any(h in lowered for h in _GENERIC_NAME_HINTS)


def _title_company(title: str) -> str:
    if not title:
        return ""
    title = title.strip()
    parts = None
    for sep in (" | ", " - ", " — ", " · ", " :: ", " – "):
        if sep in title:
            parts = [p.strip() for p in title.split(sep)]
            break
    if parts:
        # Prefer the first non-generic part; otherwise use the last part.
        for part in parts:
            if part and not _is_generic_name(part):
                return part
        return parts[-1] if parts[-1] else title
    return title


def _domain_name(domain: str) -> str:
    if not domain:
        return ""
    return domain.split(".")[0].capitalize()


def extract_organization(url: str, html: str, text: str = "") -> OrganizationInfo:
    info = OrganizationInfo()
    host = (urlparse(url).hostname or "").lower()
    info.official_domain = registrable_domain(url)

    soup = BeautifulSoup(html, "lxml") if html else None
    company_name = ""

    if soup:
        for attr in _META_OG_SITE:
            meta = soup.find("meta", attrs={"property": attr}) or soup.find("meta", attrs={"name": attr})
            if meta and meta.get("content"):
                candidate = meta["content"].strip()
                # On third-party platforms the og:site_name is the platform
                # (HackerOne/Bugcrowd/...), not the program's company — skip it.
                if candidate not in _PLATFORM_NAMES:
                    company_name = candidate
                    break

    if not company_name and soup and soup.title:
        company_name = _title_company(soup.title.get_text(" ", strip=True))

    if (not company_name or _is_generic_name(company_name) or company_name in _PLATFORM_NAMES) and info.official_domain:
        company_name = _domain_name(info.official_domain)

    info.company_name = company_name

    # Verification: the page is plausibly the organization's own page if it
    # references the org domain in its content or exposes an og:site_name.
    if info.official_domain:
        domain_label = info.official_domain.split(".")[0]
        normalized = (text or "").lower()
        references_domain = domain_label in normalized or info.official_domain in normalized
        has_site_name = bool(soup and any(
            (soup.find("meta", attrs={"property": a}) or soup.find("meta", attrs={"name": a}))
            for a in _META_OG_SITE
        ))
        info.verified = references_domain or has_site_name

    info.evidence.append(
        Evidence(
            field="official_domain",
            value=info.official_domain,
            source=url,
            evidence_text=f"Official domain derived from program URL: {info.official_domain}",
        )
    )
    if info.verified:
        info.evidence.append(
            Evidence(
                field="organization_verified",
                value=True,
                source=url,
                evidence_text=f"Page references organization '{info.company_name}' on domain {info.official_domain}",
            )
        )
    return info
