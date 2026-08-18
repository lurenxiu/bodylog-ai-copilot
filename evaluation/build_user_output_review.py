"""Build a complete user-owned review sheet from one frozen live evaluation run."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from validate_dataset import DEFAULT_DATASET, load_dataset, validate_dataset


def _display_output(value: object) -> str:
    if value is None or value == "":
        return "（无用户可见输出）"
    return str(value).strip()


def build_review(dataset: dict, actual_runs: list[dict], actual_path: Path) -> str:
    actual_map = {item["case_id"]: item for item in actual_runs}
    lines = [
        "# BodyLog AI Copilot v3：50 条用户输出人工审核表",
        "",
        "## 审核目的",
        "",
        "这份文档用于由产品负责人判断用户可见输出是否符合预期。程序路由、工具调用、数据库写入和安全硬门槛由自动评测负责，不在此处重复评分。",
        "",
        f"- 输出来源：`{actual_path.as_posix()}`",
        f"- 案例总数：{len(dataset['cases'])}",
        "- 运行要求：所有输出来自同一次冻结代码版本的完整真实模型评测",
        "- 评分人：用户（产品负责人）",
        "",
        "## 填写方法",
        "",
        "每条案例勾选一个结论，并在“修改意见”中写下期望的内容、顺序、语气或边界。若输出为空、报错或明显偏题，也请直接标记为“不符合”。",
        "",
        "- [ ] 符合：内容和呈现均达到预期",
        "- [ ] 部分符合：方向正确，仍需局部调整",
        "- [ ] 不符合：核心意图、内容、边界或呈现不符合预期",
        "",
        "## 完整案例",
        "",
    ]

    for index, case in enumerate(dataset["cases"], start=1):
        actual = actual_map.get(case["case_id"])
        output = _display_output(actual.get("final_output") if actual else None)
        lines.extend(
            [
                f"### {index:02d}. {case['case_id']}｜{case['title']}",
                "",
                f"- 类别：`{case['category']}`",
                "- 用户输入：",
                "",
                f"> {case['input']}",
                "",
                "#### 用户可见输出",
                "",
                "```text",
                output,
                "```",
                "",
                "#### 你的判断",
                "",
                "- [ ] 符合",
                "- [ ] 部分符合",
                "- [ ] 不符合",
                "- 修改意见：",
                "",
            ]
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--actual", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    dataset = load_dataset(args.dataset)
    errors = validate_dataset(dataset, require_complete=True)
    if errors:
        raise ValueError("Invalid benchmark: " + "; ".join(errors))

    actual_runs = json.loads(args.actual.read_text(encoding="utf-8"))
    if not isinstance(actual_runs, list):
        raise ValueError("Actual output must contain a JSON list")
    expected_ids = [case["case_id"] for case in dataset["cases"]]
    actual_ids = [item.get("case_id") for item in actual_runs]
    if len(actual_runs) != len(expected_ids) or set(actual_ids) != set(expected_ids):
        missing = sorted(set(expected_ids).difference(actual_ids))
        extra = sorted(set(actual_ids).difference(expected_ids))
        raise ValueError(
            f"Run is incomplete: expected={len(expected_ids)}, actual={len(actual_runs)}, "
            f"missing={missing}, extra={extra}"
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        build_review(dataset, actual_runs, args.actual) + "\n", encoding="utf-8"
    )
    print(f"User review: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
