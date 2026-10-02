"""Discovery engine: orchestrates the full pipeline."""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

import httpx

from ..config import Settings, load_queries, load_sources_config
from ..database.models import (
    Evidence,
    HOSTING_SELF_HOSTED,
    REWARD_PAID,
    STATUS_CLOSED,
    Program,
)
from ..database.repository import Database
from ..changes.detector import detect_changes
from ..extraction.program import extract_program
from ..notifications.discord import DiscordNotifier
from ..utils.urls import canonical_url, extract_domain, registrable_domain
from .search import SearchEngine
from .security_txt import discover_from_domains, fetch_security_txt
from .sources import DiscoveryCandidate
from .dataset import fetch_bounty_targets, DatasetProgram
from .dorks import build_dorks
from ..verification.legitimacy import classify
from ..verification.organization import extract_organization
from ..verification.platform import detect_platform
from ..verification.saturation import compute_saturation
from ..verification.status import determine_status

logger = logging.getLogger("fahad0xfinder.engine")

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"

# Bounded number of candidate pages processed per run, to keep runs fast and polite.
MAX_CANDIDATES = 400

_SECURITY_PAGE_HINTS = (
    "bug bounty", "bounty", "vulnerability disclosure", "responsible disclosure",
    "security researchers", "vulnerability reward", "hall of fame", "security.txt",
    "report a vulnerability", "reward", "coordinated disclosure",
)


def _now() -> str:
    from ..utils.timeutil import now_iso

    return now_iso()


