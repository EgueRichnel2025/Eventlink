"""Tests for the strict EventLink-side allowlist of compact funding facts."""

import pytest

from app.services.official_funding_evidence import is_compact_official_funding_value


@pytest.mark.parametrize(
    "value",
    [
        "USD 5,000.50 / month",
        "EUR 1,500 / year",
        "FCFA 500,000 / month",
        "XOF 250000",
        "$ 800 / week",
        "full funding stated",
        "partial funding stated",
        "tuition support stated",
        "stipend support stated",
        "travel support stated",
        "accommodation support stated",
        "insurance support stated",
        "USD 5,000 / month; tuition support stated; stipend support stated",
    ],
)
def test_accepts_only_allowlisted_compact_financial_values(value: str) -> None:
    assert is_compact_official_funding_value(value) is True


@pytest.mark.parametrize(
    "value",
    [
        "A comprehensive support package is provided to selected fellows.",
        "Fully funded programme with USD 5,000 per month for selected candidates.",
        "This award includes full tuition, housing and travel costs.",
        "USD 5,000 per month; other benefits may apply.",
        "No funding is guaranteed.",
        "application requirements",
        "full funding stated; private prose appended",
        "",
        "   ",
    ],
)
def test_rejects_source_prose_or_unrecognized_funding_phrases(value: str) -> None:
    assert is_compact_official_funding_value(value) is False


def test_rejects_compact_projection_values_over_the_upstream_contract_limit() -> None:
    assert is_compact_official_funding_value("x" * 241) is False
