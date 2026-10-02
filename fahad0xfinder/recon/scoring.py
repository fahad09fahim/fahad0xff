"""Deterministic recon intelligence: interest scoring, route-family clustering,
parameter analysis, and manual-hunt lead generation.

No LLM and no network here — it turns the discovered surface into a ranked,
readable set of leads you can hunt manually.
"""

from __future__ import annotations

import re
from typing import Iterable

from ..database.models import (
    RECON_KIND_API,
    RECON_KIND_CONFIG,
    RECON_KIND_FORM,
    RECON_KIND_JS,
    ReconEndpoint,
    ReconFinding,
)
from . import settings as cfg

_API_SEGMENTS = {"api", "graphql", "gql", "rest", "services", "service"}


def score_endpoint(ep: ReconEndpoint) -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []
    keywords = cfg.scoring_keywords()
    haystack = f"{ep.path}?{ep.query}".lower()
    for keyword, weight in keywords.items():
        if keyword and keyword in haystack:
            score += weight
            reasons.append(keyword)
    sensitive = cfg.sensitive_params()
    for name in ep.param_names:
        if name.lower() in sensitive:
            score += 4
            reasons.append(f"param:{name}")
    if ep.has_params:
        score += 2
        reasons.append("parameters")
    if ep.method.upper() not in ("GET", "HEAD"):
        score += 2
        reasons.append(ep.method.upper())
    if ep.kind == RECON_KIND_API:
        score += 3
        reasons.append("api")
    elif ep.kind == RECON_KIND_FORM:
        score += 2
        reasons.append("form")
    elif ep.kind == RECON_KIND_CONFIG:
        score += 3
        reasons.append("config")
    elif ep.kind == RECON_KIND_JS:
        score += 1
    # Dedupe reasons, preserve order.
    seen: set[str] = set()
    uniq = [r for r in reasons if not (r in seen or seen.add(r))]
    return score, uniq


def cluster_key(path: str) -> str:
    segments = [s for s in (path or "/").split("/") if s]
    if not segments:
        return "/"
    if segments[0].lower() in _API_SEGMENTS and len(segments) >= 2:
        return "/" + "/".join(segments[:2]) + "/*"
    return "/" + segments[0] + "/*"


def cluster_endpoints(endpoints: Iterable[ReconEndpoint]) -> list[dict]:
    groups: dict[str, list[ReconEndpoint]] = {}
    for ep in endpoints:
        groups.setdefault(cluster_key(ep.path), []).append(ep)
    clusters = []
    for key, members in groups.items():
        top = max((m.score for m in members), default=0)
        clusters.append(
            {
                "cluster": key,
                "count": len(members),
                "max_score": top,
                "kinds": sorted({m.kind for m in members}),
                "examples": [m.url for m in sorted(members, key=lambda x: -x.score)[:5]],
            }
        )
    clusters.sort(key=lambda c: (-c["max_score"], -c["count"]))
    return clusters


def _lead(lead_id: str, title: str, surface: str, score: int, reason: str, examples: list[str], note: str = "") -> dict:
    return {
        "id": lead_id,
        "title": title,
        "surface": surface,
        "score": score,
        "reason": reason,
        "count": len(examples),
        "examples": examples[:10],
        "note": note,
    }


