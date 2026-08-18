"""Tests for the BodyLog RecordDraft data contract."""

from datetime import datetime

import pytest
from pydantic import ValidationError

from bodylog_agent.schemas import IntentClassification, RecordDraft, RecordExtraction
from bodylog_agent.types import IntentType


def test_intent_classification_uses_business_enum() -> None:
    result = IntentClassification(intent="create_record")

    assert result.intent == IntentType.CREATE_RECORD


def test_record_extraction_does_not_accept_program_metadata() -> None:
    with pytest.raises(ValidationError):
        RecordExtraction.model_validate(
            {"symptom_type": "headache", "source_text": "模型伪造的原文"}
        )


def test_record_extraction_accepts_only_a_bounded_event_evidence_list() -> None:
    extraction = RecordExtraction(
        separate_event_evidence=["下午眼睛干涩", "晚上头疼"]
    )

    assert extraction.separate_event_evidence == ["下午眼睛干涩", "晚上头疼"]

    with pytest.raises(ValidationError):
        RecordExtraction(separate_event_evidence=[str(index) for index in range(6)])


def test_valid_record_draft_passes_validation() -> None:
    draft = RecordDraft(
        symptom_type="headache",
        severity=3,
        occurred_at=datetime.fromisoformat("2026-07-28T15:00:00+08:00"),
        context_tags=["late_night", "screen_time"],
        feeling_tags=["bloating"],
        note="太阳穴胀",
        source_text="今天下午看电脑时太阳穴一直胀，大概三分。",
    )

    assert draft.symptom_type == "headache"
    assert draft.severity == 3
    assert draft.missing_fields == []
    assert draft.requires_clarification is False


def test_severity_outside_one_to_five_is_rejected() -> None:
    with pytest.raises(ValidationError):
        RecordDraft(
            symptom_type="headache",
            severity=6,
            occurred_at=datetime.fromisoformat("2026-07-28T15:00:00+08:00"),
            source_text="头疼程度六分。",
        )


def test_model_generated_user_id_is_rejected() -> None:
    with pytest.raises(ValidationError):
        RecordDraft.model_validate(
            {
                "symptom_type": "headache",
                "severity": 3,
                "occurred_at": "2026-07-28T15:00:00+08:00",
                "source_text": "今天下午头疼，大概三分。",
                "user_id": "model-generated-user",
            }
        )


def test_missing_required_fields_trigger_clarification() -> None:
    draft = RecordDraft(
        context_tags=["screen_time"],
        source_text="今天看电脑时不太舒服。",
    )

    assert draft.missing_fields == [
        "symptom_type",
        "severity",
        "occurred_at",
    ]
    assert draft.requires_clarification is True
