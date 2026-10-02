"""Recon finding analyzers.

Turns crawled HTML/JS into structured, read-only recon leads: source maps,
runtime config files, secret patterns (**redacted before storage**), API route
prefixes, admin/internal paths, and technology/control hints.

These are leads, not vulnerabilities. Secrets are never stored raw.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urljoin

SEV_INFO = "info"
SEV_LOW = "low"
SEV_MEDIUM = "medium"
SEV_HIGH = "high"

TYPE_SECRET = "secret"
TYPE_SOURCEMAP = "sourcemap"
TYPE_CONFIG = "config"
TYPE_API_PREFIX = "api_prefix"
TYPE_ADMIN_PATH = "admin_path"
TYPE_TECH = "tech"
TYPE_RATE_LIMIT = "rate_limit"


@dataclass
class Finding:
    type: str
    pattern: str
    value: str  # already redacted for secrets
    severity: str = SEV_INFO
    url: str = ""
    source: str = ""
    note: str = ""


_SECRET_PATTERNS: list[tuple[str, re.Pattern, str, str]] = [
    ("aws_access_key", re.compile(r"\b(AKIA[0-9A-Z]{16})\b"), SEV_HIGH,
     "AWS access key id — confirm read-only with `aws sts get-caller-identity`"),
    ("stripe_secret", re.compile(r"\b(sk_live_[0-9a-zA-Z]{10,})\b"), SEV_HIGH,
     "Stripe live secret — verify with a read-only /v1/balance call"),
    ("stripe_restricted", re.compile(r"\b(rk_live_[0-9a-zA-Z]{10,})\b"), SEV_HIGH,
     "Stripe restricted live key"),
    ("github_token", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{36,})\b"), SEV_HIGH,
     "GitHub token — scope decides impact"),
    ("slack_token", re.compile(r"\b(xox[baprs]-[0-9A-Za-z-]{10,})\b"), SEV_HIGH,
     "Slack token — workspace access"),
    ("google_api_key", re.compile(r"\b(AIza[0-9A-Za-z_\-]{35})\b"), SEV_LOW,
     "Google API key — public unless API restrictions are absent"),
    ("sendgrid_key", re.compile(r"\b(SG\.[A-Za-z0-9_\-]{22}\.[A-Za-z0-9_\-]{43})\b"), SEV_HIGH,
     "SendGrid key — mail abuse / billing"),
    ("twilio_key", re.compile(r"\b(SK[0-9a-fA-F]{32})\b"), SEV_MEDIUM, "Twilio key"),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), SEV_HIGH,
     "Private key present in client content"),
    ("jwt", re.compile(r"\b(eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,})\b"), SEV_LOW,
     "JWT — often a public client token; check claims and scope"),
]

_GENERIC_SECRET = re.compile(
    r"""(?i)\b(api[_-]?key|apikey|client[_-]?secret|access[_-]?token|auth[_-]?token|secret[_-]?key|password)\b
        \s*[:=]\s*["']([A-Za-z0-9_\-./+=]{16,})["']""",
    re.VERBOSE,
)
_SOURCEMAP = re.compile(r"""(?://[#@]\s*sourceMappingURL=|sourceMappingURL=)([^\s'"`)]+\.map)""", re.IGNORECASE)
_CONFIG_HINTS = re.compile(
    r"""["'`]([^"'`\s]{0,120}?(?:/config\.js|/environment\.js|/api/config|/api/environment\.js|"""
    r"""/runtime-config\.json|/asset-manifest\.json|__NEXT_DATA__|/env\.js|/\.env\b))["'`]""",
    re.IGNORECASE,
)
_API_PREFIX = re.compile(r"""["'`](\/(?:api|graphql|gql|rest)(?:\/v[0-9]+)?(?:\/[a-z0-9_\-]+)?)["'`]""", re.IGNORECASE)
_ADMIN_PATH = re.compile(
    r"""["'`](\/(?:admin|administrator|internal|debug|manage|management|console|dashboard|"""
    r"""actuator|server-status|wp-admin|phpmyadmin|jenkins|grafana)(?:\/[a-z0-9_\-]+)*)["'`]""",
    re.IGNORECASE,
)

