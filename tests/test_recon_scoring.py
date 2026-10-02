"""Tests for recon scoring, clustering and lead generation."""

from fahad0xfinder.database.models import ReconEndpoint, ReconFinding
from fahad0xfinder.recon.scoring import build_leads, cluster_endpoints, cluster_key, score_endpoint


def ep(path, params=None, kind="page", method="GET"):
    query = "&".join(f"{p}=1" for p in (params or []))
    return ReconEndpoint(
        url=f"https://example.com{path}" + (f"?{query}" if query else ""),
        path=path, query=query, kind=kind, method=method,
        param_names=list(params or []), has_params=bool(params), in_scope=True,
    )


def test_admin_path_scores_higher_than_plain():
    admin = score_endpoint(ep("/admin/users"))[0]
    plain = score_endpoint(ep("/blog/post"))[0]
    assert admin > plain


def test_sensitive_param_adds_weight():
    with_id = score_endpoint(ep("/profile", ["user_id"]))[0]
    without = score_endpoint(ep("/profile"))[0]
    assert with_id > without


def test_cluster_key_groups_family():
    assert cluster_key("/api/v2/users/123") == "/api/v2/*"
    assert cluster_key("/blog/2024/post") == "/blog/*"


def test_cluster_endpoints():
    eps = [ep("/api/v1/a"), ep("/api/v1/b"), ep("/blog/x")]
    clusters = {c["cluster"]: c["count"] for c in cluster_endpoints(eps)}
    assert clusters["/api/v1/*"] == 2


def test_build_leads_object_refs():
    eps = [ep("/user/profile", ["user_id"])]
    leads = build_leads(eps, [])
    ids = {lead["id"] for lead in leads}
    assert "object_refs" in ids


def test_build_leads_secret_finding():
    finding = ReconFinding(target_id=1, type="secret", pattern="aws_access_key", value="AKIA…X", url="https://example.com/a.js")
    leads = build_leads([], [finding])
    assert any(lead["id"] == "js_secrets" for lead in leads)


def test_build_leads_dirlist_and_schema():
    fs = [
        ReconFinding(target_id=1, type="dirlist", pattern="HIGH", value="https://example.com/files/"),
        ReconFinding(target_id=1, type="schema", pattern="api-docs", value="https://example.com/openapi.json"),
    ]
    ids = {lead["id"] for lead in build_leads([], fs)}
    assert "dir_listings" in ids
    assert "api_schemas" in ids
