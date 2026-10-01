"""Tests for the third-party platform dataset normalizers."""

from fahad0xfinder.discovery.dataset import (
    _normalize_bugcrowd,
    _normalize_hackerone,
    _normalize_intigriti,
    _normalize_yeswehack,
)


def test_hackerone_offers_bounties():
    dp = _normalize_hackerone(
        {"name": "Acme", "url": "https://hackerone.com/acme", "offers_bounties": True, "submission_state": "open"},
        "src",
    )
    assert dp.platform == "HackerOne"
    assert dp.reward_type == "PAID"
    assert dp.status == "ACTIVE"


def test_hackerone_vdp():
    dp = _normalize_hackerone(
        {"name": "Acme VDP", "url": "https://hackerone.com/acme", "offers_bounties": False, "offers_swag": False},
        "src",
    )
    assert dp.reward_type == "VDP"


def test_bugcrowd_payout():
    dp = _normalize_bugcrowd({"name": "CoinDesk", "url": "https://bugcrowd.com/x", "max_payout": 7500}, "src")
    assert dp.platform == "Bugcrowd"
    assert dp.reward_type == "PAID"
    assert dp.max_reward == 7500


def test_intigriti_rewards_and_status():
    dp = _normalize_intigriti(
        {"name": "ADAC", "url": "https://www.intigriti.com/programs/adac/detail", "min_bounty": 50, "max_bounty": 5000, "status": "open"},
        "src",
    )
    assert dp.platform == "Intigriti"
    assert dp.min_reward == 50
    assert dp.max_reward == 5000
    assert dp.status == "ACTIVE"


def test_yeswehack_url_constructed():
    dp = _normalize_yeswehack({"id": "outscale", "name": "3DS OUTSCALE", "min_bounty": 50, "max_bounty": 5000, "disabled": False}, "src")
    assert dp.url == "https://yeswehack.com/programs/outscale"
    assert dp.platform == "YesWeHack"
