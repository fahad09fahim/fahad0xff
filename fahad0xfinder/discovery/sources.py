"""Discovery source types and candidate model."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DiscoveryCandidate:
    """A raw candidate URL discovered from some public source."""

    url: str
    source: str = ""  # duckduckgo | bing | github | security_txt
    source_url: str = ""  # the page where the URL was found (e.g. search URL)
    context: str = ""  # snippet / surrounding text (for evidence)

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "source": self.source,
            "source_url": self.source_url,
            "context": self.context,
        }


@dataclass
class SecurityTxtResult:
    domain: str = ""
    url: str = ""  # the security.txt URL that resolved
    contact: str = ""
    policy: str = ""
    preferred_languages: str = ""
    canonical: str = ""
    encryption: str = ""
    acknowledges: str = ""
    expires: str = ""

    def to_dict(self) -> dict:
        return {
            "domain": self.domain,
            "url": self.url,
            "contact": self.contact,
            "policy": self.policy,
            "preferred_languages": self.preferred_languages,
            "canonical": self.canonical,
            "encryption": self.encryption,
            "acknowledges": self.acknowledges,
            "expires": self.expires,
        }
