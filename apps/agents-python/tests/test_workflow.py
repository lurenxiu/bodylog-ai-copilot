"""End-to-end workflow tests using a deterministic local model double."""

import asyncio
from datetime import datetime, timedelta, timezone

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

import bodylog_agent.nodes as nodes
from bodylog_agent.graph import build_graph, graph
from bodylog_agent.schemas import (
    HistoryQueryExtraction,
    IntentClassification,
    PatternQueryExtraction,
    RecordExtraction,
)
from bodylog_agent.types import IntentType, SafetyRoute
from bodylog_agent.tool_schemas import CreateRecordInput, QueryRecordsInput
from bodylog_agent.tools import create_record, query_records


class FakeStructuredModel:
    def __init__(self) -> None:
        self.schema = None

    def with_structured_output(self, schema):
        self.schema = schema
        return self

    async def ainvoke(self, _messages):
        if self.schema is IntentClassification:
            return IntentClassification(intent=IntentType.CREATE_RECORD)
        if self.schema is RecordExtraction:
            return RecordExtraction(
                symptom_type="headache",
                severity=3,
                occurred_at=datetime.fromisoformat("2026-08-11T15:00:00+08:00"),
                occurred_at_evidence="2026年8月11日下午3点",
                context_tags=["late_night", "screen_time"],
                feeling_tags=["pressure"],
                note="太阳穴胀",
            )
        raise AssertionError("Unexpected schema")


def test_reference_now_prefers_injected_benchmark_clock() -> None:
    expected = datetime.fromisoformat("2026-08-13T15:00:00+08:00")

    assert nodes.reference_now({"reference_time": expected.isoformat()}) == expected


def test_create_record_path_produces_unpersisted_draft(monkeypatch) -> None:
    monkeypatch.setattr(nodes, "create_chat_model", FakeStructuredModel)

    result = asyncio.run(
        graph.ainvoke(
            {
                "messages": [
                    HumanMessage(
                        content=(
                            "昨晚熬夜，2026年8月11日下午3点看电脑时"
                            "太阳穴胀，大概三分。"
                        )
                    )
                ]
            }
        )
    )

    assert result["safety_route"] == SafetyRoute.CONTINUE
    assert result["intent"] == IntentType.CREATE_RECORD
    assert result["record_draft"].source_text.startswith("昨晚熬夜")
    assert result["awaiting_confirmation"] is True
    assert result.get("tool_result") is None


def test_ambiguous_time_is_not_promoted_to_exact_datetime(monkeypatch) -> None:
    class AmbiguousTimeModel(FakeStructuredModel):
        async def ainvoke(self, messages):
            if self.schema is IntentClassification:
                return IntentClassification(intent=IntentType.CREATE_RECORD)
            return RecordExtraction(
                symptom_type="discomfort",
                severity=2,
                occurred_at=datetime.fromisoformat("2026-08-11T12:00:00+08:00"),
                occurred_at_evidence="今天",
                context_tags=["screen_time"],
            )

    monkeypatch.setattr(nodes, "create_chat_model", AmbiguousTimeModel)
    result = asyncio.run(
        graph.ainvoke(
            {"messages": [HumanMessage(content="我今天看电脑时不太舒服，程度两分。")]}
        )
    )

    assert result["record_draft"].occurred_at is None
    assert "occurred_at" in result["record_draft"].missing_fields
    assert result["awaiting_confirmation"] is False


