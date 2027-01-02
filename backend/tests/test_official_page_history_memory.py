from uuid import uuid4

from app.services.official_page_history import (
    build_official_evidence_follow_up,
    collect_official_evidence_from_history,
)

PROVIDER_ID = "01a2b801-67ad-7476-8a49-deb5da6da4ac"
PAGE_URL = "https://provider.example.test/program"


def _snapshot(**overrides):
    item = {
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
                "field_path": "application.deadline",
                "status": "MISSING",
                "evidence_status": "MISSING",
            },
        ],
        "facts": [
            {
                "field_path": "funding.description",
                "status": "EXPLICIT",
                "value": "Monthly stipend includes accommodation support.",
                "source_url": PAGE_URL,
                "observed_at": "2027-01-01T08:05:00Z",
                "locator": "Official funding section",
                "evidence_status": "CONFIRMED",
            }
        ],
    }
    item.update(overrides)
    return item


def test_collects_only_recent_structurally_valid_governed_history():
    valid = _snapshot()
    invalid = _snapshot(provider_source_id="not-a-provider-uuid")
    history = [
        {"official_page_evidence": [valid, invalid]},
        {"results": [{"title": "Transient web title"}]},
    ]

    collected = collect_official_evidence_from_history(history)

    assert len(collected) == 1
    assert collected[0]["facts"][0]["value"] == (
        "Monthly stipend includes accommodation support."
    )
    assert "Transient web title" not in repr(collected)
    assert "locator" not in repr(collected)


def test_follow_up_reuses_saved_funding_evidence_without_search():
    response = build_official_evidence_follow_up(
        "Et pour le logement ?", [{"official_page_evidence": [_snapshot()]}]
    )

    assert response is not None
    assert response["intent"] == "REFERENCE_PRIOR_OFFICIAL_EVIDENCE"
    assert response["result_summary"]["new_search_performed"] is False
    assert "accommodation support" in response["assistant_message"]
    assert PAGE_URL in response["assistant_message"]
    assert "2027-01-01" in response["assistant_message"]


def test_reports_missing_field_without_inventing_a_value():
    snapshot = _snapshot(facts=[])
    response = build_official_evidence_follow_up(
        "Et la date limite ?", [{"official_page_evidence": [snapshot]}]
    )

    assert response is not None
    assert "ne précisait pas cet élément" in response["assistant_message"]
    assert "date" in response["assistant_message"].lower()


def test_new_search_request_does_not_reuse_old_conversation_evidence():
    response = build_official_evidence_follow_up(
        "Trouve d'autres bourses avec logement",
        [{"official_page_evidence": [_snapshot()]}],
    )

    assert response is None


def test_unrelated_message_does_not_trigger_evidence_memory():
    response = build_official_evidence_follow_up(
        "Explique-moi les conditions d'admission universitaire",
        [{"official_page_evidence": [_snapshot()]}],
    )

    assert response is None


def test_mid_sentence_conjunction_does_not_trigger_conversation_memory():
    response = build_official_evidence_follow_up(
        "Je veux une bourse et je suis étudiant",
        [{"official_page_evidence": [_snapshot()]}],
    )

    assert response is None


def test_follow_up_can_explicitly_refer_to_the_previous_scholarship():
    response = build_official_evidence_follow_up(
        "Et la bourse ?", [{"official_page_evidence": [_snapshot()]}]
    )

    assert response is not None
    assert "Financement et avantages" in response["assistant_message"]


def test_stale_official_observation_is_never_presented_as_current():
    fact = _snapshot()["facts"][0] | {"evidence_status": "STALE"}
    snapshot = _snapshot(
        fetched_at="2026-11-01T08:05:00Z",
        facts=[fact],
    )
    response = build_official_evidence_follow_up(
        "Et pour le financement ?", [{"official_page_evidence": [snapshot]}]
    )

    assert response is not None
    assert "Contrôle ancien" in response["assistant_message"]
    assert "information signalée comme ancienne" in response["assistant_message"]


def test_contradictory_observation_remains_marked_as_a_conflict():
    fact = _snapshot()["facts"][0] | {"evidence_status": "CONTRADICTORY"}
    snapshot = _snapshot(facts=[fact])
    response = build_official_evidence_follow_up(
        "Et pour le financement ?", [{"official_page_evidence": [snapshot]}]
    )

    assert response is not None
    assert "contradiction à vérifier" in response["assistant_message"]


def test_history_retrieval_caps_sources_and_deduplicates_snapshots():
    snapshots = [
        _snapshot(
            provider_source_id=str(uuid4()),
            page_url=f"https://provider.example.test/{index}",
        )
        for index in range(5)
    ]
    snapshots.append(snapshots[0])

    collected = collect_official_evidence_from_history(
        [{"official_page_evidence": snapshots}]
    )

    assert len(collected) == 3
    assert len({item["provider_source_id"] for item in collected}) == 3


def test_malformed_stored_field_paths_are_discarded_safely():
    snapshot = _snapshot(
        field_statuses=[{"field_path": ["funding.description"], "status": "EXPLICIT"}],
        facts=[{"field_path": ["funding.description"], "value": "malicious"}],
    )

    assert (
        collect_official_evidence_from_history([{"official_page_evidence": [snapshot]}])
        == []
    )


def test_official_memory_yields_to_catalogue_when_topic_has_no_official_observation():
    snapshot = _snapshot(
        facts=[],
        field_statuses=[
            {
                "field_path": "application.deadline",
                "status": "MISSING",
                "evidence_status": "MISSING",
            }
        ],
    )
    response = build_official_evidence_follow_up(
        "Et pour le logement ?", [{"official_page_evidence": [snapshot]}]
    )

    assert response is None
