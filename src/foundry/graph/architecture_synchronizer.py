from uuid import UUID

from foundry.graph.state import FoundryState
from foundry.graph.state_transaction import StateTransaction
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.architecture import ArchitectureSchema
from foundry.schemas.requirements import RequirementInput
from foundry.agents.architecture_validator import (
    ArchitectureSemanticValidator
)


class ArchitectureStateSynchronizer:

    @staticmethod
    def synchronize(
        state: FoundryState,
        task_id: UUID
    ) -> FoundryState:

        if state["current_stage"] != WorkflowStage.ARCHITECTURE:
            raise ValueError("Invalid workflow stage")

        if state["workflow_status"] != WorkflowStatus.RUNNING:
            raise ValueError("Workflow is not running")

        task = state["tasks"].get(str(task_id))

        if task is None:
            raise KeyError(f"Task not found: {task_id}")

        if task.assigned_to != AgentRole.ARCHITECT:
            raise ValueError("Task is not assigned to architect")

        if task.status != TaskStatus.COMPLETED:
            raise ValueError("Architect task is not completed")

        requirement = RequirementInput.model_validate(
            task.input_data["requirement"]
        )

        if requirement != state["requirement"]:
            raise ValueError("Requirement mismatch")

        results = [
            result
            for result in state["agent_results"].values()
            if (
                result.task_id == task_id
                and result.agent == AgentRole.ARCHITECT
                and result.status == AgentResultStatus.SUCCESS
            )
        ]

        if len(results) != 1:
            raise ValueError(
                "Expected exactly one successful architect result"
            )

        architecture = ArchitectureSchema.model_validate(
            results[0].output_data["architecture"]
        )

        ArchitectureSemanticValidator.validate(architecture)

        return StateTransaction.apply(
            state,
            {"architecture": architecture}
        )