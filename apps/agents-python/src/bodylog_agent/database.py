"""SQLite connection and schema management for the local BodyLog demo."""

from __future__ import annotations

import os
import json
import sqlite3
from pathlib import Path

from bodylog_agent.taxonomy import normalize_symptom_type, normalize_tags


def default_database_path() -> Path:
    return Path(os.getenv("BODYLOG_DB_PATH", "data/bodylog.db")).resolve()


def connect_database(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or default_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(db_path: Path | None = None) -> None:
    with connect_database(db_path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS records (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL,
                draft_id TEXT NOT NULL,
                symptom_type TEXT NOT NULL,
                severity INTEGER NOT NULL CHECK (severity BETWEEN 1 AND 5),
                occurred_at TEXT NOT NULL,
                context_tags TEXT NOT NULL,
                feeling_tags TEXT NOT NULL,
                note TEXT,
                source_text TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE (owner_id, draft_id)
            )
            """
        )
        rows = connection.execute(
            "SELECT id, symptom_type, context_tags, feeling_tags FROM records"
        ).fetchall()
        for row in rows:
            symptom = normalize_symptom_type(row["symptom_type"])
            contexts = normalize_tags(json.loads(row["context_tags"]), kind="context")
            feelings = normalize_tags(json.loads(row["feeling_tags"]), kind="feeling")
            normalized_contexts = json.dumps(contexts, ensure_ascii=False)
            normalized_feelings = json.dumps(feelings, ensure_ascii=False)
            if (
                symptom != row["symptom_type"]
                or normalized_contexts != row["context_tags"]
                or normalized_feelings != row["feeling_tags"]
            ):
                connection.execute(
                    """
                    UPDATE records
                    SET symptom_type = ?, context_tags = ?, feeling_tags = ?
                    WHERE id = ?
                    """,
                    (symptom, normalized_contexts, normalized_feelings, row["id"]),
                )
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_records_owner_occurred
            ON records (owner_id, occurred_at DESC)
            """
        )
