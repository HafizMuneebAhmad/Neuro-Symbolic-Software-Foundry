from enum import Enum
from typing import Any
from uuid import UUID, uuid4
from datetime import datetime, timezone

from pydantic import Field, model_validator

from .base import FoundryBaseModel


class AgentRole(str, Enum):
    ARCHITECT = "architect"
    FORMAL_SPECIFIER = "formal_specifier"
    CODER = "coder"
    VERIFIER = "verifier"
    SECURITY_AUDITOR = "security_auditor"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"


class AgentTask(FoundryBaseModel):

    task_id: UUID = Field(default_factory=uuid4)

    parent_task_id: UUID | None = None

    assigned_to: AgentRole

    description: str = Field(min_length=10)

    input_data: dict[str, Any]

    dependencies: list[UUID] = Field(default_factory=list)

    status: TaskStatus = Field(
        default=TaskStatus.PENDING,
        validate_default=True
    )

    retry_count: int = Field(default=0, ge=0)

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    @model_validator(mode="after")
    def validate_dependencies(self):

        if self.task_id in self.dependencies:
            raise ValueError("Task cannot depend on itself")

        if len(self.dependencies) != len(set(self.dependencies)):
            raise ValueError("Duplicate dependencies are not allowed")

        return self
