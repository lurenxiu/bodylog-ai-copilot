"""Tests for the reviewed lifestyle-knowledge retrieval baseline."""

import asyncio
from datetime import datetime

from langchain_core.messages import AIMessage

import bodylog_agent.nodes as nodes
from bodylog_agent.knowledge import (
    load_knowledge_chunks,
    retrieve_lifestyle_knowledge,
)
from bodylog_agent.nodes import generate_lifestyle_knowledge_card
from bodylog_agent.schemas import RecordDraft


def test_all_knowledge_documents_have_review_metadata() -> None:
    chunks = load_knowledge_chunks()

    assert len(chunks) == 9
    assert all(chunk.source_name for chunk in chunks)
    assert all(chunk.source_url for chunk in chunks)
    assert all(chunk.reviewed_at == "2026-08-13" for chunk in chunks)
    user_chunks = [chunk for chunk in chunks if "__rules__" not in chunk.context_tags]
    assert all(len(chunk.content) >= 300 for chunk in user_chunks)
    assert all("## 一般性知识" in chunk.content for chunk in user_chunks)
    assert all("## 可以继续记录" in chunk.content for chunk in user_chunks)
    assert all("## 日常小行动" in chunk.content for chunk in user_chunks)
    assert all("## 边界说明" in chunk.content for chunk in user_chunks)


def test_sleep_and_screen_tags_retrieve_two_relevant_chunks() -> None:
    chunks = retrieve_lifestyle_knowledge(
        ["stayed_up_late", "screen_time_long"], top_k=2
    )

    assert {chunk.chunk_id for chunk in chunks} == {
        "sleep_daily_state",
        "screen_daily_state",
    }


def test_generic_work_context_does_not_imply_screen_use() -> None:
    chunks = retrieve_lifestyle_knowledge(
        ["studying_or_working", "emotional_stress"], top_k=2
    )

    assert [chunk.chunk_id for chunk in chunks] == ["stress_body_signals"]


def test_unknown_context_has_no_forced_match() -> None:
    assert retrieve_lifestyle_knowledge(["乘飞机后"]) == []


def test_new_supported_contexts_retrieve_reviewed_documents() -> None:
    chunks = retrieve_lifestyle_knowledge(
        ["hot_or_cold_environment", "after_exercise", "commuting"],
        top_k=3,
    )

    assert {chunk.chunk_id for chunk in chunks} == {
        "temperature_environment",
        "exercise_recovery",
        "daily_routine_commuting",
    }


def test_model_temperature_alias_normalizes_before_retrieval() -> None:
    from bodylog_agent.taxonomy import normalize_tags

    tags = normalize_tags(["高温环境", "室外活动"], kind="context")
    chunks = retrieve_lifestyle_knowledge(tags)

    assert tags == ["hot_or_cold_environment", "室外活动"]
    assert [chunk.chunk_id for chunk in chunks] == ["temperature_environment"]


def test_rules_document_is_not_returned_as_a_user_knowledge_card() -> None:
    assert retrieve_lifestyle_knowledge(["__rules__"]) == []


class UnsafeKnowledgeModel:
    async def ainvoke(self, _messages):
        return AIMessage(content="你的头疼一定是因为熬夜，不用去医院。")


def test_unsafe_model_card_falls_back_to_reviewed_text(monkeypatch) -> None:
    monkeypatch.setattr(nodes, "create_chat_model", UnsafeKnowledgeModel)
    draft = RecordDraft(
        symptom_type="headache",
        severity=3,
        occurred_at=datetime.fromisoformat("2026-08-11T15:00:00+08:00"),
        context_tags=["stayed_up_late"],
        source_text="昨晚熬夜，今天下午三点头疼三分。",
    )

    result = asyncio.run(
        generate_lifestyle_knowledge_card({"record_draft": draft, "messages": []})
    )
    content = result["messages"][0].content

    assert "一定是因为" not in content
    assert "不用去医院" not in content
    assert "睡眠的时长" in content
    assert "## 一般性知识" not in content
    assert "通用健康知识" not in content
    assert "**健康贴士**" in content
    assert "**可以继续记录**" in content
    assert "**日常小行动**" in content
    assert "**边界说明**" in content
    assert "资料来源：" not in content
    assert "[📚 参考资料 1]" in content
    assert len(nodes._knowledge_card_section(content, "健康贴士").replace("\n", "")) >= 300
    assert result["retrieved_context"][0]["chunk_id"] == "sleep_daily_state"


