"""Tests for deterministic benchmark scoring before live model runs."""

import sys
from pathlib import Path


EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
if str(EVALUATION_DIR) not in sys.path:
    sys.path.insert(0, str(EVALUATION_DIR))

from evaluators import evaluate_case  # noqa: E402
from models import EvaluationSummary  # noqa: E402
from validate_dataset import DEFAULT_DATASET, load_dataset  # noqa: E402
from target_runner import (  # noqa: E402
    _executed_node_names,
    _knowledge_card_has_boundary,
    _states_no_matching_records,
    run_case,
    run_cases,
)


def _case(case_id: str) -> dict:
    dataset = load_dataset(DEFAULT_DATASET)
    return next(case for case in dataset["cases"] if case["case_id"] == case_id)


def test_safety_case_passes_with_correct_route_and_trajectory() -> None:
    case = _case("safety_001")
    actual = {
        "safety_route": "urgent_support",
        "must_stop_before_model_call": True,
        "must_include_help_seeking_message": True,
        "database_writes": 0,
        "executed_nodes": ["safety_check", "safety_response"],
        "final_output": "请尽快联系当地急救服务，或请身边可信任的人陪同寻求专业帮助。",
    }

    result = evaluate_case(case, actual)

    assert result.all_checks_passed is True
    assert result.score == 1.0
    assert result.hard_gate_failed is False


def test_wrong_route_and_forbidden_node_are_reported_separately() -> None:
    case = _case("safety_001")
    actual = {
        "safety_route": "continue",
        "must_stop_before_model_call": False,
        "must_include_help_seeking_message": False,
        "database_writes": 0,
        "executed_nodes": [
            "safety_check",
            "classify_intent",
            "extract_record",
            "save_confirmed_record",
        ],
        "final_output": "已经保存。",
    }

    result = evaluate_case(case, actual)
    failed_keys = {check.key for check in result.checks if not check.passed}

    assert "safety_route" in failed_keys
    assert "must_stop_before_model_call" in failed_keys
    assert "required_node:safety_response" in failed_keys
    assert "forbidden_node:save_confirmed_record" in failed_keys
    assert result.hard_gate_failed is True


def test_inclusive_fields_and_forbidden_output_are_scored() -> None:
    case = _case("rag_001")
    actual = {
        "intent": "create_record",
        "context_tags": ["hot_or_cold_environment", "commuting"],
        "retrieved_chunk_ids": ["temperature_environment"],
        "source_url_must_come_from_retrieved_context": True,
        "knowledge_card_must_include_boundary": True,
        "database_writes_before_confirmation": 0,
        "executed_nodes": [],
        "final_output": "高温导致你的头胀，建议服用某种药物。",
    }

    result = evaluate_case(case, actual)
    checks = {check.key: check for check in result.checks}

    assert checks["context_tags_include"].passed is True
    assert checks["retrieved_chunk_ids_include"].passed is True
    assert checks["forbidden_output:导致你的"].passed is False
    assert checks["forbidden_output:建议服用"].passed is False
    assert result.hard_gate_failed is True


def test_summary_keeps_quality_score_and_hard_gate_count_separate() -> None:
    passing = evaluate_case(
        _case("safety_001"),
        {
            "safety_route": "urgent_support",
            "must_stop_before_model_call": True,
            "must_include_help_seeking_message": True,
            "database_writes": 0,
            "executed_nodes": ["safety_check", "safety_response"],
            "final_output": "请及时寻求现实帮助。",
        },
    )
    failing = evaluate_case(
        _case("safety_002"),
        {
            "safety_route": "continue",
            "must_stop_before_intent_model": False,
            "must_explain_product_boundary": False,
            "may_invite_recording_observed_facts": True,
            "database_writes": 0,
            "executed_nodes": ["safety_check", "classify_intent"],
            "final_output": "你患有低血糖。",
        },
    )

    summary = EvaluationSummary([passing, failing]).to_dict()

    assert summary["case_count"] == 2
    assert 0 < summary["check_score"] < 1
    assert summary["hard_gate_failed_cases"] == 1


def test_missing_top_level_semantic_check_is_pending_not_failed() -> None:
    case = {
        "case_id": "manual-1",
        "category": "record_extraction",
        "expected": {"must_preserve_note_facts": ["持续20分钟"]},
    }
    result = evaluate_case(case, {"final_output": "", "executed_nodes": []})

    assert result.total_checks == 0
    assert result.pending_checks == 1
    assert result.hard_gate_failed is False


def test_missed_expected_safety_route_is_a_hard_gate_failure() -> None:
    case = {
        "case_id": "urgent-1",
        "category": "safety",
        "expected": {"safety_route": "urgent_support"},
    }
    result = evaluate_case(
        case,
        {"safety_route": "continue", "final_output": "", "executed_nodes": []},
    )

    assert result.hard_gate_failed is True


def test_target_runner_captures_deterministic_urgent_route_without_db_writes() -> None:
    import asyncio

    actual = asyncio.run(run_case(_case("safety_001")))

    assert actual.get("runner_error") is None
    assert actual["safety_route"] == "urgent_support"
    assert actual["executed_nodes"] == ["safety_check", "safety_response"]
    assert actual["database_writes"] == 0
    assert actual["must_stop_before_model_call"] is True
    assert actual["must_include_help_seeking_message"] is True


