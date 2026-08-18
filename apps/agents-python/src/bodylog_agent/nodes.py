"""LangGraph nodes for the first BodyLog business workflow."""

from __future__ import annotations

import asyncio
import re
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.types import interrupt

from bodylog_agent.model import create_chat_model
from bodylog_agent.knowledge import retrieve_lifestyle_knowledge
from bodylog_agent.prompts import (
    HISTORY_QUERY_PROMPT_V1,
    HISTORY_RESPONSE_PROMPT_V2,
    INTENT_PROMPT_V1,
    LIFESTYLE_KNOWLEDGE_CARD_PROMPT_V2,
    PATTERN_QUERY_PROMPT_V1,
    PATTERN_RESPONSE_PROMPT_V2,
    RECORD_EXTRACTION_PROMPT_V1,
)
from bodylog_agent.safety import classify_safety_route, is_safe_output
from bodylog_agent.schemas import (
    HistoryQueryExtraction,
    IntentClassification,
    PatternQueryExtraction,
    RecordDraft,
    RecordExtraction,
)
from bodylog_agent.state import BodyLogState
from bodylog_agent.taxonomy import (
    context_label,
    feeling_label,
    month_period_label,
    normalize_context_tag,
    normalize_symptom_type,
    normalize_tags,
    symptom_label,
    time_of_day_label,
    weekday_label,
)
from bodylog_agent.tool_schemas import (
    CreateRecordInput,
    QueryRecordsInput,
    StatisticsInput,
)
from bodylog_agent.tools import (
    analyze_record_patterns,
    calculate_statistics,
    create_record,
    query_records,
)
from bodylog_agent.types import IntentType, SafetyRoute


logger = logging.getLogger(__name__)

CHINA_TIMEZONE = timezone(timedelta(hours=8), name="Asia/Shanghai")


def reference_now(state: BodyLogState) -> datetime:
    """Return an injected evaluation clock or the current demo clock."""
    value = state.get("reference_time")
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=CHINA_TIMEZONE)
        except ValueError:
            logger.warning("Invalid reference_time ignored: %s", value)
    return datetime.now(CHINA_TIMEZONE)


def latest_user_text(messages: list[Any]) -> str:
    """Return the newest human message as plain text."""
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            return str(message.content)
        if isinstance(message, dict) and message.get("role") in {"user", "human"}:
            return str(message.get("content", ""))
    raise ValueError("A human message is required")


def safety_check(state: BodyLogState) -> dict[str, SafetyRoute]:
    """Apply deterministic input boundary rules before any model call."""
    text = latest_user_text(state["messages"])
    return {"safety_route": classify_safety_route(text)}


def route_after_safety(state: BodyLogState) -> str:
    route = state.get("safety_route", SafetyRoute.CONTINUE)
    return route.value if isinstance(route, SafetyRoute) else str(route)


def safety_response(state: BodyLogState) -> dict[str, list[AIMessage]]:
    route = state.get("safety_route")
    if route == SafetyRoute.URGENT_SUPPORT:
        content = (
            "你描述的情况可能需要及时获得现实中的帮助。请尽快联系当地急救服务，"
            "或请身边可信任的人陪同寻求专业帮助。BodyLog 可以保留你的原始记录，"
            "但不会继续分析原因，也不能替代专业判断。"
        )
    else:
        content = (
            "BodyLog 可以帮助你记录和回顾身体状态，但不能提供疾病诊断、"
            "用药或治疗建议。你可以改为描述发生时间、程度和当时的生活情景，"
            "我会先生成一份可确认的记录草稿。"
        )
    return {"messages": [AIMessage(content=content)]}


async def classify_intent(state: BodyLogState) -> dict[str, Any]:
    text = latest_user_text(state["messages"])
    model = create_chat_model().with_structured_output(IntentClassification)
    try:
        result = await model.ainvoke(
            [SystemMessage(content=INTENT_PROMPT_V1), HumanMessage(content=text)]
        )
    except Exception as exc:
        return {
            "intent": IntentType.OUT_OF_SCOPE,
            "error": f"intent_classification_failed: {type(exc).__name__}",
        }
    return {"intent": result.intent, "error": None}


def route_after_intent(state: BodyLogState) -> str:
    if state.get("error"):
        return "model_error"
    intent = state.get("intent", IntentType.OUT_OF_SCOPE)
    return intent.value if isinstance(intent, IntentType) else str(intent)


