"""Tests for reward extraction and classification."""

from fahad0xfinder.extraction.rewards import extract_rewards


def test_single_amount():
    info = extract_rewards("We pay $500 per valid report.")
    assert info.reward_type == "PAID"
    assert info.minimum_reward == 500
    assert info.maximum_reward == 500
    assert info.currency == "USD"


def test_range():
    info = extract_rewards("Rewards range from $500-$5000.")
    assert info.reward_type == "PAID"
    assert info.minimum_reward == 500
    assert info.maximum_reward == 5000


def test_up_to():
    info = extract_rewards("Earn up to $10,000 for critical bugs.")
    assert info.reward_type == "PAID"
    assert info.maximum_reward == 10000


def test_euro():
    info = extract_rewards("Payouts start at €1,000.")
    assert info.reward_type == "PAID"
    assert info.minimum_reward == 1000
    assert info.currency == "EUR"


def test_severity_table():
    text = "Low: $100, Medium: $500, High: $2,000, Critical: $10,000"
    info = extract_rewards(text)
    assert info.reward_type == "PAID"
    assert info.minimum_reward == 100
    assert info.maximum_reward == 10000
    assert "Critical" in info.severity_rewards


def test_no_reward_vdp():
    info = extract_rewards("This program offers no monetary reward.")
    assert info.reward_type == "VDP"


def test_hall_of_fame():
    info = extract_rewards("Researchers are listed in our hall of fame.")
    assert info.reward_type == "HALL_OF_FAME"


def test_swag():
    info = extract_rewards("Get free swag and stickers.")
    assert info.reward_type == "SWAG"


def test_unknown():
    info = extract_rewards("")
    assert info.reward_type == "UNKNOWN"
