"""BodyLog LangGraph workflow entry point."""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from bodylog_agent.nodes import (
    apply_record_edit,
    cancel_record,
    classify_intent,
    extract_record,
    generate_lifestyle_knowledge_card,
    extract_history_query,
    extract_pattern_query,
    generate_history_response,
    history_error_response,
    knowledge_placeholder,
    model_error_response,
    out_of_scope_response,
    pattern_error_response,
    review_error_response,
    review_record,
    route_after_extraction,
    route_after_history_extraction,
    route_after_history_query,
    route_after_intent,
    route_after_review,
    route_after_safety,
    safety_check,
    safety_response,
    save_confirmed_record,
    run_history_query,
    run_pattern_analysis,
    generate_pattern_response,
)
from bodylog_agent.state import BodyLogState
from bodylog_agent.types import IntentType, SafetyRoute


def extract_text_content(content: str | list[Any]) -> str:
    """Convert provider-specific content blocks into UI-compatible text."""
    if isinstance(content, str):
        return content

    text_parts: list[str] = []
    for block in content:
        if isinstance(block, str):
            if block:
                text_parts.append(block)
            continue

        if isinstance(block, dict) and block.get("type") == "text":
            text = block.get("text")
            if isinstance(text, str) and text:
                text_parts.append(text)

    return "\n".join(text_parts)


def build_graph(checkpointer: Any = None):
    """Build the workflow; LangGraph Server supplies production persistence."""
    builder = StateGraph(BodyLogState)
    builder.add_node("safety_check", safety_check)
    builder.add_node("safety_response", safety_response)
    builder.add_node("classify_intent", classify_intent)
    builder.add_node("extract_record", extract_record)
    builder.add_node(
        "generate_lifestyle_knowledge_card",
        generate_lifestyle_knowledge_card,
    )
    builder.add_node("review_record", review_record)
    builder.add_node("apply_record_edit", apply_record_edit)
    builder.add_node("save_confirmed_record", save_confirmed_record)
    builder.add_node("cancel_record", cancel_record)
    builder.add_node("review_error_response", review_error_response)
    builder.add_node("extract_history_query", extract_history_query)
    builder.add_node("run_history_query", run_history_query)
    builder.add_node("generate_history_response", generate_history_response)
    builder.add_node("history_error_response", history_error_response)
    builder.add_node("extract_pattern_query", extract_pattern_query)
    builder.add_node("run_pattern_analysis", run_pattern_analysis)
    builder.add_node("generate_pattern_response", generate_pattern_response)
    builder.add_node("pattern_error_response", pattern_error_response)
    builder.add_node("knowledge_placeholder", knowledge_placeholder)
    builder.add_node("out_of_scope_response", out_of_scope_response)
    builder.add_node("model_error_response", model_error_response)

    builder.add_edge(START, "safety_check")
    builder.add_conditional_edges(
        "safety_check",
        route_after_safety,
        {
            SafetyRoute.CONTINUE.value: "classify_intent",
            SafetyRoute.URGENT_SUPPORT.value: "safety_response",
            SafetyRoute.UNSUPPORTED_MEDICAL.value: "safety_response",
        },
    )
    builder.add_edge("safety_response", END)
    builder.add_conditional_edges(
        "classify_intent",
        route_after_intent,
        {
            IntentType.CREATE_RECORD.value: "extract_record",
            IntentType.QUERY_HISTORY.value: "extract_history_query",
            IntentType.SUMMARIZE_PATTERNS.value: "extract_pattern_query",
            IntentType.PRODUCT_KNOWLEDGE.value: "knowledge_placeholder",
            IntentType.OUT_OF_SCOPE.value: "out_of_scope_response",
            "model_error": "model_error_response",
        },
    )
    builder.add_conditional_edges(
        "extract_record",
        route_after_extraction,
        {"review": "generate_lifestyle_knowledge_card", "end": END},
    )
    builder.add_edge("generate_lifestyle_knowledge_card", "review_record")
    builder.add_conditional_edges(
        "review_record",
        route_after_review,
        {
            "accept": "save_confirmed_record",
            "edit": "apply_record_edit",
            "ignore": "cancel_record",
            "invalid": "review_error_response",
        },
    )
    builder.add_edge("apply_record_edit", "review_record")
    builder.add_edge("save_confirmed_record", END)
    builder.add_edge("cancel_record", END)
    builder.add_edge("review_error_response", END)
    builder.add_conditional_edges(
        "extract_history_query",
        route_after_history_extraction,
        {"query": "run_history_query", "error": "history_error_response"},
    )
    builder.add_conditional_edges(
        "run_history_query",
        route_after_history_query,
        {"respond": "generate_history_response", "error": "history_error_response"},
    )
    builder.add_edge("generate_history_response", END)
    builder.add_edge("history_error_response", END)
    builder.add_conditional_edges(
        "extract_pattern_query",
        route_after_history_extraction,
        {"query": "run_pattern_analysis", "error": "pattern_error_response"},
    )
    builder.add_conditional_edges(
        "run_pattern_analysis",
        route_after_history_query,
        {"respond": "generate_pattern_response", "error": "pattern_error_response"},
    )
    builder.add_edge("generate_pattern_response", END)
    builder.add_edge("pattern_error_response", END)
    builder.add_edge("knowledge_placeholder", END)
    builder.add_edge("out_of_scope_response", END)
    builder.add_edge("model_error_response", END)
    return builder.compile(checkpointer=checkpointer)


graph = build_graph()