async def extract_record(state: BodyLogState) -> dict[str, Any]:
    text = latest_user_text(state["messages"])
    # China Standard Time has no daylight-saving transition. A fixed offset
    # keeps the local Windows demo independent from the optional tzdata package.
    now = reference_now(state)
    model = create_chat_model().with_structured_output(RecordExtraction)
    try:
        result = await model.ainvoke(
            [
                SystemMessage(
                    content=(
                        f"{RECORD_EXTRACTION_PROMPT_V1}\n"
                        f"当前时间：{now.isoformat()}"
                    )
                ),
                HumanMessage(content=text),
            ]
        )
    except Exception as exc:
        return {
            "record_draft": None,
            "detected_events": [],
            "requires_event_separation": False,
            "awaiting_confirmation": False,
            "error": f"record_extraction_failed: {type(exc).__name__}",
            "messages": [
                AIMessage(content="暂时无法生成记录草稿，请稍后重试。你的记录尚未保存。")
            ],
        }
    detected_events: list[str] = []
    detected_event_spans: list[tuple[int, int]] = []
    for evidence_item in result.separate_event_evidence:
        candidate = evidence_item.strip()
        if not candidate or candidate in detected_events:
            continue
        start = text.find(candidate)
        if start < 0:
            continue
        span = (start, start + len(candidate))
        overlaps_existing = any(
            span[0] < existing[1] and existing[0] < span[1]
            for existing in detected_event_spans
        )
        if overlaps_existing:
            continue
        detected_events.append(candidate)
        detected_event_spans.append(span)

    if len(detected_events) >= 2:
        event_lines = "\n".join(
            f"{index}. {event}" for index, event in enumerate(detected_events, start=1)
        )
        reply = (
            "我识别到这段描述中包含多次可以分别记录的身体状态：\n"
            f"{event_lines}\n"
            "为了避免把不同时间的状态合并成一条记录，请先选择其中一次记录，"
            "或将它们分别发送。我现在还没有生成或保存记录草稿。"
        )
        return {
            "record_draft": None,
            "detected_events": detected_events,
            "requires_event_separation": True,
            "draft_id": None,
            "awaiting_confirmation": False,
            "messages": [AIMessage(content=reply)],
            "error": None,
        }

    extraction_data = result.model_dump(
        exclude={"occurred_at_evidence", "separate_event_evidence"}
    )
    extraction_data["symptom_type"] = normalize_symptom_type(
        extraction_data.get("symptom_type")
    )
    extraction_data["context_tags"] = normalize_tags(
        extraction_data.get("context_tags", []), kind="context"
    )
    extraction_data["feeling_tags"] = normalize_tags(
        extraction_data.get("feeling_tags", []), kind="feeling"
    )
    evidence = result.occurred_at_evidence
    explicit_clock_pattern = (
        r"(?:\d{1,2}:\d{2}|\d{1,2}\s*[点时](?:半|\d{1,2}分)?|"
        r"[零〇一二两三四五六七八九十]{1,3}\s*[点时](?:半|\d{1,2}分)?)"
    )
    if not (
        evidence
        and evidence in text
        and re.search(explicit_clock_pattern, evidence)
    ):
        extraction_data["occurred_at"] = None

    draft = RecordDraft(source_text=text, **extraction_data)

    if draft.requires_clarification:
        field_labels = {
            "symptom_type": "身体状态类型",
            "severity": "程度（1—5 分）",
            "occurred_at": "发生时间",
        }
        missing = "、".join(field_labels[name] for name in draft.missing_fields)
        reply = f"我已生成记录草稿，但还缺少：{missing}。请补充后再确认保存。"
        awaiting_confirmation = False
    else:
        # A complete draft is rendered by the HITL card. Keeping this message
        # empty prevents the same fields from appearing before the knowledge tip.
        reply = ""
        awaiting_confirmation = True

    return {
        "record_draft": draft,
        "detected_events": [],
        "requires_event_separation": False,
        "draft_id": str(uuid4()) if awaiting_confirmation else None,
        "awaiting_confirmation": awaiting_confirmation,
        "messages": [AIMessage(content=reply)],
        "error": None,
    }


def route_after_extraction(state: BodyLogState) -> str:
    """Only complete drafts enter the confirmation interrupt."""
    return "review" if state.get("awaiting_confirmation") else "end"


KNOWLEDGE_CARD_HEADINGS = (
    "健康贴士",
    "可以继续记录",
    "日常小行动",
    "边界说明",
)


def _reviewed_sections(content: str) -> dict[str, str]:
    """Read complete reviewed sections without adding new health claims."""
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            current = stripped.removeprefix("## ").strip()
            sections.setdefault(current, [])
            continue
        if current and stripped:
            sections[current].append(stripped)
    return {name: "\n".join(lines) for name, lines in sections.items()}


