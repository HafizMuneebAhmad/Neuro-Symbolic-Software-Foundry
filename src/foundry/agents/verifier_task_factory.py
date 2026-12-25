from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.graph.state import FoundryState
from foundry.graph.state_validator import FoundryStateValidator
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.schemas.agent_task import AgentRole, AgentTask, TaskStatus
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.formal_specification import FormalSpecification


class VerifierTaskFactory:

    @classmethod
    def create(cls, state: FoundryState) -> AgentTask:
        cls.validate_state(state)

        requirement = state["requirement"]
        architecture = state["architecture"]
        specification = state["formal_specification"]

        artifacts = CodeArtifactCollector.collect(state)
        CodeArtifactCollector.assemble(artifacts)

        formal_task = cls.resolve_formal_specifier_task(
            state
        )

        dependencies = [
            formal_task.task_id,
            *[artifact.task_id for artifact in artifacts]
        ]

        return AgentTask(
            assigned_to=AgentRole.VERIFIER,
            description="Verify generated code against formal specifications.",
            dependencies=dependencies,
            input_data={
                "requirement": requirement.model_dump(mode="json"),
                "architecture": architecture.model_dump(mode="json"),
                "formal_specification": specification.model_dump(
                    mode="json"
                ),
                "code_artifacts": [
                    artifact.model_dump(mode="json")
                    for artifact in artifacts
                ]
            }
        )

    @staticmethod
    def validate_state(state: FoundryState) -> None:
        FoundryStateValidator.validate(state)

        if state["current_stage"] != WorkflowStage.VERIFICATION:
            raise ValueError(
                "Verifier task requires verification stage."
            )

        if state["workflow_status"] != WorkflowStatus.RUNNING:
            raise ValueError(
                "Verifier task requires running workflow."
            )

        if state.get("architecture") is None:
            raise ValueError(
                "Architecture is required for verification."
            )

        if state.get("formal_specification") is None:
            raise ValueError(
                "Formal specification is required for verification."
            )

        if any(
            task.status != TaskStatus.COMPLETED
            for task in state["tasks"].values()
        ):
            raise ValueError(
                "All prerequisite tasks must be completed."
            )

        previous = [t for t in state["tasks"].values() if t.assigned_to == AgentRole.VERIFIER]
        if previous:
            snapshot = [a.model_dump(mode="json") for a in CodeArtifactCollector.collect(state)]
            if any(t.input_data.get("code_artifacts") == snapshot for t in previous):
                raise ValueError("Verifier task already exists.")

    @staticmethod
    def resolve_formal_specifier_task(
        state: FoundryState
    ) -> AgentTask:

        specification = state["formal_specification"]

        tasks = [
            task
            for task in state["tasks"].values()
            if task.assigned_to == AgentRole.FORMAL_SPECIFIER
        ]

        if len(tasks) != 1:
            raise ValueError(
                "Exactly one formal specifier task is required."
            )

        task = tasks[0]

        if task.status != TaskStatus.COMPLETED:
            raise ValueError(
                "Formal specifier task must be completed."
            )

        if task.task_id != specification.task_id:
            raise ValueError(
                "Formal specification task identity mismatch."
            )

        results = [
            result
            for result in state["agent_results"].values()
            if result.task_id == task.task_id
            and result.agent == AgentRole.FORMAL_SPECIFIER
            and result.status == AgentResultStatus.SUCCESS
        ]

        if len(results) != 1:
            raise ValueError(
                "Exactly one successful formal specifier result is required."
            )

        persisted_specification = FormalSpecification.model_validate(
            results[0].output_data["formal_specification"]
        )

        if persisted_specification != specification:
            raise ValueError(
                "Formal specification result mismatch."
            )

        return task.model_copy(deep=True)
