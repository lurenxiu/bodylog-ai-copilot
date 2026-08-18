"""Deterministic SQLite business tools for BodyLog records."""

from __future__ import annotations

import json
import logging
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from statistics import median
from uuid import uuid4

from bodylog_agent.database import connect_database, initialize_database
from bodylog_agent.tool_schemas import (
    CreateRecordInput,
    CreateRecordResult,
    ContextPairPattern,
    PatternAnalysisResult,
    PatternCount,
    QueryRecordsInput,
    QueryRecordsResult,
    RecordItem,
    StatisticsInput,
    StatisticsResult,
    TemporalContextPattern,
)
from bodylog_agent.taxonomy import (
    normalize_context_tag,
    normalize_symptom_type,
    normalize_tags,
)

logger = logging.getLogger(__name__)

WEEKDAY_CODES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _require_owner_id(owner_id: str) -> str:
    trusted_owner_id = owner_id.strip()
    if not trusted_owner_id:
        raise ValueError("A trusted owner_id is required")
    return trusted_owner_id


def create_record(
    data: CreateRecordInput,
    *,
    owner_id: str,
    db_path: Path | None = None,
) -> CreateRecordResult:
    """Persist one user-confirmed record; repeated draft ids are idempotent."""
    trusted_owner_id = _require_owner_id(owner_id)
    initialize_database(db_path)
    record_id = str(uuid4())
    created_at = datetime.now(timezone.utc).isoformat()

    try:
        with connect_database(db_path) as connection:
            connection.execute(
                """
                INSERT INTO records (
                    id, owner_id, draft_id, symptom_type, severity,
                    occurred_at, context_tags, feeling_tags, note,
                    source_text, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record_id,
                    trusted_owner_id,
                    data.draft_id,
                    normalize_symptom_type(data.symptom_type),
                    data.severity,
                    data.occurred_at.isoformat(),
                    json.dumps(normalize_tags(data.context_tags, kind="context"), ensure_ascii=False),
                    json.dumps(normalize_tags(data.feeling_tags, kind="feeling"), ensure_ascii=False),
                    data.note,
                    data.source_text,
                    created_at,
                ),
            )
        logger.info("Created BodyLog record %s", record_id)
        return CreateRecordResult(
            record_id=record_id,
            created=True,
            duplicate=False,
        )
    except sqlite3.IntegrityError:
        with connect_database(db_path) as connection:
            row = connection.execute(
                "SELECT id FROM records WHERE owner_id = ? AND draft_id = ?",
                (trusted_owner_id, data.draft_id),
            ).fetchone()
        if row is None:
            logger.exception("Record insert failed with an unexpected constraint")
            raise
        logger.info("Ignored duplicate BodyLog draft %s", data.draft_id)
        return CreateRecordResult(
            record_id=row["id"],
            created=False,
            duplicate=True,
        )


def _select_records(
    query: QueryRecordsInput | StatisticsInput,
    *,
    owner_id: str,
    db_path: Path | None,
) -> list[RecordItem]:
    trusted_owner_id = _require_owner_id(owner_id)
    initialize_database(db_path)
    clauses = ["owner_id = ?"]
    parameters: list[object] = [trusted_owner_id]

    if query.start_at is not None:
        clauses.append("occurred_at >= ?")
        parameters.append(query.start_at.isoformat())
    if query.end_at is not None:
        clauses.append("occurred_at <= ?")
        parameters.append(query.end_at.isoformat())
    if query.symptom_type:
        clauses.append("symptom_type = ?")
        parameters.append(normalize_symptom_type(query.symptom_type))
    if query.context_tag:
        clauses.append(
            "EXISTS (SELECT 1 FROM json_each(records.context_tags) WHERE value = ?)"
        )
        parameters.append(normalize_context_tag(query.context_tag))

    sql = f"""
        SELECT id, symptom_type, severity, occurred_at, context_tags,
               feeling_tags, note, source_text, created_at
        FROM records
        WHERE {' AND '.join(clauses)}
        ORDER BY occurred_at DESC
    """
    with connect_database(db_path) as connection:
        rows = connection.execute(sql, parameters).fetchall()

    return [
        RecordItem(
            record_id=row["id"],
            symptom_type=row["symptom_type"],
            severity=row["severity"],
            occurred_at=datetime.fromisoformat(row["occurred_at"]),
            context_tags=json.loads(row["context_tags"]),
            feeling_tags=json.loads(row["feeling_tags"]),
            note=row["note"],
            source_text=row["source_text"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )
        for row in rows
    ]


def query_records(
    query: QueryRecordsInput,
    *,
    owner_id: str,
    db_path: Path | None = None,
) -> QueryRecordsResult:
    """Query one user's records with deterministic filters."""
    records = _select_records(query, owner_id=owner_id, db_path=db_path)
    return QueryRecordsResult(records=records[: query.limit], total=len(records))


def calculate_statistics(
    query: StatisticsInput,
    *,
    owner_id: str,
    db_path: Path | None = None,
) -> StatisticsResult:
    """Calculate counts, average severity, and context co-occurrence."""
    records = _select_records(query, owner_id=owner_id, db_path=db_path)
    if not records:
        return StatisticsResult(
            record_count=0,
            average_severity=None,
            context_tag_counts={},
        )

    context_counts = Counter(
        tag for record in records for tag in set(record.context_tags)
    )
    average = round(
        sum(record.severity for record in records) / len(records),
        2,
    )
    return StatisticsResult(
        record_count=len(records),
        average_severity=average,
        context_tag_counts=dict(context_counts.most_common()),
    )


def _month_period(occurred_at: datetime) -> str:
    if occurred_at.day <= 10:
        return "early"
    if occurred_at.day <= 20:
        return "middle"
    return "late"


def _time_of_day(occurred_at: datetime) -> str:
    if occurred_at.hour < 6:
        return "night"
    if occurred_at.hour < 12:
        return "morning"
    if occurred_at.hour < 18:
        return "afternoon"
    return "evening"


def _average_severity(records: list[RecordItem]) -> float:
    return round(sum(record.severity for record in records) / len(records), 2)


def analyze_record_patterns(
    query: StatisticsInput,
    *,
    owner_id: str,
    db_path: Path | None = None,
) -> PatternAnalysisResult:
    """Calculate auditable time and context co-occurrence patterns.

    The result describes only what co-occurred in saved records. It does not
    infer causes, diagnoses, biological mechanisms, or future risk.
    """
    records = _select_records(query, owner_id=owner_id, db_path=db_path)
    if not records:
        return PatternAnalysisResult(
            record_count=0,
            average_severity=None,
            symptom_type_counts={},
            context_patterns=[],
            context_pair_patterns=[],
            month_period_counts={},
            weekday_counts={},
            time_of_day_counts={},
            interval_days=[],
            median_interval_days=None,
            temporal_context_patterns=[],
        )

    symptom_counts = Counter(record.symptom_type for record in records)
    month_period_counts = Counter(_month_period(record.occurred_at) for record in records)
    weekday_counts = Counter(
        WEEKDAY_CODES[record.occurred_at.weekday()] for record in records
    )
    time_of_day_counts = Counter(_time_of_day(record.occurred_at) for record in records)

    contexts: dict[str, list[RecordItem]] = {}
    context_pairs: dict[tuple[str, str], list[RecordItem]] = {}
    temporal_contexts: dict[tuple[str, str], list[RecordItem]] = {}
    for record in records:
        unique_tags = sorted(set(record.context_tags))
        period = _month_period(record.occurred_at)
        for tag in unique_tags:
            contexts.setdefault(tag, []).append(record)
            temporal_contexts.setdefault((period, tag), []).append(record)
        for pair in combinations(unique_tags, 2):
            context_pairs.setdefault(pair, []).append(record)

    ordered_dates = sorted(record.occurred_at.date() for record in records)
    interval_days = [
        (current - previous).days
        for previous, current in zip(ordered_dates, ordered_dates[1:])
    ]

    return PatternAnalysisResult(
        record_count=len(records),
        average_severity=_average_severity(records),
        symptom_type_counts=dict(symptom_counts.most_common()),
        context_patterns=[
            PatternCount(
                key=tag,
                count=len(matched),
                average_severity=_average_severity(matched),
            )
            for tag, matched in sorted(
                contexts.items(), key=lambda item: (-len(item[1]), item[0])
            )
        ],
        context_pair_patterns=[
            ContextPairPattern(
                context_tags=pair,
                count=len(matched),
                average_severity=_average_severity(matched),
            )
            for pair, matched in sorted(
                context_pairs.items(), key=lambda item: (-len(item[1]), item[0])
            )
        ],
        month_period_counts=dict(month_period_counts.most_common()),
        weekday_counts=dict(weekday_counts.most_common()),
        time_of_day_counts=dict(time_of_day_counts.most_common()),
        interval_days=interval_days,
        median_interval_days=float(median(interval_days)) if interval_days else None,
        temporal_context_patterns=[
            TemporalContextPattern(
                month_period=period,
                context_tag=tag,
                count=len(matched),
                average_severity=_average_severity(matched),
            )
            for (period, tag), matched in sorted(
                temporal_contexts.items(),
                key=lambda item: (-len(item[1]), item[0]),
            )
        ],
    )
