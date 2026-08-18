"""Tests for workflow enums and shared LangGraph state."""

from bodylog_agent.state import BodyLogState
from bodylog_agent.types import IntentType, SafetyRoute


def test_intent_type_values_are_stable() -> None:
    assert {intent.value for intent in IntentType} == {
        "create_record",
        "query_history",
        "summarize_patterns",
        "product_knowledge",
        "out_of_scope",
    }


def test_safety_route_values_are_stable() -> None:
    assert {route.value for route in SafetyRoute} == {
        "continue",
        "urgent_support",
        "unsupported_medical",
    }


def test_bodylog_state_contains_planned_fields() -> None:
    state_fields = set(BodyLogState.__annotations__)

    assert {
        "messages",
        "intent",
        "safety_route",
        "record_draft",
        "detected_events",
        "requires_event_separation",
        "awaiting_confirmation",
        "tool_result",
        "retrieved_context",
        "error",
    } <= state_fields
