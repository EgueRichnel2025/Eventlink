"""Tests for evidence-grounded, bounded Akin replanning."""

import pytest

from app.services.adaptive_replanning import TaskObservation, evaluate_observations


def test_successful_observation_continues_without_replanning() -> None:
    result = evaluate_observations([
        TaskObservation("catalog_discovery", "success", "50 annonces chargées", 50)
    ])
    assert result["decisions"][0]["decision"] == "continue"
    assert result["summary"]["automatic_retries_executed"] == 0


def test_partial_result_requires_review_and_preserves_uncertainty() -> None:
    result = evaluate_observations([
        TaskObservation("web_discovery", "partial", "Source temporairement indisponible")
    ])
    decision = result["decisions"][0]
    assert decision["decision"] == "review_partial_result"
    assert decision["requires_confirmation"] is True


def test_retry_is_only_a_candidate_and_never_executed() -> None:
    result = evaluate_observations([
        TaskObservation("web_discovery", "failure", "Timeout", retryable=True)
    ])
    assert result["decisions"][0]["decision"] == "retry_candidate"
    assert result["summary"]["automatic_retries_executed"] == 0
    assert result["constraints"]["advisory_only"] is True


def test_failure_without_retry_permission_stops() -> None:
    result = evaluate_observations([
        TaskObservation("catalog_discovery", "failure", "Service unavailable")
    ])
    assert result["decisions"][0]["decision"] == "stop"


def test_insufficient_evidence_never_becomes_success() -> None:
    result = evaluate_observations([
        TaskObservation("eligibility_analysis", "insufficient_evidence", "Pays non précisé")
    ])
    assert result["decisions"][0]["decision"] == "review_partial_result"
    assert result["constraints"]["insufficient_evidence_is_not_success"] is True


def test_skipped_task_is_not_treated_as_failure() -> None:
    result = evaluate_observations([
        TaskObservation("edx_discovery", "skipped", "Source non activée")
    ])
    assert result["decisions"][0]["decision"] == "preserve_skip"


def test_duplicate_observation_ids_are_rejected() -> None:
    observation = TaskObservation("catalog_discovery", "success", "ok")
    with pytest.raises(ValueError, match="identifiant unique"):
        evaluate_observations([observation, observation])


def test_retry_budget_is_strictly_bounded() -> None:
    with pytest.raises(ValueError, match="comprise entre 0 et 1"):
        evaluate_observations([], max_retries=2)


def test_retry_count_exhaustion_stops() -> None:
    result = evaluate_observations([
        TaskObservation("web_discovery", "failure", "Timeout", retryable=True, retry_count=1)
    ])
    assert result["decisions"][0]["decision"] == "stop"


def test_failed_catalog_can_continue_with_observed_secondary_evidence() -> None:
    result = evaluate_observations(
        [
            TaskObservation("catalog_discovery", "failure", "Catalogue indisponible"),
            TaskObservation(
                "web_discovery", "partial", "Pistes reçues, planificateur de requêtes indisponible", evidence_count=2
            ),
        ]
    )
    catalog_decision = next(
        item for item in result["decisions"] if item["task_id"] == "catalog_discovery"
    )
    assert catalog_decision["decision"] == "continue_with_fallback"
    assert "web_discovery" in catalog_decision["reason"]


def test_failed_catalog_does_not_claim_fallback_without_evidence() -> None:
    result = evaluate_observations(
        [
            TaskObservation("catalog_discovery", "failure", "Catalogue indisponible"),
            TaskObservation("web_discovery", "partial", "Aucun résultat exploitable"),
        ]
    )
    catalog_decision = next(
        item for item in result["decisions"] if item["task_id"] == "catalog_discovery"
    )
    assert catalog_decision["decision"] == "stop"
