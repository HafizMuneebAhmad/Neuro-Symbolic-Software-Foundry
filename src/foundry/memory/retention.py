from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from foundry.schemas.failure_pattern import FailurePattern


@dataclass(frozen=True)
class MemoryRetentionPolicy:
    max_age: timedelta = timedelta(days=30)
    max_patterns: int = 100

    def __post_init__(self) -> None:
        if self.max_age <= timedelta(0):
            raise ValueError("max_age must be positive")
        if self.max_patterns < 1:
            raise ValueError("max_patterns must be positive")

    def select(
        self,
        patterns: list[FailurePattern],
        *,
        request_id: UUID,
        now: datetime,
    ) -> list[FailurePattern]:
        if now.utcoffset() is None:
            raise ValueError("now must include a timezone")

        cutoff = now - self.max_age
        newest_first = sorted(
            patterns,
            key=lambda p: (p.created_at, p.pattern_id),
            reverse=True,
        )
        kept: dict[tuple[str, str, str | None], FailurePattern] = {}

        for pattern in newest_first:
            if pattern.request_id != request_id:
                raise ValueError("Pattern belongs to a different request")
            if pattern.created_at < cutoff:
                continue

            key = (pattern.stage, pattern.summary, pattern.resolution)
            existing = kept.get(key)

            if existing is None:
                if len(kept) < self.max_patterns:
                    kept[key] = pattern
                continue

            source_ids = tuple(
                dict.fromkeys((*existing.source_record_ids, *pattern.source_record_ids))
            )
            kept[key] = existing.model_copy(update={"source_record_ids": source_ids})

        return list(kept.values())