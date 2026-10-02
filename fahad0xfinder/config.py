"""Configuration loading for Fahad0xFinder.

Reads environment + a local ``.env`` file for non-secret defaults, merges in a
runtime-mutable ``data/settings.json`` (webhook, notification toggles, schedule)
and loads search queries from ``config/queries.yaml``.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
SETTINGS_PATH = PROJECT_ROOT / "data" / "settings.json"
QUERIES_PATH = PROJECT_ROOT / "config" / "queries.yaml"
RECON_PATH = PROJECT_ROOT / "config" / "recon.yaml"
PARAM_WORDLIST_PATH = PROJECT_ROOT / "config" / "wordlists" / "params.txt"
WEBHOOKS_PATH = PROJECT_ROOT / "config" / "webhooks.yaml"

_SECRET_KEYS = {"discord_webhook_url", "recon_webhook_url", "webhook_url"}


@dataclass
class Settings:
    discord_webhook_url: str = ""
    # Separate webhook for recon notifications (falls back to the program webhook).
    recon_webhook_url: str = ""
    database_path: str = "data/fahad0xfinder.db"
    request_timeout: float = 15.0
    max_concurrent_requests: int = 5
    min_reward: int = 0
    self_hosted_only: bool = True
    # Notification toggles (mutable via the web UI).
    notifications_enabled: bool = True
    notify_new: bool = True
    notify_reward_change: bool = True
    notify_scope_change: bool = True
    notify_status_change: bool = True
    notify_eligibility_change: bool = True
    notify_policy_change: bool = True
    # Recon notifications (scan completion + brief attachment).
    notify_recon: bool = True
    # Scheduling. One of: manual, 6h, 12h, 24h, or a custom seconds interval.
    schedule_mode: str = "manual"
    schedule_interval_hours: float = 0.0
    # Recon engine defaults (polite, rate-limited). Per-target overrides live on
    # the recon_targets table and can be changed live from the web UI.
    recon_requests_per_second: float = 1.0
    recon_max_concurrency: int = 2
    recon_max_depth: int = 3
    recon_max_pages: int = 300
    recon_respect_robots: bool = True
    recon_fetch_timeout: float = 15.0
    host: str = "127.0.0.1"
    port: int = 8000

    def recon_defaults(self) -> dict:
        """Global recon defaults (used when a target has no override)."""
        return {
            "requests_per_second": max(0.1, self.recon_requests_per_second),
            "max_concurrency": max(1, min(self.recon_max_concurrency, 16)),
            "max_depth": max(0, self.recon_max_depth),
            "max_pages": max(1, self.recon_max_pages),
            "respect_robots": self.recon_respect_robots,
            "fetch_timeout": max(1.0, self.recon_fetch_timeout),
        }

    @property
    def database_abs_path(self) -> Path:
        p = Path(self.database_path)
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        return p

    @property
    def webhook_configured(self) -> bool:
        return bool(self.discord_webhook_url.strip())

    @property
    def recon_webhook_configured(self) -> bool:
        return bool(self.recon_webhook_url.strip())


def _load_dotenv(path: Path) -> dict[str, str]:
    """Minimal .env parser (KEY=VALUE, ``#`` comments, optional quotes)."""
    if not path.exists():
        return {}
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if value and value[0] in ("'", '"') and value[-1] == value[0]:
            value = value[1:-1]
        out[key] = value
    return out


def _as_bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _as_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _env_settings() -> dict[str, Any]:
    env = _load_dotenv(ENV_PATH)
    env.update(os.environ)
    return {
        "discord_webhook_url": env.get("DISCORD_WEBHOOK_URL", ""),
        "recon_webhook_url": env.get("RECON_WEBHOOK_URL", ""),
        "database_path": env.get("DATABASE_PATH", "data/fahad0xfinder.db"),
        "request_timeout": _as_float(env.get("REQUEST_TIMEOUT"), 15.0),
        "max_concurrent_requests": _as_int(env.get("MAX_CONCURRENT_REQUESTS"), 5),
        "min_reward": _as_int(env.get("MIN_REWARD"), 0),
        "self_hosted_only": _as_bool(env.get("SELF_HOSTED_ONLY"), True),
        "recon_requests_per_second": _as_float(env.get("RECON_REQUESTS_PER_SECOND"), 1.0),
        "recon_max_concurrency": _as_int(env.get("RECON_MAX_CONCURRENCY"), 2),
        "recon_max_depth": _as_int(env.get("RECON_MAX_DEPTH"), 3),
        "recon_max_pages": _as_int(env.get("RECON_MAX_PAGES"), 300),
        "recon_respect_robots": _as_bool(env.get("RECON_RESPECT_ROBOTS"), True),
        "recon_fetch_timeout": _as_float(env.get("RECON_FETCH_TIMEOUT"), 15.0),
        "host": env.get("HOST", "127.0.0.1"),
        "port": _as_int(env.get("PORT"), 8000),
    }


def load_settings() -> Settings:
    """Merge env defaults with the runtime settings.json and the manual webhook file."""
    base = _env_settings()
    if SETTINGS_PATH.exists():
        try:
            stored = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                base.update({k: v for k, v in stored.items() if v is not None})
        except (json.JSONDecodeError, OSError):
            pass
    # config/webhooks.yaml wins for any non-empty webhook it defines.
    manual = load_webhook_file()
    programs = manual.get("programs_webhook_url") or manual.get("discord_webhook_url") or manual.get("program_webhook_url")
    if programs:
        base["discord_webhook_url"] = programs
    if manual.get("recon_webhook_url"):
        base["recon_webhook_url"] = manual["recon_webhook_url"]
    return Settings(**{k: v for k, v in base.items() if k in Settings.__dataclass_fields__})


def load_webhook_file() -> dict[str, str]:
    """Read ``config/webhooks.yaml`` (manual webhook configuration)."""
    if not WEBHOOKS_PATH.exists():
        return {}
    try:
        data = yaml.safe_load(WEBHOOKS_PATH.read_text(encoding="utf-8")) or {}
    except (yaml.YAMLError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    out: dict[str, str] = {}
    for key, value in data.items():
        if value is None:
            continue
        out[str(key)] = str(value).strip()
    return out


def save_webhooks(
    programs_webhook_url: str | None = None,
    recon_webhook_url: str | None = None,
    clear_programs: bool = False,
    clear_recon: bool = False,
) -> None:
    """Update ``config/webhooks.yaml`` (used by the Settings UI).

    Empty values are omitted so a blank file never overrides ``.env``/
    ``settings.json``.
    """
    current = load_webhook_file()
    programs = current.get("programs_webhook_url") or current.get("discord_webhook_url") or current.get("program_webhook_url") or ""
    recon = current.get("recon_webhook_url") or ""
    if clear_programs:
        programs = ""
    if clear_recon:
        recon = ""
    if programs_webhook_url:
        programs = programs_webhook_url.strip()
    if recon_webhook_url:
        recon = recon_webhook_url.strip()

    payload = {k: v for k, v in (("programs_webhook_url", programs), ("recon_webhook_url", recon)) if v}
    WEBHOOKS_PATH.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "# Fahad0xFinder webhooks — edit manually or via the Settings UI.\n"
        "# Non-empty values here override .env and data/settings.json.\n"
        "#   programs_webhook_url : program discovery notifications\n"
        "#   recon_webhook_url    : recon notifications\n"
    )
    body = yaml.safe_dump(payload, default_flow_style=False, sort_keys=False) if payload else ""
    WEBHOOKS_PATH.write_text(header + body, encoding="utf-8")


def save_settings(settings: Settings) -> None:
    """Persist runtime-mutable settings (excluding static env-only fields)."""
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    data = asdict(settings)
    # Keep the webhook out of env-only concerns but store it in settings.json so
    # the web UI can manage it locally; the API layer redacts it on read.
    SETTINGS_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def redact(settings: Settings) -> dict[str, Any]:
    """Return a dict safe to expose over the API (no webhook secret)."""
    data = asdict(settings)
    out: dict[str, Any] = {}
    for key, value in data.items():
        out[key] = "" if key in _SECRET_KEYS else value
    out["webhook_configured"] = settings.webhook_configured
    out["recon_webhook_configured"] = settings.recon_webhook_configured
    return out


def load_queries() -> list[str]:
    """Load discovery search queries from config/queries.yaml."""
    if not QUERIES_PATH.exists():
        return []
    try:
        data = yaml.safe_load(QUERIES_PATH.read_text(encoding="utf-8")) or {}
        queries = data.get("queries", [])
        return [q.strip() for q in queries if isinstance(q, str) and q.strip()]
    except (yaml.YAMLError, OSError):
        return []


def load_sources_config() -> dict[str, Any]:
    if not QUERIES_PATH.exists():
        return {}
    try:
        data = yaml.safe_load(QUERIES_PATH.read_text(encoding="utf-8")) or {}
        return data.get("sources", {}) or {}
    except (yaml.YAMLError, OSError):
        return {}


def load_dorks() -> list[str]:
    """Load Yandex-operator dork queries from config/queries.yaml."""
    if not QUERIES_PATH.exists():
        return []
    try:
        data = yaml.safe_load(QUERIES_PATH.read_text(encoding="utf-8")) or {}
        dorks = data.get("dorks", [])
        return [d.strip() for d in dorks if isinstance(d, str) and d.strip()]
    except (yaml.YAMLError, OSError):
        return []


def load_recon_config() -> dict[str, Any]:
    """Load recon engine configuration from config/recon.yaml.

    Returns an empty dict when the file is missing or invalid; callers fall back
    to their built-in defaults.
    """
    if not RECON_PATH.exists():
        return {}
    try:
        data = yaml.safe_load(RECON_PATH.read_text(encoding="utf-8")) or {}
        return data if isinstance(data, dict) else {}
    except (yaml.YAMLError, OSError):
        return {}


def load_param_wordlist() -> list[str]:
    """Load the curated hidden-parameter wordlist (one name per line)."""
    if not PARAM_WORDLIST_PATH.exists():
        return []
    out: list[str] = []
    for raw in PARAM_WORDLIST_PATH.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out
