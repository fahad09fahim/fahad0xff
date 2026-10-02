"""SQLite repository for programs, evidence, changes, and notifications."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from .models import (
    DiscoveryRun,
    Evidence,
    NotificationRecord,
    Program,
    ProgramChange,
    ReconEndpoint,
    ReconFinding,
    ReconParam,
    ReconRun,
    ReconSchema,
    ReconTarget,
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS programs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_name TEXT NOT NULL DEFAULT '',
    company_domain TEXT NOT NULL DEFAULT '',
    program_name TEXT NOT NULL DEFAULT '',
    program_url TEXT NOT NULL DEFAULT '',
    canonical_url TEXT NOT NULL DEFAULT '',
    hosting_type TEXT NOT NULL DEFAULT 'UNKNOWN',
    platform TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'UNKNOWN',
    reward_type TEXT NOT NULL DEFAULT 'UNKNOWN',
    minimum_reward INTEGER,
    maximum_reward INTEGER,
    currency TEXT NOT NULL DEFAULT '',
    scope_summary TEXT NOT NULL DEFAULT '',
    submission_method TEXT NOT NULL DEFAULT '',
    security_email TEXT NOT NULL DEFAULT '',
    security_txt_url TEXT NOT NULL DEFAULT '',
    hall_of_fame_url TEXT NOT NULL DEFAULT '',
    program_launch_date TEXT NOT NULL DEFAULT '',
    program_updated_date TEXT NOT NULL DEFAULT '',
    eligibility_summary TEXT NOT NULL DEFAULT '',
    policy_summary TEXT NOT NULL DEFAULT '',
    saturation TEXT NOT NULL DEFAULT '',
    first_seen TEXT NOT NULL DEFAULT '',
    last_seen TEXT NOT NULL DEFAULT '',
    last_verified TEXT NOT NULL DEFAULT '',
    content_hash TEXT NOT NULL DEFAULT '',
    confidence TEXT NOT NULL DEFAULT 'LOW',
    needs_review INTEGER NOT NULL DEFAULT 0,
    review_reason TEXT NOT NULL DEFAULT '',
    manually_approved INTEGER NOT NULL DEFAULT 0,
    rejected INTEGER NOT NULL DEFAULT 0,
    reject_reason TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_programs_canonical ON programs(canonical_url);
CREATE INDEX IF NOT EXISTS idx_programs_domain ON programs(company_domain);
CREATE INDEX IF NOT EXISTS idx_programs_status ON programs(status);

CREATE TABLE IF NOT EXISTS evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    program_id INTEGER NOT NULL,
    field TEXT NOT NULL,
    value TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    evidence_text TEXT NOT NULL DEFAULT '',
    currency TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_evidence_program ON evidence(program_id);

CREATE TABLE IF NOT EXISTS program_changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    program_id INTEGER NOT NULL,
    field TEXT NOT NULL,
    previous_value TEXT NOT NULL DEFAULT '',
    current_value TEXT NOT NULL DEFAULT '',
    detected_at TEXT NOT NULL DEFAULT '',
    change_kind TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_changes_program ON program_changes(program_id);

CREATE TABLE IF NOT EXISTS discovery_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    program_id INTEGER NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    source_url TEXT NOT NULL DEFAULT '',
    first_seen TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_sources_program ON discovery_sources(program_id);

CREATE TABLE IF NOT EXISTS notification_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    program_id INTEGER NOT NULL DEFAULT 0,
    kind TEXT NOT NULL DEFAULT '',
    sent_at TEXT NOT NULL DEFAULT '',
    discord_message_id TEXT NOT NULL DEFAULT '',
    success INTEGER NOT NULL DEFAULT 0,
    error TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_notifications_program ON notification_history(program_id);

CREATE TABLE IF NOT EXISTS discovery_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL DEFAULT '',
    finished_at TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'RUNNING',
    stats TEXT NOT NULL DEFAULT '{}',
    error TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS recon_targets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL DEFAULT '',
    seed_url TEXT NOT NULL DEFAULT '',
    domain TEXT NOT NULL DEFAULT '',
    include_subdomains INTEGER NOT NULL DEFAULT 0,
    scope_hosts TEXT NOT NULL DEFAULT '[]',
    exclude_paths TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    requests_per_second REAL,
    max_concurrency INTEGER,
    respect_robots INTEGER,
    max_depth INTEGER,
    max_pages INTEGER,
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT '',
    last_scan_at TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    discord_webhook_url TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_recon_targets_domain ON recon_targets(domain);

CREATE TABLE IF NOT EXISTS recon_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'RUNNING',
    phase TEXT NOT NULL DEFAULT '',
    stats TEXT NOT NULL DEFAULT '{}',
    started_at TEXT NOT NULL DEFAULT '',
    finished_at TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_recon_runs_target ON recon_runs(target_id);

CREATE TABLE IF NOT EXISTS recon_endpoints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_id INTEGER NOT NULL,
    run_id INTEGER NOT NULL DEFAULT 0,
    url TEXT NOT NULL DEFAULT '',
    method TEXT NOT NULL DEFAULT 'GET',
    host TEXT NOT NULL DEFAULT '',
    path TEXT NOT NULL DEFAULT '',
    query TEXT NOT NULL DEFAULT '',
    signature TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'other',
    status_code INTEGER NOT NULL DEFAULT 0,
    content_type TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    size INTEGER NOT NULL DEFAULT 0,
    depth INTEGER NOT NULL DEFAULT 0,
    has_params INTEGER NOT NULL DEFAULT 0,
    param_names TEXT NOT NULL DEFAULT '[]',
    score INTEGER NOT NULL DEFAULT 0,
    reasons TEXT NOT NULL DEFAULT '[]',
    in_scope INTEGER NOT NULL DEFAULT 1,
    first_seen TEXT NOT NULL DEFAULT '',
    last_seen TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_recon_endpoints_target ON recon_endpoints(target_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_recon_endpoints_sig ON recon_endpoints(target_id, signature);

CREATE TABLE IF NOT EXISTS recon_params (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_id INTEGER NOT NULL,
    endpoint_id INTEGER NOT NULL DEFAULT 0,
    name TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT 'query',
    source TEXT NOT NULL DEFAULT '',
    confidence TEXT NOT NULL DEFAULT 'LOW',
    sample_value TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_recon_params_target ON recon_params(target_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_recon_params_unique ON recon_params(target_id, name, location);

CREATE TABLE IF NOT EXISTS recon_findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_id INTEGER NOT NULL,
    run_id INTEGER NOT NULL DEFAULT 0,
    type TEXT NOT NULL DEFAULT '',
    severity TEXT NOT NULL DEFAULT 'info',
    pattern TEXT NOT NULL DEFAULT '',
    value TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_recon_findings_target ON recon_findings(target_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_recon_findings_unique ON recon_findings(target_id, type, pattern, value);

CREATE TABLE IF NOT EXISTS recon_schemas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_id INTEGER NOT NULL,
    url TEXT NOT NULL DEFAULT '',
    spec_kind TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    paths_count INTEGER NOT NULL DEFAULT 0,
    fetched_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_recon_schemas_target ON recon_schemas(target_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_recon_schemas_unique ON recon_schemas(target_id, url);
"""


