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


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _serialize(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value)
    return str(value)
