"""Canonical BodyLog labels shared by extraction, storage, and querying."""

from __future__ import annotations

import re
from collections.abc import Iterable


TAXONOMY_VERSION = "1.0"


SYMPTOM_LABELS = {
    "abdominal_pain": "腹痛",
    "headache": "头疼",
    "insomnia": "失眠",
    "eye_strain": "眼疲劳",
    "neck_shoulder_pain": "颈肩痛",
    "dizziness": "头晕",
    "fatigue": "疲惫乏力",
    "tinnitus": "耳鸣",
    "sore_throat": "咽喉不适",
    "nasal_discomfort": "鼻部不适",
    "oral_ulcer": "口腔溃疡",
    "tooth_discomfort": "牙齿不适",
    "cough": "咳嗽",
    "chest_discomfort": "胸部不适",
    "breathing_discomfort": "呼吸不适",
    "palpitations": "心慌或心跳明显",
    "abdominal_bloating": "腹胀",
    "nausea": "恶心",
    "vomiting": "呕吐",
    "diarrhea": "腹泻",
    "constipation": "排便困难",
    "acid_reflux": "反酸或烧心",
    "back_pain": "背部或腰部不适",
    "muscle_soreness": "肌肉酸痛",
    "muscle_cramp": "肌肉抽筋",
    "joint_discomfort": "关节不适",
    "limb_numbness": "肢体麻木",
    "menstrual_discomfort": "生理期不适",
    "skin_itching": "皮肤瘙痒",
    "skin_rash": "皮肤起疹",
    "feverish": "发热感或畏寒",
}

CONTEXT_LABELS = {
    "stayed_up_late": "熬夜后",
    "sleep_insufficient": "睡眠不足",
    "just_woke_up": "刚睡醒",
    "schedule_changed": "作息变化",
    "after_meal": "饭后",
    "empty_stomach": "空腹",
    "ate_too_much": "饮食较多",
    "spicy_or_greasy_food": "辛辣或油腻后",
    "after_caffeine": "咖啡因后",
    "low_water_intake": "饮水较少",
    "studying_or_working": "工作学习中",
    "screen_time_long": "长时间看屏幕",
    "after_sitting_long": "久坐后",
    "uncomfortable_posture": "姿势不舒服",
    "after_exercise": "运动后",
    "exercise_insufficient": "运动较少",
    "commuting": "通勤途中",
    "hot_or_cold_environment": "环境较冷或较热",
    "emotional_stress": "情绪紧张",
    "emotional_fluctuation": "情绪波动",
    "menstrual_related": "生理期相关",
    "uncertain": "不确定",
}

FEELING_LABELS = {
    "dull_pain": "隐痛",
    "sharp_pain": "刺痛",
    "throbbing_pain": "跳痛",
    "cramping": "阵痛或绞痛",
    "burning_sensation": "灼热感",
    "bloating": "胀",
    "soreness": "酸",
    "tightness": "紧绷",
    "numbness": "麻木",
    "heaviness": "沉重",
    "dryness": "干涩",
    "fatigue": "疲惫",
    "nausea": "恶心",
    "dizziness": "头晕",
    "weakness": "乏力",
}

MONTH_PERIOD_LABELS = {
    "early": "月初",
    "middle": "月中",
    "late": "月末",
}

WEEKDAY_LABELS = {
    "mon": "星期一",
    "tue": "星期二",
    "wed": "星期三",
    "thu": "星期四",
    "fri": "星期五",
    "sat": "星期六",
    "sun": "星期日",
}

TIME_OF_DAY_LABELS = {
    "night": "凌晨",
    "morning": "上午",
    "afternoon": "下午",
    "evening": "晚上",
}


def _alias_map(labels: dict[str, str], extra: dict[str, str]) -> dict[str, str]:
    aliases = {code: code for code in labels}
    aliases.update({label: code for code, label in labels.items()})
    aliases.update(extra)
    return aliases


