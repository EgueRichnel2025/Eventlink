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