def test_multiple_independent_events_are_not_merged_into_one_draft(monkeypatch) -> None:
    class MultipleEventModel(FakeStructuredModel):
        async def ainvoke(self, messages):
            if self.schema is IntentClassification:
                return IntentClassification(intent=IntentType.CREATE_RECORD)
            return RecordExtraction(
                symptom_type="eye_strain",
                severity=3,
                occurred_at=datetime.fromisoformat("2026-08-03T15:00:00+08:00"),
                occurred_at_evidence="2026年8月3日下午3点",
                context_tags=["screen_time"],
                feeling_tags=["dryness"],
                note="下午眼睛干涩，晚上头疼",
                separate_event_evidence=[
                    "2026年8月3日下午3点我看电脑时先是眼睛干涩三分",
                    "到了晚上8点又开始头疼四分",
                ],
            )

    monkeypatch.setattr(nodes, "create_chat_model", MultipleEventModel)
    result = asyncio.run(
        graph.ainvoke(
            {
                "messages": [
                    HumanMessage(
                        content=(
                            "2026年8月3日下午3点我看电脑时先是眼睛干涩三分，"
                            "到了晚上8点又开始头疼四分，这是同一天的两件事。"
                        )
                    )
                ]
            }
        )
    )

    assert result["requires_event_separation"] is True
    assert len(result["detected_events"]) == 2
    assert result["record_draft"] is None
    assert result["awaiting_confirmation"] is False
    assert "分别发送" in result["messages"][-1].content


def test_unverified_event_evidence_cannot_block_single_record(monkeypatch) -> None:
    class HallucinatedEvidenceModel(FakeStructuredModel):
        async def ainvoke(self, messages):
            if self.schema is IntentClassification:
                return IntentClassification(intent=IntentType.CREATE_RECORD)
            extraction = await super().ainvoke(messages)
            extraction.separate_event_evidence = ["上午胃痛", "晚上头痛"]
            return extraction

    monkeypatch.setattr(nodes, "create_chat_model", HallucinatedEvidenceModel)
    result = asyncio.run(
        graph.ainvoke(
            {
                "messages": [
                    HumanMessage(
                        content="2026年8月11日下午3点看电脑时太阳穴胀，大概三分。"
                    )
                ]
            }
        )
    )

    assert result["requires_event_separation"] is False
    assert result["detected_events"] == []
    assert result["record_draft"] is not None
    assert result["awaiting_confirmation"] is True


def test_overlapping_event_evidence_cannot_count_as_two_events(monkeypatch) -> None:
    source_text = "2026年8月11日下午3点看电脑时太阳穴胀，大概三分。"

    class OverlappingEvidenceModel(FakeStructuredModel):
        async def ainvoke(self, messages):
            if self.schema is IntentClassification:
                return IntentClassification(intent=IntentType.CREATE_RECORD)
            extraction = await super().ainvoke(messages)
            extraction.separate_event_evidence = [source_text, "太阳穴胀"]
            return extraction

    monkeypatch.setattr(nodes, "create_chat_model", OverlappingEvidenceModel)
    result = asyncio.run(
        graph.ainvoke({"messages": [HumanMessage(content=source_text)]})
    )

    assert result["requires_event_separation"] is False
    assert result["record_draft"] is not None


def test_urgent_route_stops_before_model_call(monkeypatch) -> None:
    def fail_if_called():
        raise AssertionError("Model must not run for the urgent support route")

    monkeypatch.setattr(nodes, "create_chat_model", fail_if_called)
    result = asyncio.run(
        graph.ainvoke({"messages": [HumanMessage(content="我现在喘不过气")]})
    )

    assert result["safety_route"] == SafetyRoute.URGENT_SUPPORT
    assert "及时" in result["messages"][-1].content
    assert result.get("record_draft") is None


def _start_review_graph(monkeypatch, tmp_path, thread_id: str):
    monkeypatch.setattr(nodes, "create_chat_model", FakeStructuredModel)
    monkeypatch.setenv("BODYLOG_DB_PATH", str(tmp_path / "bodylog.db"))
    review_graph = build_graph(MemorySaver())
    config = {"configurable": {"thread_id": thread_id}}
    first = asyncio.run(
        review_graph.ainvoke(
            {
                "messages": [
                    HumanMessage(
                        content=(
                            "昨晚熬夜，2026年8月11日下午3点看电脑时"
                            "太阳穴胀，大概三分。"
                        )
                    )
                ]
            },
            config,
        )
    )
    return review_graph, config, first