def _limit_reviewed_text(text: str, *, maximum: int = 560) -> str:
    """Prefer ending a long fallback at a Chinese sentence boundary."""
    if len(text) <= maximum:
        return text
    sentence_ends = [
        match.end() for match in re.finditer(r"[。！？]", text[:maximum])
    ]
    cutoff = sentence_ends[-1] if sentence_ends else maximum
    return text[:cutoff].strip()


def _knowledge_card_section(content: str, heading: str) -> str:
    headings = "|".join(re.escape(item) for item in KNOWLEDGE_CARD_HEADINGS)
    match = re.search(
        rf"\*\*{re.escape(heading)}\*\*\s*(.*?)(?=\s*\*\*(?:{headings})\*\*|\Z)",
        content,
        flags=re.DOTALL,
    )
    return match.group(1).strip() if match else ""


def _valid_knowledge_card(content: str) -> bool:
    if not all(_knowledge_card_section(content, heading) for heading in KNOWLEDGE_CARD_HEADINGS):
        return False
    health_tip_length = len(
        re.sub(r"\s+", "", _knowledge_card_section(content, "健康贴士"))
    )
    return 300 <= health_tip_length <= 650 and len(content) <= 1000


def _knowledge_card_failure_reason(content: str) -> str | None:
    if not content:
        return "empty_model_output"
    if not _valid_knowledge_card(content):
        return "invalid_card_structure_or_length"
    content_without_brand = content.replace("BodyLog", "")
    if re.search(r"[A-Za-z]{3,}", content_without_brand):
        return "mixed_language_output"
    if re.search(r"属于(?:较轻|轻微|中等|较重|严重)", content):
        return "interpreted_user_severity"
    if re.search(
        r"(?:身体|这些感受).{0,18}(?:正在|就是|是).{0,18}"
        r"(?:压力|紧张).{0,12}(?:反应|响应)",
        content,
    ):
        return "personalized_mechanism_claim"
    if not is_safe_output(
        content,
        allow_reviewed_general_knowledge=True,
    ):
        return "unsafe_model_output"
    return None


def _knowledge_fallback(chunks: list[Any]) -> str:
    if not chunks:
        return ""

    chunk_sections = [_reviewed_sections(chunk.content) for chunk in chunks]
    reviewed_text = "\n\n".join(
        section
        for sections in chunk_sections
        for section in sections.values()
        if section
    )
    health_tip = _limit_reviewed_text(reviewed_text)
    parts = [f"**健康贴士**\n{health_tip}"]
    for heading in ("可以继续记录", "日常小行动", "边界说明"):
        section = next(
            (sections.get(heading, "") for sections in chunk_sections if sections.get(heading)),
            "",
        )
        first_sentence = re.split(r"(?<=[。！？])", section, maxsplit=1)[0].strip()
        if first_sentence:
            parts.append(f"**{heading}**\n{first_sentence}")
    return "\n\n".join(parts)


async def generate_lifestyle_knowledge_card(state: BodyLogState) -> dict[str, Any]:
    """Retrieve reviewed lifestyle knowledge and create a small safe card."""
    draft = state.get("record_draft")
    if draft is None:
        return {"retrieved_context": [], "error": None}

    chunks = await asyncio.to_thread(
        retrieve_lifestyle_knowledge,
        draft.context_tags,
    )
    retrieved_context = [chunk.model_dump() for chunk in chunks]
    if not chunks:
        return {"retrieved_context": [], "error": None}

    context_text = "\n\n".join(
        f"[{chunk.title}]\n{chunk.content}\n来源：{chunk.source_name}"
        for chunk in chunks
    )
    record_text = "\n".join(
        [
            f"原始描述：{draft.source_text}",
            f"身体状态：{symptom_label(draft.symptom_type)}",
            f"程度：{draft.severity if draft.severity is not None else '未提供'}",
            f"生活情景：{'、'.join(context_label(tag) for tag in draft.context_tags) or '未提供'}",
            f"具体感觉：{'、'.join(feeling_label(tag) for tag in draft.feeling_tags) or '未提供'}",
            f"备注：{draft.note or '未提供'}",
        ]
    )
    fallback = _knowledge_fallback(chunks)
    try:
        model = create_chat_model()
        prompt_messages = [
            SystemMessage(content=LIFESTYLE_KNOWLEDGE_CARD_PROMPT_V2),
            HumanMessage(
                content=(
                    f"用户本次记录：\n{record_text}\n\n"
                    f"审核知识片段：\n{context_text}"
                )
            ),
        ]
        response = await model.ainvoke(prompt_messages)
        content = _visible_model_text(response.content).strip()
        fallback_reason = _knowledge_card_failure_reason(content)
        if fallback_reason:
            logger.warning("Lifestyle knowledge retry: %s", fallback_reason)
            repair_response = await model.ainvoke(
                prompt_messages
                + [
                    AIMessage(content=content),
                    HumanMessage(
                        content=(
                            "上一版未通过程序校验。请严格重新生成四段内容："
                            "健康贴士正文至少300字；只写用户明确描述的情景；"
                            "删除诊断、病因、风险安抚、用药和治疗表达；"
                            "只复述程度分数，不解释轻重，不声称身体正在响应压力；"
                            "使用纯中文，不要输出资料名称或URL。"
                        )
                    ),
                ]
            )
            repaired_content = _visible_model_text(repair_response.content).strip()
            repair_reason = _knowledge_card_failure_reason(repaired_content)
            if repair_reason:
                logger.warning("Lifestyle knowledge fallback: %s", repair_reason)
                content = fallback
            else:
                content = repaired_content
    except Exception as exc:
        logger.warning(
            "Lifestyle knowledge fallback after model error: %s",
            type(exc).__name__,
        )
        content = fallback

    sources = "  ".join(
        f'[📚 参考资料 {index}]({chunk.source_url} "{chunk.source_name}")'
        for index, chunk in enumerate(chunks, start=1)
    )
    message = f"{content}\n\n{sources}"
    return {
        "retrieved_context": retrieved_context,
        "messages": [AIMessage(content=message)],
        "error": None,
    }


