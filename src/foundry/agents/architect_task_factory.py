from foundry.schemas.agent_task import AgentTask, AgentRole
from foundry.schemas.requirements import RequirementInput


class ArchitectTaskFactory:

    @staticmethod
    def create(requirement: RequirementInput) -> AgentTask:
        return AgentTask(
            assigned_to=AgentRole.ARCHITECT,
            description="Generate modular software architecture.",
            input_data={
                "requirement": requirement.model_dump(mode="json")
            }
        )