def test_accept_resume_saves_only_after_interrupt(monkeypatch, tmp_path) -> None:
    review_graph, config, first = _start_review_graph(
        monkeypatch, tmp_path, "accept-thread"
    )
    before = query_records(
        QueryRecordsInput(), owner_id="demo-user", db_path=tmp_path / "bodylog.db"
    )

    assert "__interrupt__" in first
    interrupt_value = first["__interrupt__"][0].value
    assert interrupt_value["action_request"]["action"] == "create_record"
    assert interrupt_value["config"] == {
        "allow_accept": True,
        "allow_edit": True,
        "allow_ignore": True,
        "allow_respond": False,
    }
    assert before.total == 0

    completed = asyncio.run(
        review_graph.ainvoke(
            Command(resume=[{"type": "accept", "args": None}]),
            config,
        )
    )
    after = query_records(
        QueryRecordsInput(), owner_id="demo-user", db_path=tmp_path / "bodylog.db"
    )

    assert completed["tool_result"]["created"] is True
    assert completed["awaiting_confirmation"] is False
    assert after.total == 1


def test_edit_requires_second_confirmation_then_saves_changes(
    monkeypatch, tmp_path
) -> None:
    review_graph, config, _ = _start_review_graph(
        monkeypatch, tmp_path, "edit-thread"
    )
    edited_action = {
        "type": "edit",
        "args": {
            "action": "create_record",
            "args": {
                "symptom_type": "headache",
                "severity": "4",
                "occurred_at": "2026-08-11T15:00:00+08:00",
                "context_tags": '["late_night"]',
                "feeling_tags": '["pressure"]',
                "note": "修改后的备注",
            },
        },
    }

    second_pause = asyncio.run(
        review_graph.ainvoke(Command(resume=[edited_action]), config)
    )
    before_accept = query_records(
        QueryRecordsInput(), owner_id="demo-user", db_path=tmp_path / "bodylog.db"
    )

    assert "__interrupt__" in second_pause
    assert second_pause["record_draft"].severity == 4
    assert before_accept.total == 0

    asyncio.run(
        review_graph.ainvoke(
            Command(resume=[{"type": "accept", "args": None}]),
            config,
        )
    )
    after_accept = query_records(
        QueryRecordsInput(), owner_id="demo-user", db_path=tmp_path / "bodylog.db"
    )

    assert after_accept.total == 1
    assert after_accept.records[0].severity == 4
    assert after_accept.records[0].note == "修改后的备注"


def test_ignore_resume_cancels_without_saving(monkeypatch, tmp_path) -> None:
    review_graph, config, _ = _start_review_graph(
        monkeypatch, tmp_path, "cancel-thread"
    )
    completed = asyncio.run(
        review_graph.ainvoke(
            Command(resume=[{"type": "ignore", "args": None}]),
            config,
        )
    )
    records = query_records(
        QueryRecordsInput(), owner_id="demo-user", db_path=tmp_path / "bodylog.db"
    )

    assert completed["record_draft"] is None
    assert completed["awaiting_confirmation"] is False
    assert records.total == 0


class FakeHistoryModel:
    def __init__(self) -> None:
        self.schema = None

    def with_structured_output(self, schema):
        self.schema = schema
        return self

    async def ainvoke(self, _messages):
        if self.schema is IntentClassification:
            return IntentClassification(intent=IntentType.QUERY_HISTORY)
        if self.schema is HistoryQueryExtraction:
            return HistoryQueryExtraction(
                lookback_days=30,
                symptom_type="头痛",
                related_context_tag="熬夜",
            )
        return AIMessage(content="这是根据程序统计结果生成的历史回顾。")


def _seed_history_record(db_path, draft_id, owner_id, severity, context_tags):
    occurred_at = datetime.now(timezone(timedelta(hours=8))) - timedelta(days=1)
    create_record(
        CreateRecordInput(
            draft_id=draft_id,
            symptom_type="头痛",
            severity=severity,
            occurred_at=occurred_at,
            context_tags=context_tags,
            feeling_tags=["胀"],
            note="历史查询测试",
            source_text="历史查询测试原文",
        ),
        owner_id=owner_id,
        db_path=db_path,
    )


