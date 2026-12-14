
from enum import Enum

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from .base import FoundryBaseModel
from .agent_task import AgentRole


class AgentResultStatus(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    PARTIAL = "partial"


class AgentResult(FoundryBaseModel):

    result_id: UUID = Field(default_factory=uuid4)

    task_id: UUID

    agent: AgentRole

    status: AgentResultStatus

    output_data: dict[str, Any] = Field(default_factory=dict)

    error_message: str | None = None

    execution_time_ms: float = Field(ge=0)

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    @model_validator(mode="after")
    def validate_result(self):

        if self.status == AgentResultStatus.SUCCESS:
            if self.error_message is not None:
                raise ValueError(
                    "Successful result cannot contain an error"
                )

        if self.status == AgentResultStatus.FAILURE:
            if not self.error_message:
                raise ValueError(
                    "Failed result must contain an error message"
                )

        return self
