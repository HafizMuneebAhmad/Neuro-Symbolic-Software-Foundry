from collections.abc import Mapping
from typing import Self

from pydantic import Field

from foundry.schemas.agent_task import AgentRole, AgentTask
from foundry.schemas.base import FoundryBaseModel


class RepairAttemptPolicy(FoundryBaseModel):
    max_repair_attempts: int = Field(default=3, ge=0, strict=True)

    def allows_repair(self: Self, tasks: Mapping[str, AgentTask]) -> bool:
        """Check the workflow budget before submitting a new coder repair task."""
        submitted_repairs = sum(
            1
            for task in tasks.values()
            if task.assigned_to == AgentRole.CODER and "repair_context" in task.input_data
        )
        return submitted_repairs < self.max_repair_attempts