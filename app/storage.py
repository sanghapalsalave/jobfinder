from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from uuid import uuid4

from app.models import CandidateProfile, JobSearchResponse


class SearchStore:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self._lock = Lock()
        self._initialized = False
        self._use_memory = False
        self._memory_rows: list[dict[str, object]] = []

    def initialize(self) -> None:
        with self._lock:
            if self._initialized:
                return
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                self._create_schema()
            except sqlite3.OperationalError:
                self._use_memory = True
            self._initialized = True

    def _create_schema(self) -> None:
        with sqlite3.connect(self.database_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS searches (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    query TEXT NOT NULL,
                    profile_json TEXT NOT NULL,
                    response_json TEXT NOT NULL
                )
                """
            )
            connection.execute("CREATE INDEX IF NOT EXISTS idx_searches_created_at ON searches(created_at DESC)")

    def save_search(self, profile: CandidateProfile, response: JobSearchResponse) -> str:
        self.initialize()
        search_id = str(uuid4())
        response.search_id = search_id
        created_at = datetime.now(timezone.utc).isoformat()
        if self._use_memory:
            with self._lock:
                self._memory_rows.insert(
                    0,
                    {
                        "id": search_id,
                        "created_at": created_at,
                        "query": profile.query,
                        "profile_json": profile.model_dump_json(),
                        "response_json": response.model_dump_json(),
                    },
                )
            return search_id
        with self._lock, sqlite3.connect(self.database_path) as connection:
            connection.execute(
                """
                INSERT INTO searches (id, created_at, query, profile_json, response_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    search_id,
                    created_at,
                    profile.query,
                    profile.model_dump_json(),
                    response.model_dump_json(),
                ),
            )
        return search_id

    def list_searches(self, limit: int = 20) -> list[dict[str, object]]:
        self.initialize()
        if self._use_memory:
            rows = self._memory_rows[:limit]
            return [
                {
                    "id": row["id"],
                    "created_at": row["created_at"],
                    "query": row["query"],
                    "match_count": len(json.loads(str(row["response_json"])).get("matches", [])),
                }
                for row in rows
            ]
        with self._lock, sqlite3.connect(self.database_path) as connection:
            rows = connection.execute(
                """
                SELECT id, created_at, query, response_json
                FROM searches
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "id": row[0],
                "created_at": row[1],
                "query": row[2],
                "match_count": len(json.loads(row[3]).get("matches", [])),
            }
            for row in rows
        ]

    def get_search(self, search_id: str) -> dict[str, object] | None:
        self.initialize()
        if self._use_memory:
            row = next((item for item in self._memory_rows if item["id"] == search_id), None)
            if row is None:
                return None
            return {
                "id": row["id"],
                "created_at": row["created_at"],
                "profile": json.loads(str(row["profile_json"])),
                "response": json.loads(str(row["response_json"])),
            }
        with self._lock, sqlite3.connect(self.database_path) as connection:
            row = connection.execute(
                """
                SELECT id, created_at, profile_json, response_json
                FROM searches
                WHERE id = ?
                """,
                (search_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "id": row[0],
            "created_at": row[1],
            "profile": json.loads(row[2]),
            "response": json.loads(row[3]),
        }
