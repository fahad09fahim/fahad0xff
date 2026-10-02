"""Tests for recon report rendering and local saving."""

from fahad0xfinder.database.models import ReconEndpoint, ReconFinding, ReconParam, ReconSchema, ReconTarget
from fahad0xfinder.database.repository import Database
from fahad0xfinder.recon.report import build_brief, render_brief_markdown, save_brief


def seed(db):
    tid = db.create_recon_target(
        ReconTarget(name="Example", seed_url="https://example.com", domain="example.com", scope_hosts=["example.com"])
    )
    rid = db.start_recon_run(tid)
    db.upsert_recon_endpoints([
        ReconEndpoint(target_id=tid, run_id=rid, url="https://example.com/api/v1/users?id=1",
                      signature="GET example.com/api/v1/users?id", kind="api", path="/api/v1/users",
                      query="id=1", param_names=["id"], has_params=True, score=16, in_scope=True),
        ReconEndpoint(target_id=tid, run_id=rid, url="https://example.com/blog",
                      signature="GET example.com/blog?", kind="page", path="/blog", score=1, in_scope=True),
    ])
    db.upsert_recon_params([ReconParam(target_id=tid, name="id", location="query"), ReconParam(target_id=tid, name="page", location="query")])
    db.add_recon_findings([
        ReconFinding(target_id=tid, run_id=rid, type="secret", severity="high", pattern="aws_access_key", value="AKIA…MPLE", url="https://example.com/app.js"),
    ])
    db.upsert_recon_schema(ReconSchema(target_id=tid, url="https://example.com/openapi.json", spec_kind="openapi-json", paths_count=2))
    db.finish_recon_run(rid, "COMPLETE", {"pages_crawled": 3})
    return db.get_recon_target(tid)


def test_render_brief_markdown(tmp_path):
    db = Database(tmp_path / "r.db")
    target = seed(db)
    brief = build_brief(db, target)
    md = render_brief_markdown(brief)
    assert "# Recon brief — Example" in md
    assert "## Leads" in md
    assert "## Top endpoints" in md
    assert "## Sensitive parameters" in md
    assert "## API schemas" in md
    assert "https://example.com/api/v1/users?id=1" in md
    # Secrets must remain redacted in the report.
    assert "AKIAIOSFODNN7EXAMPLE" not in md


def test_save_brief_writes_run_and_latest(tmp_path):
    db = Database(tmp_path / "r.db")
    target = seed(db)
    brief = build_brief(db, target)
    saved = save_brief(brief, reports_dir=tmp_path / "reports")
    folder = tmp_path / "reports" / f"target-{target.id}"
    assert (folder / "latest.md").exists()
    assert "# Recon brief" in (folder / "latest.md").read_text(encoding="utf-8")
    assert saved["latest_path"].endswith("latest.md")
    run_id = brief["summary"]["last_run"]["id"]
    assert (folder / f"run-{run_id}.md").exists()
