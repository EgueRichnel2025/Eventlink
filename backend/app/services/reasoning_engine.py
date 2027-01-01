"""Bounded task-graph planning for Akin's multi-step reasoning engine.

This first version is deliberately deterministic: it can select only registered,
read-only tools and emits an explicit dependency graph. Execution remains owned by
agent_service; the planner never invokes tools or invents evidence.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterable

REASONING_PLAN_VERSION = "akin-reasoning-plan-v1"


@dataclass(frozen=True, slots=True)
class ToolCapability:
    name: str
    description: str
    read_only: bool = True


@dataclass(frozen=True, slots=True)
class ReasoningTask:
    id: str
    objective: str
    tool: str | None
    depends_on: tuple[str, ...] = ()
    required: bool = True


# Explicit allowlist. Adding a capability here does not grant it execution access;
# agent_service must still implement and authorize its invocation.
TOOL_REGISTRY: dict[str, ToolCapability] = {
    "opportunity_catalog.list": ToolCapability(
        "opportunity_catalog.list", "Lire les opportunités du catalogue autorisé."
    ),
    "opportunity_catalog.filter": ToolCapability(
        "opportunity_catalog.filter", "Qualifier et classer les opportunités."
    ),
    "web_search.search": ToolCapability(
        "web_search.search", "Découvrir des pistes dans les sources Web autorisées."
    ),
    "x_recent_search.search": ToolCapability(
        "x_recent_search.search", "Découvrir des pistes via la recherche X autorisée."
    ),
    "edx.course_catalog.discover": ToolCapability(
        "edx.course_catalog.discover", "Rechercher des cours dans le catalogue edX."
    ),
    "official_page.inspect": ToolCapability(
        "official_page.inspect", "Examiner les pages officielles accessibles."
    ),
}


def _topological_order(tasks: Iterable[ReasoningTask]) -> list[ReasoningTask]:
    """Return a stable topological ordering and reject invalid dependency graphs."""
    task_list = list(tasks)
    remaining = {task.id: task for task in task_list}
    if len(remaining) != len(task_list):
        raise ValueError("Le graphe de raisonnement contient des identifiants de tâche dupliqués.")
    ordered: list[ReasoningTask] = []
    completed: set[str] = set()
    while remaining:
        ready = [
            task
            for task in remaining.values()
            if set(task.depends_on) <= completed
        ]
        if not ready:
            raise ValueError("Le graphe de raisonnement contient une dépendance invalide ou un cycle.")
        for task in ready:
            ordered.append(task)
            completed.add(task.id)
            del remaining[task.id]
    return ordered


def build_reasoning_plan(
    *,
    intent: str,
    categories: Iterable[str] = (),
    web_search_enabled: bool = False,
    x_search_enabled: bool = False,
    edx_discovery_enabled: bool = False,
    official_inspection_enabled: bool = False,
) -> dict:
    """Build a bounded task graph from validated intent and available capabilities."""
    category_set = set(categories)
    tasks = [
        ReasoningTask(
            id="catalog_discovery",
            objective="Collecter les opportunités disponibles dans le catalogue autorisé.",
            tool="opportunity_catalog.list",
        ),
        ReasoningTask(
            id="catalog_qualification",
            objective="Évaluer la pertinence, le public cible et les preuves d'éligibilité.",
            tool="opportunity_catalog.filter",
            depends_on=("catalog_discovery",),
        ),
    ]
    discovery_dependencies = ["catalog_discovery"]
    if web_search_enabled:
        tasks.append(
            ReasoningTask(
                id="web_discovery",
                objective="Chercher des pistes complémentaires dans les sources Web autorisées.",
                tool="web_search.search",
            )
        )
        discovery_dependencies.append("web_discovery")
    if x_search_enabled:
        tasks.append(
            ReasoningTask(
                id="x_discovery",
                objective="Chercher des pistes complémentaires via la source X autorisée.",
                tool="x_recent_search.search",
            )
        )
        discovery_dependencies.append("x_discovery")
    if edx_discovery_enabled and "TRAINING" in category_set:
        tasks.append(
            ReasoningTask(
                id="edx_discovery",
                objective="Rechercher des cours correspondant à la demande dans edX.",
                tool="edx.course_catalog.discover",
            )
        )
        discovery_dependencies.append("edx_discovery")
    if official_inspection_enabled and web_search_enabled:
        tasks.append(
            ReasoningTask(
                id="official_verification",
                objective="Examiner les pages officielles des pistes Web retenues.",
                tool="official_page.inspect",
                depends_on=("web_discovery",),
                required=False,
            )
        )
        discovery_dependencies.append("official_verification")
    tasks.append(
        ReasoningTask(
            id="synthesis",
            objective="Consolider les résultats, conserver les incertitudes et citer les sources.",
            tool=None,
            depends_on=tuple(
                ["catalog_qualification"]
                + [
                    task_id
                    for task_id in discovery_dependencies
                    if task_id != "catalog_discovery"
                ]
            ),
        )
    )

    ordered = _topological_order(tasks)
    selected_tools = [task.tool for task in ordered if task.tool is not None]
    if any(tool not in TOOL_REGISTRY for tool in selected_tools):
        raise ValueError("Le plan contient un outil qui ne figure pas dans la liste blanche.")
    if any(not TOOL_REGISTRY[tool].read_only for tool in selected_tools):
        raise ValueError("Le plan contient un outil avec effet de bord non autorisé.")
    return {
        "version": REASONING_PLAN_VERSION,
        "mode": "deterministic_task_graph",
        "intent": intent,
        "tasks": [asdict(task) for task in ordered],
        "tools_selected": selected_tools,
        "constraints": {
            "registered_tools_only": True,
            "read_only_tools_only": True,
            "model_cannot_execute_tools": True,
            "unknown_eligibility_is_not_approval": True,
            "evidence_must_remain_attributed": True,
        },
    }


__all__ = [
    "REASONING_PLAN_VERSION",
    "TOOL_REGISTRY",
    "ReasoningTask",
    "build_reasoning_plan",
]
