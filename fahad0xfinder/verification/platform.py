"""Hosting/platform detection: self-hosted vs third-party bounty platform."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlparse

from ..database.models import (
    HOSTING_SELF_HOSTED,
    HOSTING_THIRD_PARTY,
    HOSTING_UNKNOWN,
    Evidence,
)

# Map a hostname substring to a known centralized bounty platform.
_PLATFORM_DOMAINS = {
    "hackerone.com": "HackerOne",
    "hackerone": "HackerOne",
    "bugcrowd.com": "Bugcrowd",
    "bugcrowd": "Bugcrowd",
    "intigriti.com": "Intigriti",
    "intigriti": "Intigriti",
    "yeswehack.com": "YesWeHack",
    "yeswehack": "YesWeHack",
    "immunefi.com": "Immunefi",
    "immunefi": "Immunefi",
    "hackenproof.com": "HackenProof",
    "hacken.io": "HackenProof",
    "synack.com": "Synack",
    "synack": "Synack",
    "cobalt.io": "Cobalt",
    "openbugbounty.org": "Open Bug Bounty",
    "bugbounty.jp": "BugBounty.jp",
    "huntr.dev": "huntr",
    "huntr.com": "huntr",
    "detectify.com": "Detectify",
    "firebounty.com": "FireBounty",
    "bugv.io": "BugV",
    "yogosha.com": "Yogosha",
    "zerocopter.com": "Zerocopter",
}


@dataclass
class PlatformInfo:
    hosting_type: str = HOSTING_UNKNOWN
    platform: str = ""
    evidence: list[Evidence] = field(default_factory=list)


def detect_platform(url: str) -> PlatformInfo:
    info = PlatformInfo()
    host = (urlparse(url).hostname or "").lower()
    if not host:
        return info

    # A platform is matched if the host itself, or its registrable parent,
    # belongs to a known platform.
    for hint, name in _PLATFORM_DOMAINS.items():
        if host == hint or host.endswith("." + hint):
            info.hosting_type = HOSTING_THIRD_PARTY
            info.platform = name
            info.evidence.append(
                Evidence(
                    field="hosting_type",
                    value=HOSTING_THIRD_PARTY,
                    source=url,
                    evidence_text=f"Domain {host} matches known platform {name}",
                )
            )
            return info

    info.hosting_type = HOSTING_SELF_HOSTED
    info.evidence.append(
        Evidence(
            field="hosting_type",
            value=HOSTING_SELF_HOSTED,
            source=url,
            evidence_text=f"Domain {host} is not a known third-party bounty platform",
        )
    )
    return info


def is_third_party(url: str) -> bool:
    return detect_platform(url).hosting_type == HOSTING_THIRD_PARTY
