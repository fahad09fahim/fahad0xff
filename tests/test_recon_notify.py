"""Tests for recon Discord notifications."""

from fahad0xfinder.database.models import ReconTarget
from fahad0xfinder.notifications.discord import DiscordNotifier

TARGET = ReconTarget(id=7, name="Example", seed_url="https://example.com", domain="example.com")
BRIEF = {
    "summary": {
        "endpoints": {"total": 12, "interesting": 3},
        "params": 5,
        "schemas": 1,
        "leads": 4,
        "last_run": {"id": 2},
    },
    "leads": [
        {"id": "object_refs", "title": "Object-reference parameters", "count": 3, "score": 16, "reason": "id param", "note": "", "examples": []},
    ],
    "findings": [
        {"severity": "high", "type": "secret", "pattern": "aws_access_key", "value": "AKIA…MPLE", "url": "https://example.com/a.js"},
        {"severity": "info", "type": "tech", "pattern": "server", "value": "nginx", "url": "https://example.com"},
    ],
}


def test_notify_recon_builds_embed_and_attachment():
    notifier = DiscordNotifier("https://discord.com/api/webhooks/1/abc", db=None, enabled=True)
    captured = {}

    def fake_post(payload, filename, content, content_type="text/markdown"):
        captured["payload"] = payload
        captured["filename"] = filename
        captured["content"] = content
        return True, ""

    notifier._post_with_file = fake_post
    ok, err = notifier.notify_recon(TARGET, BRIEF)
    assert ok and err == ""
    embed = captured["payload"]["embeds"][0]
    assert "RECON COMPLETE" in embed["title"]
    names = {f["name"] for f in embed["fields"]}
    assert {"Target", "Endpoints", "Leads"}.issubset(names)
    assert "Top leads" in names
    assert "Notable findings" in names
    assert captured["filename"] == "recon-Example.md"
    assert "# Recon brief" in captured["content"]


def test_notify_recon_disabled():
    notifier = DiscordNotifier("https://discord.com/api/webhooks/1/abc", db=None, enabled=False)
    ok, err = notifier.notify_recon(TARGET, BRIEF)
    assert ok is False
    assert "disabled" in err.lower()


def test_notify_recon_not_configured():
    notifier = DiscordNotifier("", db=None, enabled=True)
    ok, err = notifier.notify_recon(TARGET, BRIEF)
    assert ok is False
    assert "webhook" in err.lower()
