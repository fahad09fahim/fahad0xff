"""Tests for change detection."""

from fahad0xfinder.changes.detector import detect_changes, describe_change
from fahad0xfinder.database.models import Program


def base_program(**overrides):
    p = Program(
        company_name="Example Corp",
        company_domain="example.com",
        program_name="Bug Bounty",
        program_url="https://example.com/bug-bounty",
        canonical_url="https://example.com/bug-bounty",
        status="ACTIVE",
        reward_type="PAID",
        minimum_reward=500,
        maximum_reward=5000,
        currency="USD",
        scope_summary="web application",
        submission_method="email",
        security_email="security@example.com",
        hall_of_fame_url="",
    )
    for k, v in overrides.items():
        setattr(p, k, v)
    return p


def test_reward_increase_detected():
    old = base_program(maximum_reward=5000)
    new = base_program(maximum_reward=10000)
    changes = detect_changes(old, new)
    assert any(c.field == "maximum_reward" and c.change_kind == "reward" for c in changes)


def test_no_change():
    old = base_program()
    new = base_program()
    assert detect_changes(old, new) == []


def test_status_change():
    old = base_program(status="ACTIVE")
    new = base_program(status="CLOSED")
    changes = detect_changes(old, new)
    assert any(c.field == "status" and c.change_kind == "status" for c in changes)


def test_eligibility_change():
    old = base_program(eligibility_summary="Worldwide")
    new = base_program(eligibility_summary="Country restrictions")
    changes = detect_changes(old, new)
    assert any(c.field == "eligibility_summary" and c.change_kind == "eligibility" for c in changes)


def test_policy_change():
    old = base_program(policy_summary="Safe harbor")
    new = base_program(policy_summary="Safe harbor; Disclosure terms")
    changes = detect_changes(old, new)
    assert any(c.field == "policy_summary" and c.change_kind == "policy" for c in changes)


def test_describe_reward_increase():
    old = base_program(maximum_reward=5000)
    new = base_program(maximum_reward=10000)
    change = [c for c in detect_changes(old, new) if c.field == "maximum_reward"][0]
    assert "increased" in describe_change(change)