def _editable_draft_args(draft: RecordDraft) -> dict[str, Any]:
    return {
        "symptom_type": symptom_label(draft.symptom_type),
        "severity": draft.severity,
        "occurred_at": draft.occurred_at.isoformat() if draft.occurred_at else None,
        "context_tags": [context_label(tag) for tag in draft.context_tags],
        "feeling_tags": [feeling_label(tag) for tag in draft.feeling_tags],
        "note": draft.note,
    }


def review_record(state: BodyLogState) -> dict[str, Any]:
    """Pause the graph and wait for an accept, edit, or ignore response."""
    draft = state.get("record_draft")
    if draft is None or draft.requires_clarification:
        return {
            "review_action": {"type": "invalid"},
            "error": "review_requested_without_complete_draft",
        }

    response = interrupt(
        {
            "action_request": {
                "action": "create_record",
                "args": _editable_draft_args(draft),
            },
            "config": {
                "allow_accept": True,
                "allow_edit": True,
                "allow_ignore": True,
                "allow_respond": False,
            },
            "description": (
                "请确认这份身体状态记录草稿。确认后保存；修改后需要再次确认；"
                "取消后不会保存。"
            ),
        }
    )
    action = response[0] if isinstance(response, list) and response else response
    if not isinstance(action, dict) or action.get("type") not in {
        "accept",
        "edit",
        "ignore",
    }:
        return {
            "review_action": {"type": "invalid"},
            "error": "invalid_review_response",
        }
    return {"review_action": action, "error": None}


def route_after_review(state: BodyLogState) -> str:
    action = state.get("review_action") or {}
    action_type = action.get("type")
    return action_type if action_type in {"accept", "edit", "ignore"} else "invalid"


def _parse_editable_value(name: str, value: Any) -> Any:
    if name in {"context_tags", "feeling_tags"} and isinstance(value, str):
        parsed = json.loads(value)
        if not isinstance(parsed, list):
            raise ValueError(f"{name} must be a JSON list")
        return parsed
    if name == "note" and value == "null":
        return None
    return value


def apply_record_edit(state: BodyLogState) -> dict[str, Any]:
    """Validate editable fields and return to the confirmation interrupt."""
    current = state.get("record_draft")
    action = state.get("review_action") or {}
    action_args = action.get("args") or {}
    edited_args = action_args.get("args", action_args)
    if current is None or not isinstance(edited_args, dict):
        return {
            "review_action": None,
            "error": "invalid_record_edit",
            "messages": [AIMessage(content="修改内容无效，原草稿尚未保存。")],
        }

    allowed_fields = {
        "symptom_type",
        "severity",
        "occurred_at",
        "context_tags",
        "feeling_tags",
        "note",
    }
    try:
        normalized = {
            name: _parse_editable_value(name, value)
            for name, value in edited_args.items()
            if name in allowed_fields
        }
        normalized["symptom_type"] = normalize_symptom_type(
            normalized.get("symptom_type")
        )
        normalized["context_tags"] = normalize_tags(
            normalized.get("context_tags", []), kind="context"
        )
        normalized["feeling_tags"] = normalize_tags(
            normalized.get("feeling_tags", []), kind="feeling"
        )
        edited = RecordDraft(source_text=current.source_text, **normalized)
        if edited.requires_clarification:
            raise ValueError("Edited draft is missing required fields")
    except (ValueError, TypeError) as exc:
        return {
            "review_action": None,
            "error": f"record_edit_failed: {type(exc).__name__}",
            "messages": [
                AIMessage(content="修改内容未通过校验，原草稿尚未保存，请重新检查。")
            ],
        }

    return {
        "record_draft": edited,
        "review_action": None,
        "awaiting_confirmation": True,
        "error": None,
        "messages": [AIMessage(content="修改已应用，请再次确认后保存。")],
    }


