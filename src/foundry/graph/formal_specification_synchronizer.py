from uuid import UUID

from foundry.graph.state import FoundryState
from foundry.graph.state_transaction import StateTransaction
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema
from foundry.schemas.formal_specification import FormalSpecification
from foundry.agents.formal_specification_validator import (
    FormalSpecificationOutputValidator
)


class FormalSpecificationStateSynchronizer:

    @staticmethod
    def synchronize(
        state: FoundryState,
        task_id: UUID
    ) -> FoundryState:

        if state["current_stage"] != WorkflowStage.FORMAL_SPECIFICATION:
            raise ValueError("Invalid workflow stage")

        if state["workflow_status"] != WorkflowStatus.RUNNING:
            raise ValueError("Workflow is not running")

        if state["architecture"] is None:
            raise ValueError("Architecture is missing")

        task = state["tasks"].get(str(task_id))

        if task is None:
            raise KeyError(f"Task not found: {task_id}")

        if task.assigned_to != AgentRole.FORMAL_SPECIFIER:
            raise ValueError("Invalid formal specifier task")

        if task.status != TaskStatus.COMPLETED:
            raise ValueError("Formal specifier task is not completed")

        if len(task.dependencies) != 1:
            raise ValueError("Invalid architect dependency")

        dependency = state["tasks"].get(
            str(task.dependencies[0])
        )

        if (
            dependency is None
            or dependency.assigned_to != AgentRole.ARCHITECT
            or dependency.status != TaskStatus.COMPLETED
        ):
            raise ValueError("Invalid architect dependency")

        requirement = RequirementInput.model_validate(
            task.input_data["requirement"]
        )

        architecture = ArchitectureSchema.model_validate(
            task.input_data["architecture"]
        )

        if requirement != state["requirement"]:
            raise ValueError("Requirement mismatch")

        if architecture != state["architecture"]:
            raise ValueError("Architecture mismatch")

        results = [
            result
            for result in state["agent_results"].values()
            if (
                result.task_id == task_id
                and result.agent == AgentRole.FORMAL_SPECIFIER
                and result.status == AgentResultStatus.SUCCESS
            )
        ]

        if len(results) != 1:
            raise ValueError(
                "Expected exactly one successful formal specifier result"
            )

        result = results[0]

        specification = FormalSpecification.model_validate(
            result.output_data["formal_specification"]
        )

        if specification.task_id != task_id:
            raise ValueError("Specification task ID mismatch")

        consistency = FormalSpecificationOutputValidator().validate(
            specification
        )

        if consistency != result.output_data.get("constraint_consistency"):
            raise ValueError("Constraint consistency mismatch")

        return StateTransaction.apply(
            state,
            {"formal_specification": specification}
        )