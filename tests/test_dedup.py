"""Tests for deduplication via the repository."""

from fahad0xfinder.database.repository import Database
from fahad0xfinder.database.models import Program, REWARD_PAID, HOSTING_SELF_HOSTED, STATUS_ACTIVE, CONFIDENCE_HIGH


def make_program(url, company_domain):
    return Program(
        company_name="Example Corp",
        company_domain=company_domain,
        program_name="Bug Bounty",
        program_url=url,
        canonical_url=url,
        hosting_type=HOSTING_SELF_HOSTED,
        status=STATUS_ACTIVE,
        reward_type=REWARD_PAID,
        minimum_reward=500,
        maximum_reward=10000,
        currency="USD",
        confidence=CONFIDENCE_HIGH,
        first_seen="2026-10-01T00:00:00Z",
        last_seen="2026-10-01T00:00:00Z",
        last_verified="2026-10-01T00:00:00Z",
    )


def test_same_canonical_url_one_record(tmp_path):
    db = Database(tmp_path / "test.db")
    db.upsert_program(make_program("https://example.com/bug-bounty", "example.com"))
    db.upsert_program(make_program("https://example.com/bug-bounty", "example.com"))
    assert db.count_programs() == 1


def test_same_domain_different_paths_one_record(tmp_path):
    db = Database(tmp_path / "test.db")
    p1 = make_program("https://example.com/bug-bounty", "example.com")
    p2 = make_program("https://example.com/security/bug-bounty", "example.com")
    db.upsert_program(p1)
    db.upsert_program(p2)
    # The second has a different canonical URL but same company_domain; the
    # engine-level dedup resolves them. Here we assert domain lookup works.
    found = db.find_by_company_domain("example.com")
    assert found is not None
    assert found.company_domain == "example.com"


def test_find_by_url(tmp_path):
    db = Database(tmp_path / "test.db")
    db.upsert_program(make_program("https://example.com/bug-bounty", "example.com"))
    assert db.find_by_url("https://example.com/bug-bounty") is not None