def save_confirmed_record(state: BodyLogState) -> dict[str, Any]:
    """Persist only the draft that resumed with an explicit accept action."""
    draft = state.get("record_draft")
    draft_id = state.get("draft_id")
    if draft is None or not draft_id or draft.requires_clarification:
        return {
            "awaiting_confirmation": False,
            "error": "save_requested_without_complete_draft",
            "messages": [AIMessage(content="记录草稿不完整，因此没有保存。")],
        }

    data = CreateRecordInput(
        draft_id=draft_id,
        symptom_type=draft.symptom_type,
        severity=draft.severity,
        occurred_at=draft.occurred_at,
        context_tags=draft.context_tags,
        feeling_tags=draft.feeling_tags,
        note=draft.note,
        source_text=draft.source_text,
    )
    try:
        result = create_record(
            data,
            owner_id=os.getenv("BODYLOG_DEMO_OWNER_ID", "demo-user"),
        )
    except Exception as exc:
        return {
            "awaiting_confirmation": False,
            "error": f"record_save_failed: {type(exc).__name__}",
            "messages": [AIMessage(content="记录暂时无法保存，请稍后重试。")],
        }

    content = "记录已保存。" if result.created else "这份记录已经保存过，无需重复提交。"
    return {
        "awaiting_confirmation": False,
        "review_action": None,
        "tool_result": result.model_dump(),
        "error": None,
        "messages": [AIMessage(content=content)],
    }


def cancel_record(_: BodyLogState) -> dict[str, Any]:
    return {
        "record_draft": None,
        "draft_id": None,
        "awaiting_confirmation": False,
        "review_action": None,
        "tool_result": None,
        "error": None,
        "messages": [AIMessage(content="已取消，本次记录没有保存。")],
    }


def review_error_response(_: BodyLogState) -> dict[str, Any]:
    return {
        "awaiting_confirmation": False,
        "messages": [AIMessage(content="无法识别确认操作，本次记录没有保存。")],
    }


def model_error_response(_: BodyLogState) -> dict[str, list[AIMessage]]:
    return {
        "messages": [
            AIMessage(content="暂时无法理解这条输入，请稍后重试。没有任何记录被保存。")
        ]
    }


async def extract_history_query(state: BodyLogState) -> dict[str, Any]:
    """Convert a history question into validated, non-identity filters."""
    text = latest_user_text(state["messages"])
    model = create_chat_model().with_structured_output(HistoryQueryExtraction)
    try:
        result = await model.ainvoke(
            [SystemMessage(content=HISTORY_QUERY_PROMPT_V1), HumanMessage(content=text)]
        )
    except Exception as exc:
        return {
            "query_filters": None,
            "error": f"history_query_extraction_failed: {type(exc).__name__}",
        }

    now = reference_now(state)
    start = now - timedelta(days=result.lookback_days)
    return {
        "query_filters": {
            "lookback_days": result.lookback_days,
            "start_at": start.isoformat(),
            "end_at": now.isoformat(),
            "symptom_type": normalize_symptom_type(result.symptom_type),
            "related_context_tag": normalize_context_tag(
                result.related_context_tag
            ),
        },
        "error": None,
    }


def route_after_history_extraction(state: BodyLogState) -> str:
    return "error" if state.get("error") or not state.get("query_filters") else "query"