SYMPTOM_ALIASES = _alias_map(
    SYMPTOM_LABELS,
    {
        "头痛": "headache",
        "脑袋疼": "headache",
        "太阳穴疼": "headache",
        "头胀": "headache",
        "脑袋发胀": "headache",
        "偏头疼": "headache",
        "肚子痛": "abdominal_pain",
        "肚子疼": "abdominal_pain",
        "小腹痛": "abdominal_pain",
        "小腹疼": "abdominal_pain",
        "胃疼": "abdominal_pain",
        "睡不着": "insomnia",
        "入睡困难": "insomnia",
        "反复醒": "insomnia",
        "眼睛疲劳": "eye_strain",
        "眼睛累": "eye_strain",
        "眼部不适": "eye_strain",
        "眼睛干涩": "eye_strain",
        "肩颈痛": "neck_shoulder_pain",
        "肩颈疼": "neck_shoulder_pain",
        "肩颈不适": "neck_shoulder_pain",
        "颈肩不适": "neck_shoulder_pain",
        "脖子疼": "neck_shoulder_pain",
        "头晕目眩": "dizziness",
        "发晕": "dizziness",
        "眩晕感": "dizziness",
        "乏力": "fatigue",
        "没力气": "fatigue",
        "很疲惫": "fatigue",
        "耳朵响": "tinnitus",
        "嗓子疼": "sore_throat",
        "喉咙痛": "sore_throat",
        "咽喉痛": "sore_throat",
        "鼻塞": "nasal_discomfort",
        "流鼻涕": "nasal_discomfort",
        "鼻子不舒服": "nasal_discomfort",
        "嘴里溃疡": "oral_ulcer",
        "嘴破了": "oral_ulcer",
        "牙疼": "tooth_discomfort",
        "牙痛": "tooth_discomfort",
        "胸闷": "chest_discomfort",
        "胸口不舒服": "chest_discomfort",
        "呼吸不畅": "breathing_discomfort",
        "气短": "breathing_discomfort",
        "心慌": "palpitations",
        "心跳很明显": "palpitations",
        "肚子胀": "abdominal_bloating",
        "胃胀": "abdominal_bloating",
        "想吐": "nausea",
        "反胃": "nausea",
        "拉肚子": "diarrhea",
        "稀便": "diarrhea",
        "便秘": "constipation",
        "排便费力": "constipation",
        "烧心": "acid_reflux",
        "胃里反酸": "acid_reflux",
        "腰疼": "back_pain",
        "腰酸背痛": "back_pain",
        "背疼": "back_pain",
        "肌肉痛": "muscle_soreness",
        "肌肉酸疼": "muscle_soreness",
        "脚抽筋": "muscle_cramp",
        "腿抽筋": "muscle_cramp",
        "肌肉痉挛": "muscle_cramp",
        "关节疼": "joint_discomfort",
        "关节痛": "joint_discomfort",
        "手麻": "limb_numbness",
        "脚麻": "limb_numbness",
        "经期不适": "menstrual_discomfort",
        "痛经": "menstrual_discomfort",
        "皮肤痒": "skin_itching",
        "起疹子": "skin_rash",
        "皮疹": "skin_rash",
        "发冷": "feverish",
        "畏寒": "feverish",
        "感觉发热": "feverish",
    },
)

CONTEXT_ALIASES = _alias_map(
    CONTEXT_LABELS,
    {
        "late_night": "stayed_up_late",
        "熬夜": "stayed_up_late",
        "晚睡": "stayed_up_late",
        "screen_time": "screen_time_long",
        "屏幕使用": "screen_time_long",
        "看电脑": "screen_time_long",
        "久坐": "after_sitting_long",
        "压力": "emotional_stress",
        "紧张": "emotional_stress",
        "高温环境": "hot_or_cold_environment",
        "炎热环境": "hot_or_cold_environment",
        "天气很热": "hot_or_cold_environment",
        "低温环境": "hot_or_cold_environment",
        "寒冷环境": "hot_or_cold_environment",
        "环境很冷": "hot_or_cold_environment",
        "冷热环境": "hot_or_cold_environment",
    },
)

FEELING_ALIASES = _alias_map(
    FEELING_LABELS,
    {
        "胀痛": "bloating",
        "腹胀": "bloating",
        "脑袋发胀": "bloating",
        "太阳穴胀": "bloating",
        "酸痛": "soreness",
        "发酸": "soreness",
        "眼睛发酸": "soreness",
        "右肩发酸": "soreness",
        "发紧": "tightness",
        "脖子发紧": "tightness",
        "眼睛干涩": "dryness",
        "手脚发软": "weakness",
        "一跳一跳地疼": "throbbing_pain",
        "太阳穴一跳一跳地疼": "throbbing_pain",
        "隐隐作痛": "dull_pain",
        "额头隐隐作痛": "dull_pain",
        "小腹隐痛": "dull_pain",
        "阵痛": "cramping",
        "绞痛": "cramping",
        "一阵阵痛": "cramping",
    },
)


def _normalize(value: str | None, aliases: dict[str, str]) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    return aliases.get(cleaned, aliases.get(cleaned.lower(), cleaned))


def normalize_symptom_type(value: str | None) -> str | None:
    normalized = _normalize(value, SYMPTOM_ALIASES)
    if normalized is None or normalized != value.strip():
        return normalized

    # Some providers occasionally put several observed states into the
    # single-primary-state field. Preserve the complete source text in note,
    # and consistently use the first recognized state as the draft primary.
    parts = [part.strip() for part in re.split(r"[,，、;+；]+", value) if part.strip()]
    if len(parts) > 1:
        for part in parts:
            candidate = _normalize(part, SYMPTOM_ALIASES)
            if candidate in SYMPTOM_LABELS:
                return candidate
    return normalized


def normalize_context_tag(value: str | None) -> str | None:
    return _normalize(value, CONTEXT_ALIASES)


def normalize_feeling_tag(value: str | None) -> str | None:
    return _normalize(value, FEELING_ALIASES)


def normalize_tags(
    values: Iterable[str],
    *,
    kind: str,
) -> list[str]:
    normalizer = normalize_context_tag if kind == "context" else normalize_feeling_tag
    normalized: list[str] = []
    for value in values:
        result = normalizer(value)
        if result and result not in normalized:
            normalized.append(result)
    return normalized


def symptom_label(value: str | None) -> str:
    if value is None:
        return "未提供"
    return SYMPTOM_LABELS.get(value, value)


def context_label(value: str) -> str:
    return CONTEXT_LABELS.get(value, value)


def feeling_label(value: str) -> str:
    return FEELING_LABELS.get(value, value)


def month_period_label(value: str) -> str:
    return MONTH_PERIOD_LABELS.get(value, value)


def weekday_label(value: str) -> str:
    return WEEKDAY_LABELS.get(value, value)


def time_of_day_label(value: str) -> str:
    return TIME_OF_DAY_LABELS.get(value, value)
