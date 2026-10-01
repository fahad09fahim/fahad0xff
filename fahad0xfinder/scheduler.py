"""Background scheduler for automatic discovery."""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta, timezone

from .config import Settings

logger = logging.getLogger("fahad0xfinder.scheduler")

# schedule_mode -> hours
_MODE_HOURS = {"6h": 6.0, "12h": 12.0, "24h": 24.0}


class Scheduler:
    """Runs a callback on a configurable schedule while the backend lives.

    Reads the current schedule from settings on every tick so the web UI can
    change it live.
    """

    def __init__(self, settings: Settings, callback):
        self.settings = settings
        self.callback = callback
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_run: datetime | None = None
        self.next_run: datetime | None = None
        self._lock = threading.Lock()

    def interval_hours(self) -> float:
        mode = self.settings.schedule_mode
        if mode in _MODE_HOURS:
            return _MODE_HOURS[mode]
        if mode == "custom":
            return max(0.0, self.settings.schedule_interval_hours)
        return 0.0  # manual

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, daemon=True, name="fahad0xfinder-scheduler")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        logger.info("Scheduler started")
        while not self._stop.is_set():
            hours = self.interval_hours()
            now = datetime.now(timezone.utc)
            with self._lock:
                if hours <= 0:
                    self.next_run = None
                else:
                    if self.next_run is None:
                        self.next_run = now + timedelta(hours=hours)
                    if self.last_run and (now - self.last_run) >= timedelta(hours=hours):
                        self.next_run = now + timedelta(hours=hours)
            if hours > 0 and self.next_run and now >= self.next_run:
                logger.info("Scheduled discovery triggered")
                with self._lock:
                    self.last_run = now
                    self.next_run = now + timedelta(hours=hours)
                try:
                    self.callback()
                except Exception as exc:
                    logger.exception("Scheduled discovery failed: %s", exc)
            self._stop.wait(5)

    def status(self) -> dict:
        with self._lock:
            return {
                "mode": self.settings.schedule_mode,
                "interval_hours": self.interval_hours(),
                "last_run": self.last_run.isoformat() if self.last_run else None,
                "next_run": self.next_run.isoformat() if self.next_run else None,
            }