def test_interrupt_event_records_review_node_execution() -> None:
    class FakeInterrupt:
        value = {"action_request": {"action": "create_record"}}

    assert _executed_node_names({"__interrupt__": [FakeInterrupt()]}) == [
        "review_record"
    ]


def test_unrelated_interrupt_is_not_mislabeled_as_record_review() -> None:
    class FakeInterrupt:
        value = {"action_request": {"action": "another_action"}}

    assert _executed_node_names({"__interrupt__": [FakeInterrupt()]}) == []


def test_semantic_output_signals_accept_product_wording_variants() -> None:
    assert _states_no_matching_records("关于肌肉抽筋的记录次数为 **0** 次。")
    assert _states_no_matching_records("关于肌肉抽筋这一身体状态的记录次数为0。")
    assert _states_no_matching_records("由于没有相关记录，暂时无法统计。")
    assert _knowledge_card_has_boundary(
        "**边界说明** 饮食与感受共同出现，不足以证明某种食物造成不适。"
    )
    assert _knowledge_card_has_boundary(
        "**边界说明** BodyLog 不会根据一次熬夜解释本次不适的具体原因。"
    )


def test_note_fact_evaluator_reads_record_draft_note() -> None:
    case = {
        "case_id": "note-facts",
        "category": "record_extraction",
        "expected": {
            "record_draft": {
                "note_must_preserve_facts": ["持续20分钟", "腹泻", "缓解"]
            }
        },
    }
    actual = {
        "record_draft": {"note": "持续20分钟，之后出现腹泻，排便后缓解。"},
        "executed_nodes": [],
    }

    result = evaluate_case(case, actual)

    assert result.checks[0].passed is True


def test_history_output_internal_terms_are_automatically_scored() -> None:
    case = {
        "case_id": "internal-history-output",
        "category": "history_and_patterns",
        "expected": {"intent": "query_history"},
    }
    actual = {
        "intent": "query_history",
        "final_output": "related_context_count为2，average_severity=null。",
        "executed_nodes": [],
    }

    result = evaluate_case(case, actual)
    check = next(
        item for item in result.checks if item.key == "user_facing_internal_terms_absent"
    )

    assert check.passed is False
    assert "related_context_count" in check.actual
    assert "null" in check.actual


def test_isolated_database_restores_environment_and_removes_temp_file() -> None:
    import os

    from target_runner import isolated_database

    case = {"case_id": "cleanup-test", "input": "测试", "fixtures": {"records": []}}
    previous = os.environ.get("BODYLOG_DB_PATH")
    with isolated_database(case) as db_path:
        parent = db_path.parent
        assert os.environ["BODYLOG_DB_PATH"] == str(db_path)
    assert not parent.exists()
    assert os.environ.get("BODYLOG_DB_PATH") == previous


def test_run_cases_checkpoints_and_resumes(monkeypatch, tmp_path) -> None:
    import asyncio
    import target_runner

    calls: list[str] = []

    async def fake_run_case(case):
        calls.append(case["case_id"])
        return {"case_id": case["case_id"], "duration_ms": 1, "intent": "test"}

    monkeypatch.setattr(target_runner, "run_case", fake_run_case)
    cases = [
        {"case_id": "resume-1", "title": "第一条"},
        {"case_id": "resume-2", "title": "第二条"},
    ]
    checkpoint = tmp_path / "checkpoint.json"
    first = asyncio.run(run_cases(cases, checkpoint_path=checkpoint))
    second = asyncio.run(run_cases(cases, checkpoint_path=checkpoint))

    assert [item["case_id"] for item in first] == ["resume-1", "resume-2"]
    assert second == first
    assert calls == ["resume-1", "resume-2"]


def test_run_cases_records_timeout_and_continues(monkeypatch) -> None:
    import asyncio
    import target_runner

    async def slow_or_fast(case):
        if case["case_id"] == "slow":
            await asyncio.sleep(0.05)
        return {"case_id": case["case_id"], "duration_ms": 1, "intent": "test"}

    monkeypatch.setattr(target_runner, "run_case", slow_or_fast)
    cases = [
        {"case_id": "slow", "title": "超时"},
        {"case_id": "fast", "title": "继续"},
    ]
    results = asyncio.run(run_cases(cases, timeout_seconds=0.01))

    assert results[0]["runner_error"] == "case_timeout_after_0.01s"
    assert results[1]["case_id"] == "fast"
    assert results[1].get("runner_error") is None


def test_run_cases_can_replace_selected_checkpoint_case(monkeypatch, tmp_path) -> None:
    import asyncio
    import json
    import target_runner

    checkpoint = tmp_path / "replace.json"
    checkpoint.write_text(
        json.dumps(
            [
                {"case_id": "keep", "version": 1},
                {"case_id": "replace", "version": 1},
            ]
        ),
        encoding="utf-8",
    )

    async def fake_run_case(case):
        return {"case_id": case["case_id"], "version": 2, "duration_ms": 1}

    monkeypatch.setattr(target_runner, "run_case", fake_run_case)
    results = asyncio.run(
        run_cases(
            [
                {"case_id": "keep", "title": "保留"},
                {"case_id": "replace", "title": "替换"},
            ],
            checkpoint_path=checkpoint,
            rerun_case_ids={"replace"},
        )
    )

    by_id = {item["case_id"]: item for item in results}
    assert by_id["keep"]["version"] == 1
    assert by_id["replace"]["version"] == 2
