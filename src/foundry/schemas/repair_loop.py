from typing import Literal
from uuid import UUID

from pydantic import Field

from foundry.schemas.base import FoundryBaseModel


RepairSource = Literal["verification", "security_audit", "sandbox"]


class RepairFeedback(FoundryBaseModel):
    source: RepairSource
    source_task_id: UUID
    check_name: str = Field(min_length=1)
    message: str = Field(min_length=1)
    artifact_id: UUID | None = None
    file_path: str | None = Field(default=None, min_length=1)


class RepairAttempt(FoundryBaseModel):
    attempt_number: int = Field(ge=1, strict=True)
    parent_artifact_id: UUID
    feedback: list[RepairFeedback] = Field(min_length=1)