"""Lower researcher-saturation signals.

These are *observable hints*, not measured facts. A self-hosted program that is
recently launched, has no public Hall of Fame, and exposes a narrow scope is
plausibly less saturated with competing researchers — but we label it as a
signal, never a guaranteed truth.
"""

from __future__ import annotations

from ..database.models import Evidence, HOSTING_SELF_HOSTED

# A program launched within this many days is considered "recently launched".
RECENT_LAUNCH_DAYS = 180


def compute_saturation(
    hosting_type: str,
    recently_launched: bool,
    hall_of_fame_url: str,
    scope_summary: str,
    source_url: str = "",
) -> tuple[str, list[Evidence]]:
    """Return (saturation_level, evidence).

    level is "LOW_SATURATION" when at least two credible signals are present,
    otherwise "UNKNOWN".
    """
    signals: list[str] = []

    if hosting_type == HOSTING_SELF_HOSTED:
        signals.append("Self-hosted (less visible than third-party listings)")
    if recently_launched:
        signals.append("Recently launched (fewer researchers likely aware)")
    if not hall_of_fame_url:
        signals.append("No public Hall of Fame / acknowledgments found")
    if scope_summary:
        asset_count = scope_summary.count(",") + 1
        if asset_count <= 2:
            signals.append("Narrow scope (few asset types)")

    level = "LOW_SATURATION" if len(signals) >= 2 else "UNKNOWN"
    evidence: list[Evidence] = []
    for signal in signals:
        evidence.append(
            Evidence(field="saturation_signal", value=signal, source=source_url, evidence_text=signal)
        )
    return level, evidence