class Database:
    def __init__(self, path: str | Path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            self._migrate(conn)

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        """Add columns introduced after the initial release, for existing DBs."""
        existing = {r[1] for r in conn.execute("PRAGMA table_info(programs)")}
        additions = {
            "program_launch_date": "TEXT NOT NULL DEFAULT ''",
            "program_updated_date": "TEXT NOT NULL DEFAULT ''",
            "eligibility_summary": "TEXT NOT NULL DEFAULT ''",
            "policy_summary": "TEXT NOT NULL DEFAULT ''",
            "saturation": "TEXT NOT NULL DEFAULT ''",
        }
        for column, ddl in additions.items():
            if column not in existing:
                conn.execute(f"ALTER TABLE programs ADD COLUMN {column} {ddl}")
        recon_existing = {r[1] for r in conn.execute("PRAGMA table_info(recon_targets)")}
        if recon_existing and "discord_webhook_url" not in recon_existing:
            conn.execute("ALTER TABLE recon_targets ADD COLUMN discord_webhook_url TEXT NOT NULL DEFAULT ''")
        conn.commit()

    # ------------------------------------------------------------------ programs
    @staticmethod
    def _row_to_program(row: sqlite3.Row) -> Program:
        return Program(
            id=row["id"],
            company_name=row["company_name"],
            company_domain=row["company_domain"],
            program_name=row["program_name"],
            program_url=row["program_url"],
            canonical_url=row["canonical_url"],
            hosting_type=row["hosting_type"],
            platform=row["platform"],
            status=row["status"],
            reward_type=row["reward_type"],
            minimum_reward=row["minimum_reward"],
            maximum_reward=row["maximum_reward"],
            currency=row["currency"],
            scope_summary=row["scope_summary"],
            submission_method=row["submission_method"],
            security_email=row["security_email"],
            security_txt_url=row["security_txt_url"],
            hall_of_fame_url=row["hall_of_fame_url"],
            program_launch_date=row["program_launch_date"],
            program_updated_date=row["program_updated_date"],
            eligibility_summary=row["eligibility_summary"],
            policy_summary=row["policy_summary"],
            saturation=row["saturation"],
            first_seen=row["first_seen"],
            last_seen=row["last_seen"],
            last_verified=row["last_verified"],
            content_hash=row["content_hash"],
            confidence=row["confidence"],
            needs_review=bool(row["needs_review"]),
            review_reason=row["review_reason"],
            manually_approved=bool(row["manually_approved"]),
            rejected=bool(row["rejected"]),
            reject_reason=row["reject_reason"],
        )

    def get_program(self, program_id: int) -> Program | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM programs WHERE id = ?", (program_id,)).fetchone()
        if row is None:
            return None
        program = self._row_to_program(row)
        program.evidence = self.get_evidence(program_id)
        return program

    def find_by_canonical(self, canonical_url: str) -> Program | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM programs WHERE canonical_url = ?", (canonical_url,)
            ).fetchone()
        return self._row_to_program(row) if row else None

    def find_by_url(self, url: str) -> Program | None:
        """Find a program by canonical URL or exact company domain."""
        from ..utils.urls import canonical_url, extract_domain

        canon = canonical_url(url)
        program = self.find_by_canonical(canon)
        if program:
            return program
        domain = extract_domain(url)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM programs WHERE company_domain = ? ORDER BY id LIMIT 1",
                (domain,),
            ).fetchone()
        return self._row_to_program(row) if row else None

    def find_by_company_domain(self, domain: str) -> Program | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM programs WHERE company_domain = ? ORDER BY id LIMIT 1",
                (domain,),
            ).fetchone()
        return self._row_to_program(row) if row else None

    def upsert_program(self, program: Program) -> int:
        """Insert a new program or update an existing one by canonical URL.
        Returns the program id."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM programs WHERE canonical_url = ?", (program.canonical_url,)
            ).fetchone()
            if row:
                program_id = row["id"]
                conn.execute(
                    """UPDATE programs SET
                        company_name=?, company_domain=?, program_name=?, program_url=?,
                        hosting_type=?, platform=?, status=?, reward_type=?,
                        minimum_reward=?, maximum_reward=?, currency=?, scope_summary=?,
                        submission_method=?, security_email=?, security_txt_url=?,
                        hall_of_fame_url=?, program_launch_date=?, program_updated_date=?,
                        eligibility_summary=?, policy_summary=?, saturation=?,
                        last_seen=?, last_verified=?, content_hash=?,
                        confidence=?, needs_review=?, review_reason=?,
                        manually_approved=?, rejected=?, reject_reason=?
                    WHERE id=?""",
                    (
                        program.company_name, program.company_domain, program.program_name,
                        program.program_url, program.hosting_type, program.platform,
                        program.status, program.reward_type, program.minimum_reward,
                        program.maximum_reward, program.currency, program.scope_summary,
                        program.submission_method, program.security_email,
                        program.security_txt_url, program.hall_of_fame_url,
                        program.program_launch_date, program.program_updated_date,
                        program.eligibility_summary, program.policy_summary, program.saturation,
                        program.last_seen, program.last_verified, program.content_hash,
                        program.confidence, int(program.needs_review), program.review_reason,
                        int(program.manually_approved), int(program.rejected),
                        program.reject_reason, program_id,
                    ),
                )
            else:
                cur = conn.execute(
                    """INSERT INTO programs (
                        company_name, company_domain, program_name, program_url, canonical_url,
                        hosting_type, platform, status, reward_type, minimum_reward,
                        maximum_reward, currency, scope_summary, submission_method,
                        security_email, security_txt_url, hall_of_fame_url,
                        program_launch_date, program_updated_date, eligibility_summary,
                        policy_summary, saturation, first_seen,
                        last_seen, last_verified, content_hash, confidence, needs_review,
                        review_reason, manually_approved, rejected, reject_reason
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        program.company_name, program.company_domain, program.program_name,
                        program.program_url, program.canonical_url, program.hosting_type,
                        program.platform, program.status, program.reward_type,
                        program.minimum_reward, program.maximum_reward, program.currency,
                        program.scope_summary, program.submission_method,
                        program.security_email, program.security_txt_url,
                        program.hall_of_fame_url, program.program_launch_date,
                        program.program_updated_date, program.eligibility_summary,
                        program.policy_summary, program.saturation, program.first_seen,
                        program.last_seen, program.last_verified, program.content_hash,
                        program.confidence, int(program.needs_review), program.review_reason,
                        int(program.manually_approved), int(program.rejected),
                        program.reject_reason,
                    ),
                )
                program_id = cur.lastrowid
            conn.commit()
        return program_id

    def list_programs(
        self,
        reward_type: str | None = None,
        hosting_type: str | None = None,
        platform: str | None = None,
        status: str | None = None,
        confidence: str | None = None,
        needs_review: bool | None = None,
        rejected: bool | None = None,
        search: str | None = None,
        limit: int = 1000,
        offset: int = 0,
    ) -> list[Program]:
        where = ["1=1"]
        params: list[Any] = []
        if reward_type:
            where.append("reward_type = ?")
            params.append(reward_type)
        if hosting_type:
            where.append("hosting_type = ?")
            params.append(hosting_type)
        if platform:
            where.append("platform = ?")
            params.append(platform)
        if status:
            where.append("status = ?")
            params.append(status)
        if confidence:
            where.append("confidence = ?")
            params.append(confidence)
        if needs_review is not None:
            where.append("needs_review = ?")
            params.append(int(needs_review))
        if rejected is not None:
            where.append("rejected = ?")
            params.append(int(rejected))
        if search:
            where.append(
                "(company_name LIKE ? OR program_name LIKE ? OR company_domain LIKE ? OR program_url LIKE ?)"
            )
            like = f"%{search}%"
            params.extend([like, like, like, like])
        query = f"SELECT * FROM programs WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._row_to_program(r) for r in rows]

    def count_programs(self) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM programs").fetchone()[0]

    def set_manual_review(
        self, program_id: int, decision: str, reason: str = ""
    ) -> None:
        """decision: approve | reject | requeue"""
        now = _now()
        with self._connect() as conn:
            if decision == "approve":
                conn.execute(
                    "UPDATE programs SET manually_approved=1, needs_review=0, rejected=0, review_reason=?, last_verified=? WHERE id=?",
                    (reason, now, program_id),
                )
            elif decision == "reject":
                conn.execute(
                    "UPDATE programs SET rejected=1, needs_review=0, manually_approved=0, reject_reason=?, last_verified=? WHERE id=?",
                    (reason, now, program_id),
                )
            elif decision == "requeue":
                conn.execute(
                    "UPDATE programs SET needs_review=1, last_verified=? WHERE id=?",
                    (now, program_id),
                )
            conn.commit()

    def update_program_status(self, program_id: int, status: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE programs SET status=?, last_verified=? WHERE id=?",
                (status, _now(), program_id),
            )
            conn.commit()

    # ------------------------------------------------------------------ evidence
    def add_evidence(self, program_id: int, evidence: Evidence) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO evidence (program_id, field, value, source, evidence_text, currency) VALUES (?,?,?,?,?,?)",
                (
                    program_id,
                    evidence.field,
                    _serialize(evidence.value),
                    evidence.source,
                    evidence.evidence_text,
                    evidence.currency,
                ),
            )
            conn.commit()

    def clear_evidence(self, program_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM evidence WHERE program_id = ?", (program_id,))
            conn.commit()

    def get_evidence(self, program_id: int) -> list[Evidence]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM evidence WHERE program_id = ? ORDER BY id", (program_id,)
            ).fetchall()
        return [
            Evidence(
                field=r["field"],
                value=r["value"],
                source=r["source"],
                evidence_text=r["evidence_text"],
                currency=r["currency"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------ sources
    def add_source(self, program_id: int, source: str, source_url: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO discovery_sources (program_id, source, source_url, first_seen) VALUES (?,?,?,?)",
                (program_id, source, source_url, _now()),
            )
            conn.commit()

    def get_sources(self, program_id: int) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT source, source_url, first_seen FROM discovery_sources WHERE program_id = ? ORDER BY id",
                (program_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------ changes
    def record_change(self, change: ProgramChange) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO program_changes (program_id, field, previous_value, current_value, detected_at, change_kind) VALUES (?,?,?,?,?,?)",
                (
                    change.program_id,
                    change.field,
                    change.previous_value,
                    change.current_value,
                    change.detected_at,
                    change.change_kind,
                ),
            )
            conn.commit()
            return cur.lastrowid

    def list_changes(self, limit: int = 100, program_id: int | None = None) -> list[ProgramChange]:
        where = ""
        params: list[Any] = []
        if program_id is not None:
            where = "WHERE program_id = ?"
            params.append(program_id)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM program_changes {where} ORDER BY id DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
        return [
            ProgramChange(
                id=r["id"],
                program_id=r["program_id"],
                field=r["field"],
                previous_value=r["previous_value"],
                current_value=r["current_value"],
                detected_at=r["detected_at"],
                change_kind=r["change_kind"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------ notifications
    def record_notification(self, record: NotificationRecord) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO notification_history (program_id, kind, sent_at, discord_message_id, success, error) VALUES (?,?,?,?,?,?)",
                (
                    record.program_id,
                    record.kind,
                    record.sent_at,
                    record.discord_message_id,
                    int(record.success),
                    record.error,
                ),
            )
            conn.commit()
            return cur.lastrowid

    def has_recent_notification(self, program_id: int, kind: str) -> bool:
        """True if a successful notification of this kind was already sent."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM notification_history WHERE program_id=? AND kind=? AND success=1",
                (program_id, kind),
            ).fetchone()
        return bool(row and row[0] > 0)

    def list_notifications(self, limit: int = 100) -> list[NotificationRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM notification_history ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [
            NotificationRecord(
                id=r["id"],
                program_id=r["program_id"],
                kind=r["kind"],
                sent_at=r["sent_at"],
                discord_message_id=r["discord_message_id"],
                success=bool(r["success"]),
                error=r["error"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------ runs
    def start_run(self) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO discovery_runs (started_at, status) VALUES (?, 'RUNNING')",
                (_now(),),
            )
            conn.commit()
            return cur.lastrowid

    def finish_run(self, run_id: int, status: str, stats: dict[str, Any], error: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE discovery_runs SET finished_at=?, status=?, stats=?, error=? WHERE id=?",
                (_now(), status, json.dumps(stats), error, run_id),
            )
            conn.commit()

    def get_run(self, run_id: int) -> DiscoveryRun | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM discovery_runs WHERE id=?", (run_id,)).fetchone()
        return self._run_from_row(row) if row else None

    def list_runs(self, limit: int = 20) -> list[DiscoveryRun]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM discovery_runs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._run_from_row(r) for r in rows]

    def latest_run(self) -> DiscoveryRun | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM discovery_runs ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return self._run_from_row(row) if row else None

    def latest_completed_run(self) -> DiscoveryRun | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM discovery_runs WHERE status='COMPLETE' ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return self._run_from_row(row) if row else None

    @staticmethod
    def _run_from_row(row: sqlite3.Row) -> DiscoveryRun:
        try:
            stats = json.loads(row["stats"]) if row["stats"] else {}
        except json.JSONDecodeError:
            stats = {}
        return DiscoveryRun(
            id=row["id"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            status=row["status"],
            stats=stats,
            error=row["error"],
        )

    # ------------------------------------------------------------------ stats
    def stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM programs").fetchone()[0]
            verified = conn.execute(
                "SELECT COUNT(*) FROM programs WHERE confidence='HIGH' AND rejected=0"
            ).fetchone()[0]
            paid = conn.execute(
                "SELECT COUNT(*) FROM programs WHERE reward_type='PAID' AND rejected=0"
            ).fetchone()[0]
            self_hosted_paid = conn.execute(
                "SELECT COUNT(*) FROM programs WHERE reward_type='PAID' AND hosting_type='SELF_HOSTED' AND rejected=0"
            ).fetchone()[0]
            needs_review = conn.execute(
                "SELECT COUNT(*) FROM programs WHERE needs_review=1 AND rejected=0"
            ).fetchone()[0]
            rejected = conn.execute(
                "SELECT COUNT(*) FROM programs WHERE rejected=1"
            ).fetchone()[0]
        return {
            "total": total,
            "verified": verified,
            "paid": paid,
            "self_hosted_paid": self_hosted_paid,
            "needs_review": needs_review,
            "rejected": rejected,
        }

    # ------------------------------------------------------------------ recon
    @staticmethod
    def _json_list(value: Any) -> str:
        if isinstance(value, list):
            return json.dumps(value)
        if isinstance(value, str) and value:
            return value
        return "[]"

    @staticmethod
    def _load_list(value: Any) -> list:
        if not value:
            return []
        if isinstance(value, list):
            return value
        try:
            data = json.loads(value)
            return data if isinstance(data, list) else []
        except (json.JSONDecodeError, TypeError):
            return []

    @staticmethod
    def _row_to_recon_target(row: sqlite3.Row) -> ReconTarget:
        return ReconTarget(
            id=row["id"], name=row["name"], seed_url=row["seed_url"], domain=row["domain"],
            include_subdomains=bool(row["include_subdomains"]),
            scope_hosts=Database._load_list(row["scope_hosts"]),
            exclude_paths=Database._load_list(row["exclude_paths"]),
            status=row["status"],
            requests_per_second=row["requests_per_second"],
            max_concurrency=row["max_concurrency"],
            respect_robots=None if row["respect_robots"] is None else bool(row["respect_robots"]),
            max_depth=row["max_depth"], max_pages=row["max_pages"],
            created_at=row["created_at"], updated_at=row["updated_at"],
            last_scan_at=row["last_scan_at"], notes=row["notes"],
            discord_webhook_url=row["discord_webhook_url"],
        )

    def create_recon_target(self, target: ReconTarget) -> int:
        now = _now()
        with self._connect() as conn:
            cur = conn.execute(
                """INSERT INTO recon_targets (
                    name, seed_url, domain, include_subdomains, scope_hosts, exclude_paths,
                    status, requests_per_second, max_concurrency, respect_robots, max_depth,
                    max_pages, created_at, updated_at, last_scan_at, notes, discord_webhook_url
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    target.name, target.seed_url, target.domain,
                    int(target.include_subdomains), self._json_list(target.scope_hosts),
                    self._json_list(target.exclude_paths), target.status or "ACTIVE",
                    target.requests_per_second, target.max_concurrency,
                    None if target.respect_robots is None else int(target.respect_robots),
                    target.max_depth, target.max_pages,
                    target.created_at or now, target.updated_at or now,
                    target.last_scan_at, target.notes, target.discord_webhook_url or "",
                ),
            )
            conn.commit()
            return cur.lastrowid

    def update_recon_target(self, target: ReconTarget) -> None:
        with self._connect() as conn:
            conn.execute(
                """UPDATE recon_targets SET
                    name=?, seed_url=?, domain=?, include_subdomains=?, scope_hosts=?,
                    exclude_paths=?, status=?, requests_per_second=?, max_concurrency=?,
                    respect_robots=?, max_depth=?, max_pages=?, updated_at=?, notes=?, discord_webhook_url=?
                WHERE id=?""",
                (
                    target.name, target.seed_url, target.domain,
                    int(target.include_subdomains), self._json_list(target.scope_hosts),
                    self._json_list(target.exclude_paths), target.status,
                    target.requests_per_second, target.max_concurrency,
                    None if target.respect_robots is None else int(target.respect_robots),
                    target.max_depth, target.max_pages, _now(), target.notes,
                    target.discord_webhook_url or "", target.id,
                ),
            )
            conn.commit()

    def set_recon_target_webhook(self, target_id: int, webhook_url: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE recon_targets SET discord_webhook_url=?, updated_at=? WHERE id=?",
                (webhook_url or "", _now(), target_id),
            )
            conn.commit()

    def set_recon_target_limits(self, target_id: int, requests_per_second: float | None, max_concurrency: int | None) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE recon_targets SET requests_per_second=?, max_concurrency=?, updated_at=? WHERE id=?",
                (requests_per_second, max_concurrency, _now(), target_id),
            )
            conn.commit()

    def touch_recon_target_scan(self, target_id: int) -> None:
        now = _now()
        with self._connect() as conn:
            conn.execute(
                "UPDATE recon_targets SET last_scan_at=?, updated_at=? WHERE id=?",
                (now, now, target_id),
            )
            conn.commit()

    def get_recon_target(self, target_id: int) -> ReconTarget | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM recon_targets WHERE id=?", (target_id,)).fetchone()
        return self._row_to_recon_target(row) if row else None

    def list_recon_targets(self, limit: int = 200) -> list[ReconTarget]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM recon_targets ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row_to_recon_target(r) for r in rows]

    def count_recon_targets(self) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM recon_targets").fetchone()[0]

    def delete_recon_target(self, target_id: int) -> None:
        with self._connect() as conn:
            for table in ("recon_endpoints", "recon_params", "recon_findings", "recon_schemas", "recon_runs"):
                conn.execute(f"DELETE FROM {table} WHERE target_id=?", (target_id,))
            conn.execute("DELETE FROM recon_targets WHERE id=?", (target_id,))
            conn.commit()

    # ------------------------------------------------------------------ recon runs
    @staticmethod
    def _row_to_recon_run(row: sqlite3.Row) -> ReconRun:
        try:
            stats = json.loads(row["stats"]) if row["stats"] else {}
        except json.JSONDecodeError:
            stats = {}
        return ReconRun(
            id=row["id"], target_id=row["target_id"], status=row["status"],
            phase=row["phase"], stats=stats, started_at=row["started_at"],
            finished_at=row["finished_at"], error=row["error"],
        )

    def start_recon_run(self, target_id: int) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO recon_runs (target_id, status, started_at) VALUES (?, 'RUNNING', ?)",
                (target_id, _now()),
            )
            conn.commit()
            return cur.lastrowid

    def set_recon_run_phase(self, run_id: int, phase: str) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE recon_runs SET phase=? WHERE id=?", (phase, run_id))
            conn.commit()

    def finish_recon_run(self, run_id: int, status: str, stats: dict[str, Any] | None = None, error: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE recon_runs SET finished_at=?, status=?, stats=?, error=? WHERE id=?",
                (_now(), status, json.dumps(stats or {}), error, run_id),
            )
            conn.commit()

    def get_recon_run(self, run_id: int) -> ReconRun | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM recon_runs WHERE id=?", (run_id,)).fetchone()
        return self._row_to_recon_run(row) if row else None

    def list_recon_runs(self, target_id: int | None = None, limit: int = 50) -> list[ReconRun]:
        if target_id is not None:
            query, params = "SELECT * FROM recon_runs WHERE target_id=? ORDER BY id DESC LIMIT ?", (target_id, limit)
        else:
            query, params = "SELECT * FROM recon_runs ORDER BY id DESC LIMIT ?", (limit,)
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._row_to_recon_run(r) for r in rows]

    def latest_recon_run(self, target_id: int) -> ReconRun | None:
        runs = self.list_recon_runs(target_id=target_id, limit=1)
        return runs[0] if runs else None

    # ------------------------------------------------------------------ recon endpoints
    def upsert_recon_endpoints(self, endpoints: list[ReconEndpoint]) -> int:
        """Insert new endpoints and refresh existing ones (unique by target+signature).
        Returns the number of newly inserted rows."""
        endpoints = [e for e in endpoints if e.signature]
        if not endpoints:
            return 0
        target_id = endpoints[0].target_id
        with self._connect() as conn:
            before = conn.execute(
                "SELECT COUNT(*) FROM recon_endpoints WHERE target_id=?", (target_id,)
            ).fetchone()[0]
            conn.executemany(
                """INSERT INTO recon_endpoints (
                    target_id, run_id, url, method, host, path, query, signature, source,
                    kind, status_code, content_type, title, size, depth, has_params,
                    param_names, score, reasons, in_scope, first_seen, last_seen
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(target_id, signature) DO UPDATE SET
                    run_id=excluded.run_id,
                    url=excluded.url,
                    source=excluded.source,
                    kind=excluded.kind,
                    status_code=CASE WHEN excluded.status_code>0 THEN excluded.status_code ELSE recon_endpoints.status_code END,
                    content_type=CASE WHEN excluded.content_type!='' THEN excluded.content_type ELSE recon_endpoints.content_type END,
                    title=CASE WHEN excluded.title!='' THEN excluded.title ELSE recon_endpoints.title END,
                    size=CASE WHEN excluded.size>0 THEN excluded.size ELSE recon_endpoints.size END,
                    depth=MIN(recon_endpoints.depth, excluded.depth),
                    has_params=MAX(recon_endpoints.has_params, excluded.has_params),
                    param_names=excluded.param_names,
                    score=MAX(recon_endpoints.score, excluded.score),
                    reasons=excluded.reasons,
                    in_scope=excluded.in_scope,
                    last_seen=excluded.last_seen""",
                [
                    (
                        e.target_id, e.run_id, e.url, e.method, e.host, e.path, e.query,
                        e.signature, e.source, e.kind, e.status_code, e.content_type,
                        e.title, e.size, e.depth, int(e.has_params),
                        self._json_list(e.param_names), e.score, self._json_list(e.reasons),
                        int(e.in_scope), e.first_seen or _now(), e.last_seen or _now(),
                    )
                    for e in endpoints
                ],
            )
            conn.commit()
            after = conn.execute(
                "SELECT COUNT(*) FROM recon_endpoints WHERE target_id=?", (target_id,)
            ).fetchone()[0]
        return after - before

    @staticmethod
    def _recon_endpoint_where(
        target_id: int,
        kind: str | None,
        source: str | None,
        scope: str | None,
        min_score: int,
        has_params: bool | None,
        search: str | None,
    ) -> tuple[list[str], list[Any]]:
        where = ["target_id = ?"]
        params: list[Any] = [target_id]
        if kind:
            where.append("kind = ?")
            params.append(kind)
        if source:
            where.append("source = ?")
            params.append(source)
        if scope == "external":
            where.append("in_scope = 0")
        elif scope == "internal":
            where.append("in_scope = 1")
        if min_score:
            where.append("score >= ?")
            params.append(min_score)
        if has_params is not None:
            where.append("has_params = ?")
            params.append(int(has_params))
        if search:
            where.append("(url LIKE ? OR path LIKE ? OR reasons LIKE ?)")
            like = f"%{search}%"
            params.extend([like, like, like])
        return where, params

    def list_recon_endpoints(
        self,
        target_id: int,
        kind: str | None = None,
        source: str | None = None,
        scope: str | None = None,
        min_score: int = 0,
        has_params: bool | None = None,
        search: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[ReconEndpoint]:
        where, params = self._recon_endpoint_where(target_id, kind, source, scope, min_score, has_params, search)
        params.extend([limit, offset])
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM recon_endpoints WHERE {' AND '.join(where)} "
                "ORDER BY score DESC, id ASC LIMIT ? OFFSET ?",
                params,
            ).fetchall()
        return [self._row_to_recon_endpoint(r) for r in rows]

    def count_recon_endpoints(
        self,
        target_id: int,
        kind: str | None = None,
        source: str | None = None,
        scope: str | None = None,
        min_score: int = 0,
        has_params: bool | None = None,
        search: str | None = None,
    ) -> int:
        where, params = self._recon_endpoint_where(target_id, kind, source, scope, min_score, has_params, search)
        with self._connect() as conn:
            return conn.execute(
                f"SELECT COUNT(*) FROM recon_endpoints WHERE {' AND '.join(where)}", params
            ).fetchone()[0]

    @staticmethod
    def _row_to_recon_endpoint(row: sqlite3.Row) -> ReconEndpoint:
        return ReconEndpoint(
            id=row["id"], target_id=row["target_id"], run_id=row["run_id"], url=row["url"],
            method=row["method"], host=row["host"], path=row["path"], query=row["query"],
            signature=row["signature"], source=row["source"], kind=row["kind"],
            status_code=row["status_code"], content_type=row["content_type"], title=row["title"],
            size=row["size"], depth=row["depth"], has_params=bool(row["has_params"]),
            param_names=Database._load_list(row["param_names"]), score=row["score"],
            reasons=Database._load_list(row["reasons"]), in_scope=bool(row["in_scope"]),
            first_seen=row["first_seen"], last_seen=row["last_seen"],
        )

    def recon_endpoint_summary(self, target_id: int) -> dict[str, Any]:
        with self._connect() as conn:
            kinds = {
                r["kind"]: r["n"]
                for r in conn.execute(
                    "SELECT kind, COUNT(*) AS n FROM recon_endpoints WHERE target_id=? GROUP BY kind",
                    (target_id,),
                ).fetchall()
            }
            sources = {
                r["source"]: r["n"]
                for r in conn.execute(
                    "SELECT source, COUNT(*) AS n FROM recon_endpoints WHERE target_id=? GROUP BY source",
                    (target_id,),
                ).fetchall()
            }
            total = conn.execute(
                "SELECT COUNT(*) FROM recon_endpoints WHERE target_id=?", (target_id,)
            ).fetchone()[0]
            interesting = conn.execute(
                "SELECT COUNT(*) FROM recon_endpoints WHERE target_id=? AND score>=8", (target_id,)
            ).fetchone()[0]
            params = conn.execute(
                "SELECT COUNT(DISTINCT name) FROM recon_params WHERE target_id=?", (target_id,)
            ).fetchone()[0]
        return {"total": total, "interesting": interesting, "params": params, "by_kind": kinds, "by_source": sources}

    def recon_target_summaries(self) -> list[dict[str, Any]]:
        """Per-target result counts for the recon overview."""
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT t.id, t.name, t.domain, t.seed_url, t.last_scan_at,
                    (SELECT COUNT(*) FROM recon_endpoints e WHERE e.target_id=t.id) AS endpoints,
                    (SELECT COUNT(*) FROM recon_findings f WHERE f.target_id=t.id) AS findings,
                    (SELECT COUNT(*) FROM recon_params p WHERE p.target_id=t.id) AS params
                FROM recon_targets t ORDER BY t.id DESC"""
            ).fetchall()
        return [dict(r) for r in rows]

    def recent_recon_findings(self, limit: int = 15) -> list[dict[str, Any]]:
        """Recent findings across all targets, most severe first."""
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT f.*, t.name AS target_name, t.domain AS target_domain
                FROM recon_findings f LEFT JOIN recon_targets t ON t.id = f.target_id
                ORDER BY CASE f.severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 WHEN 'low' THEN 2 ELSE 3 END,
                         f.id DESC
                LIMIT ?""",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------ recon params
    def upsert_recon_params(self, params: list[ReconParam]) -> int:
        params = [p for p in params if p.name]
        if not params:
            return 0
        target_id = params[0].target_id
        with self._connect() as conn:
            before = conn.execute(
                "SELECT COUNT(*) FROM recon_params WHERE target_id=?", (target_id,)
            ).fetchone()[0]
            conn.executemany(
                """INSERT INTO recon_params (target_id, endpoint_id, name, location, source, confidence, sample_value)
                VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(target_id, name, location) DO UPDATE SET
                    source=excluded.source,
                    confidence=excluded.confidence,
                    sample_value=CASE WHEN excluded.sample_value!='' THEN excluded.sample_value ELSE recon_params.sample_value END""",
                [
                    (p.target_id, p.endpoint_id, p.name, p.location, p.source, p.confidence, p.sample_value)
                    for p in params
                ],
            )
            conn.commit()
            after = conn.execute(
                "SELECT COUNT(*) FROM recon_params WHERE target_id=?", (target_id,)
            ).fetchone()[0]
        return after - before

    def list_recon_params(
        self,
        target_id: int,
        location: str | None = None,
        search: str | None = None,
        limit: int = 500,
        offset: int = 0,
    ) -> list[ReconParam]:
        where = ["target_id = ?"]
        params: list[Any] = [target_id]
        if location:
            where.append("location = ?")
            params.append(location)
        if search:
            where.append("name LIKE ?")
            params.append(f"%{search}%")
        params.extend([limit, offset])
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM recon_params WHERE {' AND '.join(where)} ORDER BY name ASC LIMIT ? OFFSET ?",
                params,
            ).fetchall()
        return [
            ReconParam(
                id=r["id"], target_id=r["target_id"], endpoint_id=r["endpoint_id"],
                name=r["name"], location=r["location"], source=r["source"],
                confidence=r["confidence"], sample_value=r["sample_value"],
            )
            for r in rows
        ]

    def count_recon_params(self, target_id: int) -> int:
        with self._connect() as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM recon_params WHERE target_id=?", (target_id,)
            ).fetchone()[0]

    # ------------------------------------------------------------------ recon findings
    def add_recon_findings(self, findings: list[ReconFinding]) -> int:
        findings = [f for f in findings if f.type and f.value]
        if not findings:
            return 0
        target_id = findings[0].target_id
        with self._connect() as conn:
            before = conn.execute(
                "SELECT COUNT(*) FROM recon_findings WHERE target_id=?", (target_id,)
            ).fetchone()[0]
            conn.executemany(
                """INSERT OR IGNORE INTO recon_findings (
                    target_id, run_id, type, severity, pattern, value, url, source, note, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                [
                    (
                        f.target_id, f.run_id, f.type, f.severity, f.pattern, f.value,
                        f.url, f.source, f.note, f.created_at or _now(),
                    )
                    for f in findings
                ],
            )
            conn.commit()
            after = conn.execute(
                "SELECT COUNT(*) FROM recon_findings WHERE target_id=?", (target_id,)
            ).fetchone()[0]
        return after - before

    def list_recon_findings(
        self,
        target_id: int,
        type: str | None = None,
        severity: str | None = None,
        search: str | None = None,
        limit: int = 500,
        offset: int = 0,
    ) -> list[ReconFinding]:
        where = ["target_id = ?"]
        params: list[Any] = [target_id]
        if type:
            where.append("type = ?")
            params.append(type)
        if severity:
            where.append("severity = ?")
            params.append(severity)
        if search:
            where.append("(value LIKE ? OR url LIKE ? OR pattern LIKE ?)")
            like = f"%{search}%"
            params.extend([like, like, like])
        params.extend([limit, offset])
        with self._connect() as conn:
            rows = conn.execute(
                f"""SELECT * FROM recon_findings WHERE {' AND '.join(where)}
                ORDER BY CASE severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 WHEN 'low' THEN 2 ELSE 3 END, id DESC
                LIMIT ? OFFSET ?""",
                params,
            ).fetchall()
        return [
            ReconFinding(
                id=r["id"], target_id=r["target_id"], run_id=r["run_id"], type=r["type"],
                severity=r["severity"], pattern=r["pattern"], value=r["value"], url=r["url"],
                source=r["source"], note=r["note"], created_at=r["created_at"],
            )
            for r in rows
        ]

    def count_recon_findings(self, target_id: int) -> int:
        with self._connect() as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM recon_findings WHERE target_id=?", (target_id,)
            ).fetchone()[0]

    def recon_finding_summary(self, target_id: int) -> dict[str, Any]:
        with self._connect() as conn:
            by_type = {
                r["type"]: r["n"]
                for r in conn.execute(
                    "SELECT type, COUNT(*) AS n FROM recon_findings WHERE target_id=? GROUP BY type",
                    (target_id,),
                ).fetchall()
            }
            by_severity = {
                r["severity"]: r["n"]
                for r in conn.execute(
                    "SELECT severity, COUNT(*) AS n FROM recon_findings WHERE target_id=? GROUP BY severity",
                    (target_id,),
                ).fetchall()
            }
        return {"by_type": by_type, "by_severity": by_severity}

    # ------------------------------------------------------------------ recon schemas
    def upsert_recon_schema(self, schema: ReconSchema) -> None:
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO recon_schemas (target_id, url, spec_kind, title, paths_count, fetched_at)
                VALUES (?,?,?,?,?,?)
                ON CONFLICT(target_id, url) DO UPDATE SET
                    spec_kind=excluded.spec_kind, title=excluded.title,
                    paths_count=excluded.paths_count, fetched_at=excluded.fetched_at""",
                (
                    schema.target_id, schema.url, schema.spec_kind, schema.title,
                    schema.paths_count, schema.fetched_at or _now(),
                ),
            )
            conn.commit()

    def list_recon_schemas(self, target_id: int, limit: int = 200) -> list[ReconSchema]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM recon_schemas WHERE target_id=? ORDER BY id DESC LIMIT ?",
                (target_id, limit),
            ).fetchall()
        return [
            ReconSchema(
                id=r["id"], target_id=r["target_id"], url=r["url"], spec_kind=r["spec_kind"],
                title=r["title"], paths_count=r["paths_count"], fetched_at=r["fetched_at"],
            )
            for r in rows
        ]


def _now() -> str:
    from ..utils.timeutil import now_iso

    return now_iso()


def _serialize(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value)
    return str(value)
