"""FastAPI backend exposing the discovery engine over a local HTTP API."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import (
    PROJECT_ROOT,
    Settings,
    load_settings,
    redact,
    save_settings,
)
from .database.repository import Database
from .discovery.engine import DiscoveryEngine, VerifyEngine, analyze_url
from .notifications.discord import DiscordNotifier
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


class AppState:
    def __init__(self):
        self.settings: Settings = load_settings()
        self.db = Database(self.settings.database_abs_path)
        self.notifier = self._build_notifier()
        self.manager = DiscoveryManager()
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
    notifications_enabled: bool | None = None
    notify_new: bool | None = None
    notify_reward_change: bool | None = None
    notify_scope_change: bool | None = None
    notify_status_change: bool | None = None
    notify_eligibility_change: bool | None = None
    notify_policy_change: bool | None = None
    schedule_mode: str | None = None
    schedule_interval_hours: float | None = None


class AnalyzeRequest(BaseModel):
    url: str


class ReviewRequest(BaseModel):
    decision: str  # approve | reject | requeue
    reason: str = ""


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
        "discord": {
            "configured": st.notifier.configured,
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
    elif body.discord_webhook_url is not None and body.discord_webhook_url.strip():
        s.discord_webhook_url = body.discord_webhook_url.strip()

    bool_fields = {
        "notifications_enabled": body.notifications_enabled,
        "notify_new": body.notify_new,
        "notify_reward_change": body.notify_reward_change,
        "notify_scope_change": body.notify_scope_change,
        "notify_status_change": body.notify_status_change,
        "notify_eligibility_change": body.notify_eligibility_change,
        "notify_policy_change": body.notify_policy_change,
    }
    for field, value in bool_fields.items():
        if value is not None:
            setattr(s, field, value)

    if body.schedule_mode is not None:
        s.schedule_mode = body.schedule_mode
    if body.schedule_interval_hours is not None:
        s.schedule_interval_hours = max(0.0, body.schedule_interval_hours)

    save_settings(s)
    st.refresh()
    return redact(st.settings)


@app.post("/api/settings/test-webhook")
def test_webhook(body: SettingsUpdate):
    st = get_state()
    url = body.discord_webhook_url
    if not url:
        url = st.settings.discord_webhook_url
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


# Serve the built frontend if present (single-port mode on :8000).
_dist = PROJECT_ROOT / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=str(_dist), html=True), name="frontend")