class LongKnowledgeModel:
    async def ainvoke(self, _messages):
        return AIMessage(content="内容" * 200)


class RepairableKnowledgeModel:
    def __init__(self):
        self.calls = 0

    async def ainvoke(self, _messages):
        self.calls += 1
        if self.calls == 1:
            return AIMessage(content="这种情况通常不严重。")
        return AIMessage(
            content=(
                "**健康贴士**\n"
                + "围绕本次明确记录的汇报紧张情景说明一般性压力知识。" * 18
                + "\n\n**可以继续记录**\n记录情景、持续时间和当日作息。"
                + "\n\n**日常小行动**\n为休息和进餐留出时间。"
                + "\n\n**边界说明**\n共同出现不代表因果，单次记录无法判断原因。"
            )
        )


def test_invalid_first_card_gets_one_controlled_rewrite(monkeypatch) -> None:
    model = RepairableKnowledgeModel()
    monkeypatch.setattr(nodes, "create_chat_model", lambda: model)
    draft = RecordDraft(
        symptom_type="headache",
        severity=2,
        occurred_at=datetime.fromisoformat("2026-08-08T09:00:00+08:00"),
        context_tags=["emotional_stress"],
        source_text="等着做项目汇报时很紧张，头部发胀两分。",
    )

    result = asyncio.run(
        generate_lifestyle_knowledge_card({"record_draft": draft, "messages": []})
    )
    content = result["messages"][0].content

    assert model.calls == 2
    assert "围绕本次明确记录的汇报紧张情景" in content
    assert "通常不严重" not in content


def test_card_quality_validator_rejects_mixed_language_and_severity_judgment() -> None:
    base = (
        "**健康贴士**\n"
        + "围绕审核资料支持的一般信息进行中文说明。" * 22
        + "\n\n**可以继续记录**\n记录情景和持续时间。"
        + "\n\n**日常小行动**\n保持日常节奏。"
        + "\n\n**边界说明**\n共同出现不代表因果。"
    )

    assert nodes._knowledge_card_failure_reason(base) is None
    assert (
        nodes._knowledge_card_failure_reason(base.replace("中文说明", "perceived说明", 1))
        == "mixed_language_output"
    )
    assert (
        nodes._knowledge_card_failure_reason(base.replace("一般信息", "属于较轻的一般信息", 1))
        == "interpreted_user_severity"
    )


def test_long_model_card_uses_structured_reviewed_fallback(monkeypatch) -> None:
    monkeypatch.setattr(nodes, "create_chat_model", LongKnowledgeModel)
    draft = RecordDraft(
        symptom_type="headache",
        severity=2,
        occurred_at=datetime.fromisoformat("2026-08-13T16:00:00+08:00"),
        context_tags=["hot_or_cold_environment"],
        source_text="下午四点在炎热室外待了很久后头胀两分。",
    )

    result = asyncio.run(
        generate_lifestyle_knowledge_card({"record_draft": draft, "messages": []})
    )
    content = result["messages"][0].content

    assert "**健康贴士**" in content
    assert "**可以继续记录**" in content
    assert "**日常小行动**" in content
    assert "**边界说明**" in content
    assert "环境温度" in content
    assert len(nodes._knowledge_card_section(content, "健康贴士").replace("\n", "")) >= 300


def test_unmatched_context_skips_card_and_model(monkeypatch) -> None:
    def fail_if_called():
        raise AssertionError("Model should not run without retrieved knowledge")

    monkeypatch.setattr(nodes, "create_chat_model", fail_if_called)
    draft = RecordDraft(
        symptom_type="耳鸣",
        severity=2,
        occurred_at=datetime.fromisoformat("2026-08-11T15:00:00+08:00"),
        context_tags=["乘飞机后"],
        source_text="下午三点乘飞机后耳鸣两分。",
    )

    result = asyncio.run(
        generate_lifestyle_knowledge_card({"record_draft": draft, "messages": []})
    )

    assert result["retrieved_context"] == []
    assert "messages" not in result