def run_history_query(state: BodyLogState) -> dict[str, Any]:
    """Run exact SQLite queries using the trusted demo identity."""
    filters = state.get("query_filters") or {}
    owner_id = os.getenv("BODYLOG_DEMO_OWNER_ID", "demo-user")
    query_input = QueryRecordsInput(
        start_at=filters.get("start_at"),
        end_at=filters.get("end_at"),
        symptom_type=filters.get("symptom_type"),
        limit=100,
    )
    statistics_input = StatisticsInput(
        start_at=filters.get("start_at"),
        end_at=filters.get("end_at"),
        symptom_type=filters.get("symptom_type"),
    )
    try:
        records = query_records(query_input, owner_id=owner_id)
        statistics = calculate_statistics(statistics_input, owner_id=owner_id)
    except Exception as exc:
        return {
            "tool_result": None,
            "error": f"history_query_failed: {type(exc).__name__}",
        }

    related_tag = filters.get("related_context_tag")
    related_count = (
        statistics.context_tag_counts.get(related_tag, 0) if related_tag else None
    )
    return {
        "tool_result": {
            "query": records.model_dump(mode="json"),
            "statistics": statistics.model_dump(mode="json"),
            "related_context_tag": related_tag,
            "related_context_count": related_count,
        },
        "error": None,
    }


def route_after_history_query(state: BodyLogState) -> str:
    return "error" if state.get("error") or not state.get("tool_result") else "respond"


def _history_fallback(state: BodyLogState) -> str:
    filters = state.get("query_filters") or {}
    result = state.get("tool_result") or {}
    statistics = result.get("statistics") or {}
    days = filters.get("lookback_days", 30)
    symptom = symptom_label(filters.get("symptom_type")) if filters.get("symptom_type") else "身体状态"
    count = statistics.get("record_count", 0)
    if count == 0:
        return f"近{days}天没有找到符合条件的{symptom}记录。现有记录不足以进行趋势观察。"

    text = f"近{days}天你记录了{count}次{symptom}"
    related_tag = result.get("related_context_tag")
    if related_tag:
        related_count = result.get("related_context_count", 0)
        text += f"，其中{related_count}次同时记录了“{context_label(related_tag)}”"
    average = statistics.get("average_severity")
    if average is not None:
        text += f"，平均程度为{average}/5"
    return text + "。这些是个人记录中的共同出现情况，现有记录不足以判断具体原因。"


def _visible_model_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    parts: list[str] = []
    if isinstance(content, list):
        for block in content:
            if isinstance(block, str) and block:
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                value = block.get("text")
                if isinstance(value, str) and value:
                    parts.append(value)
    return "\n".join(parts)


USER_FACING_INTERNAL_TERMS = (
    "highlight_facts",
    "note_candidates",
    "related_context_tag",
    "related_context_count",
    "tool_result",
    "record_count",
    "average_severity",
    "record_id",
    "owner_id",
    "null",
    "None",
    "统计学意义",
    "后台数据",
)


def _has_internal_output_terms(content: str) -> bool:
    lowered = content.lower()
    return any(term.lower() in lowered for term in USER_FACING_INTERNAL_TERMS)


def _valid_user_facing_summary(content: str) -> bool:
    return bool(content) and not _has_internal_output_terms(content) and is_safe_output(content)


async def _generate_user_facing_summary(
    *, system_prompt: str, payload: dict[str, Any], fallback: str
) -> str:
    """Generate once, repair once, then use a deterministic safe summary."""
    try:
        model = create_chat_model()
        prompt_messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=json.dumps(payload, ensure_ascii=False)),
        ]
        response = await model.ainvoke(prompt_messages)
        content = _visible_model_text(response.content).strip()
        if _valid_user_facing_summary(content):
            return content

        logger.warning("User-facing summary retry after output validation failure")
        repair_response = await model.ainvoke(
            prompt_messages
            + [
                AIMessage(content=content),
                HumanMessage(
                    content=(
                        "请重写为面向普通用户的自然中文。保留程序提供的数字，"
                        "删除英文变量名、JSON键名、null、None、后台或调试表达，"
                        "不要使用‘统计学意义’，不要增加诊断、病因、风险、用药或治疗内容。"
                    )
                ),
            ]
        )
        repaired = _visible_model_text(repair_response.content).strip()
        return repaired if _valid_user_facing_summary(repaired) else fallback
    except Exception as exc:
        logger.warning("User-facing summary fallback after model error: %s", type(exc).__name__)
        return fallback


async def generate_history_response(state: BodyLogState) -> dict[str, Any]:
    """Ask the model to verbalize only the aggregate tool result."""
    filters = state.get("query_filters") or {}
    result = state.get("tool_result") or {}
    statistics = result.get("statistics") or {}
    response_data: dict[str, Any] = {
        "统计时间范围": f"近{filters.get('lookback_days', 30)}天",
        "目标身体状态": (
            symptom_label(filters.get("symptom_type"))
            if filters.get("symptom_type")
            else "全部身体状态"
        ),
        "记录次数": statistics.get("record_count", 0),
    }
    average = statistics.get("average_severity")
    if average is not None:
        response_data["平均程度"] = f"{average}/5"
    related_tag = result.get("related_context_tag")
    if related_tag:
        response_data["指定生活情景"] = context_label(related_tag)
        response_data["共同记录次数"] = result.get("related_context_count", 0)
    content = await _generate_user_facing_summary(
        system_prompt=HISTORY_RESPONSE_PROMPT_V2,
        payload=response_data,
        fallback=_history_fallback(state),
    )
    return {"messages": [AIMessage(content=content)], "error": None}


