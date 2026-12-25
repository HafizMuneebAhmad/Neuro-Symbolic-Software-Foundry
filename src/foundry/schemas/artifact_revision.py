from uuid import UUID

from foundry.schemas.base import FoundryBaseModel
from pydantic import Field, model_validator


class ArtifactRevision(FoundryBaseModel):
    module_name: str = Field(min_length=2)
    attempt_number: int = Field(ge=1, strict=True)
    parent_task_id: UUID
    task_id: UUID
    parent_artifact_id: UUID
    artifact_id: UUID

    @model_validator(mode="after")
    def validate_revision_identity(self):
        if self.parent_task_id == self.task_id:
            raise ValueError("A revision requires a new coder task ID")
        if self.parent_artifact_id == self.artifact_id:
            raise ValueError("A revision requires a new artifact ID")
        return self