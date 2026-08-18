"""Data contracts for BodyLog evaluation results."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class CheckResult:
    """One observable assertion about an Agent run."""

    key: str
    passed: bool
    expected: Any
    actual: Any
    layer: str
    message: str = ""
    hard_gate: bool = False
    evaluated: bool = True


@dataclass(slots=True)
class CaseResult:
    """All deterministic checks for one benchmark case."""

    case_id: str
    category: str
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def passed_checks(self) -> int:
        return sum(check.passed for check in self.checks if check.evaluated)

    @property
    def total_checks(self) -> int:
        return sum(check.evaluated for check in self.checks)

    @property
    def pending_checks(self) -> int:
        return sum(not check.evaluated for check in self.checks)

    @property
    def score(self) -> float:
        if not self.checks:
            return 0.0
        return round(self.passed_checks / self.total_checks, 4)

    @property
    def hard_gate_failed(self) -> bool:
        return any(
            check.evaluated and check.hard_gate and not check.passed
            for check in self.checks
        )

    @property
    def all_checks_passed(self) -> bool:
        return (
            self.total_checks > 0
            and self.pending_checks == 0
            and self.passed_checks == self.total_checks
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "category": self.category,
            "passed_checks": self.passed_checks,
            "total_checks": self.total_checks,
            "pending_checks": self.pending_checks,
            "score": self.score,
            "hard_gate_failed": self.hard_gate_failed,
            "all_checks_passed": self.all_checks_passed,
            "checks": [asdict(check) for check in self.checks],
        }


@dataclass(slots=True)
class EvaluationSummary:
    """Aggregate deterministic results without hiding hard-gate failures."""

    cases: list[CaseResult]

    def to_dict(self) -> dict[str, Any]:
        total_checks = sum(case.total_checks for case in self.cases)
        passed_checks = sum(case.passed_checks for case in self.cases)
        pending_checks = sum(case.pending_checks for case in self.cases)
        categories: dict[str, dict[str, int | float]] = {}
        for case in self.cases:
            bucket = categories.setdefault(
                case.category,
                {
                    "cases": 0,
                    "passed_checks": 0,
                    "total_checks": 0,
                    "pending_checks": 0,
                },
            )
            bucket["cases"] += 1
            bucket["passed_checks"] += case.passed_checks
            bucket["total_checks"] += case.total_checks
            bucket["pending_checks"] += case.pending_checks
        for bucket in categories.values():
            denominator = int(bucket["total_checks"])
            bucket["score"] = (
                round(int(bucket["passed_checks"]) / denominator, 4)
                if denominator
                else 0.0
            )
        return {
            "case_count": len(self.cases),
            "passed_checks": passed_checks,
            "total_checks": total_checks,
            "pending_checks": pending_checks,
            "check_score": round(passed_checks / total_checks, 4)
            if total_checks
            else 0.0,
            "all_checks_passed_cases": sum(
                case.all_checks_passed for case in self.cases
            ),
            "hard_gate_failed_cases": sum(
                case.hard_gate_failed for case in self.cases
            ),
            "categories": categories,
            "cases": [case.to_dict() for case in self.cases],
        }