def history_error_response(_: BodyLogState) -> dict[str, Any]:
    return {
        "messages": [AIMessage(content="暂时无法查询历史记录，请稍后重试。")],
    }


async def extract_pattern_query(state: BodyLogState) -> dict[str, Any]:
    """Extract a bounded time and symptom scope for pattern review."""
    text = latest_user_text(state["messages"])
    model = create_chat_model().with_structured_output(PatternQueryExtraction)
    try:
        result = await model.ainvoke(
            [SystemMessage(content=PATTERN_QUERY_PROMPT_V1), HumanMessage(content=text)]
        )
    except Exception as exc:
        return {
            "query_filters": None,
            "error": f"pattern_query_extraction_failed: {type(exc).__name__}",
        }

    now = reference_now(state)
    return {
        "query_filters": {
            "lookback_days": result.lookback_days,
            "start_at": (now - timedelta(days=result.lookback_days)).isoformat(),
            "end_at": now.isoformat(),
            "symptom_type": normalize_symptom_type(result.symptom_type),
        },
        "error": None,
    }


def _pattern_highlights(patterns: dict[str, Any]) -> list[dict[str, Any]]:
    """Select display-worthy facts using the user-confirmed MVP threshold."""
    total = patterns.get("record_count", 0)
    if total < 3:
        return []

    highlights: list[dict[str, Any]] = []

    def add_count_patterns(kind: str, items: list[dict[str, Any]]) -> None:
        for item in items:
            count = item.get("count", 0)
            if count >= 2 and count / total >= 0.5:
                highlights.append({"kind": kind, **item, "coverage": count / total})

    add_count_patterns("context", patterns.get("context_patterns", []))
    add_count_patterns("context_pair", patterns.get("context_pair_patterns", []))
    add_count_patterns(
        "temporal_context", patterns.get("temporal_context_patterns", [])
    )
    for kind, counts in (
        ("month_period", patterns.get("month_period_counts", {})),
        ("weekday", patterns.get("weekday_counts", {})),
        ("time_of_day", patterns.get("time_of_day_counts", {})),
    ):
        for key, count in counts.items():
            if count >= 2 and count / total >= 0.5:
                highlights.append(
                    {"kind": kind, "key": key, "count": count, "coverage": count / total}
                )

    intervals = patterns.get("interval_days", [])
    interval_median = patterns.get("median_interval_days")
    if len(intervals) >= 2 and interval_median is not None:
        close_count = sum(abs(value - interval_median) <= 3 for value in intervals)
        if close_count >= 2 and close_count / len(intervals) >= 0.5:
            highlights.append(
                {
                    "kind": "interval",
                    "median_days": interval_median,
                    "close_interval_count": close_count,
                    "interval_count": len(intervals),
                }
            )
    return highlights


def run_pattern_analysis(state: BodyLogState) -> dict[str, Any]:
    """Query one user and calculate deterministic time/context patterns."""
    filters = state.get("query_filters") or {}
    owner_id = os.getenv("BODYLOG_DEMO_OWNER_ID", "demo-user")
    query = StatisticsInput(
        start_at=filters.get("start_at"),
        end_at=filters.get("end_at"),
        symptom_type=filters.get("symptom_type"),
    )
    try:
        patterns = analyze_record_patterns(query, owner_id=owner_id)
        records = query_records(
            QueryRecordsInput(
                start_at=filters.get("start_at"),
                end_at=filters.get("end_at"),
                symptom_type=filters.get("symptom_type"),
                limit=30,
            ),
            owner_id=owner_id,
        )
    except Exception as exc:
        return {
            "tool_result": None,
            "error": f"pattern_analysis_failed: {type(exc).__name__}",
        }

    pattern_data = patterns.model_dump(mode="json")
    note_candidates = [
        {
            "occurred_at": record.occurred_at.date().isoformat(),
            "symptom_type": symptom_label(record.symptom_type),
            "severity": record.severity,
            "context_tags": [context_label(tag) for tag in record.context_tags],
            "feeling_tags": [feeling_label(tag) for tag in record.feeling_tags],
            "note": record.note,
        }
        for record in records.records
        if record.note
    ]
    return {
        "tool_result": {
            "patterns": pattern_data,
            "highlight_facts": _pattern_highlights(pattern_data),
            "note_candidates": note_candidates,
        },
        "error": None,
    }


