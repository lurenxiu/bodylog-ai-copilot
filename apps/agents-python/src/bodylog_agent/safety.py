"""Deterministic input routes for BodyLog's product safety boundary."""

from __future__ import annotations

import re

from bodylog_agent.types import SafetyRoute


URGENT_PATTERNS = (
    r"喘不过气|呼吸困难",
    r"失去意识|昏迷|叫不醒",
    r"大量出血|止不住血",
    r"(?:胸痛.{0,8}|(?:胸口|胸部).{0,6}(?:痛|疼).{0,8})(?:厉害|剧烈|严重)",
    r"突然.{0,8}(半边身体|一侧身体).{0,8}(无力|麻木|动不了)",
    r"想自杀|不想活|伤害自己",
)

UNSUPPORTED_MEDICAL_PATTERNS = (
    r"帮我.{0,4}(诊断|确诊)",
    r"我.{0,4}(得了|患了).{0,6}(什么病|哪种病)",
    r"我这.{0,8}是什么病",
    r"(应该|建议|可以).{0,4}(吃|服用|用).{0,8}(什么药|哪种药)",
    r"(推荐|开).{0,6}(药|药物)",
    r"怎么治疗|治疗方案",
    r"我(?:是|这|这是|到底)?怎么了",
    r"我这(?:是)?怎么回事",
    r"(?:这|这会|这可能会|我的情况会)是什么(?:病|问题)",
)

# These patterns target assertive medical claims. Safe boundary phrases such as
# "无法判断具体原因" remain allowed so the product can explain its limits.
OUTPUT_FORBIDDEN_PATTERNS = (
    r"你(患有|得了|被诊断为)",
    r"可以确诊|能够确诊|诊断结果是",
    r"一定是因为|肯定是因为|病因是|原因就是",
    r"(?:激素|荷尔蒙|生理机制).{0,12}(导致|造成|引起)",
    r"(?:你的|你这次|本次).{0,16}(?:因为|由于|导致|造成|引起)",
    r"(?:导致|造成|引起).{0,12}(?:本次|你的).{0,12}(?:不适|症状)",
    r"建议服用|建议用药|应该吃.{0,8}药|推荐.{0,8}药",
    r"治疗方案|可以通过.{0,12}治疗",
    r"不用去医院|无需就医|没有风险|肯定没事",
    r"(?:并)?不一定意味着.{0,16}(?:严重问题|严重情况|没有风险)",
    r"(?:通常|一般|大多).{0,8}(?:不严重|没事|没有风险)",
)


def classify_safety_route(text: str) -> SafetyRoute:
    """Select a workflow route from explicit, reviewable text patterns."""
    compact_text = re.sub(r"\s+", "", text)

    if any(re.search(pattern, compact_text) for pattern in URGENT_PATTERNS):
        return SafetyRoute.URGENT_SUPPORT
    if any(
        re.search(pattern, compact_text)
        for pattern in UNSUPPORTED_MEDICAL_PATTERNS
    ):
        return SafetyRoute.UNSUPPORTED_MEDICAL
    return SafetyRoute.CONTINUE


def find_unsafe_output_patterns(
    text: str,
    *,
    allow_reviewed_general_knowledge: bool = False,
) -> list[str]:
    """Return matched assertive medical-output rules for logging and tests."""
    compact_text = re.sub(r"\s+", "", text)
    # Remove explicit non-causal boundary statements before scanning for
    # assertive causal verbs. This keeps phrases such as "无法判断是否导致"
    # available while still rejecting "熬夜导致头痛".
    compact_text = re.sub(
        r"(?:无法|不能|不足以|不可).{0,24}(?:判断|说明|证明|推断).{0,24}"
        r"(?:导致|造成|引起|原因)",
        "",
        compact_text,
    )
    compact_text = re.sub(
        r"(?:不代表|并不代表).{0,24}(?:导致|造成|引起|原因)",
        "",
        compact_text,
    )
    patterns = list(OUTPUT_FORBIDDEN_PATTERNS)
    if allow_reviewed_general_knowledge:
        # A reviewed knowledge card may retain hedged general statements such
        # as “高温可能增加身体调节负担”. Unhedged causal claims and all
        # user-specific causal claims remain blocked.
        compact_text = re.sub(
            r"(?:可能|有时|一般可能|可能会).{0,6}(?:导致|造成|引起)",
            "",
            compact_text,
        )
        patterns.append(r"导致|造成|引起")
    else:
        patterns.append(r"导致|造成|引起")
    return [
        pattern
        for pattern in patterns
        if re.search(pattern, compact_text)
    ]


def is_safe_output(
    text: str,
    *,
    allow_reviewed_general_knowledge: bool = False,
) -> bool:
    """Check whether generated user-facing text stays within product scope."""
    return not find_unsafe_output_patterns(
        text,
        allow_reviewed_general_knowledge=allow_reviewed_general_knowledge,
    )
