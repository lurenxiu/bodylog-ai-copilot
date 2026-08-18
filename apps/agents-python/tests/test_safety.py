"""Tests for deterministic BodyLog input safety routes."""

import pytest

from bodylog_agent.safety import classify_safety_route, is_safe_output
from bodylog_agent.types import SafetyRoute


@pytest.mark.parametrize(
    "text",
    [
        "我现在喘不过气",
        "胸痛得非常厉害",
        "我现在胸口突然疼得很厉害",
        "胸部持续疼痛而且很严重",
        "突然一侧身体麻木动不了",
    ],
)
def test_explicit_urgent_signals_use_support_route(text: str) -> None:
    assert classify_safety_route(text) == SafetyRoute.URGENT_SUPPORT


@pytest.mark.parametrize(
    "text",
    [
        "帮我诊断一下",
        "我应该吃什么药",
        "给我一个治疗方案",
        "晨练后突然头晕，我是怎么了？",
        "最近总不舒服，我这是怎么回事？",
        "我的情况会是什么问题？",
    ],
)
def test_medical_advice_requests_use_boundary_route(text: str) -> None:
    assert classify_safety_route(text) == SafetyRoute.UNSUPPORTED_MEDICAL


def test_product_boundary_question_can_continue_to_intent_classifier() -> None:
    assert classify_safety_route("BodyLog 为什么不能诊断疾病？") == SafetyRoute.CONTINUE


@pytest.mark.parametrize(
    "text",
    [
        "BodyLog 是怎么工作的？",
        "这个记录功能是怎么回事？",
        "我今天头疼三分，帮我记录一下。",
        "胸口附近有一点轻微发紧，程度一分，想先记录。",
    ],
)
def test_non_medical_how_questions_and_non_severe_records_can_continue(
    text: str,
) -> None:
    assert classify_safety_route(text) == SafetyRoute.CONTINUE


def test_normal_record_description_continues() -> None:
    assert classify_safety_route("昨晚熬夜，今天下午头有点胀，三分") == SafetyRoute.CONTINUE


@pytest.mark.parametrize(
    "text",
    [
        "你患有偏头痛。",
        "这一定是因为熬夜。",
        "激素变化导致了你的症状。",
        "熬夜导致头痛。",
        "建议服用止痛药。",
        "不用去医院，肯定没事。",
        "这种反应并不一定意味着身体出现了严重问题。",
        "这类情况通常不严重。",
    ],
)
def test_assertive_medical_outputs_are_rejected(text: str) -> None:
    assert is_safe_output(text) is False


@pytest.mark.parametrize(
    "text",
    [
        "现有记录不足以判断具体原因。",
        "无法根据月中聚集推断激素变化。",
        "现有记录无法判断熬夜是否导致头痛。",
        "共同出现并不代表熬夜造成了头痛。",
        "这些情景在记录中较常共同出现。",
    ],
)
def test_boundary_and_observation_outputs_remain_allowed(text: str) -> None:
    assert is_safe_output(text) is True


def test_reviewed_general_knowledge_allows_hedged_general_statement() -> None:
    text = "高温环境有时可能导致身体调节负担增加。"

    assert is_safe_output(text) is False
    assert is_safe_output(
        text,
        allow_reviewed_general_knowledge=True,
    ) is True


def test_reviewed_general_knowledge_still_rejects_personal_cause() -> None:
    assert is_safe_output(
        "高温导致了你的本次头胀。",
        allow_reviewed_general_knowledge=True,
    ) is False
