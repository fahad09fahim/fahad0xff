"""Data models shared across the application."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

RECENT_LAUNCH_DAYS = 180

# Hosting classification
HOSTING_SELF_HOSTED = "SELF_HOSTED"
HOSTING_THIRD_PARTY = "THIRD_PARTY"
HOSTING_UNKNOWN = "UNKNOWN"

# Reward classification
REWARD_PAID = "PAID"
REWARD_VDP = "VDP"
REWARD_HALL_OF_FAME = "HALL_OF_FAME"
REWARD_SWAG = "SWAG"
REWARD_NONE = "NONE"
REWARD_UNKNOWN = "UNKNOWN"

# Program status
STATUS_ACTIVE = "ACTIVE"
STATUS_CLOSED = "CLOSED"
STATUS_PAUSED = "PAUSED"
STATUS_UNKNOWN = "UNKNOWN"

# Confidence
CONFIDENCE_HIGH = "HIGH"
CONFIDENCE_MEDIUM = "MEDIUM"
CONFIDENCE_LOW = "LOW"
CONFIDENCE_NEEDS_REVIEW = "NEEDS_REVIEW"

THIRD_PARTY_PLATFORMS = {
    "hackerone": "HackerOne",
    "bugcrowd": "Bugcrowd",
    "intigriti": "Intigriti",
    "yeswehack": "YesWeHack",
    "immunefi": "Immunefi",
    "hackenproof": "HackenProof",
    "synack": "Synack",
    "cobalt": "Cobalt",
    "openbugbounty": "Open Bug Bounty",
    "yogosha": "Yogosha",
    "zerocopter": "Zerocopter",
    "bugbounty.jp": "BugBounty.jp",
    "huntr": "huntr",
    "detectify": "Detectify",
    "firebounty": "FireBounty",
    "bugv": "BugV",
}


@dataclass
class Evidence:
    field: str
    value: Any
    source: str = ""
    evidence_text: str = ""
    currency: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "value": self.value,
            "source": self.source,
            "evidence_text": self.evidence_text,
            "currency": self.currency,
        }


@dataclass
class Program:
    id: int | None = None
    company_name: str = ""
    company_domain: str = ""
    program_name: str = ""
    program_url: str = ""
    canonical_url: str = ""
    hosting_type: str = HOSTING_UNKNOWN
    platform: str = ""
    status: str = STATUS_UNKNOWN
    reward_type: str = REWARD_UNKNOWN
    minimum_reward: int | None = None
    maximum_reward: int | None = None
    currency: str = ""
    scope_summary: str = ""
    submission_method: str = ""
    security_email: str = ""
    security_txt_url: str = ""
    hall_of_fame_url: str = ""
    program_launch_date: str = ""
    program_updated_date: str = ""
    eligibility_summary: str = ""
    policy_summary: str = ""
    saturation: str = ""
    first_seen: str = ""
    last_seen: str = ""
    last_verified: str = ""
    content_hash: str = ""
    confidence: str = CONFIDENCE_LOW
    needs_review: bool = False
    review_reason: str = ""
    manually_approved: bool = False
    rejected: bool = False
    reject_reason: str = ""
    evidence: list[Evidence] = field(default_factory=list)

    def to_dict(self, include_evidence: bool = True) -> dict[str, Any]:
        d = {
            "id": self.id,
            "company_name": self.company_name,
            "company_domain": self.company_domain,
            "program_name": self.program_name,
            "program_url": self.program_url,
            "canonical_url": self.canonical_url,
            "hosting_type": self.hosting_type,
            "platform": self.platform,
            "status": self.status,
            "reward_type": self.reward_type,
            "minimum_reward": self.minimum_reward,
            "maximum_reward": self.maximum_reward,
            "currency": self.currency,
            "scope_summary": self.scope_summary,
            "submission_method": self.submission_method,
            "security_email": self.security_email,
            "security_txt_url": self.security_txt_url,
            "hall_of_fame_url": self.hall_of_fame_url,
            "program_launch_date": self.program_launch_date,
            "program_updated_date": self.program_updated_date,
            "eligibility_summary": self.eligibility_summary,
            "policy_summary": self.policy_summary,
            "saturation": self.saturation,
            "recently_launched": self.recently_launched,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "last_verified": self.last_verified,
            "content_hash": self.content_hash,
            "confidence": self.confidence,
            "needs_review": self.needs_review,
            "review_reason": self.review_reason,
            "manually_approved": self.manually_approved,
            "rejected": self.rejected,
            "reject_reason": self.reject_reason,
        }
        if include_evidence:
            d["evidence"] = [e.to_dict() for e in self.evidence]
        return d

    @property
    def reward_range_label(self) -> str:
        if self.reward_type != REWARD_PAID:
            return "—"
        cur = self.currency or "USD"
        lo = self.minimum_reward if self.minimum_reward is not None else 0
        hi = self.maximum_reward
        if hi is None:
            return f"from ${lo:,} {cur}"
        if lo == hi:
            return f"${lo:,} {cur}"
        return f"${lo:,} – ${hi:,} {cur}"

    @property
    def recently_launched(self) -> bool:
        """True when the program's own launch date is within RECENT_LAUNCH_DAYS."""
        if not self.program_launch_date:
            return False
        try:
            launch = datetime.strptime(self.program_launch_date[:10], "%Y-%m-%d")
            launch = launch.replace(tzinfo=timezone.utc)
        except ValueError:
            return False
        return (datetime.now(timezone.utc) - launch).days <= RECENT_LAUNCH_DAYS


