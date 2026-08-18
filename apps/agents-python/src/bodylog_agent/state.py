"""Shared state carried through the BodyLog LangGraph workflow."""

from __future__ import annotations

from typing import Any

from langgraph.graph import MessagesState

from bodylog_agent.schemas import RecordDraft
from bodylog_agent.types import IntentType, SafetyRoute


class BodyLogState(MessagesState, total=False):
    """Data shared by BodyLog nodes during one graph run.

    ``MessagesState`` provides the ``messages`` field and its message reducer.
    ``total=False`` allows nodes to return partial state updates instead of
    constructing every field each time.
    """

    intent: IntentType | None
    safety_route: SafetyRoute
    record_draft: RecordDraft | None
    detected_events: list[str]
    requires_event_separation: bool
    draft_id: str | None
    awaiting_confirmation: bool
    review_action: dict[str, Any] | None
    query_filters: dict[str, Any] | None
    tool_result: dict[str, Any] | None
    retrieved_context: list[dict[str, Any]]
    reference_time: str | None
    error: str | None
