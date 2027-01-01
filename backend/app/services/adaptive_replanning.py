"""Evidence-grounded evaluation and bounded replanning for Akin.

This module never executes tools. It turns observed execution outcomes into
explicit, auditable next-step decisions for the orchestrator or the user.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterable, Literal

ObservationStatus = Literal[
    "success", "partial", "failure", "skipped", "insufficient_evidence"
]
DecisionKind = Literal[
    "continue",
    "continue_with_fallback",
    "review_partial_result",
    "retry_candidate",
    "stop",
    "preserve_skip",
]

REPLANNING_VERSION = "akin-adaptive-replanning-v1"
MAX_AUTOMATIC_RETRIES = 1


@dataclass(frozen=True, slots=True)
class TaskObservation:
    task_id: str
    status: ObservationStatus
    detail: str
    evidence_count: int = 0
    retryable: bool = False
    retry_count: int = 0


@dataclass(frozen=True, slots=True)
class ReplanDecision:
    task_id: str
    decision: DecisionKind
    reason: str
    requires_confirmation: bool = False


def evaluate_observations(
    observations: Iterable[TaskObservation],
    *,
    max_retries: int = MAX_AUTOMATIC_RETRIES,
) -> dict:
    """Evaluate real observations without claiming unperformed retries.

    A retry_candidate is advisory only. The caller must explicitly schedule it
    under its own capability, budget and provenance checks.
    """
    if max_retries < 0 or max_retries > MAX_AUTOMATIC_RETRIES:
        raise ValueError("La limite de reprise doit rester comprise entre 0 et 1.")

    items = list(observations)
    seen: set[str] = set()
    decisions: list[ReplanDecision] = []
    for observation in items:
        if not observation.task_id or observation.task_id in seen:
            raise ValueError("Chaque observation doit avoir un identifiant unique.")
        seen.add(observation.task_id)
        if observation.evidence_count < 0 or observation.retry_count < 0:
            raise ValueError("Les compteurs d'observation ne peuvent pas être négatifs.")
        if observation.status == "success":
            decision = ReplanDecision(
                observation.task_id, "continue", "La tâche est terminée selon sa trace."
            )
        elif observation.status == "partial":
            decision = ReplanDecision(
                observation.task_id,
                "review_partial_result",
                "Le résultat est partiel ; conserver les limites et examiner les éléments manquants.",
                requires_confirmation=True,
            )
        elif observation.status == "failure":
            can_retry = (
                observation.retryable and observation.retry_count < max_retries
            )
            decision = ReplanDecision(
                observation.task_id,
                "retry_candidate" if can_retry else "stop",
                (
                    "Une reprise bornée est envisageable, mais n'a pas été exécutée."
                    if can_retry
                    else "Échec sans reprise autorisée ou budget de reprise épuisé."
                ),
                requires_confirmation=can_retry,
            )
        elif observation.status == "insufficient_evidence":
            decision = ReplanDecision(
                observation.task_id,
                "review_partial_result",
                "Les éléments disponibles ne suffisent pas à conclure ; aucune confirmation ne doit être inférée.",
                requires_confirmation=True,
            )
        else:
            decision = ReplanDecision(
                observation.task_id,
                "preserve_skip",
                "La tâche n'a pas été exécutée ; son absence ne vaut pas un résultat négatif.",
            )
        decisions.append(decision)

    # A failed primary catalog can be compensated by actual evidence from an
    # independent, already-authorized discovery provider in the same run.
    catalog_failed = any(
        item.task_id == "catalog_discovery" and item.status == "failure"
        for item in items
    )
    fallback_evidence = [
        item
        for item in items
        if item.task_id in {"web_discovery", "x_discovery", "edx_discovery"}
        and item.status in {"success", "partial"}
        and item.evidence_count > 0
    ]
    if catalog_failed and fallback_evidence:
        fallback_names = ", ".join(item.task_id for item in fallback_evidence)
        decisions = [
            ReplanDecision(
                decision.task_id,
                "continue_with_fallback",
                (
                    "Le catalogue principal a échoué, mais des éléments ont été reçus "
                    f"depuis une source secondaire autorisée : {fallback_names}. "
                    "Les résultats restent soumis à leurs propres niveaux de vérification."
                ),
            )
            if decision.task_id == "catalog_discovery"
            else decision
            for decision in decisions
        ]

    failures = sum(item.status == "failure" for item in items)
    partials = sum(
        item.status in {"partial", "insufficient_evidence"} for item in items
    )
    return {
        "version": REPLANNING_VERSION,
        "mode": "evidence_grounded_advisory",
        "observations": [asdict(item) for item in items],
        "decisions": [asdict(item) for item in decisions],
        "summary": {
            "observed_tasks": len(items),
            "successful_tasks": sum(item.status == "success" for item in items),
            "partial_tasks": partials,
            "failed_tasks": failures,
            "skipped_tasks": sum(item.status == "skipped" for item in items),
            "retry_candidates": sum(d.decision == "retry_candidate" for d in decisions),
            "automatic_retries_executed": sum(item.retry_count for item in items),
        },
        "constraints": {
            "advisory_only": True,
            "automatic_retries_executed": any(item.retry_count > 0 for item in items),
            "maximum_retry_budget": max_retries,
            "unobserved_is_not_failure": True,
            "insufficient_evidence_is_not_success": True,
            "external_side_effects_allowed": False,
        },
    }


__all__ = [
    "MAX_AUTOMATIC_RETRIES",
    "REPLANNING_VERSION",
    "ReplanDecision",
    "TaskObservation",
    "evaluate_observations",
]
