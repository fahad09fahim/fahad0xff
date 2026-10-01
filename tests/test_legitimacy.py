"""Tests for third-party platform classification."""

from fahad0xfinder.verification.legitimacy import classify
from fahad0xfinder.verification.platform import PlatformInfo, detect_platform
from fahad0xfinder.verification.organization import OrganizationInfo
from fahad0xfinder.extraction.program import ProgramExtraction


def _ex(reward_type="PAID", max_reward=5000, submission="form"):
    return ProgramExtraction(reward_type=reward_type, maximum_reward=max_reward, submission_method=submission)


def test_third_party_is_not_rejected():
    ex = _ex()
    platform = PlatformInfo(hosting_type="THIRD_PARTY", platform="HackerOne")
    org = OrganizationInfo()
    c = classify(ex, platform, org, "ACTIVE")
    assert c.rejected is False
    assert c.is_qualifying_paid is False
    assert c.reward_type == "PAID"
    assert c.confidence in ("MEDIUM", "LOW")


def test_detect_hackerone_platform_name():
    info = detect_platform("https://hackerone.com/acme")
    assert info.platform == "HackerOne"
    assert info.hosting_type == "THIRD_PARTY"
