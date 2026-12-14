from foundry.schemas.agent_task import AgentTask, AgentRole, TaskStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema


class FormalSpecifierTaskFactory:

    @staticmethod
    def create(
        requirement: RequirementInput,
        architecture: ArchitectureSchema,
        architect_task: AgentTask
    ) -> AgentTask:

        if architect_task.assigned_to != AgentRole.ARCHITECT:
            raise ValueError("Invalid architect task")

        if architect_task.status != TaskStatus.COMPLETED:
            raise ValueError("Architect task is not completed")

        original_requirement = RequirementInput.model_validate(
            architect_task.input_data["requirement"]
        )

        if original_requirement != requirement:
            raise ValueError("Requirement mismatch")

        return AgentTask(
            assigned_to=AgentRole.FORMAL_SPECIFIER,
            description="Generate formal mathematical specifications.",
            dependencies=[architect_task.task_id],
            input_data={
                "requirement": requirement.model_dump(mode="json"),
                "architecture": architecture.model_dump(mode="json")
            }
        )