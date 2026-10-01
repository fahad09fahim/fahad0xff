"""Configuration loading for Fahad0xFinder.

Reads environment + a local ``.env`` file for non-secret defaults, merges in a
runtime-mutable ``data/settings.json`` (webhook, notification toggles, schedule)
and loads search queries from ``config/queries.yaml``.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
SETTINGS_PATH = PROJECT_ROOT / "data" / "settings.json"
QUERIES_PATH = PROJECT_ROOT / "config" / "queries.yaml"

_SECRET_KEYS = {"discord_webhook_url", "webhook_url"}


@dataclass
class Settings:
    discord_webhook_url: str = ""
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
    # Scheduling. One of: manual, 6h, 12h, 24h, or a custom seconds interval.
    schedule_mode: str = "manual"
    schedule_interval_hours: float = 0.0
    host: str = "127.0.0.1"
    port: int = 8000

    @property
    def database_abs_path(self) -> Path:
        p = Path(self.database_path)
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        return p

    @property
    def webhook_configured(self) -> bool:
        return bool(self.discord_webhook_url.strip())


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
        "database_path": env.get("DATABASE_PATH", "data/fahad0xfinder.db"),
        "request_timeout": _as_float(env.get("REQUEST_TIMEOUT"), 15.0),
        "max_concurrent_requests": _as_int(env.get("MAX_CONCURRENT_REQUESTS"), 5),
        "min_reward": _as_int(env.get("MIN_REWARD"), 0),
        "self_hosted_only": _as_bool(env.get("SELF_HOSTED_ONLY"), True),
        "host": env.get("HOST", "127.0.0.1"),
        "port": _as_int(env.get("PORT"), 8000),
    }


def load_settings() -> Settings:
    """Merge env defaults with the runtime-mutable settings.json."""
    base = _env_settings()
    if SETTINGS_PATH.exists():
        try:
            stored = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                base.update({k: v for k, v in stored.items() if v is not None})
        except (json.JSONDecodeError, OSError):
            pass
    return Settings(**{k: v for k, v in base.items() if k in Settings.__dataclass_fields__})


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
        if key in _SECRET_KEYS:
            out[key] = ""
            out["webhook_configured"] = settings.webhook_configured
        else:
            out[key] = value
    out["webhook_configured"] = settings.webhook_configured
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