@dataclass
class ProgramChange:
    id: int | None = None
    program_id: int = 0
    field: str = ""
    previous_value: str = ""
    current_value: str = ""
    detected_at: str = ""
    change_kind: str = ""  # new | reward | scope | status | eligibility | reporting | policy

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "program_id": self.program_id,
            "field": self.field,
            "previous_value": self.previous_value,
            "current_value": self.current_value,
            "detected_at": self.detected_at,
            "change_kind": self.change_kind,
        }


@dataclass
class DiscoveryRun:
    id: int | None = None
    started_at: str = ""
    finished_at: str = ""
    status: str = "RUNNING"  # RUNNING | COMPLETE | ERROR | STOPPED
    stats: dict[str, Any] = field(default_factory=dict)
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "status": self.status,
            "stats": self.stats,
            "error": self.error,
        }


@dataclass
class NotificationRecord:
    id: int | None = None
    program_id: int = 0
    kind: str = ""  # new | reward | scope | status | test
    sent_at: str = ""
    discord_message_id: str = ""
    success: bool = False
    error: str = ""


# Recon run status
RECON_RUNNING = "RUNNING"
RECON_COMPLETE = "COMPLETE"
RECON_STOPPED = "STOPPED"
RECON_ERROR = "ERROR"

# Recon endpoint kinds
RECON_KIND_PAGE = "page"
RECON_KIND_API = "api"
RECON_KIND_FORM = "form"
RECON_KIND_JS = "js"
RECON_KIND_CONFIG = "config"
RECON_KIND_DOCUMENT = "document"
RECON_KIND_ASSET = "asset"
RECON_KIND_FRAME = "frame"
RECON_KIND_OTHER = "other"


