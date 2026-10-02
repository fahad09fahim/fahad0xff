"""Merged recon configuration with built-in defaults (graceful degradation).

Reads ``config/recon.yaml`` once and deep-merges it over the defaults below, so
the engine works even if the file is missing or partial.
"""

from __future__ import annotations

from typing import Any

from ..config import load_recon_config

_DEFAULTS: dict[str, Any] = {
    "phases": {
        "known_files": True,
        "historical": True,
        "crawl": True,
        "swagger": True,
        "dlisting": True,
        "params": True,
    },
    "limits": {
        "historical_max_urls": 5000,
        "historical_max_pages": 20,
        "history_start_year": 2016,
        "sitemap_max_docs": 25,
        "sitemap_max_urls": 3000,
        "swagger_max_bases": 60,
        "dlisting_max_urls": 80,
        "params_max_jobs": 20,
        "params_max_names": 40,
    },
    "common_files": ["/robots.txt", "/sitemap.xml", "/sitemap_index.xml"],
    "well_known_paths": [
        "/.well-known/security.txt",
        "/security.txt",
        "/.well-known/change-password",
        "/.well-known/openid-configuration",
        "/humans.txt",
    ],
    "swagger_paths": [
        "/swagger", "/swagger-ui.html", "/swagger.json", "/swagger.yaml",
        "/api/swagger.json", "/api/swagger-ui.html", "/api/docs", "/docs",
        "/openapi", "/openapi.json", "/openapi.yaml", "/api-docs", "/api-docs.json",
        "/v1/api-docs", "/v2/api-docs", "/v3/api-docs", "/redoc", "/api/redoc",
    ],
    "common_directories": [
        "/admin", "/login", "/api", "/uploads", "/files", "/backup", "/backups",
        "/static", "/assets", "/images", "/downloads", "/.well-known", "/console",
        "/debug", "/internal", "/test", "/dev", "/staging",
    ],
    "static_extensions": [
        ".css", ".scss", ".sass", ".less", ".png", ".jpg", ".jpeg", ".gif", ".webp",
        ".svg", ".ico", ".bmp", ".tif", ".tiff", ".avif", ".woff", ".woff2", ".ttf",
        ".otf", ".eot", ".mp4", ".webm", ".mp3", ".wav", ".avi", ".mov", ".pdf",
        ".zip", ".gz", ".tar", ".rar", ".7z", ".apk", ".dmg", ".exe", ".msi", ".deb", ".rpm",
    ],
    "tracking_params": [
        "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id",
        "utm_cid", "fbclid", "gclid", "gclsrc", "dclid", "msclkid", "mc_cid", "mc_eid",
        "igshid", "ysclid", "_ga", "_gl", "ref",
    ],
    "scoring": {
        "keywords": {
            "admin": 6, "administrator": 6, "api": 3, "graphql": 5, "graphiql": 5,
            "rest": 3, "v1": 2, "v2": 2, "v3": 2, "login": 4, "signin": 4, "sign-in": 4,
            "logout": 2, "auth": 4, "oauth": 5, "token": 5, "register": 3, "signup": 3,
            "reset": 3, "password": 5, "account": 3, "user": 2, "upload": 5, "file": 2,
            "download": 3, "export": 2, "import": 2, "backup": 5, "config": 4, "debug": 6,
            "test": 2, "internal": 5, "private": 4, "secret": 5, "webhook": 3,
            "callback": 3, "redirect": 4, "proxy": 4, "gateway": 3, "swagger": 5,
            "openapi": 3, "actuator": 6, "metrics": 3, "wp-admin": 6, "phpmyadmin": 6,
            "jenkins": 5, ".git": 6, ".env": 6, ".svn": 6, "server-status": 6,
        },
        "sensitive_params": [
            "id", "uid", "uuid", "user", "user_id", "userid", "account", "account_id",
            "org", "org_id", "tenant", "tenant_id", "role", "admin", "token", "api_key",
            "apikey", "secret", "password", "email", "url", "uri", "redirect", "next",
            "return", "file", "filename", "path", "dir", "cmd", "command", "debug", "test",
        ],
    },
}

_cached: dict[str, Any] | None = None


def _merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def recon_config() -> dict[str, Any]:
    global _cached
    if _cached is None:
        _cached = _merge(_DEFAULTS, load_recon_config())
    return _cached


def reload_config() -> None:
    global _cached
    _cached = None


def cfg_list(key: str) -> list[str]:
    value = recon_config().get(key)
    if isinstance(value, list):
        return [str(v) for v in value]
    return list(_DEFAULTS.get(key, []))


def cfg_set(key: str) -> set[str]:
    return set(cfg_list(key))


def cfg_dict(key: str) -> dict:
    value = recon_config().get(key)
    return value if isinstance(value, dict) else {}


def limit(key: str, default: int) -> int:
    value = recon_config().get("limits", {}).get(key, default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def phase_enabled(name: str) -> bool:
    return bool(recon_config().get("phases", {}).get(name, True))


def scoring_keywords() -> dict[str, int]:
    out: dict[str, int] = {}
    for key, weight in cfg_dict("scoring").get("keywords", {}).items():
        try:
            out[str(key).lower()] = int(weight)
        except (TypeError, ValueError):
            continue
    return out


def sensitive_params() -> set[str]:
    values = cfg_dict("scoring").get("sensitive_params", [])
    return {str(v).lower() for v in values}
