"""Fahad0xFinder command-line interface."""

from __future__ import annotations

import argparse
import sys
import threading

from . import __version__
from .config import Settings, load_settings, load_queries
from .database.repository import Database
from .discovery.engine import DiscoveryEngine, VerifyEngine, analyze_url
from .notifications.discord import DiscordNotifier
from .utils.logging import setup_logging, get_logger

log = get_logger()


def _build_settings(args: argparse.Namespace) -> Settings:
    return load_settings()


def _build_db(settings: Settings) -> Database:
    return Database(settings.database_abs_path)


def _build_notifier(settings: Settings, db: Database) -> DiscordNotifier:
    return DiscordNotifier(settings.discord_webhook_url, db=db, enabled=settings.notifications_enabled)


def _reward_label(p) -> str:
    if p.reward_type != "PAID":
        return p.reward_type or "—"
    return p.reward_range_label


def cmd_discover(args: argparse.Namespace) -> int:
    settings = _build_settings(args)
    db = _build_db(settings)
    notifier = _build_notifier(settings, db)

    print("[+] Starting discovery...\n")
    queries = load_queries()
    print(f"[+] Search queries: {len(queries)}")

    stop_event = threading.Event()

    def progress(stage: str, data: dict) -> None:
        if stage == "search" and "total" in data and "provider" not in data:
            pass
        elif stage == "search" and "provider" in data:
            pass

    engine = DiscoveryEngine(settings, db, notifier, progress_cb=progress, stop_event=stop_event)
    try:
        stats = engine.run()
    except KeyboardInterrupt:
        stop_event.set()
        print("\n[!] Interrupted.")
        return 130

    print()
    _print_summary(stats)
    return 0


def _print_summary(stats: dict) -> None:
    print("--------------------------------")
    print("Discovery Complete\n")
    print(f"Discovered:        {stats.get('urls_discovered', 0)}")
    print(f"Candidates:        {stats.get('candidates', 0)}")
    print(f"Verified paid:     {stats.get('verified_paid', 0)}")
    print(f"Self-hosted paid:  {stats.get('self_hosted_paid', 0)}")
    print(f"Third-party:       {stats.get('third_party', 0)}")
    print(f"Needs review:      {stats.get('needs_review', 0)}")
    print(f"Rejected:          {stats.get('rejected', 0)}")
    print(f"New:               {stats.get('new', 0)}")
    print(f"Changed:           {stats.get('changed', 0)}")
    print(f"Discord alerts:    {stats.get('discord_alerts', 0)}")
    print("--------------------------------")


def cmd_verify(args: argparse.Namespace) -> int:
    settings = _build_settings(args)
    db = _build_db(settings)
    notifier = _build_notifier(settings, db)
    stop_event = threading.Event()

    engine = VerifyEngine(settings, db, notifier, stop_event=stop_event)
    print("[+] Verifying existing programs...")
    try:
        stats = engine.run()
    except KeyboardInterrupt:
        stop_event.set()
        print("\n[!] Interrupted.")
        return 130
    print()
    print(f"Verified:     {stats['verified']}")
    print(f"Changed:      {stats['changed']}")
    print(f"Closed:       {stats['closed']}")
    print(f"Discord:      {stats['discord_alerts']}")
    print(f"Errors:       {stats['errors']}")
    return 0


def cmd_changes(args: argparse.Namespace) -> int:
    settings = _build_settings(args)
    db = _build_db(settings)
    changes = db.list_changes(limit=args.limit or 50)
    if not changes:
        print("No recent changes.")
        return 0
    for c in changes:
        prog = db.get_program(c.program_id)
        name = prog.company_name if prog else f"#{c.program_id}"
        print(f"[{c.detected_at}] {name}: {c.field}  {c.previous_value} -> {c.current_value}")
    return 0


def cmd_new(args: argparse.Namespace) -> int:
    settings = _build_settings(args)
    db = _build_db(settings)
    programs = db.list_programs(limit=args.limit or 20)
    if not programs:
        print("No programs stored yet.")
        return 0
    for p in programs:
        print(f"[{p.first_seen}] {p.company_name or p.company_domain} — {_reward_label(p)} — {p.program_url}")
    return 0


def cmd_programs(args: argparse.Namespace) -> int:
    settings = _build_settings(args)
    db = _build_db(settings)
    programs = db.list_programs(
        reward_type=args.reward_type,
        hosting_type=args.hosting,
        status=args.status,
        confidence=args.confidence,
        limit=args.limit or 100,
    )
    if not programs:
        print("No programs match.")
        return 0
    for p in programs:
        flags = []
        if p.hosting_type == "SELF_HOSTED":
            flags.append("self-hosted")
        if p.reward_type == "PAID":
            flags.append("paid")
        if p.needs_review:
            flags.append("review")
        if p.rejected:
            flags.append("rejected")
        suffix = f"  [{', '.join(flags)}]" if flags else ""
        print(f"{p.company_name or p.company_domain}  {_reward_label(p)}  {p.status}{suffix}")
        print(f"    {p.program_url}")
    return 0