def build_leads(
    endpoints: list[ReconEndpoint],
    findings: list[ReconFinding],
    params: list[dict] | None = None,
) -> list[dict]:
    """Map the discovered surface to recon-phase hunt ideas (leads only)."""
    params = params or []
    leads: list[dict] = []
    sensitive = cfg.sensitive_params()

    # 1. Object-reference / parameterized endpoints (BOLA/IDOR candidates).
    object_eps = [
        e for e in endpoints
        if e.in_scope and any(p.lower() in sensitive for p in e.param_names)
    ]
    if object_eps:
        leads.append(_lead(
            "object_refs", "Object-reference parameters (IDOR/BOLA candidates)",
            "access-control", max(e.score for e in object_eps),
            "endpoint takes an id/user/account/org-style parameter",
            [e.url for e in sorted(object_eps, key=lambda x: -x.score)],
            "Swap the identifier with a second account's object; answer how the attacker obtains the id.",
        ))

    # 2. Admin / internal / debug surface.
    admin_eps = [
        e for e in endpoints
        if re.search(r"/(admin|administrator|internal|debug|manage|management|console|actuator|server-status|\.git|\.env)", e.path, re.I)
    ]
    if admin_eps:
        leads.append(_lead(
            "admin_internal", "Admin / internal / debug surface",
            "misconfiguration", max(e.score for e in admin_eps),
            "path looks administrative or internal",
            [e.url for e in sorted(admin_eps, key=lambda x: -x.score)],
            "Check exposure (status/auth), scheme differences (http vs https), and sibling endpoints.",
        ))

    # 3. URL/redirect parameters (open redirect / SSRF-shaped inputs to review manually).
    url_param_eps = [
        e for e in endpoints
        if any(p.lower() in {"url", "uri", "redirect", "redirect_uri", "next", "return", "returnurl", "callback", "target", "host", "domain"} for p in e.param_names)
    ]
    if url_param_eps:
        leads.append(_lead(
            "url_params", "URL / redirect / callback parameters",
            "recon-input", max(e.score for e in url_param_eps),
            "endpoint accepts a URL/host-like parameter",
            [e.url for e in sorted(url_param_eps, key=lambda x: -x.score)],
            "Manual review of redirect/import/callback handling; verify scope before any test.",
        ))

    # 4. File / path parameters.
    file_param_eps = [
        e for e in endpoints
        if any(p.lower() in {"file", "filename", "path", "dir", "folder", "document", "doc", "attachment"} for p in e.param_names)
    ]
    if file_param_eps:
        leads.append(_lead(
            "file_params", "File / path parameters (upload & download flows)",
            "recon-input", max(e.score for e in file_param_eps),
            "endpoint accepts a file/path-like parameter",
            [e.url for e in sorted(file_param_eps, key=lambda x: -x.score)],
            "Review upload naming, predictable filenames, and export/download authorization.",
        ))

    # 5. API surface (families to mine).
    api_eps = [e for e in endpoints if e.in_scope and e.kind == RECON_KIND_API]
    if api_eps:
        leads.append(_lead(
            "api_surface", "API surface",
            "api", max(e.score for e in api_eps),
            "API-shaped endpoints discovered",
            [e.url for e in sorted(api_eps, key=lambda x: -x.score)],
            "Clone a finding across sibling endpoints; compare methods and parameters.",
        ))

    # 6. GraphQL.
    gql_eps = [e for e in endpoints if re.search(r"graphi?ql", e.path, re.I)]
    if gql_eps:
        leads.append(_lead(
            "graphql", "GraphQL endpoints",
            "graphql", max(e.score for e in gql_eps),
            "GraphQL path discovered",
            [e.url for e in gql_eps],
            "Check introspection, node-id predictability, and relation traversal (authorized only).",
        ))

    # 7. Forms (auth/registration/membership flows).
    forms = [e for e in endpoints if e.kind == RECON_KIND_FORM]
    if forms:
        leads.append(_lead(
            "forms", "Forms (auth / registration / membership)",
            "business-logic", max(e.score for e in forms),
            "forms discovered",
            [e.url for e in forms],
            "Review parameter-source confusion, UI-only constraints, and invitation/membership flows.",
        ))

    # 8. Sibling clusters with many endpoints.
    clusters = [c for c in cluster_endpoints(endpoints) if c["count"] >= 5]
    if clusters:
        leads.append(_lead(
            "sibling_families", "Sibling endpoint families",
            "recon-endpoint-discovery", clusters[0]["max_score"],
            "a route family has many endpoints",
            [c["cluster"] for c in clusters[:10]],
            "One finding often clones across a family — vary method and parameter names (method/param mutation).",
        ))

    # 9. Findings-driven leads.
    by_type: dict[str, list[ReconFinding]] = {}
    for f in findings:
        by_type.setdefault(f.type, []).append(f)
    if by_type.get("secret"):
        leads.append(_lead(
            "js_secrets", "Secrets in client code", "info-disclosure",
            9, "secret-like values found in JS (redacted)", [f.url for f in by_type["secret"]],
            "Verify usability with a single read-only call; never test third-party credentials.",
        ))
    if by_type.get("sourcemap"):
        leads.append(_lead(
            "source_maps", "Source maps exposed", "info-disclosure",
            6, "sourceMappingURL referenced", [f.value for f in by_type["sourcemap"]],
            "Fetch the .map — original sources often reveal internal routes and config.",
        ))
    if by_type.get("config"):
        leads.append(_lead(
            "config_files", "Runtime config / env files referenced", "info-disclosure",
            5, "config/env file referenced", [f.value for f in by_type["config"]],
            "Check for leaked values and unreferenced environment files.",
        ))
    if by_type.get("api_prefix"):
        leads.append(_lead(
            "route_prefixes", "API route prefixes (mine the family)", "recon-endpoint-discovery",
            4, "route prefixes extracted from bundles", [f.value for f in by_type["api_prefix"]],
            "Enumerate the family around each prefix using the app's own nouns.",
        ))
    if by_type.get("dirlist"):
        leads.append(_lead(
            "dir_listings", "Open directory listings", "misconfiguration",
            7, "directory listing detected", [f.url for f in by_type["dirlist"]],
            "Listed files can reveal backups, source, and config.",
        ))
    if by_type.get("schema"):
        leads.append(_lead(
            "api_schemas", "API documentation exposed", "api",
            6, "Swagger/OpenAPI exposed", [f.url for f in by_type["schema"]],
            "Use the spec to enumerate the full API and spot unauthenticated operations.",
        ))

    leads.sort(key=lambda lead: -lead["score"])
    return leads
