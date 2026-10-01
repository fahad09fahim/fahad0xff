"""Scope extraction."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..database.models import Evidence
from ..utils.hashing import normalize_text

_ASSET_KEYWORDS = (
    "web application", "web apps", "website", "api", "apis", "mobile application",
    "mobile app", "ios", "android", "domain", "subdomain", "cloud", "infrastructure",
    "network", "saas", "source code", "hardware", "firmware", "smart contract",
    "blockchain", "wallet",
)
_SCOPE_MARKER_RE = re.compile(
    r"(in[- ]scope|out[- ]of[- ]scope|scope|eligible|excluded|targets?|assets)",
    re.IGNORECASE,
)


@dataclass
class ScopeInfo:
    scope_summary: str = ""
    evidence: list[Evidence] = field(default_factory=list)
    has_scope: bool = False


def extract_scope(text: str, source_url: str = "") -> ScopeInfo:
    info = ScopeInfo()
    if not text:
        return info

    found_assets = sorted({k for k in _ASSET_KEYWORDS if k in normalize_text(text)})
    info.has_scope = bool(found_assets) or bool(_SCOPE_MARKER_RE.search(text))

    if found_assets:
        info.scope_summary = ", ".join(found_assets[:6])
        info.evidence.append(
            Evidence(
                field="scope",
                value=info.scope_summary,
                source=source_url,
                evidence_text=f"Detected asset types: {', '.join(found_assets[:6])}",
            )
        )
    elif info.has_scope:
        match = _SCOPE_MARKER_RE.search(text)
        info.scope_summary = "Scope defined on page"
        info.evidence.append(
            Evidence(
                field="scope",
                value="defined",
                source=source_url,
                evidence_text=match.group(0) if match else "",
            )
        )
    return info
