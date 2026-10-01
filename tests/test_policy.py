"""Tests for eligibility and disclosure-policy extraction."""

from fahad0xfinder.extraction.policy import extract_eligibility, extract_policy


def test_eligibility_worldwide():
    summary, evidence = extract_eligibility("Program is open to researchers worldwide.")
    assert "Worldwide" in summary


def test_eligibility_country_restriction():
    summary, _ = extract_eligibility("Not open to residents of sanctioned countries.")
    assert "Country restrictions" in summary


def test_eligibility_age():
    summary, _ = extract_eligibility("Researchers must be at least 18 years old.")
    assert "Age requirement" in summary


def test_eligibility_none():
    summary, _ = extract_eligibility("We reward security researchers.")
    assert summary == ""


def test_policy_safe_harbor_and_disclosure():
    text = "We offer safe harbor and a coordinated disclosure policy with a 90-day timeline."
    summary, _ = extract_policy(text)
    assert "Safe harbor" in summary
    assert "Disclosure terms" in summary


def test_policy_none():
    summary, _ = extract_policy("Thank you for your interest.")
    assert summary == ""
