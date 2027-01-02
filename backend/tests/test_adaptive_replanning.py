"""Tests for evidence-grounded, bounded Akin replanning."""

import pytest

from app.services.adaptive_replanning import (
    TaskObservation,
    broaden_query_without_relaxing_hard_constraints,
    evaluate_observations,
)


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


def test_query_broadening_removes_soft_preference_and_keeps_hard_constraints() -> None:
    adapted = broaden_query_without_relaxing_hard_constraints(
        "(site:example.org) machine learning scholarships students Benin",
        soft_preferences=["students"],
        hard_constraints=["Benin", "individual applicants"],
    )
    assert adapted is not None
    assert "students" not in adapted
    assert "site:example.org" in adapted
    assert "Benin" in adapted
    assert "individual applicants" in adapted


def test_query_broadening_never_removes_a_hard_constraint_also_marked_soft() -> None:
    adapted = broaden_query_without_relaxing_hard_constraints(
        "Benin scholarship",
        soft_preferences=["Benin"],
        hard_constraints=["Benin"],
    )
    assert adapted is None


def test_query_broadening_refuses_to_truncate_hard_constraints() -> None:
    adapted = broaden_query_without_relaxing_hard_constraints(
        "site:example.org topic",
        hard_constraints=["a mandatory constraint that cannot fit"],
        max_length=12,
    )
    assert adapted is None
