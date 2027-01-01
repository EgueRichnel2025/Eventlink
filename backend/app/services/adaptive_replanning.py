"""Evidence-grounded evaluation and bounded replanning for Akin.

This module never executes tools. It turns observed execution outcomes into
explicit, auditable next-step decisions for the orchestrator or the user.
"""

from __future__ import annotations

import re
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


def broaden_query_without_relaxing_hard_constraints(
    query: str,
    *,
    soft_preferences: Iterable[str] = (),
    hard_constraints: Iterable[str] = (),
    max_length: int = 500,
) -> str | None:
    """Remove soft search preferences while retaining every hard constraint.

    This only changes query wording after a successful provider call returned no
    leads. It does not alter eligibility filters or turn unknown facts into claims.
    ``None`` means there is no safe, useful alternate query to execute.
    """
    if max_length < 1:
        raise ValueError("La longueur maximale de requête doit être positive.")
    original = " ".join(query.split()).strip()
    if not original:
        return None

    adapted = original
    hard = [" ".join(value.split()).strip() for value in hard_constraints]
    hard = list(dict.fromkeys(value for value in hard if value))
    soft = [" ".join(value.split()).strip() for value in soft_preferences]
    soft = sorted(
        (value for value in dict.fromkeys(soft) if value),
        key=len,
        reverse=True,
    )
    for preference in soft:
        if any(preference.casefold() == constraint.casefold() for constraint in hard):
            continue
        adapted = re.sub(
            rf"(?<![\w]){re.escape(preference)}(?![\w])",
            " ",
            adapted,
            flags=re.IGNORECASE,
        )
    adapted = " ".join(adapted.split()).strip()

    missing_hard = [
        constraint
        for constraint in hard
        if not re.search(
            rf"(?<![\w]){re.escape(constraint)}(?![\w])",
            adapted,
            flags=re.IGNORECASE,
        )
    ]
    if missing_hard:
        required = " ".join(missing_hard)
        if len(required) > max_length:
            return None
        # Keep source restrictions (site:...) and hard criteria; trim only the
        # descriptive query body when the provider's query budget is exceeded.
        source_prefix_match = re.match(r"^(\([^)]*site:[^)]*\))\s*", adapted)
        source_prefix = source_prefix_match.group(0).strip() if source_prefix_match else ""
        body = adapted[len(source_prefix):].strip() if source_prefix else adapted
        fixed = " ".join(part for part in (source_prefix, required) if part)
        body_budget = max_length - len(fixed) - (1 if body and fixed else 0)
        if body_budget < 0:
            return None
        if len(body) > body_budget:
            body = body[:body_budget].rsplit(" ", 1)[0].strip()
        adapted = " ".join(part for part in (source_prefix, body, required) if part)

    if len(adapted) > max_length:
        # Do not silently truncate a hard constraint or a site restriction.
        return None
    if adapted.casefold() == original.casefold():
        return None
    return adapted


__all__ = [
    "MAX_AUTOMATIC_RETRIES",
    "REPLANNING_VERSION",
    "ReplanDecision",
    "TaskObservation",
    "evaluate_observations",
    "broaden_query_without_relaxing_hard_constraints",
]
