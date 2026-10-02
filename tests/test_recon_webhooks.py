"""Tests for separate webhooks (programs vs recon) and the recon overview."""

from fahad0xfinder.config import Settings, redact
from fahad0xfinder.database.models import ReconEndpoint, ReconFinding, ReconParam, ReconTarget
from fahad0xfinder.database.repository import Database


def test_redact_hides_both_webhooks():
    settings = Settings(discord_webhook_url="https://discord.com/api/webhooks/1/programs",
                        recon_webhook_url="https://discord.com/api/webhooks/2/recon")
    out = redact(settings)
    assert out["discord_webhook_url"] == ""
    assert out["recon_webhook_url"] == ""
    assert out["webhook_configured"] is True
    assert out["recon_webhook_configured"] is True


def test_notify_recon_default_on():
    assert Settings().notify_recon is True


def test_recon_webhook_falls_back_independently():
    # Programs configured, recon not -> recon_configured is only the recon flag.
    settings = Settings(discord_webhook_url="https://discord.com/api/webhooks/1/p")
    out = redact(settings)
    assert out["webhook_configured"] is True
    assert out["recon_webhook_configured"] is False


def test_recon_target_summaries_and_recent_findings(tmp_path):
    db = Database(tmp_path / "r.db")
    tid = db.create_recon_target(ReconTarget(name="Example", seed_url="https://example.com", domain="example.com"))
    rid = db.start_recon_run(tid)
    db.upsert_recon_endpoints([
        ReconEndpoint(target_id=tid, run_id=rid, url="https://example.com/a", signature="GET example.com/a?", score=5),
        ReconEndpoint(target_id=tid, run_id=rid, url="https://example.com/b", signature="GET example.com/b?", score=2),
    ])
    db.upsert_recon_params([ReconParam(target_id=tid, name="id", location="query")])
    db.add_recon_findings([
        ReconFinding(target_id=tid, run_id=rid, type="tech", severity="info", pattern="server", value="nginx"),
        ReconFinding(target_id=tid, run_id=rid, type="secret", severity="high", pattern="aws_access_key", value="AKIA…X"),
    ])

    summaries = db.recon_target_summaries()
    assert len(summaries) == 1
    row = summaries[0]
    assert row["endpoints"] == 2
    assert row["findings"] == 2
    assert row["params"] == 1

    recent = db.recent_recon_findings(limit=10)
    assert recent[0]["severity"] == "high"  # most severe first
    assert recent[0]["target_name"] == "Example"
