"""Typed API contracts for Akin's conversational agent workspace."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AgentMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = Field(default=None, min_length=24, max_length=24)


class AgentExecutionStepPublic(BaseModel):
    id: str
    title: str
    detail: str
    tool: str | None = None
    status: str


class AgentExecutionPublic(BaseModel):
    id: str
    status: str
    intent: str
    planning_mode: str = "rules"
    planner_prompt_version: str = "akin-rules-v2"
    started_at: str
    completed_at: str
    steps: list[AgentExecutionStepPublic]
    tools_used: list[str]
    result_count: int


class AgentMessagePublic(BaseModel):
    conversation_id: str
    user_message: str
    assistant_message: str
    animation_state: str
    execution: AgentExecutionPublic
    results: list[dict[str, Any]] = Field(default_factory=list)
    result_summary: dict[str, Any] = Field(default_factory=dict)


class AgentConversationSummaryPublic(BaseModel):
    id: str
    title: str
    updated_at: str
    message_count: int


class AgentConversationDetailPublic(AgentConversationSummaryPublic):
    messages: list[dict[str, Any]] = Field(default_factory=list)
    executions: list[dict[str, Any]] = Field(default_factory=list)


__all__ = [
    "AgentConversationDetailPublic",
    "AgentConversationSummaryPublic",
    "AgentExecutionPublic",
    "AgentExecutionStepPublic",
    "AgentMessagePublic",
    "AgentMessageRequest",
]
