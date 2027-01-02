"""Tests for provenance-preserving catalogue and official-page comparisons."""

from app.services.conversation_opportunity_evidence_comparison import (
    build_conversation_opportunity_evidence_comparison,
)
from app.services.official_page_history import collect_official_evidence_from_history

CATALOGUE_URL = "https://provider.example.test/program?cohort=2027"


def _catalogue(**overrides):
    record = {
        "source_verification_status": "CATALOG_SOURCE_CLASSIFICATION",
        "source_item_id": "catalog:program-2027",
        "title": "Research Fellowship 2027",
        "publication_url": CATALOGUE_URL,
        "observed_at": "2027-01-01T08:00:00Z",
        "benin_specific_eligibility": "NOT_STATED",
        "benin_eligibility_evidence_status": "MISSING",
        "international_individual_eligibility": "EXPLICITLY_ALLOWED",
        "international_eligibility_evidence_status": "CONFIRMED",
        "funding_coverage": "PARTIAL_FUNDING_EXPLICIT",
        "funding_evidence_status": "CONFIRMED",
        "funding_benefits": ["Accommodation"],
    }
    record.update(overrides)
    return record


def _official(**overrides):
    record = {
        "provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
        "page_url": CATALOGUE_URL,
        "fetched_at": "2027-01-01T09:00:00Z",
        "catalogue_reference": {
            "source_item_id": "catalog:program-2027",
            "title": "Research Fellowship 2027",
            "publication_url": CATALOGUE_URL,
            "observed_at": "2027-01-01T08:00:00Z",
        },
        "field_statuses": [
            {
                "field_path": "eligibility.countries",
                "status": "MISSING",
                "evidence_status": "MISSING",
            },
            {
                "field_path": "application.deadline",
                "status": "CONFLICTING",
                "evidence_status": "CONTRADICTORY",
            },
        ],
        "facts": [
            {
                "field_path": "funding.description",
                "status": "EXPLICIT",
                "value": "USD 5,000 / month; stipend support stated",
                "source_url": CATALOGUE_URL,
                "observed_at": "2027-01-01T09:00:00Z",
                "locator": "Funding section",
                "evidence_status": "CONFIRMED",
            }
        ],
    }
    record.update(overrides)
    return record


def _history(catalogue=None, official=None):
    execution = {}
    if catalogue is not None:
        execution["catalog_opportunity_memory"] = [catalogue]
    if official is not None:
        execution["official_page_evidence"] = [official]
    return [execution]


def test_compares_only_exactly_linked_catalogue_and_official_snapshots():
    result = build_conversation_opportunity_evidence_comparison(
        "Compare cette fiche aux preuves officielles",
        _history(_catalogue(), _official()),
    )

    assert result is not None
    assert result["intent"] == "COMPARE_CATALOG_AND_OFFICIAL_EVIDENCE"
    assert result["result_summary"]["official_evidence_catalogue_links"] == 1
    assert "Research Fellowship 2027" in result["assistant_message"]
    assert "Admissibilité non précisée" in result["assistant_message"]
    assert "NOT_STATED" not in result["assistant_message"]
    assert "USD 5,000 / month; stipend support stated" in result["assistant_message"]
    assert "contradictoires sur la page contrôlée" in result["assistant_message"]
    assert (
        "ne modifie pas automatiquement la classification"
        in result["assistant_message"]
    )
    assert result["result_summary"]["new_search_performed"] is False


def test_does_not_attach_official_page_to_a_different_catalogue_url():
    unrelated = _official(
        page_url="https://provider.example.test/other-program",
        facts=[
            {
                "field_path": "funding.description",
                "status": "EXPLICIT",
                "value": "Funding facts for another program.",
                "source_url": "https://provider.example.test/other-program",
                "observed_at": "2027-01-01T09:00:00Z",
                "locator": "Funding section",
                "evidence_status": "CONFIRMED",
            }
        ],
    )
    result = build_conversation_opportunity_evidence_comparison(
        "Compare cette fiche aux preuves officielles",
        _history(_catalogue(), unrelated),
    )

    assert result is not None
    assert result["result_summary"]["official_evidence_catalogue_links"] == 0
    assert result["result_summary"]["independent_official_evidence_sources"] == 1
    assert "Aucun contrôle officiel conservé n’est relié" in result["assistant_message"]
    assert "Contrôles officiels indépendants" in result["assistant_message"]
    assert (
        "Cette source n’est attribuée à aucune fiche catalogue"
        in result["assistant_message"]
    )


def test_does_not_attach_reference_to_catalogue_id_not_in_conversation_memory():
    official = _official(
        catalogue_reference={
            "source_item_id": "catalog:deleted-or-other-user-record",
            "title": "Unrelated record",
            "publication_url": CATALOGUE_URL,
            "observed_at": "2027-01-01T08:00:00Z",
        }
    )
    result = build_conversation_opportunity_evidence_comparison(
        "Compare cette fiche aux preuves officielles",
        _history(_catalogue(), official),
    )

    assert result is not None
    assert result["result_summary"]["official_evidence_catalogue_links"] == 0
    assert result["result_summary"]["independent_official_evidence_sources"] == 1


def test_drops_malformed_or_mismatched_saved_catalogue_reference():
    official = _official(
        catalogue_reference={
            "source_item_id": "catalog:program-2027",
            "title": "Research Fellowship 2027",
            "publication_url": "https://provider.example.test/different-url",
            "observed_at": "2027-01-01T08:00:00Z",
        }
    )

    collected = collect_official_evidence_from_history(_history(official=official))

    assert len(collected) == 1
    assert "catalogue_reference" not in collected[0]


def test_official_and_catalogue_only_memories_are_reported_without_fabricating_pairs():
    result = build_conversation_opportunity_evidence_comparison(
        "Compare la fiche et les preuves officielles",
        _history(_catalogue(), _official(page_url="https://another.example.test/page")),
    )

    assert result is not None
    assert result["result_summary"]["official_evidence_catalogue_links"] == 0
    assert "ne désigne" not in result["assistant_message"]
    assert "aucune fiche catalogue correspondante" in result["assistant_message"]


def test_new_search_request_is_not_intercepted_as_memory_comparison():
    result = build_conversation_opportunity_evidence_comparison(
        "Trouve d'autres bourses et compare leurs preuves officielles",
        _history(_catalogue(), _official()),
    )

    assert result is None


def test_unrelated_comparisons_are_not_intercepted():
    result = build_conversation_opportunity_evidence_comparison(
        "Compare Python et Java",
        _history(_catalogue(), _official()),
    )

    assert result is None