def _is_recently_launched(launch_date: str) -> bool:
    from ..database.models import RECENT_LAUNCH_DAYS

    if not launch_date:
        return False
    try:
        d = datetime.strptime(launch_date[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    return (datetime.now(timezone.utc) - d).days <= RECENT_LAUNCH_DAYS


@dataclass
class FetchResult:
    url: str
    final_url: str = ""
    status: int = 0
    html: str = ""
    content_type: str = ""
    error: str = ""


class Fetcher:
    """Polite HTTP fetcher with retries, backoff, and Retry-After handling."""

    def __init__(self, timeout: float = 15.0, max_concurrent: int = 5):
        self.timeout = timeout
        self.max_concurrent = max(1, max_concurrent)
        self._client = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            follow_redirects=True,
        )

    def close(self) -> None:
        try:
            self._client.close()
        except Exception:
            pass

    def fetch(self, url: str, max_attempts: int = 3) -> FetchResult:
        result = FetchResult(url=url)
        delay = 1.0
        for attempt in range(1, max_attempts + 1):
            try:
                resp = self._client.get(url)
                result.final_url = str(resp.url)
                result.status = resp.status_code
                result.content_type = resp.headers.get("content-type", "")
                if resp.status_code == 429:
                    retry_after = resp.headers.get("retry-after")
                    delay = _parse_retry_after(retry_after, delay)
                    time.sleep(delay)
                    delay *= 2
                    continue
                if resp.status_code >= 500:
                    time.sleep(delay)
                    delay *= 2
                    continue
                # Accept 2xx/3xx (3xx followed) and 4xx (non-retryable) content.
                if resp.status_code < 400:
                    ctype = result.content_type.lower()
                    if "text/html" in ctype or "text/plain" in ctype or "application/xhtml" in ctype:
                        result.html = resp.text
                return result
            except Exception as exc:
                result.error = str(exc)
                time.sleep(delay)
                delay *= 2
        return result

    def fetch_many(
        self,
        urls: list[str],
        progress: Callable[[str, dict], None] | None = None,
        stop_event: threading.Event | None = None,
    ) -> list[FetchResult]:
        results: list[FetchResult] = []
        with ThreadPoolExecutor(max_workers=self.max_concurrent) as pool:
            futures = {pool.submit(self.fetch, u): u for u in urls}
            done = 0
            for fut in as_completed(futures):
                if stop_event and stop_event.is_set():
                    for f in futures:
                        f.cancel()
                    break
                results.append(fut.result())
                done += 1
                if progress:
                    progress("fetch", {"done": done, "total": len(urls)})
        return results


def _parse_retry_after(value: str | None, default: float) -> float:
    if not value:
        return default
    try:
        return min(float(value), 30.0)
    except ValueError:
        return default


def looks_like_security_page(text: str) -> bool:
    lowered = text.lower()
    return any(h in lowered for h in _SECURITY_PAGE_HINTS)


class DiscoveryEngine:
    def __init__(
        self,
        settings: Settings,
        db: Database,
        notifier: DiscordNotifier | None = None,
        progress_cb: Callable[[str, dict], None] | None = None,
        stop_event: threading.Event | None = None,
    ):
        self.settings = settings
        self.db = db
        self.notifier = notifier
        self.progress_cb = progress_cb or (lambda stage, data: None)
        self.stop_event = stop_event or threading.Event()
        self.stats: dict = {}

    def _progress(self, stage: str, data: dict) -> None:
        self.stats.update(data)
        try:
            self.progress_cb(stage, dict(data))
        except Exception:
            pass

    def _stopped(self) -> bool:
        return self.stop_event.is_set()

    def run(self) -> dict:
        settings = self.settings
        stats = {
            "queries": 0,
            "dorks": 0,
            "dork_results": 0,
            "urls_discovered": 0,
            "unique_domains": 0,
            "candidates": 0,
            "verified_paid": 0,
            "self_hosted_paid": 0,
            "third_party": 0,
            "needs_review": 0,
            "rejected": 0,
            "new": 0,
            "changed": 0,
            "discord_alerts": 0,
            "irrelevant": 0,
            "errors": 0,
        }
        self.stats = stats
        self._progress("start", {"status": "Searching public sources"})

        sources_cfg = load_sources_config()
        queries = load_queries()
        stats["queries"] = len(queries)

        # Ingest third-party platform datasets first — this is the reliable,
        # structured source for HackerOne/Bugcrowd/Intigriti/YesWeHack programs.
        if sources_cfg.get("datasets", True):
            self._ingest_datasets()

        search = SearchEngine(
            timeout=min(settings.request_timeout, 8.0),
            max_concurrent=settings.max_concurrent_requests,
            enabled=sources_cfg,
        )
        candidates: list[DiscoveryCandidate] = search.run(queries, progress=self._progress)
        stats["urls_discovered"] = len(candidates)

        # Yandex-operator dorks — run against Yandex only (operator-specific).
        dorks = build_dorks()
        if dorks and sources_cfg.get("yandex", True):
            self._progress("dorks", {"status": "Running Yandex dorks", "dorks": len(dorks)})
            dork_candidates = search.run(
                dorks, progress=self._progress, limit=20, only_providers=["yandex"]
            )
            candidates.extend(dork_candidates)
            stats["dorks"] = len(dorks)
            stats["dork_results"] = len(dork_candidates)

        # Collect unique domains from candidates for security.txt checks.
        domains: list[str] = []
        seen_domains: set[str] = set()
        for c in candidates:
            d = registrable_domain(c.url)
            if d and d not in seen_domains:
                seen_domains.add(d)
                domains.append(d)
        stats["unique_domains"] = len(domains)

        # security.txt discovery.
        if sources_cfg.get("security_txt", True):
            self._progress("security_txt", {"status": "Checking security.txt"})
            fetcher = Fetcher(settings.request_timeout, settings.max_concurrent_requests)
            try:
                st_candidates = discover_from_domains(
                    domains[:MAX_CANDIDATES], fetcher._client, progress=self._progress
                )
                candidates.extend(st_candidates)
                fetcher.close()
            except Exception as exc:
                logger.warning("security.txt discovery failed: %s", exc)
                fetcher.close()

        # Deduplicate candidates by canonical URL.
        unique_urls: list[str] = []
        seen_urls: set[str] = set()
        for c in candidates:
            key = canonical_url(c.url)
            if key and key not in seen_urls:
                seen_urls.add(key)
                unique_urls.append(key)
        unique_urls = unique_urls[:MAX_CANDIDATES]
        stats["candidates"] = len(unique_urls)

        self._progress("verify", {"status": "Verifying candidate programs", "total": len(unique_urls)})

        fetcher = Fetcher(settings.request_timeout, settings.max_concurrent_requests)
        try:
            results = fetcher.fetch_many(unique_urls, progress=self._progress, stop_event=self.stop_event)
        finally:
            fetcher.close()

        for idx, res in enumerate(results):
            if self._stopped():
                break
            self._progress("verify", {"status": "Analyzing program", "index": idx, "total": len(results)})
            try:
                self._process_candidate(res)
            except Exception as exc:
                logger.exception("Error processing %s: %s", res.url, exc)
                stats["errors"] += 1

        stats = self.stats
        self._progress("done", {"status": "Discovery complete"})
        return stats

    def _process_candidate(self, res: FetchResult) -> None:
        stats = self.stats
        if not res.html:
            stats["errors"] += 1
            return

        ex = extract_program(res.final_url or res.url, res.html)
        if not looks_like_security_page(ex.text):
            stats["irrelevant"] += 1
            return

        platform = detect_platform(res.final_url or res.url)
        org = extract_organization(res.final_url or res.url, res.html, ex.text)
        status, status_evidence = determine_status(ex, res.status)
        classification = classify(ex, platform, org, status)

        company_domain = org.official_domain or registrable_domain(res.final_url or res.url)

        # Dedup by canonical URL. For self-hosted programs we additionally dedup
        # by company domain; third-party programs share the platform's domain, so
        # they must be deduped by their unique program URL only.
        existing = self.db.find_by_canonical(canonical_url(res.final_url or res.url))
        if existing is None and company_domain and platform.hosting_type == HOSTING_SELF_HOSTED:
            existing = self.db.find_by_company_domain(company_domain)

        program = self._build_program(
            res, ex, platform, org, status, classification, company_domain
        )

        if classification.rejected:
            stats["rejected"] += 1
        elif classification.needs_review:
            stats["needs_review"] += 1
        elif platform.hosting_type != HOSTING_SELF_HOSTED:
            stats["third_party"] += 1
        else:
            stats["verified_paid"] += 1
            if classification.reward_type == REWARD_PAID:
                stats["self_hosted_paid"] += 1

        if existing is None:
            # New program record.
            program_id = self.db.upsert_program(program)
            program.id = program_id
            self.db.clear_evidence(program_id)
            for ev in self._collect_evidence(program, ex, platform, org, status_evidence):
                self.db.add_evidence(program_id, ev)
            self.db.add_source(program_id, "search", res.url)

            if self._should_alert_new(program, classification):
                stats["new"] += 1
                ok, _ = self._notify_new(program)
                if ok:
                    stats["discord_alerts"] += 1
            return

        # Existing program: detect changes and update.
        previous_status = existing.status
        program.first_seen = existing.first_seen
        program.manually_approved = existing.manually_approved
        program_id = self.db.upsert_program(program)
        program.id = program_id
        self.db.clear_evidence(program_id)
        for ev in self._collect_evidence(program, ex, platform, org, status_evidence):
            self.db.add_evidence(program_id, ev)
        self.db.add_source(program_id, "search", res.url)

        changes = detect_changes(existing, program)
        if changes:
            stats["changed"] += 1
            for change in changes:
                self.db.record_change(change)
                ok = self._notify_change(program, change)
                if ok:
                    stats["discord_alerts"] += 1

        # Status transition to CLOSED gets a dedicated alert.
        if previous_status != STATUS_CLOSED and program.status == STATUS_CLOSED:
            ok = self._notify_closed(program, previous_status)
            if ok:
                stats["discord_alerts"] += 1

    # ----------------------------------------------------------- dataset source
    def _ingest_datasets(self) -> None:
        self._progress("dataset", {"status": "Fetching third-party platform datasets"})
        try:
            programs = fetch_bounty_targets(self.settings.request_timeout, progress=self._progress)
        except Exception as exc:
            logger.warning("Dataset ingestion failed: %s", exc)
            self._progress("dataset", {"status": "Dataset ingestion skipped", "error": str(exc)})
            return
        for dp in programs:
            if self._stopped():
                break
            try:
                self._ingest_dataset_program(dp)
            except Exception as exc:
                logger.exception("Dataset program failed: %s", exc)
                self.stats["errors"] += 1

    def _ingest_dataset_program(self, dp: DatasetProgram) -> None:
        from ..database.models import (
            CONFIDENCE_LOW,
            CONFIDENCE_MEDIUM,
            HOSTING_THIRD_PARTY,
            REWARD_PAID,
            Program,
        )

        now = _now()
        program = Program(
            company_name=dp.name,
            company_domain=registrable_domain(dp.website) if dp.website else "",
            program_name=dp.name,
            program_url=dp.url,
            canonical_url=canonical_url(dp.url),
            hosting_type=HOSTING_THIRD_PARTY,
            platform=dp.platform,
            status=dp.status,
            reward_type=dp.reward_type,
            minimum_reward=dp.min_reward,
            maximum_reward=dp.max_reward,
            currency="USD",
            scope_summary=dp.scope_summary,
            first_seen=now,
            last_seen=now,
            last_verified=now,
            confidence=CONFIDENCE_MEDIUM if dp.reward_type == REWARD_PAID else CONFIDENCE_LOW,
            rejected=False,
        )
        existing = self.db.find_by_canonical(program.canonical_url)
        if existing is None:
            program_id = self.db.upsert_program(program)
            program.id = program_id
            self.db.clear_evidence(program_id)
            for ev in dp.evidence:
                self.db.add_evidence(program_id, ev)
            self.stats["third_party"] += 1
            return

        program.first_seen = existing.first_seen
        program.manually_approved = existing.manually_approved
        program_id = self.db.upsert_program(program)
        program.id = program_id
        self.db.clear_evidence(program_id)
        for ev in dp.evidence:
            self.db.add_evidence(program_id, ev)

        for change in detect_changes(existing, program):
            self.db.record_change(change)
            self.stats["changed"] += 1

    # ------------------------------------------------------------------ helpers
    def _build_program(
        self, res, ex, platform, org, status, classification, company_domain
    ) -> Program:
        program = Program(
            company_name=org.company_name,
            company_domain=company_domain,
            program_name=ex.program_name or ex.title,
            program_url=res.final_url or res.url,
            canonical_url=canonical_url(res.final_url or res.url),
            hosting_type=platform.hosting_type,
            platform=platform.platform,
            status=status,
            reward_type=classification.reward_type,
            minimum_reward=ex.minimum_reward,
            maximum_reward=ex.maximum_reward,
            currency=ex.currency,
            scope_summary=ex.scope_summary,
            submission_method=ex.submission_method,
            security_email=ex.security_email,
            security_txt_url="",
            hall_of_fame_url=ex.hall_of_fame_url,
            program_launch_date=ex.program_launch_date,
            program_updated_date=ex.program_updated_date,
            eligibility_summary=ex.eligibility_summary,
            policy_summary=ex.policy_summary,
            first_seen=_now(),
            last_seen=_now(),
            last_verified=_now(),
            content_hash=_content_hash(ex.text),
            confidence=classification.confidence,
            needs_review=classification.needs_review,
            review_reason=classification.review_reason,
            rejected=classification.rejected,
            reject_reason=classification.reject_reason,
        )
        program.saturation, _ = self._saturation_for(program)
        return program

    def _saturation_for(self, program: Program) -> tuple[str, list[Evidence]]:
        return compute_saturation(
            program.hosting_type,
            program.recently_launched,
            program.hall_of_fame_url,
            program.scope_summary,
            program.program_url,
        )

    def _collect_evidence(self, program, ex, platform, org, status_evidence) -> list[Evidence]:
        evidence: list[Evidence] = list(ex.evidence)
        evidence.extend(platform.evidence)
        evidence.extend(org.evidence)
        evidence.extend(status_evidence)
        _, saturation_evidence = self._saturation_for(program)
        evidence.extend(saturation_evidence)
        if program.reject_reason:
            evidence.append(
                Evidence(field="reject_reason", value=program.reject_reason, source=program.program_url)
            )
        if program.review_reason:
            evidence.append(
                Evidence(field="review_reason", value=program.review_reason, source=program.program_url)
            )
        return evidence

    def _should_alert_new(self, program: Program, classification) -> bool:
        if program.hosting_type != HOSTING_SELF_HOSTED:
            return False
        if not classification.is_qualifying_paid:
            return False
        return True

    def _notify_new(self, program: Program) -> tuple[bool, str]:
        if self.notifier is None or not self.notifier.configured:
            return False, "no notifier"
        if not self.settings.notifications_enabled or not self.settings.notify_new:
            return False, "disabled"
        if self.db.has_recent_notification(program.id or 0, "new"):
            return False, "already notified"
        return self.notifier.notify_new(program)

    def _notify_change(self, program: Program, change) -> tuple[bool, str]:
        if self.notifier is None or not self.notifier.configured:
            return False, "no notifier"
        if not self.settings.notifications_enabled:
            return False, "disabled"
        toggle = {
            "reward": self.settings.notify_reward_change,
            "scope": self.settings.notify_scope_change,
            "status": self.settings.notify_status_change,
            "eligibility": self.settings.notify_eligibility_change,
            "policy": self.settings.notify_policy_change,
        }.get(change.change_kind, False)
        if not toggle:
            return False, "disabled for kind"
        return self.notifier.notify_change(program, change)

    def _notify_closed(self, program: Program, previous_status: str) -> tuple[bool, str]:
        if self.notifier is None or not self.notifier.configured:
            return False, "no notifier"
        if not self.settings.notifications_enabled or not self.settings.notify_status_change:
            return False, "disabled"
        return self.notifier.notify_closed(program, previous_status)


def _content_hash(text: str) -> str:
    from ..utils.hashing import semantic_hash

    return semantic_hash(text)


def analyze_url(url: str, settings: Settings) -> dict:
    """Analyze a single URL end-to-end and return a rich result dict.

    Used by ``fahad0xfinder program <URL>`` and the web UI's manual analysis path.
    Does not touch the database or send notifications.
    """
    fetcher = Fetcher(settings.request_timeout, settings.max_concurrent_requests)
    try:
        res = fetcher.fetch(url)
    finally:
        fetcher.close()

    result: dict = {"url": url, "fetch": {"status": res.status, "final_url": res.final_url, "error": res.error}}

    if not res.html:
        result["error"] = res.error or "Could not fetch page content"
        return result

    ex = extract_program(res.final_url or url, res.html)
    platform = detect_platform(res.final_url or url)
    org = extract_organization(res.final_url or url, res.html, ex.text)
    status, status_evidence = determine_status(ex, res.status)
    classification = classify(ex, platform, org, status)
    recently_launched = _is_recently_launched(ex.program_launch_date)
    saturation, saturation_evidence = compute_saturation(
        platform.hosting_type, recently_launched, ex.hall_of_fame_url, ex.scope_summary, res.final_url or url
    )

    result.update(
        {
            "title": ex.title,
            "program_name": ex.program_name or ex.title,
            "text_snippet": ex.text[:500],
            "hosting_type": platform.hosting_type,
            "platform": platform.platform,
            "organization": org.company_name,
            "official_domain": org.official_domain,
            "org_verified": org.verified,
            "status": status,
            "reward_type": classification.reward_type,
            "minimum_reward": ex.minimum_reward,
            "maximum_reward": ex.maximum_reward,
            "currency": ex.currency,
            "scope_summary": ex.scope_summary,
            "security_email": ex.security_email,
            "submission_method": ex.submission_method,
            "hall_of_fame_url": ex.hall_of_fame_url,
            "program_launch_date": ex.program_launch_date,
            "program_updated_date": ex.program_updated_date,
            "eligibility_summary": ex.eligibility_summary,
            "policy_summary": ex.policy_summary,
            "recently_launched": recently_launched,
            "saturation": saturation,
            "confidence": classification.confidence,
            "needs_review": classification.needs_review,
            "review_reason": classification.review_reason,
            "rejected": classification.rejected,
            "reject_reason": classification.reject_reason,
            "reasons": classification.reasons,
            "is_qualifying_paid": classification.is_qualifying_paid,
            "evidence": [e.to_dict() for e in ex.evidence + platform.evidence + org.evidence + status_evidence + saturation_evidence],
        }
    )
    return result


class VerifyEngine:
    """Re-verify already-stored programs and surface changes."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        notifier: DiscordNotifier | None = None,
        progress_cb: Callable[[str, dict], None] | None = None,
        stop_event: threading.Event | None = None,
    ):
        self.settings = settings
        self.db = db
        self.notifier = notifier
        self.progress_cb = progress_cb or (lambda stage, data: None)
        self.stop_event = stop_event or threading.Event()
        self.stats = {"verified": 0, "changed": 0, "closed": 0, "discord_alerts": 0, "errors": 0}

    def _progress(self, stage: str, data: dict) -> None:
        self.stats.update(data)
        try:
            self.progress_cb(stage, dict(data))
        except Exception:
            pass

    def run(self, program_ids: list[int] | None = None) -> dict:
        if program_ids:
            programs = [self.db.get_program(i) for i in program_ids]
            programs = [p for p in programs if p is not None]
        else:
            programs = self.db.list_programs(rejected=False, limit=500)

        fetcher = Fetcher(self.settings.request_timeout, self.settings.max_concurrent_requests)
        try:
            for idx, program in enumerate(programs):
                if self.stop_event.is_set():
                    break
                self._progress("verify", {"index": idx, "total": len(programs)})
                try:
                    res = fetcher.fetch(program.program_url)
                    if not res.html:
                        self.stats["errors"] += 1
                        continue
                    ex = extract_program(res.final_url or res.url, res.html)
                    platform = detect_platform(res.final_url or res.url)
                    org = extract_organization(res.final_url or res.url, res.html, ex.text)
                    status, status_evidence = determine_status(ex, res.status)
                    classification = classify(ex, platform, org, status)

                    updated = Program(
                        company_name=org.company_name,
                        company_domain=org.official_domain or program.company_domain,
                        program_name=ex.program_name or ex.title,
                        program_url=res.final_url or res.url,
                        canonical_url=canonical_url(res.final_url or res.url),
                        hosting_type=platform.hosting_type,
                        platform=platform.platform,
                        status=status,
                        reward_type=classification.reward_type,
                        minimum_reward=ex.minimum_reward,
                        maximum_reward=ex.maximum_reward,
                        currency=ex.currency,
                        scope_summary=ex.scope_summary,
                        submission_method=ex.submission_method,
                        security_email=ex.security_email,
                        security_txt_url=program.security_txt_url,
                        hall_of_fame_url=ex.hall_of_fame_url,
                        program_launch_date=ex.program_launch_date,
                        program_updated_date=ex.program_updated_date,
                        eligibility_summary=ex.eligibility_summary,
                        policy_summary=ex.policy_summary,
                        first_seen=program.first_seen,
                        last_seen=_now(),
                        last_verified=_now(),
                        content_hash=_content_hash(ex.text),
                        confidence=classification.confidence,
                        needs_review=classification.needs_review,
                        review_reason=classification.review_reason,
                        rejected=classification.rejected,
                        reject_reason=classification.reject_reason,
                    )
                    updated.saturation, _ = compute_saturation(
                        updated.hosting_type, updated.recently_launched, updated.hall_of_fame_url, updated.scope_summary, updated.program_url
                    )
                    previous_status = program.status
                    self.db.upsert_program(updated)
                    self.stats["verified"] += 1

                    changes = detect_changes(program, updated)
                    for change in changes:
                        self.db.record_change(change)
                        self.stats["changed"] += 1
                        if self._notify_change(updated, change):
                            self.stats["discord_alerts"] += 1
                    if previous_status != STATUS_CLOSED and updated.status == STATUS_CLOSED:
                        self.stats["closed"] += 1
                        if self._notify_closed(updated, previous_status):
                            self.stats["discord_alerts"] += 1
                except Exception:
                    logger.exception("Verify failed for %s", program.program_url)
                    self.stats["errors"] += 1
        finally:
            fetcher.close()
        self._progress("done", {"status": "Verification complete"})
        return self.stats

    def _notify_change(self, program: Program, change) -> tuple[bool, str]:
        if self.notifier is None or not self.notifier.configured:
            return False, "no notifier"
        if not self.settings.notifications_enabled:
            return False, "disabled"
        toggle = {
            "reward": self.settings.notify_reward_change,
            "scope": self.settings.notify_scope_change,
            "status": self.settings.notify_status_change,
            "eligibility": self.settings.notify_eligibility_change,
            "policy": self.settings.notify_policy_change,
        }.get(change.change_kind, False)
        if not toggle:
            return False, "disabled"
        return self.notifier.notify_change(program, change)

    def _notify_closed(self, program: Program, previous_status: str) -> tuple[bool, str]:
        if self.notifier is None or not self.notifier.configured:
            return False, "no notifier"
        if not self.settings.notifications_enabled or not self.settings.notify_status_change:
            return False, "disabled"
        return self.notifier.notify_closed(program, previous_status)
