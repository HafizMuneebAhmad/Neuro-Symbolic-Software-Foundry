import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import UUID


class GitHubDeliveryStore:
    def __init__(self, database_path: Path) -> None:
        database_path.parent.mkdir(parents=True, exist_ok=True)
        self.database_path = database_path

        with closing(self._connect()) as connection, connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS github_deliveries (
                    delivery_id TEXT PRIMARY KEY,
                    body_sha256 TEXT NOT NULL UNIQUE,
                    claimed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.database_path, timeout=10)

    def claim(self, delivery_id: str, body: bytes) -> bool:
        try:
            normalized_id = str(UUID(delivery_id))
        except (ValueError, TypeError, AttributeError) as error:
            raise ValueError("Invalid X-GitHub-Delivery header.") from error

        digest = hashlib.sha256(body).hexdigest()

        with closing(self._connect()) as connection, connection:
            cursor = connection.execute(
                """
                INSERT INTO github_deliveries (delivery_id, body_sha256)
                VALUES (?, ?)
                ON CONFLICT DO NOTHING
                """,
                (normalized_id, digest),
            )
            return cursor.rowcount == 1