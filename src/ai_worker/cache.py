from contextlib import closing
import json
import os
import sqlite3
from typing import Any, Dict, Optional

DEFAULT_DB_PATH = os.path.join(os.path.dirname(__file__), "analysis_cache.db")


class AnalysisCache:
    """Persistent SHA-256 cache for Gemini book image analyses."""

    def __init__(self, db_path: str = DEFAULT_DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS image_cache (
                    sha256 TEXT PRIMARY KEY,
                    model TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.commit()

    def get(self, sha256: str, model: str) -> Optional[Dict[str, Any]]:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT result_json FROM image_cache WHERE sha256 = ? AND model = ?",
                (sha256, model),
            ).fetchone()
        if not row:
            return None
        return json.loads(row[0])

    def set(self, sha256: str, model: str, result: Dict[str, Any]) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                """
                INSERT INTO image_cache (sha256, model, result_json)
                VALUES (?, ?, ?)
                ON CONFLICT(sha256) DO UPDATE SET
                    model = excluded.model,
                    result_json = excluded.result_json,
                    created_at = CURRENT_TIMESTAMP
                """,
                (sha256, model, json.dumps(result, ensure_ascii=False)),
            )
            conn.commit()
