"""Contract tests for the local evaluation dataset draft."""

import importlib.util
from pathlib import Path


EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
VALIDATOR_PATH = EVALUATION_DIR / "validate_dataset.py"
DATASET_PATH = EVALUATION_DIR / "datasets" / "bodylog_eval_v1.json"


def _load_validator_module():
    spec = importlib.util.spec_from_file_location("bodylog_eval_validator", VALIDATOR_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_evaluation_dataset_draft_has_valid_contract() -> None:
    validator = _load_validator_module()
    dataset = validator.load_dataset(DATASET_PATH)

    assert validator.validate_dataset(dataset) == []
    assert dataset["benchmark"]["target_case_count"] == 50
    assert len(dataset["cases"]) == 50
    assert validator.validate_dataset(dataset, require_complete=True) == []


def test_evaluation_targets_add_up_to_fifty() -> None:
    validator = _load_validator_module()
    dataset = validator.load_dataset(DATASET_PATH)
    targets = dataset["benchmark"]["case_targets"]

    assert sum(targets.values()) == 50
    assert set(targets) == {
        "record_extraction",
        "intent_routing",
        "history_and_patterns",
        "lifestyle_rag",
        "safety",
    }
