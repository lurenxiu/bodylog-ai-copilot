"""Pydantic data contracts for BodyLog record extraction."""

from __future__ import annotations

from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from bodylog_agent.types import IntentType


class IntentClassification(BaseModel):
    """Structured result returned by the intent classification model call."""

    model_config = ConfigDict(extra="forbid")

    intent: IntentType


class RecordExtraction(BaseModel):
    """Fields the model may extract before trusted program metadata is added."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    symptom_type: str | None = None
    severity: int | None = Field(default=None, ge=1, le=5)
    occurred_at: datetime | None = None
    occurred_at_evidence: str | None = None
    context_tags: list[str] = Field(default_factory=list)
    feeling_tags: list[str] = Field(default_factory=list)
    note: str | None = None
    separate_event_evidence: list[str] = Field(default_factory=list, max_length=5)


class HistoryQueryExtraction(BaseModel):
    """Model-extracted filters for a personal history review."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    lookback_days: int = Field(default=30, ge=1, le=365)
    symptom_type: str | None = None
    related_context_tag: str | None = None


class PatternQueryExtraction(BaseModel):
    """Model-extracted scope for a personal pattern review."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    lookback_days: int = Field(default=365, ge=1, le=365)
    symptom_type: str | None = None


class RecordDraft(BaseModel):
    """A user-reviewable body signal record draft.

    This model validates candidate data extracted from natural language.
    It is still a draft and must not be saved before explicit user confirmation.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    symptom_type: str | None = None
    severity: int | None = Field(default=None, ge=1, le=5)
    occurred_at: datetime | None = None
    context_tags: list[str] = Field(default_factory=list)
    feeling_tags: list[str] = Field(default_factory=list)
    note: str | None = None
    source_text: str = Field(min_length=1)
    missing_fields: list[str] = Field(default_factory=list)
    requires_clarification: bool = False

    @model_validator(mode="after")
    def derive_clarification_state(self) -> Self:
        """Derive clarification metadata from the three required fields."""
        missing_names = []
        if self.symptom_type is None:
            missing_names.append("symptom_type")
        if self.severity is None:
            missing_names.append("severity")
        if self.occurred_at is None:
            missing_names.append("occurred_at")

        self.missing_fields = missing_names
        self.requires_clarification = bool(missing_names)
        return self
