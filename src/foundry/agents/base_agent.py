from abc import ABC, abstractmethod

from foundry.schemas.agent_task import AgentTask, AgentRole
from foundry.schemas.agent_result import AgentResult


class BaseAgent(ABC):

    @property
    @abstractmethod
    def role(self) -> AgentRole:
        pass

    @abstractmethod
    async def execute(self, task: AgentTask) -> AgentResult:
        pass

    def validate_task(self, task: AgentTask) -> None:

        if task.assigned_to != self.role:
            raise ValueError(
                f"Task assigned to {task.assigned_to}, "
                f"but received by {self.role}"
            )