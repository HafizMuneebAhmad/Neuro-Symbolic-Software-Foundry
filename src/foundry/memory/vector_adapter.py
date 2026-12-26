import json
from collections.abc import Sequence
from contextlib import closing
from math import isfinite
from pathlib import Path
import sqlite3
from uuid import UUID

from langchain_core.embeddings import Embeddings

from foundry.schemas.failure_pattern import FailurePattern

from datetime import datetime, timezone

from foundry.memory.retention import MemoryRetentionPolicy


class VectorMemoryAdapter:
    def __init__(
        self,
        database_path: Path,
        embeddings: Embeddings,
        *,
        embedding_space: str,
        dimensions: int,
    ) -> None:
        if not embedding_space.strip() or dimensions < 1:
            raise ValueError("A model identifier and positive dimensions are required")

        self._path = database_path
        self._embeddings = embeddings
        self._space = embedding_space.strip()
        self._dimensions = dimensions

        self._path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self._path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS failure_vectors (
                    request_id TEXT NOT NULL,
                    embedding_space TEXT NOT NULL,
                    dimensions INTEGER NOT NULL,
                    pattern_id TEXT NOT NULL,
                    pattern_json TEXT NOT NULL,
                    vector_json TEXT NOT NULL,
                    PRIMARY KEY (request_id, embedding_space, dimensions, pattern_id)
                )
            """)

    def _validate_vector(self, values: Sequence[float]) -> tuple[float, ...]:
        vector = tuple(float(value) for value in values)
        if len(vector) != self._dimensions:
            raise ValueError("Embedding dimension mismatch")
        if not all(isfinite(value) for value in vector) or not any(vector):
            raise ValueError("Embedding must be finite and non-zero")
        return vector

    def save(self, pattern: FailurePattern) -> None:
        (values,) = self._embeddings.embed_documents([pattern.summary])
        vector = self._validate_vector(values)

        with closing(sqlite3.connect(self._path)) as db, db:
            db.execute(
                """
                INSERT INTO failure_vectors
                    (request_id, embedding_space, dimensions, pattern_id, pattern_json, vector_json)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT (request_id, embedding_space, dimensions, pattern_id)
                DO UPDATE SET
                    pattern_json = excluded.pattern_json,
                    vector_json = excluded.vector_json
                """,
                (
                    str(pattern.request_id),
                    self._space,
                    self._dimensions,
                    str(pattern.pattern_id),
                    pattern.model_dump_json(),
                    json.dumps(vector, allow_nan=False),
                ),
            )

    def embed_query(self, text: str) -> tuple[float, ...]:
        if not text.strip():
            raise ValueError("Query text is empty")
        return self._validate_vector(self._embeddings.embed_query(text))

    def load(self, request_id: UUID) -> list[tuple[FailurePattern, tuple[float, ...]]]:
        with closing(sqlite3.connect(self._path)) as db:
            rows = db.execute(
                """
                SELECT pattern_json, vector_json
                FROM failure_vectors
                WHERE request_id = ? AND embedding_space = ? AND dimensions = ?
                ORDER BY pattern_id
                """,
                (str(request_id), self._space, self._dimensions),
            )
            return [
                (
                    FailurePattern.model_validate_json(pattern_json),
                    self._validate_vector(json.loads(vector_json)),
                )
                for pattern_json, vector_json in rows
            ]
    
    def apply_retention(
        self,
        request_id: UUID,
        policy: MemoryRetentionPolicy,
        *,
        now: datetime | None = None,
    ) -> int:
        scope = (str(request_id), self._space, self._dimensions)
        where = "request_id = ? AND embedding_space = ? AND dimensions = ?"

        with closing(sqlite3.connect(self._path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute(
                f"SELECT pattern_id, pattern_json FROM failure_vectors WHERE {where}",
                scope,
            ).fetchall()

            originals = {
                pattern_id: FailurePattern.model_validate_json(payload)
                for pattern_id, payload in rows
            }
            kept = policy.select(
                list(originals.values()),
                request_id=request_id,
                now=now if now is not None else datetime.now(timezone.utc),
            )
            kept_ids = {str(pattern.pattern_id) for pattern in kept}

            for pattern in kept:
                key = str(pattern.pattern_id)
                if pattern != originals[key]:
                    db.execute(
                        f"UPDATE failure_vectors SET pattern_json = ? "
                        f"WHERE {where} AND pattern_id = ?",
                        (pattern.model_dump_json(), *scope, key),
                    )

            removed = originals.keys() - kept_ids
            db.executemany(
                f"DELETE FROM failure_vectors WHERE {where} AND pattern_id = ?",
                [(*scope, key) for key in removed],
            )

        return len(removed)        