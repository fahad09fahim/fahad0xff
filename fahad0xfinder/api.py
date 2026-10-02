"""FastAPI backend exposing the discovery engine over a local HTTP API."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import (
    PROJECT_ROOT,
    Settings,
    load_settings,
    redact,
    save_settings,
    save_webhooks,
)
from .database.models import (
    RECON_COMPLETE,
    RECON_ERROR,
    RECON_STOPPED,
    ReconTarget,
)
from .database.repository import Database
from .discovery.engine import DiscoveryEngine, VerifyEngine, analyze_url
from .notifications.discord import DiscordNotifier
from .recon.engine import PHASES, ReconEngine, build_params
from .recon.rate_limiter import TargetLimit, TargetRateLimiter
from .recon.report import build_brief, render_brief_markdown, save_brief
from .recon.targets import build_target, effective_settings, is_valid_seed
from .scheduler import Scheduler
from .utils.logging import setup_logging

logger = logging.getLogger("fahad0xfinder.api")

setup_logging()


# --------------------------------------------------------------------------- state
class DiscoveryManager:
    def __init__(self):
        self._lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.stop_event = threading.Event()
        self.running = False
        self.run_id: int | None = None
        self.verify_only = False
        self.state: dict[str, Any] = {"stage": "idle", "status": "Idle", "stats": {}, "error": ""}

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            return dict(self.state), self.running, self.run_id, self.verify_only

    def _set(self, **kwargs) -> None:
        with self._lock:
            self.state.update(kwargs)

    def start(self, app_state: "AppState", verify_only: bool = False, program_ids: list[int] | None = None) -> bool:
        with self._lock:
            if self.running:
                return False
            self.running = True
            self.verify_only = verify_only
            self.stop_event = threading.Event()
            self.state = {"stage": "starting", "status": "Starting", "stats": {}, "error": ""}

        def target():
            try:
                app_state.refresh()
                settings = app_state.settings
                db = app_state.db
                notifier = app_state.notifier
                run_id = db.start_run()
                self.run_id = run_id

                def progress(stage: str, data: dict) -> None:
                    with self._lock:
                        self.state["stage"] = stage
                        self.state["status"] = str(data.get("status", stage))
                        for k, v in data.items():
                            if k != "status":
                                self.state["stats"][k] = v

                if verify_only:
                    engine = VerifyEngine(settings, db, notifier, progress_cb=progress, stop_event=self.stop_event)
                    stats = engine.run(program_ids=program_ids)
                else:
                    engine = DiscoveryEngine(settings, db, notifier, progress_cb=progress, stop_event=self.stop_event)
                    stats = engine.run()

                db.finish_run(run_id, "STOPPED" if self.stop_event.is_set() else "COMPLETE", stats)
                self._set(stage="done", status="Complete", stats=stats)
            except Exception as exc:
                logger.exception("Discovery run failed")
                self._set(stage="error", status="Error", error=str(exc))
                try:
                    if self.run_id:
                        app_state.db.finish_run(self.run_id, "ERROR", self.state.get("stats", {}), str(exc))
                except Exception:
                    pass
            finally:
                with self._lock:
                    self.running = False

        self.thread = threading.Thread(target=target, daemon=True, name="fahad0xfinder-discovery")
        self.thread.start()
        return True

    def stop(self) -> None:
        self.stop_event.set()
        with self._lock:
            self.state["status"] = "Stopping"


class ReconManager:
    """Runs a single recon scan in a background thread."""

    def __init__(self):
        self._lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.stop_event = threading.Event()
        self.running = False
        self.target_id: int | None = None
        self.run_id: int | None = None
        self.limiter = TargetRateLimiter()
        self.state: dict[str, Any] = {
            "stage": "idle", "status": "Idle", "stats": {}, "error": "",
            "current_url": "", "target_id": None,
        }

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            return dict(self.state), self.running, self.target_id, self.run_id

    def _set(self, **kwargs) -> None:
        with self._lock:
            self.state.update(kwargs)

    def start(self, target: ReconTarget, phases: set[str] | None = None) -> bool:
        with self._lock:
            if self.running:
                return False
            self.running = True
            self.stop_event = threading.Event()
            self.target_id = target.id
            self.run_id = None
            self.state = {
                "stage": "starting", "status": "Starting", "stats": {}, "error": "",
                "current_url": "", "target_id": target.id,
            }
        self.limiter = TargetRateLimiter(limit_provider=_recon_limit_provider)
        params = build_params(target, get_state().settings, phases=phases)

        def run():
            db = get_state().db
            run_id: int | None = None
            try:
                run_id = db.start_recon_run(target.id or 0)
                self.run_id = run_id

                def progress(stage: str, data: dict) -> None:
                    with self._lock:
                        self.state["stage"] = stage
                        self.state["status"] = str(data.get("status", stage))
                        if data.get("url"):
                            self.state["current_url"] = data["url"]
                        stats = self.state.setdefault("stats", {})
                        for key, value in data.items():
                            if key != "status":
                                stats[key] = value

                engine = ReconEngine(
                    db, target, run_id, self.limiter, params,
                    progress_cb=progress, stop_event=self.stop_event,
                )
                stats = engine.run()
                status = RECON_STOPPED if self.stop_event.is_set() else RECON_COMPLETE
                db.finish_recon_run(run_id, status, stats)

                # Locally save the brief, then push it to the target's webhook.
                report_path = ""
                brief = None
                try:
                    brief = build_brief(db, target)
                    saved = save_brief(brief)
                    report_path = saved.get("latest_path", "")
                    stats["report_path"] = report_path
                except Exception:
                    logger.exception("Recon report save failed")

                try:
                    settings = get_state().settings
                    if brief is not None and settings.notifications_enabled and settings.notify_recon:
                        webhook = (
                            target.discord_webhook_url
                            or settings.recon_webhook_url
                            or settings.discord_webhook_url
                            or ""
                        ).strip()
                        if webhook:
                            notifier = DiscordNotifier(webhook, db=db, enabled=True)
                            ok, error = notifier.notify_recon(target, brief)
                            if ok:
                                stats["notified"] = True
                            else:
                                stats["notify_error"] = error
                except Exception:
                    logger.exception("Recon notification failed")

                self._set(
                    stage="done",
                    status="Stopped" if status == RECON_STOPPED else "Complete",
                    stats=stats,
                    report_path=report_path,
                )
            except Exception as exc:
                logger.exception("Recon scan failed")
                self._set(stage="error", status="Error", error=str(exc))
                try:
                    if run_id:
                        get_state().db.finish_recon_run(run_id, RECON_ERROR, self.state.get("stats", {}), str(exc))
                except Exception:
                    pass
            finally:
                with self._lock:
                    self.running = False

        self.thread = threading.Thread(target=run, daemon=True, name="fahad0xfinder-recon")
        self.thread.start()
        return True

    def stop(self) -> None:
        self.stop_event.set()
        self._set(status="Stopping")


def _recon_limit_provider(host: str) -> TargetLimit:  # noqa: ARG001 - single-target scan
    """Read the live per-target recon limit from the database (UI-editable)."""
    st = get_state()
    tid = st.recon.target_id
    if not tid:
        return TargetLimit()
    target = st.db.get_recon_target(tid)
    if not target:
        return TargetLimit()
    effective = effective_settings(target, st.settings)
    return TargetLimit(
        requests_per_second=float(effective["requests_per_second"]),
        max_concurrency=int(effective["max_concurrency"]),
    )


class AppState:
    def __init__(self):
        self.settings: Settings = load_settings()
        self.db = Database(self.settings.database_abs_path)
        self.notifier = self._build_notifier()
        self.manager = DiscoveryManager()
        self.recon = ReconManager()
        self.scheduler = Scheduler(self.settings, callback=self._on_schedule)
        self.scheduler.start()

    def _build_notifier(self) -> DiscordNotifier:
        return DiscordNotifier(
            self.settings.discord_webhook_url,
            db=self.db,
            enabled=self.settings.notifications_enabled,
        )

    def refresh(self) -> None:
        self.settings = load_settings()
        self.db = Database(self.settings.database_abs_path)
        self.notifier = self._build_notifier()

    def _on_schedule(self) -> None:
        if not self.manager.running:
            self.manager.start(self, verify_only=False)


_state: AppState | None = None


def get_state() -> AppState:
    global _state
    if _state is None:
        _state = AppState()
    return _state


# --------------------------------------------------------------------------- app
app = FastAPI(title="Fahad0xFinder", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:3000",
        "http://localhost:3000",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------------------------------- models
class SettingsUpdate(BaseModel):
    discord_webhook_url: str | None = None
    clear_webhook: bool = False
    recon_webhook_url: str | None = None
    clear_recon_webhook: bool = False
    which: str | None = None  # test-webhook: "programs" (default) | "recon"
    notifications_enabled: bool | None = None
    notify_new: bool | None = None
    notify_reward_change: bool | None = None
    notify_scope_change: bool | None = None
    notify_status_change: bool | None = None
    notify_eligibility_change: bool | None = None
    notify_policy_change: bool | None = None
    notify_recon: bool | None = None
    schedule_mode: str | None = None
    schedule_interval_hours: float | None = None
    recon_requests_per_second: float | None = None
    recon_max_concurrency: int | None = None
    recon_max_depth: int | None = None
    recon_max_pages: int | None = None
    recon_respect_robots: bool | None = None


class AnalyzeRequest(BaseModel):
    url: str


class ReviewRequest(BaseModel):
    decision: str  # approve | reject | requeue
    reason: str = ""


class ReconTargetCreate(BaseModel):
    seed_url: str
    name: str | None = None
    include_subdomains: bool = False
    scope_hosts: list[str] = []
    exclude_paths: list[str] = []
    requests_per_second: float | None = None
    max_concurrency: int | None = None
    max_depth: int | None = None
    max_pages: int | None = None
    respect_robots: bool | None = None
    notes: str = ""
    discord_webhook_url: str | None = None


class ReconTargetUpdate(BaseModel):
    name: str | None = None
    include_subdomains: bool | None = None
    scope_hosts: list[str] | None = None
    exclude_paths: list[str] | None = None
    respect_robots: bool | None = None
    max_depth: int | None = None
    max_pages: int | None = None
    notes: str | None = None
    discord_webhook_url: str | None = None
    clear_webhook: bool = False


class ReconWebhookUpdate(BaseModel):
    discord_webhook_url: str | None = None
    clear: bool = False


class ReconLimitsUpdate(BaseModel):
    requests_per_second: float | None = None
    max_concurrency: int | None = None
    clear: bool = False


class ReconScanRequest(BaseModel):
    phases: list[str] | None = None
    requests_per_second: float | None = None
    max_concurrency: int | None = None
    max_depth: int | None = None
    max_pages: int | None = None
    respect_robots: bool | None = None
    include_subdomains: bool | None = None
    save_limits: bool = False


def _clamp_rps(value: float) -> float:
    return max(0.1, min(float(value), 20.0))


def _clamp_concurrency(value: int) -> int:
    return max(1, min(int(value), 16))


# --------------------------------------------------------------------------- routes
@app.get("/api/health")
def health():
    st = get_state()
    return {"status": "ok", "webhook_configured": st.notifier.configured}


@app.get("/api/status")
def status():
    st = get_state()
    stats = st.db.stats()
    latest = st.db.latest_completed_run()
    state, running, run_id, verify_only = st.manager.get_state()
    recon_state, recon_running, recon_target_id, recon_run_id = st.recon.get_state()
    sched = st.scheduler.status()
    return {
        "programs": stats,
        "last_discovery": latest.started_at if latest else None,
        "discovery": {
            "running": running,
            "verify_only": verify_only,
            "stage": state.get("stage"),
            "status": state.get("status"),
            "stats": state.get("stats", {}),
            "error": state.get("error"),
        },
        "recon": {
            "running": recon_running,
            "target_id": recon_target_id,
            "run_id": recon_run_id,
            "stage": recon_state.get("stage"),
            "status": recon_state.get("status"),
            "stats": recon_state.get("stats", {}),
            "error": recon_state.get("error"),
        },
        "discord": {
            "configured": st.notifier.configured,
            "recon_configured": bool(st.settings.recon_webhook_url.strip() or st.settings.discord_webhook_url.strip()),
            "enabled": st.settings.notifications_enabled,
        },
        "scheduler": sched,
    }


@app.get("/api/programs")
def programs(
    reward_type: str | None = None,
    hosting_type: str | None = None,
    platform: str | None = None,
    status: str | None = None,
    confidence: str | None = None,
    needs_review: bool | None = None,
    rejected: bool | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
):
    st = get_state()
    rows = st.db.list_programs(
        reward_type=reward_type,
        hosting_type=hosting_type,
        platform=platform,
        status=status,
        confidence=confidence,
        needs_review=needs_review,
        rejected=rejected,
        search=search,
        limit=min(limit, 500),
        offset=offset,
    )
    return {
        "programs": [p.to_dict(include_evidence=False) for p in rows],
        "total": st.db.count_programs(),
        "limit": limit,
        "offset": offset,
    }


@app.get("/api/platforms")
def platforms():
    st = get_state()
    rows = st.db.list_programs(hosting_type="THIRD_PARTY", limit=1000)
    grouped: dict[str, list] = {}
    for p in rows:
        name = p.platform or "Other"
        grouped.setdefault(name, []).append(p.to_dict(include_evidence=False))
    platforms_list = [
        {"name": name, "count": len(progs), "programs": progs}
        for name, progs in sorted(grouped.items(), key=lambda kv: -len(kv[1]))
    ]
    return {"platforms": platforms_list, "total": len(rows)}


@app.get("/api/programs/{program_id}")
def program_detail(program_id: int):
    st = get_state()
    program = st.db.get_program(program_id)
    if not program:
        raise HTTPException(status_code=404, detail="Program not found")
    return {
        "program": program.to_dict(include_evidence=True),
        "sources": st.db.get_sources(program_id),
        "changes": [c.to_dict() for c in st.db.list_changes(limit=50, program_id=program_id)],
    }


@app.post("/api/discover")
def start_discover():
    st = get_state()
    started = st.manager.start(st, verify_only=False)
    if not started:
        raise HTTPException(status_code=409, detail="Discovery already running")
    return {"started": True}


@app.post("/api/discover/stop")
def stop_discover():
    st = get_state()
    st.manager.stop()
    return {"stopped": True}


@app.get("/api/discover/status")
def discover_status():
    st = get_state()
    state, running, run_id, verify_only = st.manager.get_state()
    return {
        "running": running,
        "verify_only": verify_only,
        "stage": state.get("stage"),
        "status": state.get("status"),
        "stats": state.get("stats", {}),
        "error": state.get("error"),
    }


@app.post("/api/verify")
def start_verify(payload: dict | None = None):
    st = get_state()
    program_ids = None
    if payload and isinstance(payload.get("program_ids"), list):
        program_ids = payload["program_ids"]
    started = st.manager.start(st, verify_only=True, program_ids=program_ids)
    if not started:
        raise HTTPException(status_code=409, detail="Operation already running")
    return {"started": True}


@app.get("/api/runs")
def runs():
    st = get_state()
    return {"runs": [r.to_dict() for r in st.db.list_runs(limit=50)]}


@app.get("/api/changes")
def changes(limit: int = 100):
    st = get_state()
    rows = st.db.list_changes(limit=min(limit, 500))
    out = []
    for c in rows:
        prog = st.db.get_program(c.program_id)
        out.append(
            {
                **c.to_dict(),
                "company_name": prog.company_name if prog else "",
                "program_url": prog.program_url if prog else "",
            }
        )
    return {"changes": out}


@app.get("/api/notifications")
def notifications(limit: int = 100):
    st = get_state()
    return {"notifications": [n.__dict__ for n in st.db.list_notifications(limit=min(limit, 500))]}


@app.get("/api/review")
def review(limit: int = 100):
    st = get_state()
    rows = st.db.list_programs(needs_review=True, rejected=False, limit=min(limit, 500))
    out = []
    for p in rows:
        out.append(
            {
                "program": p.to_dict(include_evidence=False),
                "evidence": [e.to_dict() for e in st.db.get_evidence(p.id or 0)],
            }
        )
    return {"programs": out}


@app.post("/api/review/{program_id}")
def review_decision(program_id: int, body: ReviewRequest):
    st = get_state()
    if body.decision not in ("approve", "reject", "requeue"):
        raise HTTPException(status_code=400, detail="decision must be approve/reject/requeue")
    st.db.set_manual_review(program_id, body.decision, body.reason)
    return {"ok": True}


@app.get("/api/settings")
def get_settings():
    st = get_state()
    return redact(st.settings)


@app.post("/api/settings")
def update_settings(body: SettingsUpdate):
    st = get_state()
    s = st.settings

    if body.clear_webhook:
        s.discord_webhook_url = ""
        save_webhooks(clear_programs=True)
    elif body.discord_webhook_url is not None and body.discord_webhook_url.strip():
        s.discord_webhook_url = body.discord_webhook_url.strip()
        save_webhooks(programs_webhook_url=s.discord_webhook_url)

    if body.clear_recon_webhook:
        s.recon_webhook_url = ""
        save_webhooks(clear_recon=True)
    elif body.recon_webhook_url is not None and body.recon_webhook_url.strip():
        s.recon_webhook_url = body.recon_webhook_url.strip()
        save_webhooks(recon_webhook_url=s.recon_webhook_url)

    bool_fields = {
        "notifications_enabled": body.notifications_enabled,
        "notify_new": body.notify_new,
        "notify_reward_change": body.notify_reward_change,
        "notify_scope_change": body.notify_scope_change,
        "notify_status_change": body.notify_status_change,
        "notify_eligibility_change": body.notify_eligibility_change,
        "notify_policy_change": body.notify_policy_change,
        "notify_recon": body.notify_recon,
    }
    for field, value in bool_fields.items():
        if value is not None:
            setattr(s, field, value)

    if body.schedule_mode is not None:
        s.schedule_mode = body.schedule_mode
    if body.schedule_interval_hours is not None:
        s.schedule_interval_hours = max(0.0, body.schedule_interval_hours)

    if body.recon_requests_per_second is not None:
        s.recon_requests_per_second = _clamp_rps(body.recon_requests_per_second)
    if body.recon_max_concurrency is not None:
        s.recon_max_concurrency = _clamp_concurrency(body.recon_max_concurrency)
    if body.recon_max_depth is not None:
        s.recon_max_depth = max(0, min(int(body.recon_max_depth), 10))
    if body.recon_max_pages is not None:
        s.recon_max_pages = max(1, min(int(body.recon_max_pages), 5000))
    if body.recon_respect_robots is not None:
        s.recon_respect_robots = body.recon_respect_robots

    save_settings(s)
    st.refresh()
    return redact(st.settings)


@app.post("/api/settings/test-webhook")
def test_webhook(body: SettingsUpdate):
    st = get_state()
    if (body.which or "programs").lower() == "recon":
        url = body.recon_webhook_url or st.settings.recon_webhook_url
    else:
        url = body.discord_webhook_url or st.settings.discord_webhook_url
    if not url:
        raise HTTPException(status_code=400, detail="No webhook URL provided")
    notifier = DiscordNotifier(url, db=st.db, enabled=True)
    ok, error = notifier.test()
    return {"success": ok, "error": error}


@app.post("/api/analyze")
def analyze(body: AnalyzeRequest):
    st = get_state()
    result = analyze_url(body.url, st.settings)
    return result


# --------------------------------------------------------------------------- recon
def _get_target_or_404(target_id: int) -> ReconTarget:
    target = get_state().db.get_recon_target(target_id)
    if not target:
        raise HTTPException(status_code=404, detail="Recon target not found")
    return target


@app.get("/api/recon/targets")
def recon_targets():
    st = get_state()
    return {
        "targets": [t.to_dict() for t in st.db.list_recon_targets()],
        "running": st.recon.running,
        "running_target_id": st.recon.target_id,
    }


@app.get("/api/recon/overview")
def recon_overview():
    st = get_state()
    targets = st.db.recon_target_summaries()
    totals = {
        "targets": len(targets),
        "endpoints": sum(t["endpoints"] for t in targets),
        "findings": sum(t["findings"] for t in targets),
        "params": sum(t["params"] for t in targets),
    }
    return {
        "targets": targets,
        "totals": totals,
        "recent_findings": st.db.recent_recon_findings(limit=15),
        "running": st.recon.running,
        "running_target_id": st.recon.target_id,
    }


@app.post("/api/recon/targets")
def create_recon_target(body: ReconTargetCreate):
    st = get_state()
    if not is_valid_seed(body.seed_url):
        raise HTTPException(status_code=400, detail="A valid http(s) seed URL is required")
    target = build_target(body.seed_url, body.name or "", body.include_subdomains, body.scope_hosts)
    target.exclude_paths = list(body.exclude_paths or [])
    target.notes = body.notes
    target.respect_robots = body.respect_robots
    target.max_depth = body.max_depth
    target.max_pages = body.max_pages
    if body.discord_webhook_url is not None:
        target.discord_webhook_url = body.discord_webhook_url.strip()
    if body.requests_per_second is not None:
        target.requests_per_second = _clamp_rps(body.requests_per_second)
    if body.max_concurrency is not None:
        target.max_concurrency = _clamp_concurrency(body.max_concurrency)
    target_id = st.db.create_recon_target(target)
    return _get_target_or_404(target_id).to_dict()


@app.get("/api/recon/targets/{target_id}")
def recon_target(target_id: int):
    st = get_state()
    target = _get_target_or_404(target_id)
    return {
        "target": target.to_dict(),
        "limits": effective_settings(target, st.settings),
        "summary": st.db.recon_endpoint_summary(target_id),
        "finding_summary": st.db.recon_finding_summary(target_id),
    }


@app.put("/api/recon/targets/{target_id}")
def update_recon_target(target_id: int, body: ReconTargetUpdate):
    st = get_state()
    target = _get_target_or_404(target_id)
    if body.name is not None:
        target.name = body.name
    if body.include_subdomains is not None:
        target.include_subdomains = body.include_subdomains
    if body.scope_hosts is not None:
        target.scope_hosts = [h.lower() for h in body.scope_hosts]
    if body.exclude_paths is not None:
        target.exclude_paths = list(body.exclude_paths)
    if body.respect_robots is not None:
        target.respect_robots = body.respect_robots
    if body.max_depth is not None:
        target.max_depth = max(0, min(int(body.max_depth), 10))
    if body.max_pages is not None:
        target.max_pages = max(1, min(int(body.max_pages), 5000))
    if body.notes is not None:
        target.notes = body.notes
    if body.clear_webhook:
        target.discord_webhook_url = ""
    elif body.discord_webhook_url is not None and body.discord_webhook_url.strip():
        target.discord_webhook_url = body.discord_webhook_url.strip()
    st.db.update_recon_target(target)
    return _get_target_or_404(target_id).to_dict()


@app.put("/api/recon/targets/{target_id}/webhook")
def set_recon_webhook(target_id: int, body: ReconWebhookUpdate):
    st = get_state()
    _get_target_or_404(target_id)
    if body.clear:
        st.db.set_recon_target_webhook(target_id, "")
    elif body.discord_webhook_url is not None:
        st.db.set_recon_target_webhook(target_id, body.discord_webhook_url.strip())
    return {"target": _get_target_or_404(target_id).to_dict()}


@app.post("/api/recon/targets/{target_id}/test-webhook")
def test_recon_webhook(target_id: int, body: ReconWebhookUpdate | None = None):
    st = get_state()
    target = _get_target_or_404(target_id)
    body = body or ReconWebhookUpdate()
    url = (body.discord_webhook_url or target.discord_webhook_url or st.settings.discord_webhook_url or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="No webhook URL configured for this target")
    notifier = DiscordNotifier(url, db=st.db, enabled=True)
    ok, error = notifier.test()
    return {"success": ok, "error": error}


@app.get("/api/recon/targets/{target_id}/report")
def recon_report(target_id: int, top: int = 25):
    st = get_state()
    target = _get_target_or_404(target_id)
    brief = build_brief(st.db, target, top_n=min(max(top, 5), 100))
    return PlainTextResponse(render_brief_markdown(brief), media_type="text/markdown")


@app.delete("/api/recon/targets/{target_id}")
def delete_recon_target(target_id: int):
    st = get_state()
    _get_target_or_404(target_id)
    st.db.delete_recon_target(target_id)
    return {"deleted": True}


@app.put("/api/recon/targets/{target_id}/limits")
def set_recon_limits(target_id: int, body: ReconLimitsUpdate):
    st = get_state()
    target = _get_target_or_404(target_id)
    if body.clear:
        st.db.set_recon_target_limits(target_id, None, None)
    else:
        rps = _clamp_rps(body.requests_per_second) if body.requests_per_second is not None else target.requests_per_second
        concurrency = _clamp_concurrency(body.max_concurrency) if body.max_concurrency is not None else target.max_concurrency
        st.db.set_recon_target_limits(target_id, rps, concurrency)
    updated = _get_target_or_404(target_id)
    return {"target": updated.to_dict(), "limits": effective_settings(updated, st.settings)}


@app.post("/api/recon/targets/{target_id}/scan")
def start_recon_scan(target_id: int, body: ReconScanRequest | None = None):
    st = get_state()
    target = _get_target_or_404(target_id)
    body = body or ReconScanRequest()
    if body.include_subdomains is not None:
        target.include_subdomains = body.include_subdomains
    if body.requests_per_second is not None:
        target.requests_per_second = _clamp_rps(body.requests_per_second)
    if body.max_concurrency is not None:
        target.max_concurrency = _clamp_concurrency(body.max_concurrency)
    if body.max_depth is not None:
        target.max_depth = max(0, min(int(body.max_depth), 10))
    if body.max_pages is not None:
        target.max_pages = max(1, min(int(body.max_pages), 5000))
    if body.respect_robots is not None:
        target.respect_robots = body.respect_robots
    if body.save_limits:
        st.db.set_recon_target_limits(target_id, target.requests_per_second, target.max_concurrency)

    phases = None
    if body.phases:
        phases = {p for p in body.phases if p in PHASES}
        if not phases:
            raise HTTPException(status_code=400, detail=f"phases must be a subset of {list(PHASES)}")
    started = st.recon.start(target, phases=phases)
    if not started:
        raise HTTPException(status_code=409, detail="A recon scan is already running")
    return {"started": True, "target_id": target_id, "phases": sorted(phases) if phases else list(PHASES)}


@app.post("/api/recon/scan/stop")
def stop_recon_scan():
    st = get_state()
    st.recon.stop()
    return {"stopped": True}


@app.get("/api/recon/scan/status")
def recon_scan_status():
    st = get_state()
    state, running, target_id, run_id = st.recon.get_state()
    return {
        "running": running,
        "target_id": target_id,
        "run_id": run_id,
        "stage": state.get("stage"),
        "status": state.get("status"),
        "stats": state.get("stats", {}),
        "current_url": state.get("current_url"),
        "report_path": state.get("report_path", ""),
        "error": state.get("error"),
    }


@app.get("/api/recon/targets/{target_id}/summary")
def recon_summary(target_id: int):
    st = get_state()
    _get_target_or_404(target_id)
    return {
        "endpoints": st.db.recon_endpoint_summary(target_id),
        "findings": st.db.recon_finding_summary(target_id),
        "params": st.db.count_recon_params(target_id),
        "schemas": len(st.db.list_recon_schemas(target_id)),
    }


@app.get("/api/recon/targets/{target_id}/endpoints")
def recon_endpoints(
    target_id: int,
    kind: str | None = None,
    source: str | None = None,
    scope: str | None = None,
    min_score: int = 0,
    has_params: bool | None = None,
    search: str | None = None,
    limit: int = 200,
    offset: int = 0,
):
    st = get_state()
    _get_target_or_404(target_id)
    limit = min(limit, 2000)
    rows = st.db.list_recon_endpoints(
        target_id, kind=kind, source=source, scope=scope, min_score=min_score,
        has_params=has_params, search=search, limit=limit, offset=offset,
    )
    return {
        "endpoints": [e.to_dict() for e in rows],
        "total": st.db.count_recon_endpoints(
            target_id, kind=kind, source=source, scope=scope, min_score=min_score,
            has_params=has_params, search=search,
        ),
        "limit": limit,
        "offset": offset,
    }


@app.get("/api/recon/targets/{target_id}/params")
def recon_params(target_id: int, location: str | None = None, search: str | None = None, limit: int = 500):
    st = get_state()
    _get_target_or_404(target_id)
    return {
        "params": [p.to_dict() for p in st.db.list_recon_params(target_id, location=location, search=search, limit=min(limit, 2000))],
        "total": st.db.count_recon_params(target_id),
    }


@app.get("/api/recon/targets/{target_id}/findings")
def recon_findings(target_id: int, type: str | None = None, severity: str | None = None, search: str | None = None, limit: int = 500):
    st = get_state()
    _get_target_or_404(target_id)
    return {
        "findings": [f.to_dict() for f in st.db.list_recon_findings(target_id, type=type, severity=severity, search=search, limit=min(limit, 2000))]
    }


@app.get("/api/recon/targets/{target_id}/schemas")
def recon_schemas(target_id: int):
    st = get_state()
    _get_target_or_404(target_id)
    return {"schemas": [s.to_dict() for s in st.db.list_recon_schemas(target_id)]}


@app.get("/api/recon/targets/{target_id}/brief")
def recon_brief(target_id: int, top: int = 25):
    st = get_state()
    target = _get_target_or_404(target_id)
    return build_brief(st.db, target, top_n=min(max(top, 5), 100))


@app.get("/api/recon/targets/{target_id}/runs")
def recon_runs(target_id: int, limit: int = 50):
    st = get_state()
    _get_target_or_404(target_id)
    return {"runs": [r.to_dict() for r in st.db.list_recon_runs(target_id=target_id, limit=min(limit, 200))]}


@app.get("/api/recon/runs")
def all_recon_runs(limit: int = 50):
    st = get_state()
    return {"runs": [r.to_dict() for r in st.db.list_recon_runs(limit=min(limit, 200))]}


# Serve the built frontend if present (single-port mode on :8000).
_dist = PROJECT_ROOT / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=str(_dist), html=True), name="frontend")
