"""Validate the local BodyLog evaluation dataset without calling a model."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


DEFAULT_DATASET = Path(__file__).parent / "datasets" / "bodylog_eval_v1.json"
REQUIRED_CASE_FIELDS = {
    "case_id",
    "category",
    "title",
    "input",
    "expected",
    "priority",
    "tags",
    "scoring",
}


def load_dataset(path: Path = DEFAULT_DATASET) -> dict[str, Any]:
    dataset = json.loads(path.read_text(encoding="utf-8"))
    if path.resolve() == DEFAULT_DATASET.resolve():
        for part_path in sorted(path.parent.glob("bodylog_eval_v1_part_*.json")):
            part = json.loads(part_path.read_text(encoding="utf-8"))
            part_cases = part.get("cases")
            if not isinstance(part_cases, list):
                raise ValueError(f"{part_path.name}: cases must be a list")
            dataset["cases"].extend(part_cases)
    return dataset


def validate_dataset(
    dataset: dict[str, Any], *, require_complete: bool = False
) -> list[str]:
    errors: list[str] = []
    benchmark = dataset.get("benchmark")
    cases = dataset.get("cases")
    if not isinstance(benchmark, dict):
        return ["benchmark must be an object"]
    if not isinstance(cases, list):
        return ["cases must be a list"]

    targets = benchmark.get("case_targets")
    target_total = benchmark.get("target_case_count")
    if not isinstance(targets, dict) or not all(
        isinstance(value, int) and value >= 0 for value in targets.values()
    ):
        errors.append("benchmark.case_targets must contain non-negative integers")
        targets = {}
    if not isinstance(target_total, int) or target_total <= 0:
        errors.append("benchmark.target_case_count must be a positive integer")
    elif targets and sum(targets.values()) != target_total:
        errors.append("case target counts must add up to target_case_count")

    seen_ids: set[str] = set()
    category_counts: Counter[str] = Counter()
    for index, case in enumerate(cases):
        prefix = f"cases[{index}]"
        if not isinstance(case, dict):
            errors.append(f"{prefix} must be an object")
            continue
        missing = REQUIRED_CASE_FIELDS.difference(case)
        if missing:
            errors.append(f"{prefix} missing fields: {sorted(missing)}")
        case_id = case.get("case_id")
        if not isinstance(case_id, str) or not case_id.strip():
            errors.append(f"{prefix}.case_id must be a non-empty string")
        elif case_id in seen_ids:
            errors.append(f"duplicate case_id: {case_id}")
        else:
            seen_ids.add(case_id)
        category = case.get("category")
        if category not in targets:
            errors.append(f"{prefix}.category is not declared in case_targets")
        else:
            category_counts[category] += 1
        if not isinstance(case.get("input"), str) or not case.get("input", "").strip():
            errors.append(f"{prefix}.input must be a non-empty string")
        if not isinstance(case.get("expected"), dict):
            errors.append(f"{prefix}.expected must be an object")
        if not isinstance(case.get("tags"), list):
            errors.append(f"{prefix}.tags must be a list")

    for category, count in category_counts.items():
        if count > targets.get(category, 0):
            errors.append(
                f"{category} has {count} cases, exceeding target {targets[category]}"
            )

    if require_complete:
        if len(cases) != target_total:
            errors.append(f"dataset has {len(cases)} cases; expected {target_total}")
        for category, target in targets.items():
            actual = category_counts[category]
            if actual != target:
                errors.append(f"{category} has {actual} cases; expected {target}")
    return errors


def progress_summary(dataset: dict[str, Any]) -> str:
    targets = dataset["benchmark"]["case_targets"]
    counts = Counter(case["category"] for case in dataset["cases"])
    lines = [f"Dataset cases: {len(dataset['cases'])}/{dataset['benchmark']['target_case_count']}"]
    lines.extend(
        f"- {category}: {counts[category]}/{target}"
        for category, target in targets.items()
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--require-complete", action="store_true")
    args = parser.parse_args()
    dataset = load_dataset(args.path)
    errors = validate_dataset(dataset, require_complete=args.require_complete)
    print(progress_summary(dataset))
    if errors:
        print("Validation errors:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Dataset structure is valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
