from datetime import datetime, timezone
from typing import Self
from uuid import UUID, uuid4

from pydantic import AwareDatetime, Field, model_validator

from foundry.graph.workflow import WorkflowStage
from foundry.schemas.base import FoundryBaseModel


class FailurePattern(FoundryBaseModel):
    pattern_id: UUID = Field(default_factory=uuid4)
    request_id: UUID
    stage: WorkflowStage
    summary: str = Field(min_length=1)
    source_record_ids: tuple[UUID, ...] = Field(min_length=1)
    resolution: str | None = Field(default=None, min_length=1)
    created_at: AwareDatetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    @model_validator(mode="after")
    def validate_source_records(self) -> Self:
        if len(set(self.source_record_ids)) != len(self.source_record_ids):
            raise ValueError("Duplicate source memory record IDs")
        return self