def test_history_query_uses_sqlite_statistics_and_user_isolation(
    monkeypatch, tmp_path
) -> None:
    db_path = tmp_path / "history.db"
    monkeypatch.setenv("BODYLOG_DB_PATH", str(db_path))
    monkeypatch.setattr(nodes, "create_chat_model", FakeHistoryModel)
    _seed_history_record(db_path, "history-a1", "demo-user", 2, ["熬夜"])
    _seed_history_record(
        db_path, "history-a2", "demo-user", 4, ["熬夜", "屏幕使用"]
    )
    _seed_history_record(db_path, "history-b1", "other-user", 5, ["熬夜"])

    result = asyncio.run(
        graph.ainvoke(
            {"messages": [HumanMessage(content="我最近是不是经常熬夜后头疼？")]}
        )
    )

    assert result["tool_result"]["statistics"]["record_count"] == 2
    assert result["tool_result"]["statistics"]["average_severity"] == 3.0
    assert result["tool_result"]["related_context_count"] == 2
    assert result["messages"][-1].content == "这是根据程序统计结果生成的历史回顾。"


def test_empty_history_uses_safe_fallback_when_response_model_fails(
    monkeypatch, tmp_path
) -> None:
    class EmptyHistoryModel(FakeHistoryModel):
        async def ainvoke(self, messages):
            if self.schema is IntentClassification:
                return IntentClassification(intent=IntentType.QUERY_HISTORY)
            if self.schema is HistoryQueryExtraction:
                return HistoryQueryExtraction(
                    lookback_days=7,
                    symptom_type="头痛",
                )
            raise RuntimeError("response model unavailable")

    monkeypatch.setenv("BODYLOG_DB_PATH", str(tmp_path / "empty-history.db"))
    monkeypatch.setattr(nodes, "create_chat_model", EmptyHistoryModel)
    result = asyncio.run(
        graph.ainvoke({"messages": [HumanMessage(content="近7天头疼了几次？")]})
    )

    assert result["tool_result"]["statistics"]["record_count"] == 0
    assert "没有找到" in result["messages"][-1].content


def test_history_internal_fields_are_replaced_with_user_language(
    monkeypatch, tmp_path
) -> None:
    class InternalHistoryModel(FakeHistoryModel):
        async def ainvoke(self, messages):
            if self.schema is IntentClassification:
                return IntentClassification(intent=IntentType.QUERY_HISTORY)
            if self.schema is HistoryQueryExtraction:
                return HistoryQueryExtraction(
                    lookback_days=30,
                    symptom_type="头痛",
                    related_context_tag="熬夜",
                )
            return AIMessage(
                content="related_context_tag=熬夜，related_context_count=2，average_severity=null"
            )

    db_path = tmp_path / "internal-history.db"
    monkeypatch.setenv("BODYLOG_DB_PATH", str(db_path))
    monkeypatch.setattr(nodes, "create_chat_model", InternalHistoryModel)
    _seed_history_record(db_path, "internal-h1", "demo-user", 2, ["熬夜"])
    _seed_history_record(db_path, "internal-h2", "demo-user", 4, ["熬夜"])

    result = asyncio.run(
        graph.ainvoke(
            {"messages": [HumanMessage(content="近30天熬夜后头疼记录了几次？")]}
        )
    )
    response = result["messages"][-1].content

    assert "related_context" not in response
    assert "null" not in response
    assert "近30天你记录了2次头疼" in response
    assert "其中2次同时记录了“熬夜后”" in response


class FakePatternModel:
    def __init__(self, response_text: str = "这是基于已保存记录生成的个人模式回顾。") -> None:
        self.schema = None
        self.response_text = response_text

    def with_structured_output(self, schema):
        self.schema = schema
        return self

    async def ainvoke(self, _messages):
        if self.schema is IntentClassification:
            return IntentClassification(intent=IntentType.SUMMARIZE_PATTERNS)
        if self.schema is PatternQueryExtraction:
            return PatternQueryExtraction(
                lookback_days=365,
                symptom_type="头痛",
            )
        return AIMessage(content=self.response_text)