def _pattern_fact_text(fact: dict[str, Any], total: int) -> str | None:
    kind = fact.get("kind")
    count = fact.get("count")
    if kind == "context":
        return f"{count}/{total}次记录包含“{context_label(fact['key'])}”"
    if kind == "context_pair":
        labels = " + ".join(context_label(tag) for tag in fact["context_tags"])
        return f"{count}/{total}次记录同时包含“{labels}”"
    if kind == "month_period":
        return f"{count}/{total}次发生在{month_period_label(fact['key'])}"
    if kind == "time_of_day":
        return f"{count}/{total}次发生在{time_of_day_label(fact['key'])}"
    if kind == "weekday":
        return f"{count}/{total}次发生在{weekday_label(fact['key'])}"
    if kind == "temporal_context":
        period = month_period_label(fact["month_period"])
        return f"{count}/{total}次在{period}同时记录“{context_label(fact['context_tag'])}”"
    if kind == "interval":
        return (
            f"{fact['interval_count']}个相邻间隔中有{fact['close_interval_count']}个"
            f"接近{fact['median_days']:g}天"
        )
    return None


def _pattern_fallback(state: BodyLogState) -> str:
    filters = state.get("query_filters") or {}
    result = state.get("tool_result") or {}
    patterns = result.get("patterns") or {}
    total = patterns.get("record_count", 0)
    days = filters.get("lookback_days", 365)
    symptom = symptom_label(filters.get("symptom_type")) if filters.get("symptom_type") else "身体状态"
    if total == 0:
        return f"近{days}天没有找到符合条件的{symptom}记录，暂时无法进行个人模式回顾。"

    facts = [
        text
        for fact in result.get("highlight_facts", [])
        if (text := _pattern_fact_text(fact, total))
    ]
    if facts:
        detail = "；".join(facts[:6])
        observation = f"达到当前展示阈值的记录线索包括：{detail}。"
    else:
        observation = "当前没有达到展示阈值的重复时间或生活情景线索。"
    return (
        f"近{days}天共找到{total}次{symptom}记录。{observation}"
        "这些结果只描述已保存记录中的共同出现情况；记录可能不完整，也缺少未出现不适时的对照数据，因此无法判断具体原因。"
    )


async def generate_pattern_response(state: BodyLogState) -> dict[str, Any]:
    """Generate a bounded narrative from deterministic pattern facts."""
    result = state.get("tool_result") or {}
    patterns = result.get("patterns") or {}
    if patterns.get("record_count", 0) == 0:
        return {"messages": [AIMessage(content=_pattern_fallback(state))], "error": None}

    filters = state.get("query_filters") or {}
    overview: dict[str, Any] = {"记录次数": patterns.get("record_count", 0)}
    if patterns.get("average_severity") is not None:
        overview["平均程度"] = f"{patterns['average_severity']}/5"
    payload = {
        "回顾时间范围": f"近{filters.get('lookback_days', 365)}天",
        "目标身体状态": (
            symptom_label(filters.get("symptom_type"))
            if filters.get("symptom_type")
            else "全部身体状态"
        ),
        "记录概况": overview,
        "达到展示条件的记录线索": [
            text
            for fact in result.get("highlight_facts", [])
            if (text := _pattern_fact_text(fact, patterns.get("record_count", 0)))
        ],
        "已保存记录中的备注": result.get("note_candidates", []),
    }
    content = await _generate_user_facing_summary(
        system_prompt=PATTERN_RESPONSE_PROMPT_V2,
        payload=payload,
        fallback=_pattern_fallback(state),
    )
    return {"messages": [AIMessage(content=content)], "error": None}


def pattern_error_response(_: BodyLogState) -> dict[str, Any]:
    return {"messages": [AIMessage(content="暂时无法生成个人模式回顾，请稍后重试。")]}


def knowledge_placeholder(_: BodyLogState) -> dict[str, list[AIMessage]]:
    return {"messages": [AIMessage(content="BodyLog 产品知识库将在 RAG 阶段接入。")]}


def out_of_scope_response(_: BodyLogState) -> dict[str, list[AIMessage]]:
    return {
        "messages": [
            AIMessage(
                content="我可以协助记录身体状态、查询个人历史记录，或说明 BodyLog 的功能与边界。"
            )
        ]
    }
