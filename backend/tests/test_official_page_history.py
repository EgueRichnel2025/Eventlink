"""Tests for governance-bounded Akin official-page history snapshots."""

import pytest
from app.services.official_page_history import (
    project_official_page_evidence_for_history,
)

PROVIDER_ID = "01a2b801-67ad-7476-8a49-deb5da6da4ac"
PAGE_URL = "https://provider.example.test/fellowship?cohort=2027"


def _result() -> dict:
    return {
        "source_item_id": "web-search:source-1:tavily-search-v1:abc123",
        "title": "Transient title must not be persisted",
        "publication_url": "https://search-result.example.test/redirect",
        "search_excerpt": "Transient excerpt must not be persisted",
        "discovery_family": "general_web",
        "official_page_inspection_status": "INSPECTED",
        "official_page_storage_allowed": True,
        "official_page_reporting_allowed": True,
        "official_page_provider_source_id": PROVIDER_ID,
        "official_page_url": PAGE_URL,
        "official_page_fetched_at": "2027-01-01T08:05:00Z",
        "official_page_field_statuses": [
            {
                "field_path": "funding.description",
                "status": "EXPLICIT",
                "reason": "Raw source prose must not be retained in field status.",
                "evidence_status": "CONFIRMED",
            },
            {
                "field_path": "eligibility.countries",
                "status": "MISSING",
                "reason": "No country list was found.",
                "evidence_status": "MISSING",
            },
        ],
        "official_page_facts": [
            {
                "field_path": "funding.description",
                "status": "EXPLICIT",
                "value": "USD 5,000 / month; stipend support stated",
                "source_url": PAGE_URL,
                "observed_at": "2027-01-01T08:05:00Z",
                "locator": "body_text",
                "evidence_status": "CONFIRMED",
            }
        ],
        "official_page_source_conflicts": [
            {
                "existing_record_value": "Do not persist conflict context from another source."
            }
        ],
    }


def test_projects_only_governed_official_facts_for_persistent_history() -> None:
    result = _result()

    projected = project_official_page_evidence_for_history(result)

    assert projected == {
        "provider_source_id": PROVIDER_ID,
        "page_url": PAGE_URL,
        "fetched_at": "2027-01-01T08:05:00Z",
        "field_statuses": [
            {
                "field_path": "funding.description",
                "status": "EXPLICIT",
                "evidence_status": "CONFIRMED",
            },
            {
                "field_path": "eligibility.countries",
                "status": "MISSING",
                "evidence_status": "MISSING",
            },
        ],
        "facts": [
            {
                "field_path": "funding.description",
                "status": "EXPLICIT",
                "value": "USD 5,000 / month; stipend support stated",
                "source_url": PAGE_URL,
                "observed_at": "2027-01-01T08:05:00Z",
                "locator": "body_text",
                "evidence_status": "CONFIRMED",
            }
        ],
    }
    assert "title" not in projected
    assert "publication_url" not in projected
    assert "search_excerpt" not in projected
    assert "official_page_source_conflicts" not in projected
    assert "Raw source prose" not in repr(projected)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("official_page_storage_allowed", False),
        ("official_page_reporting_allowed", False),
        ("official_page_inspection_status", "REPORTING_NOT_APPROVED"),
        ("source_item_id", "catalog:approved-record"),
    ],
)
def test_does_not_persist_evidence_when_any_governance_gate_is_missing(
    key: str, value: object
) -> None:
    result = _result()
    result[key] = value
    assert project_official_page_evidence_for_history(result) is None


def test_rejects_invalid_provider_id_or_non_https_official_page() -> None:
    result = _result()
    result["official_page_provider_source_id"] = "not-a-uuid"
    assert project_official_page_evidence_for_history(result) is None

    result = _result()
    result["official_page_url"] = "http://provider.example.test/fellowship"
    assert project_official_page_evidence_for_history(result) is None


def test_excludes_facts_attributed_to_another_page_and_keeps_safe_field_statuses() -> (
    None
):
    result = _result()
    result["official_page_facts"][0]["source_url"] = (
        "https://attacker.example.test/fake"
    )

    projected = project_official_page_evidence_for_history(result)

    assert projected is not None
    assert projected["facts"] == []
    assert [entry["field_path"] for entry in projected["field_statuses"]] == [
        "funding.description",
        "eligibility.countries",
    ]


def test_rejects_raw_financial_prose_even_when_upstream_flags_claim_approval() -> None:
    result = _result()
    result["official_page_facts"][0]["value"] = (
        "A comprehensive award package is available for outstanding researchers."
    )

    projected = project_official_page_evidence_for_history(result)

    assert projected is not None
    assert projected["facts"] == []
    assert projected["field_statuses"][0]["evidence_status"] == "CONFIRMED"


def test_omits_unbounded_invalid_records_and_ignores_unknown_field_paths() -> None:
    result = _result()
    result["official_page_field_statuses"].append(
        {"field_path": "eligibility.private_notes", "status": "EXPLICIT"}
    )
    result["official_page_facts"].append(
        {
            "field_path": "eligibility.private_notes",
            "status": "EXPLICIT",
            "value": "secret",
            "source_url": PAGE_URL,
            "observed_at": "2027-01-01T08:05:00Z",
            "locator": "body_text",
        }
    )
    result["official_page_facts"].append(
        {
            "field_path": "opportunity.location",
            "status": "EXPLICIT",
            "value": "Wrong page fact",
            "source_url": "https://another.example.test/",
            "observed_at": "invalid",
            "locator": "body_text",
        }
    )

    projected = project_official_page_evidence_for_history(result)

    assert projected is not None
    assert len(projected["facts"]) == 1
    assert all(
        item["field_path"] != "eligibility.private_notes"
        for item in projected["field_statuses"]
    )


