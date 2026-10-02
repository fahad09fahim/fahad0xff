"""Recon brief assembly.

Combines the stored surface into a single prioritized, human-readable brief:
summary counts, manual-hunt leads, route clusters, top endpoints, sensitive
parameters, findings, and discovered API schemas. The same brief renders to
Markdown for local reports and Discord attachments.
"""

from __future__ import annotations

from pathlib import Path

from ..config import PROJECT_ROOT
from ..database.models import ReconTarget
from ..database.repository import Database
from . import settings as cfg
from .scoring import build_leads, cluster_endpoints

REPORTS_DIR = PROJECT_ROOT / "logs" / "recon"


def build_brief(db: Database, target: ReconTarget, top_n: int = 25) -> dict:
    target_id = target.id or 0
    endpoints = db.list_recon_endpoints(target_id, limit=2000)
    findings = db.list_recon_findings(target_id, limit=1000)
    params = [
        p.to_dict() for p in db.list_recon_params(target_id, limit=2000)
    ]
    schemas = [s.to_dict() for s in db.list_recon_schemas(target_id)]
    endpoint_summary = db.recon_endpoint_summary(target_id)
    finding_summary = db.recon_finding_summary(target_id)
    latest_run = db.latest_recon_run(target_id)

    sensitive = cfg.sensitive_params()
    param_counts: dict[str, dict] = {}
    for p in params:
        name = p["name"]
        entry = param_counts.setdefault(name, {"name": name, "count": 0, "locations": set(), "sensitive": name.lower() in sensitive})
        entry["count"] += 1
        entry["locations"].add(p["location"])
    top_params = sorted(param_counts.values(), key=lambda e: (-int(e["sensitive"]), -e["count"], e["name"]))[:top_n]
    for entry in top_params:
        entry["locations"] = sorted(entry["locations"])

    leads = build_leads(endpoints, findings, params)
    clusters = cluster_endpoints([e for e in endpoints if e.in_scope])[:top_n]
    top_endpoints = [e.to_dict() for e in sorted(endpoints, key=lambda x: -x.score)[:top_n]]

    return {
        "target": target.to_dict(),
        "summary": {
            "endpoints": endpoint_summary,
            "findings": finding_summary,
            "params": len(params),
            "schemas": len(schemas),
            "leads": len(leads),
            "last_run": latest_run.to_dict() if latest_run else None,
        },
        "leads": leads,
        "clusters": clusters,
        "top_endpoints": top_endpoints,
        "top_params": top_params,
        "schemas": schemas,
        "findings": [f.to_dict() for f in findings[:200]],
    }


def render_brief_markdown(brief: dict) -> str:
    """Render a brief as Markdown (local report + Discord attachment)."""
    target = brief.get("target", {})
    summary = brief.get("summary", {})
    endpoints = summary.get("endpoints", {})
    lines: list[str] = []
    lines.append(f"# Recon brief — {target.get('name') or target.get('domain') or target.get('seed_url')}")
    lines.append("")
    lines.append(f"- Seed: {target.get('seed_url')}")
    lines.append(f"- Domain: {target.get('domain')}  (subdomains: {'yes' if target.get('include_subdomains') else 'no'})")
    last_run = summary.get("last_run") or {}
    lines.append(f"- Last run: {last_run.get('finished_at') or last_run.get('started_at') or '—'}")
    lines.append(
        f"- Endpoints: {endpoints.get('total', 0)} (interesting {endpoints.get('interesting', 0)}) · "
        f"Params: {summary.get('params', 0)} · Schemas: {summary.get('schemas', 0)}"
    )
    lines.append("")
    lines.append("## Leads")
    for lead in brief.get("leads", []):
        lines.append(f"### {lead['title']}  ({lead['count']}, score {lead['score']})")
        lines.append(f"- Why: {lead['reason']}")
        if lead.get("note"):
            lines.append(f"- Next: {lead['note']}")
        for example in lead.get("examples", [])[:10]:
            lines.append(f"  - {example}")
        lines.append("")
    if brief.get("clusters"):
        lines.append("## Route families")
        for cluster in brief["clusters"]:
            lines.append(f"- {cluster['cluster']} — {cluster['count']} endpoints (max score {cluster['max_score']})")
        lines.append("")
    lines.append("## Top endpoints")
    for ep in brief.get("top_endpoints", []):
        lines.append(f"- [{ep.get('score')}] {ep.get('method')} {ep.get('url')}  ({ep.get('kind')})")
    lines.append("")
    sensitive = [p for p in brief.get("top_params", []) if p.get("sensitive")]
    if sensitive:
        lines.append("## Sensitive parameters")
        for p in sensitive:
            lines.append(f"- {p['name']} — {', '.join(p.get('locations', []))}")
        lines.append("")
    if brief.get("schemas"):
        lines.append("## API schemas")
        for s in brief["schemas"]:
            lines.append(f"- {s.get('spec_kind')} — {s.get('url')} ({s.get('paths_count', 0)} paths)")
        lines.append("")
    if brief.get("findings"):
        lines.append("## Findings")
        for f in brief["findings"][:50]:
            lines.append(f"- [{f.get('severity')}] {f.get('type')}/{f.get('pattern')}: {f.get('value')}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def save_brief(brief: dict, reports_dir: Path | None = None) -> dict:
    """Write the Markdown brief locally as a run report and a ``latest`` copy.

    Reports live under ``logs/recon/`` (gitignored). Returns the written paths.
    """
    base = reports_dir or REPORTS_DIR
    target_id = (brief.get("target") or {}).get("id") or 0
    run = ((brief.get("summary") or {}).get("last_run") or {})
    run_id = run.get("id") or "latest"
    folder = base / f"target-{target_id}"
    folder.mkdir(parents=True, exist_ok=True)
    markdown = render_brief_markdown(brief)
    run_path = folder / f"run-{run_id}.md"
    latest_path = folder / "latest.md"
    run_path.write_text(markdown, encoding="utf-8")
    latest_path.write_text(markdown, encoding="utf-8")

    def _display(path: Path) -> str:
        try:
            return str(path.relative_to(PROJECT_ROOT))
        except ValueError:
            return str(path)

    return {
        "markdown": markdown,
        "run_path": _display(run_path),
        "latest_path": _display(latest_path),
    }