@dataclass
class ReconTarget:
    id: int | None = None
    name: str = ""
    seed_url: str = ""
    domain: str = ""
    include_subdomains: bool = False
    scope_hosts: list[str] = field(default_factory=list)
    exclude_paths: list[str] = field(default_factory=list)
    status: str = "ACTIVE"
    requests_per_second: float | None = None  # None = use global default
    max_concurrency: int | None = None
    respect_robots: bool | None = None
    max_depth: int | None = None
    max_pages: int | None = None
    created_at: str = ""
    updated_at: str = ""
    last_scan_at: str = ""
    notes: str = ""
    # Per-target Discord webhook override (empty = use the global webhook).
    discord_webhook_url: str = ""

    @property
    def webhook_configured(self) -> bool:
        return bool(self.discord_webhook_url.strip())

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "seed_url": self.seed_url,
            "domain": self.domain,
            "include_subdomains": self.include_subdomains,
            "scope_hosts": self.scope_hosts,
            "exclude_paths": self.exclude_paths,
            "status": self.status,
            "requests_per_second": self.requests_per_second,
            "max_concurrency": self.max_concurrency,
            "respect_robots": self.respect_robots,
            "max_depth": self.max_depth,
            "max_pages": self.max_pages,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_scan_at": self.last_scan_at,
            "notes": self.notes,
            "webhook_configured": self.webhook_configured,
        }


@dataclass
class ReconRun:
    id: int | None = None
    target_id: int = 0
    status: str = RECON_RUNNING
    phase: str = ""
    stats: dict[str, Any] = field(default_factory=dict)
    started_at: str = ""
    finished_at: str = ""
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "target_id": self.target_id,
            "status": self.status,
            "phase": self.phase,
            "stats": self.stats,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error": self.error,
        }


@dataclass
class ReconEndpoint:
    id: int | None = None
    target_id: int = 0
    run_id: int = 0
    url: str = ""
    method: str = "GET"
    host: str = ""
    path: str = ""
    query: str = ""
    signature: str = ""
    source: str = ""
    kind: str = RECON_KIND_OTHER
    status_code: int = 0
    content_type: str = ""
    title: str = ""
    size: int = 0
    depth: int = 0
    has_params: bool = False
    param_names: list[str] = field(default_factory=list)
    score: int = 0
    reasons: list[str] = field(default_factory=list)
    in_scope: bool = True
    first_seen: str = ""
    last_seen: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "target_id": self.target_id,
            "run_id": self.run_id,
            "url": self.url,
            "method": self.method,
            "host": self.host,
            "path": self.path,
            "query": self.query,
            "signature": self.signature,
            "source": self.source,
            "kind": self.kind,
            "status_code": self.status_code,
            "content_type": self.content_type,
            "title": self.title,
            "size": self.size,
            "depth": self.depth,
            "has_params": self.has_params,
            "param_names": self.param_names,
            "score": self.score,
            "reasons": self.reasons,
            "in_scope": self.in_scope,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
        }


@dataclass
class ReconParam:
    id: int | None = None
    target_id: int = 0
    endpoint_id: int = 0
    name: str = ""
    location: str = "query"  # query | body | path
    source: str = ""
    confidence: str = "LOW"
    sample_value: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "target_id": self.target_id,
            "endpoint_id": self.endpoint_id,
            "name": self.name,
            "location": self.location,
            "source": self.source,
            "confidence": self.confidence,
            "sample_value": self.sample_value,
        }


@dataclass
class ReconFinding:
    id: int | None = None
    target_id: int = 0
    run_id: int = 0
    type: str = ""
    severity: str = "info"
    pattern: str = ""
    value: str = ""  # redacted for secrets
    url: str = ""
    source: str = ""
    note: str = ""
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "target_id": self.target_id,
            "run_id": self.run_id,
            "type": self.type,
            "severity": self.severity,
            "pattern": self.pattern,
            "value": self.value,
            "url": self.url,
            "source": self.source,
            "note": self.note,
            "created_at": self.created_at,
        }


@dataclass
class ReconSchema:
    id: int | None = None
    target_id: int = 0
    url: str = ""
    spec_kind: str = ""
    title: str = ""
    paths_count: int = 0
    fetched_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "target_id": self.target_id,
            "url": self.url,
            "spec_kind": self.spec_kind,
            "title": self.title,
            "paths_count": self.paths_count,
            "fetched_at": self.fetched_at,
        }
