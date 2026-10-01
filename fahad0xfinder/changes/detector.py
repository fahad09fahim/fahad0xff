"""Meaningful change detection between old and new program states."""

from __future__ import annotations

from datetime import datetime, timezone

from ..database.models import Program, ProgramChange

# field -> change_kind used for classification and notifications.
_FIELD_KINDS = {
    "minimum_reward": "reward",
    "maximum_reward": "reward",
    "currency": "reward",
    "reward_type": "reward",
    "scope_summary": "scope",
    "status": "status",
    "submission_method": "reporting",
    "security_email": "reporting",
    "hall_of_fame_url": "policy",
    "eligibility_summary": "eligibility",
    "policy_summary": "policy",
    "company_name": "policy",
    "program_name": "policy",
}

# Which fields are compared (in a stable order for deterministic output).
_COMPARED_FIELDS = [
    "status",
    "reward_type",
    "minimum_reward",
    "maximum_reward",
    "currency",
    "scope_summary",
    "eligibility_summary",
    "policy_summary",
    "submission_method",
    "security_email",
    "hall_of_fame_url",
    "company_name",
    "program_name",
]

_REWARD_LABELS = {"minimum_reward": "Minimum reward", "maximum_reward": "Maximum reward"}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _format_value(field: str, value) -> str:
    if value is None or value == "":
        return "—"
    if field in ("minimum_reward", "maximum_reward") and isinstance(value, int):
        return f"${value:,}"
    return str(value)


def detect_changes(old: Program, new: Program) -> list[ProgramChange]:
    changes: list[ProgramChange] = []
    for field in _COMPARED_FIELDS:
        old_val = getattr(old, field, None)
        new_val = getattr(new, field, None)
        if old_val == new_val:
            continue
        # Ignore transitions to/from empty for non-critical fields to reduce noise.
        if field not in ("status", "reward_type", "maximum_reward", "minimum_reward"):
            if (old_val in (None, "") and new_val in (None, "")):
                continue
        changes.append(
            ProgramChange(
                program_id=new.id or 0,
                field=field,
                previous_value=_format_value(field, old_val),
                current_value=_format_value(field, new_val),
                detected_at=_now(),
                change_kind=_FIELD_KINDS.get(field, "policy"),
            )
        )
    return changes


def _parse_amount(value: str) -> int:
    try:
        return int(value.replace("$", "").replace(",", "").replace(" ", ""))
    except ValueError:
        return 0


def describe_change(change: ProgramChange) -> str:
    """Short human-readable description for alerts."""
    field = change.field
    label = _REWARD_LABELS.get(field, field.replace("_", " ").capitalize())
    prev = change.previous_value
    cur = change.current_value
    if field in ("minimum_reward", "maximum_reward"):
        direction = "increased" if _parse_amount(cur) > _parse_amount(prev) else "decreased"
        return f"{label} {direction}"
    if field == "status":
        return "Program status changed"
    if field == "scope_summary":
        return "Scope changed"
    if field == "eligibility_summary":
        return "Eligibility changed"
    if field == "policy_summary":
        return "Disclosure/policy terms changed"
    if field == "submission_method":
        return "Reporting method changed"
    if field == "security_email":
        return "Security contact changed"
    if field == "reward_type":
        return "Reward type changed"
    return f"{label} changed"
