"""Tests for lower-saturation signal computation."""

from fahad0xfinder.verification.saturation import compute_saturation


def test_low_saturation_self_hosted_recent():
    level, evidence = compute_saturation(
        hosting_type="SELF_HOSTED", recently_launched=True, hall_of_fame_url="", scope_summary="web application"
    )
    assert level == "LOW_SATURATION"
    assert any("Self-hosted" in e.value for e in evidence)
    assert any("Recently launched" in e.value for e in evidence)


def test_unknown_when_third_party_and_mature():
    level, _ = compute_saturation(
        hosting_type="THIRD_PARTY", recently_launched=False, hall_of_fame_url="https://x.com/hof", scope_summary="api, mobile, web, cloud, hardware"
    )
    assert level == "UNKNOWN"


def test_single_signal_is_unknown():
    level, _ = compute_saturation(
        hosting_type="SELF_HOSTED", recently_launched=False, hall_of_fame_url="https://x.com/hof", scope_summary="api, mobile, web, cloud"
    )
    assert level == "UNKNOWN"
