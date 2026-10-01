"""Legitimacy classification: paid vs VDP vs swag/HoF, confidence, review."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..database.models import (
    CONFIDENCE_HIGH,
    CONFIDENCE_LOW,
    CONFIDENCE_MEDIUM,
    CONFIDENCE_NEEDS_REVIEW,
    HOSTING_SELF_HOSTED,
    REWARD_PAID,
    REWARD_UNKNOWN,
    STATUS_ACTIVE,
)
from ..extraction.program import ProgramExtraction
from .organization import OrganizationInfo
from .platform import PlatformInfo


@dataclass
class Classification:
    reward_type: str = REWARD_UNKNOWN
    confidence: str = CONFIDENCE_LOW
    needs_review: bool = False
    review_reason: str = ""
    rejected: bool = False
    reject_reason: str = ""
    reasons: list[str] = field(default_factory=list)
    is_qualifying_paid: bool = False


def classify(
    extraction: ProgramExtraction,
    platform: PlatformInfo,
    org: OrganizationInfo,
    status: str,
) -> Classification:
    c = Classification()
    c.reward_type = extraction.reward_type

    # --- Third-party platform: stored for reference, never in the self-hosted
    # paid pipeline. We still extract reward/status but do not reject it (it is
    # a valid program, just hosted elsewhere).
    if platform.hosting_type != HOSTING_SELF_HOSTED:
        c.reasons.append(f"Third-party platform: {platform.platform}")
        if extraction.reward_type == REWARD_PAID and extraction.maximum_reward is not None:
            c.confidence = CONFIDENCE_MEDIUM
            c.reasons.append("Explicit monetary rewards listed on platform page")
        elif extraction.reward_type == REWARD_PAID:
            c.confidence = CONFIDENCE_LOW
            c.reasons.append("Monetary reward hinted but not fully verifiable")
        else:
            c.confidence = CONFIDENCE_LOW
            c.reasons.append(f"Reward type: {extraction.reward_type}")
        c.is_qualifying_paid = False
        return c

    # --- Hard rejections (self-hosted only) ---------------------------------
    if not org.official_domain:
        c.rejected = True
        c.reject_reason = "No official domain could be determined"
        c.reasons.append("No official domain")
        return c

    if not org.verified:
        c.rejected = True
        c.reject_reason = "Organization identity could not be established"
        c.reasons.append("Organization identity not established")
        return c

    # --- Non-paid / downgrade ------------------------------------------------
    if c.reward_type != REWARD_PAID:
        c.rejected = True
        c.reject_reason = f"Not a paid bounty (reward_type={c.reward_type})"
        c.reasons.append(f"No monetary reward ({c.reward_type})")
        return c

    if extraction.maximum_reward is None and extraction.minimum_reward is None:
        c.rejected = True
        c.reject_reason = "Reward claim could not be verified"
        c.reasons.append("Reward values unverifiable")
        return c

    if not extraction.submission_method and not extraction.security_email:
        c.needs_review = True
        c.review_reason = "No reporting mechanism found"
        c.reasons.append("Missing reporting mechanism")
    else:
        c.reasons.append("Reporting mechanism present")

    # --- Confidence ----------------------------------------------------------
    checks = {
        "official_domain": bool(org.official_domain),
        "active_page": status == STATUS_ACTIVE or bool(extraction.text),
        "explicit_rewards": c.reward_type == REWARD_PAID and (extraction.maximum_reward is not None),
        "reporting_method": bool(extraction.submission_method or extraction.security_email),
        "self_hosted": platform.hosting_type == HOSTING_SELF_HOSTED,
    }
    passed = sum(1 for v in checks.values() if v)
    c.reasons.append(f"Confidence checks passed: {passed}/{len(checks)}")

    if c.needs_review:
        c.confidence = CONFIDENCE_NEEDS_REVIEW
    elif passed == len(checks):
        c.confidence = CONFIDENCE_HIGH
    elif passed >= 4:
        c.confidence = CONFIDENCE_MEDIUM
    else:
        c.confidence = CONFIDENCE_LOW

    # Medium/low confidence but paid & self-hosted still surface for review.
    if c.confidence in (CONFIDENCE_LOW,) and not c.needs_review:
        c.needs_review = True
        c.review_reason = "Low confidence: insufficient verification signals"
        c.confidence = CONFIDENCE_NEEDS_REVIEW

    c.is_qualifying_paid = (
        c.reward_type == REWARD_PAID
        and platform.hosting_type == HOSTING_SELF_HOSTED
        and status == STATUS_ACTIVE
        and not c.needs_review
        and c.confidence in (CONFIDENCE_HIGH, CONFIDENCE_MEDIUM)
    )
    return c