_TECH_HEADERS = {
    "server": "server",
    "x-powered-by": "framework",
    "x-aspnet-version": "aspnet",
    "x-generator": "generator",
    "via": "proxy",
    "x-cache": "cache",
    "cf-ray": "cloudflare",
    "x-amz-cf-id": "cloudfront",
    "x-sucuri-id": "sucuri",
    "x-akamai-transformed": "akamai",
}


def redact_secret(value: str) -> str:
    value = value.strip()
    if value.startswith("-----BEGIN"):
        return "-----BEGIN PRIVATE KEY----- (redacted)"
    if len(value) <= 8:
        return value[0] + "***"
    return f"{value[:4]}…{value[-4:]} (len {len(value)})"


def analyze_text(text: str, base_url: str, source: str = "crawl", max_chars: int = 3_000_000) -> list[Finding]:
    findings: list[Finding] = []
    if not text:
        return findings
    sample = text[:max_chars]

    for match in _SOURCEMAP.finditer(sample):
        findings.append(Finding(TYPE_SOURCEMAP, "sourceMappingURL", urljoin(base_url, match.group(1).strip()),
                                SEV_MEDIUM, base_url, source,
                                "Fetch the .map — original sources often expose config and comments"))
    for match in _CONFIG_HINTS.finditer(sample):
        findings.append(Finding(TYPE_CONFIG, "runtime-config", urljoin(base_url, match.group(1)),
                                SEV_LOW, base_url, source, "Runtime config / env file — check for leaked values"))

    seen_prefix: set[str] = set()
    for match in _API_PREFIX.finditer(sample):
        prefix = match.group(1).rstrip("/")
        if prefix.lower() in seen_prefix:
            continue
        seen_prefix.add(prefix.lower())
        findings.append(Finding(TYPE_API_PREFIX, "route-prefix", prefix, SEV_INFO, base_url, source,
                                "Mine the family from this prefix (js-prefix-route-mining)"))

    seen_admin: set[str] = set()
    for match in _ADMIN_PATH.finditer(sample):
        path = match.group(1)
        if path.lower() in seen_admin:
            continue
        seen_admin.add(path.lower())
        findings.append(Finding(TYPE_ADMIN_PATH, "admin-path", path, SEV_MEDIUM, base_url, source,
                                "Admin/internal surface — check exposure and auth"))

    for name, regex, severity, note in _SECRET_PATTERNS:
        for match in regex.finditer(sample):
            raw = match.group(1) if match.groups() else match.group(0)
            findings.append(Finding(TYPE_SECRET, name, redact_secret(raw), severity, base_url, source, note))
    for match in _GENERIC_SECRET.finditer(sample):
        findings.append(Finding(TYPE_SECRET, f"generic_{match.group(1).lower()}",
                                redact_secret(match.group(2)), SEV_LOW, base_url, source,
                                "Generic secret-like assignment — verify usability before reporting"))
    return findings


def detect_tech(headers, url: str) -> list[Finding]:
    out: list[Finding] = []
    try:
        for header, label in _TECH_HEADERS.items():
            value = headers.get(header) or headers.get(header.title()) if hasattr(headers, "get") else None
            if value:
                out.append(Finding(TYPE_TECH, label, str(value)[:120], SEV_INFO, url, "header",
                                   "Technology / infrastructure hint"))
        set_cookie = headers.get("set-cookie") or headers.get("Set-Cookie") if hasattr(headers, "get") else None
        if set_cookie:
            for part in str(set_cookie).split("\n")[:10]:
                name = part.split("=", 1)[0].strip()
                if name:
                    out.append(Finding(TYPE_TECH, "cookie", name, SEV_INFO, url, "header",
                                       "Session cookie / framework hint"))
    except Exception:
        pass
    return out


def rate_limit_finding(url: str, host: str, retry_after: float | None) -> Finding:
    value = f"{host} (Retry-After {retry_after:g}s)" if retry_after else host
    return Finding(TYPE_RATE_LIMIT, "429", value, SEV_INFO, url, "header",
                   "Target rate-limits requests — respect this limit while hunting")


def dedupe_findings(findings: list[Finding]) -> list[Finding]:
    seen: set[tuple[str, str, str]] = set()
    out: list[Finding] = []
    for f in findings:
        key = (f.type, f.pattern, f.value)
        if key in seen:
            continue
        seen.add(key)
        out.append(f)
    return out
