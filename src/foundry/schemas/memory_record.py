from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from pydantic import AwareDatetime, Field

from foundry.graph.workflow import WorkflowStage
from foundry.schemas.base import FoundryBaseModel


MemoryKind = Literal["build", "failure", "counterexample", "repair"]


class MemoryRecord(FoundryBaseModel):
    record_id: UUID = Field(default_factory=uuid4)
    request_id: UUID
    stage: WorkflowStage
    kind: MemoryKind
    summary: str = Field(min_length=1)
    task_id: UUID | None = None
    artifact_id: UUID | None = None
    created_at: AwareDatetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )