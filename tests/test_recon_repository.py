"""Tests for recon persistence in the SQLite repository."""

from fahad0xfinder.database.models import (
    ReconEndpoint,
    ReconFinding,
    ReconParam,
    ReconSchema,
    ReconTarget,
)
from fahad0xfinder.database.repository import Database


def make_db(tmp_path):
    return Database(tmp_path / "recon.db")


def test_target_crud(tmp_path):
    db = make_db(tmp_path)
    target = ReconTarget(name="Example", seed_url="https://example.com", domain="example.com", scope_hosts=["example.com"])
    target_id = db.create_recon_target(target)
    fetched = db.get_recon_target(target_id)
    assert fetched.name == "Example"
    assert fetched.scope_hosts == ["example.com"]

    db.set_recon_target_limits(target_id, 2.5, 3)
    updated = db.get_recon_target(target_id)
    assert updated.requests_per_second == 2.5
    assert updated.max_concurrency == 3

    assert len(db.list_recon_targets()) == 1
    db.delete_recon_target(target_id)
    assert db.get_recon_target(target_id) is None


def test_endpoint_upsert_dedupes_by_signature(tmp_path):
    db = make_db(tmp_path)
    tid = db.create_recon_target(ReconTarget(name="x", seed_url="https://example.com", domain="example.com"))
    rid = db.start_recon_run(tid)

    def endpoint(url, sig, score=1, status=200):
        return ReconEndpoint(target_id=tid, run_id=rid, url=url, signature=sig, host="example.com",
                             path="/a", score=score, status_code=status)

    inserted = db.upsert_recon_endpoints([endpoint("https://example.com/a", "GET example.com/a?"), endpoint("https://example.com/b", "GET example.com/b?")])
    assert inserted == 2
    # Re-sending the same signature must not create a new row, but should enrich it.
    inserted = db.upsert_recon_endpoints([endpoint("https://example.com/a", "GET example.com/a?", score=9, status=403)])
    assert inserted == 0
    rows = db.list_recon_endpoints(tid)
    assert len(rows) == 2
    enriched = [r for r in rows if r.signature == "GET example.com/a?"][0]
    assert enriched.score == 9
    assert enriched.status_code == 403

    assert db.count_recon_endpoints(tid) == 2


def test_endpoint_filters(tmp_path):
    db = make_db(tmp_path)
    tid = db.create_recon_target(ReconTarget(name="x", seed_url="https://example.com", domain="example.com"))
    db.upsert_recon_endpoints([
        ReconEndpoint(target_id=tid, url="https://example.com/api/x", signature="GET example.com/api/x?", kind="api", path="/api/x", score=12, in_scope=True, param_names=["id"], has_params=True),
        ReconEndpoint(target_id=tid, url="https://example.com/blog", signature="GET example.com/blog?", kind="page", path="/blog", score=1, in_scope=True),
    ])
    assert db.count_recon_endpoints(tid, kind="api") == 1
    assert db.count_recon_endpoints(tid, min_score=10) == 1
    assert db.count_recon_endpoints(tid, has_params=True) == 1
    summary = db.recon_endpoint_summary(tid)
    assert summary["total"] == 2
    assert summary["interesting"] == 1


def test_params_upsert_dedupes(tmp_path):
    db = make_db(tmp_path)
    tid = db.create_recon_target(ReconTarget(name="x", seed_url="https://example.com", domain="example.com"))
    assert db.upsert_recon_params([ReconParam(target_id=tid, name="id", location="query")]) == 1
    assert db.upsert_recon_params([ReconParam(target_id=tid, name="id", location="query", confidence="HIGH")]) == 0
    params = db.list_recon_params(tid)
    assert len(params) == 1
    assert params[0].confidence == "HIGH"


def test_findings_dedupe_and_summary(tmp_path):
    db = make_db(tmp_path)
    tid = db.create_recon_target(ReconTarget(name="x", seed_url="https://example.com", domain="example.com"))
    f = ReconFinding(target_id=tid, type="secret", severity="high", pattern="aws_access_key", value="AKIA…X", url="https://example.com/a.js")
    assert db.add_recon_findings([f]) == 1
    assert db.add_recon_findings([f]) == 0
    summary = db.recon_finding_summary(tid)
    assert summary["by_type"]["secret"] == 1


def test_schema_upsert(tmp_path):
    db = make_db(tmp_path)
    tid = db.create_recon_target(ReconTarget(name="x", seed_url="https://example.com", domain="example.com"))
    db.upsert_recon_schema(ReconSchema(target_id=tid, url="https://example.com/openapi.json", spec_kind="openapi-json", paths_count=3))
    db.upsert_recon_schema(ReconSchema(target_id=tid, url="https://example.com/openapi.json", spec_kind="openapi-json", paths_count=5))
    schemas = db.list_recon_schemas(tid)
    assert len(schemas) == 1
    assert schemas[0].paths_count == 5


def test_runs(tmp_path):
    db = make_db(tmp_path)
    tid = db.create_recon_target(ReconTarget(name="x", seed_url="https://example.com", domain="example.com"))
    rid = db.start_recon_run(tid)
    db.finish_recon_run(rid, "COMPLETE", {"pages_crawled": 3})
    run = db.get_recon_run(rid)
    assert run.status == "COMPLETE"
    assert run.stats["pages_crawled"] == 3
    assert db.latest_recon_run(tid).id == rid


def test_delete_target_cascades(tmp_path):
    db = make_db(tmp_path)
    tid = db.create_recon_target(ReconTarget(name="x", seed_url="https://example.com", domain="example.com"))
    db.upsert_recon_endpoints([ReconEndpoint(target_id=tid, url="https://example.com/a", signature="GET example.com/a?")])
    db.delete_recon_target(tid)
    assert db.count_recon_endpoints(tid) == 0
    assert db.list_recon_runs(target_id=tid) == []


def test_target_webhook_is_stored_but_redacted_in_dict(tmp_path):
    db = make_db(tmp_path)
    tid = db.create_recon_target(
        ReconTarget(name="x", seed_url="https://example.com", domain="example.com",
                    discord_webhook_url="https://discord.com/api/webhooks/1/secret")
    )
    target = db.get_recon_target(tid)
    assert target.discord_webhook_url.endswith("/secret")
    assert target.webhook_configured is True
    # The raw URL must not be exposed over the API.
    serialized = target.to_dict()
    assert "discord_webhook_url" not in serialized
    assert serialized["webhook_configured"] is True

    db.set_recon_target_webhook(tid, "")
    assert db.get_recon_target(tid).webhook_configured is False

