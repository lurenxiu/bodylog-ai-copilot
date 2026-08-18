"""Tests for SQLite BodyLog business tools."""

from datetime import datetime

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
from bodylog_agent.nodes import _pattern_highlights


def make_record(
    draft_id: str,
    symptom: str,
    severity: int,
    context: list[str],
    occurred_at: str = "2026-08-11T15:00:00+08:00",
):
    return CreateRecordInput(
        draft_id=draft_id,
        symptom_type=symptom,
        severity=severity,
        occurred_at=datetime.fromisoformat(occurred_at),
        context_tags=context,
        feeling_tags=["pressure"],
        note="测试记录",
        source_text="测试原始输入",
    )


def test_create_record_is_idempotent(tmp_path) -> None:
    db_path = tmp_path / "bodylog.db"
    data = make_record("draft-1", "headache", 3, ["screen_time"])

    first = create_record(data, owner_id="user-a", db_path=db_path)
    second = create_record(data, owner_id="user-a", db_path=db_path)

    assert first.created is True
    assert second.created is False
    assert second.duplicate is True
    assert second.record_id == first.record_id


def test_query_records_isolates_users_and_filters_tags(tmp_path) -> None:
    db_path = tmp_path / "bodylog.db"
    create_record(
        make_record("draft-a1", "headache", 3, ["late_night", "screen_time"]),
        owner_id="user-a",
        db_path=db_path,
    )
    create_record(
        make_record("draft-b1", "headache", 5, ["late_night"]),
        owner_id="user-b",
        db_path=db_path,
    )

    result = query_records(
        QueryRecordsInput(symptom_type="headache", context_tag="screen_time"),
        owner_id="user-a",
        db_path=db_path,
    )

    assert result.total == 1
    assert result.records[0].severity == 3


def test_calculate_statistics_uses_matching_records(tmp_path) -> None:
    db_path = tmp_path / "bodylog.db"
    create_record(
        make_record("draft-1", "headache", 2, ["late_night", "screen_time"]),
        owner_id="user-a",
        db_path=db_path,
    )
    create_record(
        make_record("draft-2", "headache", 4, ["late_night"]),
        owner_id="user-a",
        db_path=db_path,
    )

    result = calculate_statistics(
        StatisticsInput(symptom_type="headache"),
        owner_id="user-a",
        db_path=db_path,
    )

    assert result.record_count == 2
    assert result.average_severity == 3.0
    assert result.context_tag_counts == {
        "stayed_up_late": 2,
        "screen_time_long": 1,
    }


def test_empty_statistics_are_explicit(tmp_path) -> None:
    result = calculate_statistics(
        StatisticsInput(symptom_type="headache"),
        owner_id="user-a",
        db_path=tmp_path / "bodylog.db",
    )

    assert result.record_count == 0
    assert result.average_severity is None
    assert result.context_tag_counts == {}


def test_chinese_aliases_use_canonical_codes_for_write_and_query(tmp_path) -> None:
    db_path = tmp_path / "bodylog.db"
    create_record(
        make_record("draft-cn", "头痛", 3, ["熬夜", "屏幕使用"]),
        owner_id="user-a",
        db_path=db_path,
    )

    result = query_records(
        QueryRecordsInput(symptom_type="头疼", context_tag="熬夜后"),
        owner_id="user-a",
        db_path=db_path,
    )

    assert result.total == 1
    assert result.records[0].symptom_type == "headache"
    assert result.records[0].context_tags == [
        "stayed_up_late",
        "screen_time_long",
    ]


def test_pattern_analysis_calculates_time_context_and_intervals(tmp_path) -> None:
    db_path = tmp_path / "patterns.db"
    records = [
        ("p1", "2026-05-12T09:00:00+08:00", 2, ["熬夜", "压力"]),
        ("p2", "2026-06-13T15:00:00+08:00", 3, ["熬夜", "压力"]),
        ("p3", "2026-07-14T20:00:00+08:00", 4, ["熬夜", "屏幕使用"]),
        ("p4", "2026-08-15T02:00:00+08:00", 5, ["熬夜", "压力"]),
    ]
    for draft_id, occurred_at, severity, contexts in records:
        create_record(
            make_record(
                draft_id,
                "口腔溃疡",
                severity,
                contexts,
                occurred_at,
            ),
            owner_id="user-a",
            db_path=db_path,
        )
    create_record(
        make_record("other-user", "口腔溃疡", 5, ["压力"]),
        owner_id="user-b",
        db_path=db_path,
    )

    result = analyze_record_patterns(
        StatisticsInput(symptom_type="口腔溃疡"),
        owner_id="user-a",
        db_path=db_path,
    )

    assert result.record_count == 4
    assert result.month_period_counts == {"middle": 4}
    assert result.weekday_counts == {"tue": 2, "sat": 2}
    assert result.interval_days == [32, 31, 32]
    assert result.median_interval_days == 32.0
    assert result.context_patterns[0].key == "stayed_up_late"
    assert result.context_patterns[0].count == 4
    stress_pair = next(
        item
        for item in result.context_pair_patterns
        if set(item.context_tags) == {"stayed_up_late", "emotional_stress"}
    )
    assert stress_pair.count == 3
    middle_late_night = next(
        item
        for item in result.temporal_context_patterns
        if item.month_period == "middle"
        and item.context_tag == "stayed_up_late"
    )
    assert middle_late_night.count == 4


def test_empty_pattern_analysis_is_explicit(tmp_path) -> None:
    result = analyze_record_patterns(
        StatisticsInput(symptom_type="headache"),
        owner_id="user-a",
        db_path=tmp_path / "empty-patterns.db",
    )

    assert result.record_count == 0
    assert result.context_pair_patterns == []
    assert result.interval_days == []
    assert result.median_interval_days is None


def test_pattern_highlights_follow_confirmed_ten_record_threshold() -> None:
    highlights = _pattern_highlights(
        {
            "record_count": 10,
            "context_patterns": [
                {"key": "stayed_up_late", "count": 7, "average_severity": 3.0}
            ],
            "context_pair_patterns": [
                {
                    "context_tags": ["emotional_stress", "stayed_up_late"],
                    "count": 5,
                    "average_severity": 3.4,
                }
            ],
            "temporal_context_patterns": [],
            "month_period_counts": {"middle": 8, "early": 1, "late": 1},
            "weekday_counts": {},
            "time_of_day_counts": {},
            "interval_days": [29, 30, 31, 28, 32, 30, 29, 31, 30],
            "median_interval_days": 30.0,
        }
    )

    assert any(
        item["kind"] == "month_period"
        and item["key"] == "middle"
        and item["count"] == 8
        for item in highlights
    )
    assert any(
        item["kind"] == "context"
        and item["key"] == "stayed_up_late"
        and item["count"] == 7
        for item in highlights
    )
    assert any(
        item["kind"] == "context_pair" and item["count"] == 5
        for item in highlights
    )
    assert any(item["kind"] == "interval" for item in highlights)