def cmd_program(args: argparse.Namespace) -> int:
    settings = _build_settings(args)
    result = analyze_url(args.url, settings)
    if result.get("error"):
        print(f"[!] {result['error']}")
        return 1
    print(f"URL:         {result['url']}")
    print(f"Final URL:   {result['fetch']['final_url']}")
    print(f"HTTP:        {result['fetch']['status']}")
    print(f"Title:       {result.get('title', '')}")
    print(f"Program:     {result.get('program_name', '')}")
    print(f"Organization:{result.get('organization', '')}")
    print(f"Domain:      {result.get('official_domain', '')}")
    print(f"Hosting:     {result.get('hosting_type', '')} {result.get('platform', '')}")
    print(f"Status:      {result.get('status', '')}")
    print(f"Reward type: {result.get('reward_type', '')}")
    print(f"Reward:      {result.get('minimum_reward', '—')} - {result.get('maximum_reward', '—')} {result.get('currency', '')}")
    print(f"Scope:       {result.get('scope_summary', '')}")
    print(f"Email:       {result.get('security_email', '')}")
    print(f"Submission:  {result.get('submission_method', '')}")
    print(f"Launched:    {result.get('program_launch_date', '') or '—'}")
    print(f"Updated:     {result.get('program_updated_date', '') or '—'}")
    print(f"Eligibility: {result.get('eligibility_summary', '') or '—'}")
    print(f"Policy:      {result.get('policy_summary', '') or '—'}")
    print(f"Saturation:  {result.get('saturation', '') or 'UNKNOWN'}")
    print(f"Confidence:  {result.get('confidence', '')}")
    print(f"Qualifying:  {result.get('is_qualifying_paid', False)}")
    print(f"Reasons:     {', '.join(result.get('reasons', []))}")
    if result.get("evidence"):
        print("\nEvidence:")
        for e in result["evidence"]:
            print(f"  - {e['field']}: {e['value']} ({e['source']}) {e.get('evidence_text','')}")
    return 0


def cmd_discord_test(args: argparse.Namespace) -> int:
    settings = _build_settings(args)
    db = _build_db(settings)
    notifier = _build_notifier(settings, db)
    if not notifier.configured:
        print("[!] No Discord webhook URL configured. Set DISCORD_WEBHOOK_URL in .env")
        return 1
    ok, error = notifier.test()
    if ok:
        print("Discord webhook test successful.")
        return 0
    print(f"[!] Discord webhook test failed: {error}")
    return 1


def cmd_status(args: argparse.Namespace) -> int:
    settings = _build_settings(args)
    db = _build_db(settings)
    stats = db.stats()
    latest = db.latest_completed_run()
    notifier = _build_notifier(settings, db)

    print("Database")
    print(f"  Path:          {settings.database_abs_path}")
    print()
    print("Discovery")
    print(f"  Last discovery: {latest.started_at if latest else 'never'}")
    print()
    print("Programs")
    print(f"  Total:          {stats['total']}")
    print(f"  Verified:       {stats['verified']}")
    print(f"  Paid:           {stats['paid']}")
    print(f"  Self-hosted paid:{stats['self_hosted_paid']}")
    print(f"  Needs review:   {stats['needs_review']}")
    print(f"  Rejected:       {stats['rejected']}")
    print()
    print("Discord")
    print(f"  Status:         {'configured' if notifier.configured else 'not configured'}")
    print(f"  Enabled:        {settings.notifications_enabled}")
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    settings = _build_settings(args)
    db = _build_db(settings)
    programs = db.list_programs(needs_review=True, rejected=False, limit=args.limit or 50)
    if not programs:
        print("No programs awaiting review.")
        return 0
    for p in programs:
        print(f"Program:   {p.company_name or p.company_domain}")
        print(f"Reason:    {p.review_reason or 'incomplete evidence'}")
        print(f"URL:       {p.program_url}")
        ev = db.get_evidence(p.id or 0)
        if ev:
            print("Evidence:")
            for e in ev:
                print(f"  - {e.field}: {e.value}")
        print()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fahad0xfinder", description="Local self-hosted bug bounty discovery monitor")
    parser.add_argument("--version", action="version", version=f"fahad0xfinder {__version__}")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("discover", help="Run discovery")
    p.set_defaults(func=cmd_discover)

    p = sub.add_parser("verify", help="Verify existing programs")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("changes", help="Show recent changes")
    p.add_argument("--limit", type=int)
    p.set_defaults(func=cmd_changes)

    p = sub.add_parser("new", help="Show recently discovered programs")
    p.add_argument("--limit", type=int)
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("programs", help="Show stored programs")
    p.add_argument("--reward-type", dest="reward_type")
    p.add_argument("--hosting", dest="hosting")
    p.add_argument("--status", dest="status")
    p.add_argument("--confidence", dest="confidence")
    p.add_argument("--limit", type=int)
    p.set_defaults(func=cmd_programs)

    p = sub.add_parser("program", help="Analyze one program URL")
    p.add_argument("url")
    p.set_defaults(func=cmd_program)

    p = sub.add_parser("discord-test", help="Test Discord webhook")
    p.set_defaults(func=cmd_discord_test)

    p = sub.add_parser("status", help="Show summary status")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("review", help="Show programs awaiting manual review")
    p.add_argument("--limit", type=int)
    p.set_defaults(func=cmd_review)

    return parser


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
