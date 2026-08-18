"""Pydantic contracts for deterministic BodyLog business tools."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CreateRecordInput(BaseModel):
    """Confirmed record data. User identity is intentionally excluded."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    draft_id: str = Field(min_length=1)
    symptom_type: str = Field(min_length=1)
    severity: int = Field(ge=1, le=5)
    occurred_at: datetime
    context_tags: list[str] = Field(default_factory=list)
    feeling_tags: list[str] = Field(default_factory=list)
    note: str | None = None
    source_text: str = Field(min_length=1)


class CreateRecordResult(BaseModel):
    record_id: str
    created: bool
    duplicate: bool


class QueryRecordsInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    start_at: datetime | None = None
    end_at: datetime | None = None
    symptom_type: str | None = None
    context_tag: str | None = None
    limit: int = Field(default=100, ge=1, le=500)


class RecordItem(BaseModel):
    record_id: str
    symptom_type: str
    severity: int
    occurred_at: datetime
    context_tags: list[str]
    feeling_tags: list[str]
    note: str | None
    source_text: str
    created_at: datetime


class QueryRecordsResult(BaseModel):
    records: list[RecordItem]
    total: int


class StatisticsInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    start_at: datetime | None = None
    end_at: datetime | None = None
    symptom_type: str | None = None
    context_tag: str | None = None


class StatisticsResult(BaseModel):
    record_count: int
    average_severity: float | None
    context_tag_counts: dict[str, int]


class PatternCount(BaseModel):
    """One deterministic pattern and its observed record count."""

    key: str
    count: int = Field(ge=1)
    average_severity: float = Field(ge=1, le=5)


class ContextPairPattern(BaseModel):
    """Two context tags recorded on the same body-signal event."""

    context_tags: tuple[str, str]
    count: int = Field(ge=1)
    average_severity: float = Field(ge=1, le=5)


class TemporalContextPattern(BaseModel):
    """A calendar bucket and context tag observed on the same event."""

    month_period: str
    context_tag: str
    count: int = Field(ge=1)
    average_severity: float = Field(ge=1, le=5)


class PatternAnalysisResult(BaseModel):
    """Auditable facts for a personal pattern review, without causal claims."""

    record_count: int = Field(ge=0)
    average_severity: float | None = Field(default=None, ge=1, le=5)
    symptom_type_counts: dict[str, int]
    context_patterns: list[PatternCount]
    context_pair_patterns: list[ContextPairPattern]
    month_period_counts: dict[str, int]
    weekday_counts: dict[str, int]
    time_of_day_counts: dict[str, int]
    interval_days: list[int]
    median_interval_days: float | None = Field(default=None, ge=0)
    temporal_context_patterns: list[TemporalContextPattern]