def test_projection_keeps_only_a_catalogue_reference_with_an_identical_page_url():
    result = _result()
    reference = {
        "source_item_id": "catalog:approved-fellowship",
        "title": "Approved fellowship",
        "publication_url": "https://PROVIDER.example.test:443/fellowship?cohort=2027#section",
        "observed_at": "2027-01-01T08:00:00Z",
    }

    projected = project_official_page_evidence_for_history(
        result, catalogue_reference=reference
    )

    assert projected is not None
    assert projected["catalogue_reference"] == {
        "source_item_id": "catalog:approved-fellowship",
        "title": "Approved fellowship",
        "publication_url": reference["publication_url"],
        "observed_at": "2027-01-01T08:00:00Z",
    }


def test_projection_omits_catalogue_reference_when_page_urls_are_different():
    projected = project_official_page_evidence_for_history(
        _result(),
        catalogue_reference={
            "source_item_id": "catalog:other-record",
            "title": "Other record",
            "publication_url": "https://provider.example.test/another-program",
            "observed_at": "2027-01-01T08:00:00Z",
        },
    )

    assert projected is not None
    assert "catalogue_reference" not in projected


def _history_entry(fetched_at: str, value: str | None) -> dict:
    facts = []
    statuses = [
        {
            "field_path": "funding.description",
            "status": "EXPLICIT" if value else "MISSING",
            "evidence_status": "CONFIRMED" if value else "MISSING",
        }
    ]
    if value:
        facts.append(
            {
                "field_path": "funding.description",
                "status": "EXPLICIT",
                "value": value,
                "source_url": PAGE_URL,
                "observed_at": fetched_at,
                "locator": "body_text",
                "evidence_status": "CONFIRMED",
            }
        )
    return {
        "provider_source_id": PROVIDER_ID,
        "page_url": PAGE_URL,
        "fetched_at": fetched_at,
        "facts": facts,
        "field_statuses": statuses,
    }


def test_official_evidence_history_reports_changed_values_without_claiming_live_change() -> (
    None
):
    from app.services.official_page_history import (
        build_official_evidence_change_history,
    )

    execution_history = [
        {
            "official_page_evidence": [
                _history_entry("2026-12-01T08:00:00Z", "USD 5,000 / month")
            ]
        },
        {
            "official_page_evidence": [
                _history_entry("2027-01-01T08:00:00Z", "USD 6,000 / month")
            ]
        },
    ]

    result = build_official_evidence_change_history(
        "Qu'est-ce qui a changé depuis le dernier contrôle ?", execution_history
    )

    assert result is not None
    assert result["intent"] == "REVIEW_OFFICIAL_EVIDENCE_HISTORY"
    assert result["result_summary"]["official_evidence_pages_compared"] == 1
    assert result["result_summary"]["new_search_performed"] is False
    assert "USD 5,000 / month" in result["assistant_message"]
    assert "USD 6,000 / month" in result["assistant_message"]
    assert "pas nécessairement une modification certaine" in result["assistant_message"]
    timeline = result["result_summary"]["official_evidence_history_timeline"]
    assert timeline[0]["changes"][0]["kind"] == "changed"
    assert timeline[0]["changes"][0]["previous"] == "USD 5,000 / month"
    assert timeline[0]["changes"][0]["latest"] == "USD 6,000 / month"


def test_official_evidence_history_does_not_call_a_missing_field_removed() -> None:
    from app.services.official_page_history import (
        build_official_evidence_change_history,
    )

    execution_history = [
        {
            "official_page_evidence": [
                _history_entry("2026-12-01T08:00:00Z", "USD 5,000 / month")
            ]
        },
        {"official_page_evidence": [_history_entry("2027-01-01T08:00:00Z", None)]},
    ]

    result = build_official_evidence_change_history(
        "Montre l'historique des changements", execution_history
    )

    assert result is not None
    assert (
        "champ non retrouvé dans le dernier instantané" in result["assistant_message"]
    )
    assert "sans preuve de suppression" in result["assistant_message"]


def test_official_evidence_history_requires_same_provider_and_exact_page() -> None:
    from app.services.official_page_history import (
        build_official_evidence_change_history,
    )

    first = _history_entry("2026-12-01T08:00:00Z", "USD 5,000 / month")
    second = _history_entry("2027-01-01T08:00:00Z", "USD 6,000 / month")
    second["page_url"] = "https://provider.example.test/another-page"
    second["facts"][0]["source_url"] = second["page_url"]
    execution_history = [
        {"official_page_evidence": [first]},
        {"official_page_evidence": [second]},
    ]

    assert (
        build_official_evidence_change_history(
            "Compare les versions de la page officielle", execution_history
        )
        is None
    )


def test_official_evidence_history_does_not_intercept_new_search_requests() -> None:
    from app.services.official_page_history import (
        build_official_evidence_change_history,
    )

    execution_history = [
        {
            "official_page_evidence": [
                _history_entry("2026-12-01T08:00:00Z", "USD 5,000 / month")
            ]
        },
        {
            "official_page_evidence": [
                _history_entry("2027-01-01T08:00:00Z", "USD 6,000 / month")
            ]
        },
    ]

    assert (
        build_official_evidence_change_history(
            "Trouve d'autres bourses et compare les versions", execution_history
        )
        is None
    )
