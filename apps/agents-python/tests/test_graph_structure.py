"""Tests for the BodyLog workflow graph."""

from bodylog_agent.graph import extract_text_content, graph


def test_graph_contains_first_business_workflow_nodes() -> None:
    node_names = set(graph.get_graph().nodes)

    assert {
        "safety_check",
        "safety_response",
        "classify_intent",
        "extract_record",
        "generate_lifestyle_knowledge_card",
        "extract_history_query",
        "run_history_query",
        "generate_history_response",
        "history_error_response",
        "extract_pattern_query",
        "run_pattern_analysis",
        "generate_pattern_response",
        "pattern_error_response",
        "knowledge_placeholder",
        "out_of_scope_response",
        "model_error_response",
    } <= node_names


def test_extract_text_content_ignores_thinking_blocks() -> None:
    content = [
        "",
        {"type": "thinking", "thinking": "internal reasoning"},
        "Visible answer",
    ]

    assert extract_text_content(content) == "Visible answer"


def test_extract_text_content_supports_anthropic_text_blocks() -> None:
    content = [{"type": "text", "text": "Visible answer"}]

    assert extract_text_content(content) == "Visible answer"
