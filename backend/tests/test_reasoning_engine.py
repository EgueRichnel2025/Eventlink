"""Tests for Akin's bounded reasoning task graph."""

import pytest

from app.services.reasoning_engine import (
    TOOL_REGISTRY,
    ReasoningTask,
    _topological_order,
    build_reasoning_plan,
)


def test_basic_plan_contains_catalog_discovery_qualification_and_synthesis() -> None:
    plan = build_reasoning_plan(intent="BROWSE_OPPORTUNITIES")

    assert [task["id"] for task in plan["tasks"]] == [
        "catalog_discovery",
        "catalog_qualification",
        "synthesis",
    ]
    assert plan["tasks"][1]["depends_on"] == ("catalog_discovery",)
    assert plan["tools_selected"] == [
        "opportunity_catalog.list",
        "opportunity_catalog.filter",
    ]


def test_plan_selects_only_enabled_and_relevant_optional_tools() -> None:
    plan = build_reasoning_plan(
        intent="BROWSE_OPPORTUNITIES",
        categories=["TRAINING"],
        web_search_enabled=True,
        x_search_enabled=True,
        edx_discovery_enabled=True,
        official_inspection_enabled=True,
    )

    ids = [task["id"] for task in plan["tasks"]]
    assert ids == [
        "catalog_discovery",
        "web_discovery",
        "x_discovery",
        "edx_discovery",
        "catalog_qualification",
        "official_verification",
        "synthesis",
    ]
    assert plan["tasks"][-1]["depends_on"] == (
        "catalog_qualification",
        "web_discovery",
        "x_discovery",
        "edx_discovery",
        "official_verification",
    )
    assert set(plan["tools_selected"]) <= set(TOOL_REGISTRY)


def test_edx_is_not_selected_for_non_training_intent() -> None:
    plan = build_reasoning_plan(
        intent="BROWSE_OPPORTUNITIES",
        categories=["SCHOLARSHIP"],
        edx_discovery_enabled=True,
    )

    assert "edx.course_catalog.discover" not in plan["tools_selected"]


def test_optional_verification_is_not_selected_without_web_discovery() -> None:
    plan = build_reasoning_plan(
        intent="BROWSE_OPPORTUNITIES",
        official_inspection_enabled=True,
    )

    assert "official_page.inspect" not in plan["tools_selected"]


def test_topological_order_rejects_cycles_and_unknown_dependencies() -> None:
    tasks = [
        ReasoningTask("first", "First", None, ("second",)),
        ReasoningTask("second", "Second", None, ("first",)),
    ]
    with pytest.raises(ValueError, match="dépendance invalide ou un cycle"):
        _topological_order(tasks)


def test_plan_declares_safety_constraints() -> None:
    plan = build_reasoning_plan(intent="BROWSE_OPPORTUNITIES")

    assert plan["constraints"]["registered_tools_only"] is True
    assert plan["constraints"]["model_cannot_execute_tools"] is True
    assert plan["constraints"]["unknown_eligibility_is_not_approval"] is True


def test_model_selection_adds_comparison_and_analysis_dependencies() -> None:
    plan = build_reasoning_plan(
        intent="BROWSE_OPPORTUNITIES",
        model_task_ids=["catalog_discovery", "comparison", "funding_analysis"],
    )

    ids = [task["id"] for task in plan["tasks"]]
    assert "comparison" in ids
    assert "funding_analysis" in ids
    assert plan["mode"] == "validated_model_task_graph"
    synthesis = next(task for task in plan["tasks"] if task["id"] == "synthesis")
    assert "comparison" in synthesis["depends_on"]
    assert "funding_analysis" in synthesis["depends_on"]


def test_model_cannot_select_disabled_provider_or_unregistered_task() -> None:
    plan = build_reasoning_plan(
        intent="BROWSE_OPPORTUNITIES",
        categories=["TRAINING"],
        web_search_enabled=False,
        edx_discovery_enabled=False,
        model_task_ids=["web_discovery", "edx_discovery"],
    )

    ids = [task["id"] for task in plan["tasks"]]
    assert "web_discovery" not in ids
    assert "edx_discovery" not in ids

    with pytest.raises(ValueError, match="tâche de raisonnement non autorisée"):
        build_reasoning_plan(
            intent="BROWSE_OPPORTUNITIES",
            model_task_ids=["execute_arbitrary_code"],
        )


def test_model_selected_optional_tools_are_not_enabled_by_the_model() -> None:
    plan = build_reasoning_plan(
        intent="BROWSE_OPPORTUNITIES",
        categories=["TRAINING"],
        web_search_enabled=False,
        x_search_enabled=False,
        edx_discovery_enabled=False,
        official_inspection_enabled=False,
        model_task_ids=["web_discovery", "x_discovery", "edx_discovery", "official_verification"],
    )

    assert plan["tools_selected"] == [
        "opportunity_catalog.list",
        "opportunity_catalog.filter",
    ]
