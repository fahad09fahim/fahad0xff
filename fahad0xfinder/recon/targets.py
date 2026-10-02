"""Recon target helpers: seed/scope resolution and effective settings."""

from __future__ import annotations

from ..config import Settings
from ..database.models import ReconTarget
from ..utils.urls import extract_domain, is_valid_url, normalize_url, registrable_domain
from .extract import Scope


def normalize_seed_url(url: str) -> str:
    if not url:
        return ""
    return normalize_url(url.strip())


def derive_domain(seed_url: str) -> str:
    return registrable_domain(seed_url)


def build_target(
    seed_url: str,
    name: str = "",
    include_subdomains: bool = False,
    scope_hosts: list[str] | None = None,
) -> ReconTarget:
    seed = normalize_seed_url(seed_url)
    domain = derive_domain(seed)
    return ReconTarget(
        name=name or domain or seed,
        seed_url=seed,
        domain=domain,
        include_subdomains=include_subdomains,
        scope_hosts=[h.lower() for h in (scope_hosts or [])],
    )


def scope_for(target: ReconTarget) -> Scope:
    hosts = {h.lower() for h in (target.scope_hosts or [])}
    if target.seed_url:
        host = extract_domain(target.seed_url)
        if host:
            hosts.add(host)
    return Scope(
        domain=target.domain or derive_domain(target.seed_url),
        include_subdomains=bool(target.include_subdomains),
        hosts=hosts,
        exclude_paths=list(target.exclude_paths or []),
    )


def effective_settings(target: ReconTarget, settings: Settings) -> dict:
    """Merge global recon defaults with the target's overrides."""
    defaults = settings.recon_defaults()
    out = dict(defaults)
    for field_name, key in (
        ("requests_per_second", "requests_per_second"),
        ("max_concurrency", "max_concurrency"),
        ("max_depth", "max_depth"),
        ("max_pages", "max_pages"),
        ("respect_robots", "respect_robots"),
    ):
        value = getattr(target, field_name, None)
        if value is not None:
            out[key] = value
    return out


def is_valid_seed(url: str) -> bool:
    return is_valid_url(normalize_seed_url(url))
