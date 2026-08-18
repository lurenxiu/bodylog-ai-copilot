"""Tests for canonical BodyLog labels and safe unknown preservation."""

from bodylog_agent.taxonomy import (
    SYMPTOM_LABELS,
    TAXONOMY_VERSION,
    context_label,
    month_period_label,
    normalize_context_tag,
    normalize_feeling_tag,
    normalize_symptom_type,
    normalize_tags,
    symptom_label,
    time_of_day_label,
    weekday_label,
)


def test_symptom_aliases_share_one_canonical_code() -> None:
    assert normalize_symptom_type("头疼") == "headache"
    assert normalize_symptom_type("头痛") == "headache"
    assert normalize_symptom_type("headache") == "headache"
    assert symptom_label("headache") == "头疼"


def test_symptom_taxonomy_covers_common_bodylog_scenarios() -> None:
    assert TAXONOMY_VERSION == "1.0"
    assert len(SYMPTOM_LABELS) == 31
    assert normalize_symptom_type("脚抽筋") == "muscle_cramp"
    assert normalize_symptom_type("肌肉痉挛") == "muscle_cramp"
    assert normalize_symptom_type("拉肚子") == "diarrhea"
    assert normalize_symptom_type("嘴里溃疡") == "oral_ulcer"
    assert normalize_symptom_type("眼部不适") == "eye_strain"
    assert normalize_symptom_type("肩颈不适") == "neck_shoulder_pain"
    assert normalize_symptom_type("头胀") == "headache"


def test_multiple_provider_values_use_first_recognized_primary_state() -> None:
    assert normalize_symptom_type("腹痛, 腹泻") == "abdominal_pain"
    assert normalize_symptom_type("未知状态，脚抽筋") == "muscle_cramp"


def test_context_aliases_match_existing_miniprogram_codes() -> None:
    assert normalize_context_tag("熬夜") == "stayed_up_late"
    assert normalize_context_tag("late_night") == "stayed_up_late"
    assert normalize_context_tag("屏幕使用") == "screen_time_long"
    assert context_label("stayed_up_late") == "熬夜后"


def test_duplicate_aliases_are_deduplicated() -> None:
    assert normalize_tags(["熬夜", "熬夜后"], kind="context") == [
        "stayed_up_late"
    ]


def test_unknown_label_is_preserved() -> None:
    assert normalize_symptom_type("眼皮跳") == "眼皮跳"
    assert normalize_context_tag("乘飞机后") == "乘飞机后"


def test_ambiguous_english_pressure_is_not_forced_to_bloating() -> None:
    assert normalize_feeling_tag("pressure") == "pressure"


def test_natural_feeling_phrases_share_canonical_codes() -> None:
    assert normalize_feeling_tag("眼睛干涩") == "dryness"
    assert normalize_feeling_tag("右肩发酸") == "soreness"
    assert normalize_feeling_tag("脖子发紧") == "tightness"
    assert normalize_feeling_tag("太阳穴一跳一跳地疼") == "throbbing_pain"
    assert normalize_feeling_tag("小腹隐痛") == "dull_pain"
    assert normalize_feeling_tag("阵痛") == "cramping"
    assert normalize_feeling_tag("绞痛") == "cramping"


def test_temporal_codes_have_stable_chinese_labels() -> None:
    assert month_period_label("middle") == "月中"
    assert weekday_label("tue") == "星期二"
    assert time_of_day_label("afternoon") == "下午"


def test_temperature_aliases_retrieve_one_canonical_context() -> None:
    assert normalize_context_tag("高温环境") == "hot_or_cold_environment"
    assert normalize_context_tag("寒冷环境") == "hot_or_cold_environment"
    assert normalize_context_tag("环境较冷或较热") == "hot_or_cold_environment"
    assert normalize_context_tag("室外活动") == "室外活动"
