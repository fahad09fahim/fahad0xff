"""Discord webhook notifications."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from ..changes.detector import describe_change
from ..database.models import NotificationRecord, Program, ProgramChange

logger = logging.getLogger("fahad0xfinder.discord")

_COLOR_NEW = 0x22C55E
_COLOR_CHANGE = 0x3B82F6
_COLOR_CLOSED = 0xEF4444
_COLOR_TEST = 0x10B981


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _date_short(ts: str) -> str:
    return ts[:10] if ts else ""


class DiscordNotifier:
    def __init__(self, webhook_url: str, db=None, enabled: bool = True):
        self.webhook_url = webhook_url.strip()
        self.db = db
        self.enabled = enabled

    @property
    def configured(self) -> bool:
        return bool(self.webhook_url)

    def _post(self, payload: dict) -> tuple[bool, str]:
        if not self.configured:
            return False, "No webhook URL configured"
        if not self.enabled:
            return False, "Notifications disabled"
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(self.webhook_url, json=payload)
            if resp.status_code in (200, 204):
                logger.info("Discord webhook delivered (HTTP %s)", resp.status_code)
                return True, ""
            # Discord returns error details for 4xx.
            detail = ""
            try:
                detail = resp.json().get("message", "")
            except Exception:
                detail = resp.text[:200]
            logger.warning("Discord webhook failed HTTP %s: %s", resp.status_code, detail)
            return False, f"HTTP {resp.status_code}: {detail}"
        except Exception as exc:
            logger.warning("Discord webhook error: %s", exc)
            return False, str(exc)

    def _send(self, program_id: int, kind: str, payload: dict) -> tuple[bool, str]:
        success, error = self._post(payload)
        if self.db is not None:
            self.db.record_notification(
                NotificationRecord(
                    program_id=program_id,
                    kind=kind,
                    sent_at=_now(),
                    discord_message_id="",
                    success=success,
                    error=error,
                )
            )
        return success, error

    def test(self) -> tuple[bool, str]:
        payload = {
            "content": "✅ Fahad0xFinder Discord webhook is working.",
        }
        return self._post(payload)

    # ------------------------------------------------------------------ embeds
    def notify_new(self, program: Program) -> tuple[bool, str]:
        title = "🆕 NEWLY LAUNCHED SELF-HOSTED BUG BOUNTY" if program.recently_launched else "🆕 NEW SELF-HOSTED BUG BOUNTY"
        fields = [
            {"name": "Company", "value": program.company_name or "—", "inline": True},
            {"name": "Program", "value": program.program_name or "—", "inline": True},
            {"name": "Reward", "value": program.reward_range_label, "inline": True},
            {"name": "Status", "value": program.status, "inline": True},
            {"name": "Hosting", "value": program.hosting_type, "inline": True},
            {"name": "Confidence", "value": program.confidence, "inline": True},
            {"name": "Scope", "value": program.scope_summary or "—", "inline": False},
            {"name": "Submission", "value": program.submission_method or program.security_email or "—", "inline": True},
            {"name": "Launched", "value": program.program_launch_date or "—", "inline": True},
            {"name": "First Seen", "value": _date_short(program.first_seen) or "—", "inline": True},
            {"name": "Program", "value": program.program_url, "inline": False},
        ]
        if program.saturation == "LOW_SATURATION":
            fields.append(
                {"name": "Saturation", "value": "⚠️ Low-saturation signals (fewer competing researchers likely)", "inline": False}
            )
        payload = {"embeds": [{"title": title, "color": _COLOR_NEW, "fields": fields}]}
        return self._send(program.id or 0, "new", payload)

    def notify_change(self, program: Program, change: ProgramChange) -> tuple[bool, str]:
        fields = [
            {"name": "Company", "value": program.company_name or "—", "inline": True},
            {"name": "Change", "value": describe_change(change), "inline": True},
            {"name": "Previous", "value": change.previous_value or "—", "inline": True},
            {"name": "Current", "value": change.current_value or "—", "inline": True},
            {"name": "Program", "value": program.program_url, "inline": False},
            {"name": "Detected", "value": _date_short(change.detected_at) or "—", "inline": True},
        ]
        payload = {"embeds": [{"title": "🔄 BUG BOUNTY PROGRAM CHANGED", "color": _COLOR_CHANGE, "fields": fields}]}
        return self._send(program.id or 0, change.change_kind, payload)

    def notify_closed(self, program: Program, previous_status: str) -> tuple[bool, str]:
        fields = [
            {"name": "Company", "value": program.company_name or "—", "inline": True},
            {"name": "Previous", "value": previous_status or "—", "inline": True},
            {"name": "Current", "value": program.status, "inline": True},
            {"name": "Program", "value": program.program_url, "inline": False},
            {"name": "Detected", "value": _date_short(_now()), "inline": True},
        ]
        payload = {"embeds": [{"title": "⚠️ BUG BOUNTY STATUS CHANGED", "color": _COLOR_CLOSED, "fields": fields}]}
        return self._send(program.id or 0, "status", payload)