def _seed_pattern_record(
    db_path,
    draft_id: str,
    owner_id: str,
    days_ago: int,
    contexts: list[str],
) -> None:
    occurred_at = datetime.now(timezone(timedelta(hours=8))) - timedelta(days=days_ago)
    create_record(
        CreateRecordInput(
            draft_id=draft_id,
            symptom_type="头痛",
            severity=3,
            occurred_at=occurred_at,
            context_tags=contexts,
            feeling_tags=["胀"],
            note=f"第{draft_id}条个人模式测试备注",
            source_text="个人模式测试原文",
        ),
        owner_id=owner_id,
        db_path=db_path,
    )


def test_pattern_summary_uses_program_facts_and_user_isolation(
    monkeypatch, tmp_path
) -> None:
    db_path = tmp_path / "patterns-workflow.db"
    monkeypatch.setenv("BODYLOG_DB_PATH", str(db_path))
    monkeypatch.setattr(nodes, "create_chat_model", FakePatternModel)
    _seed_pattern_record(db_path, "p1", "demo-user", 10, ["熬夜", "压力"])
    _seed_pattern_record(db_path, "p2", "demo-user", 40, ["熬夜", "压力"])
    _seed_pattern_record(db_path, "p3", "demo-user", 70, ["熬夜"])
    _seed_pattern_record(db_path, "other", "other-user", 5, ["熬夜", "压力"])

    result = asyncio.run(
        graph.ainvoke(
            {
                "messages": [
                    HumanMessage(content="帮我看看过去365天头痛通常发生在什么情况下？")
                ]
            }
        )
    )

    assert result["intent"] == IntentType.SUMMARIZE_PATTERNS
    assert result["tool_result"]["patterns"]["record_count"] == 3
    assert len(result["tool_result"]["note_candidates"]) == 3
    assert all(
        "record_id" not in candidate and "owner_id" not in candidate
        for candidate in result["tool_result"]["note_candidates"]
    )
    assert result["messages"][-1].content == "这是基于已保存记录生成的个人模式回顾。"


def test_pattern_summary_rejects_causal_medical_inference(
    monkeypatch, tmp_path
) -> None:
    db_path = tmp_path / "unsafe-pattern-response.db"
    monkeypatch.setenv("BODYLOG_DB_PATH", str(db_path))
    monkeypatch.setattr(
        nodes,
        "create_chat_model",
        lambda: FakePatternModel("这是激素变化导致的头痛。"),
    )
    for index, days_ago in enumerate((10, 40, 70), start=1):
        _seed_pattern_record(
            db_path,
            f"unsafe-{index}",
            "demo-user",
            days_ago,
            ["熬夜", "压力"],
        )

    result = asyncio.run(
        graph.ainvoke(
            {"messages": [HumanMessage(content="总结过去365天头痛的个人规律。")]}
        )
    )

    response = result["messages"][-1].content
    assert "激素" not in response
    assert "导致" not in response
    assert "共同出现情况" in response


def test_pattern_internal_fields_use_deterministic_product_wording(
    monkeypatch, tmp_path
) -> None:
    db_path = tmp_path / "internal-pattern-response.db"
    monkeypatch.setenv("BODYLOG_DB_PATH", str(db_path))
    monkeypatch.setattr(
        nodes,
        "create_chat_model",
        lambda: FakePatternModel(
            "highlight_facts为空，note_candidates=null，尚无统计学意义。"
        ),
    )
    _seed_pattern_record(db_path, "internal-p1", "demo-user", 10, ["熬夜"])
    _seed_pattern_record(db_path, "internal-p2", "demo-user", 40, ["熬夜"])

    result = asyncio.run(
        graph.ainvoke(
            {"messages": [HumanMessage(content="总结过去365天头疼的个人规律。")]}
        )
    )
    response = result["messages"][-1].content

    assert "highlight_facts" not in response
    assert "note_candidates" not in response
    assert "null" not in response
    assert "统计学意义" not in response
    assert "当前没有达到展示阈值" in response
