from foundry.graph.state import FoundryState
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.code_artifact import ModuleCodeArtifact


class DependencyContextResolver:

    @classmethod
    def resolve(
        cls,
        state: FoundryState,
        module_name: str
    ) -> list[ModuleCodeArtifact]:

        architecture = state["architecture"]

        if architecture is None:
            raise ValueError("Architecture is missing")

        modules = {
            module.name: module
            for module in architecture.modules
        }

        if module_name not in modules:
            raise ValueError(f"Unknown module: {module_name}")

        return [
            cls.resolve_artifact(state, dependency)
            for dependency in modules[module_name].dependencies
        ]

    @staticmethod
    def resolve_artifact(
        state: FoundryState,
        module_name: str
    ) -> ModuleCodeArtifact:

        tasks = [
            task
            for task in state["tasks"].values()
            if (
                task.assigned_to == AgentRole.CODER
                and task.input_data.get("module_name") == module_name
            )
        ]

        if len(tasks) != 1:
            raise ValueError(
                f"Expected exactly one coder task for: {module_name}"
            )

        task = tasks[0]

        if task.status != TaskStatus.COMPLETED:
            raise ValueError(
                f"Dependency task is not completed: {module_name}"
            )

        results = [
            result
            for result in state["agent_results"].values()
            if (
                result.task_id == task.task_id
                and result.agent == AgentRole.CODER
                and result.status == AgentResultStatus.SUCCESS
            )
        ]

        if len(results) != 1:
            raise ValueError(
                f"Expected exactly one successful result for: {module_name}"
            )

        artifact = ModuleCodeArtifact.model_validate(
            results[0].output_data["code_artifact"]
        )

        if artifact.task_id != task.task_id:
            raise ValueError("Artifact task ID mismatch")

        if artifact.module_name != module_name:
            raise ValueError("Artifact module name mismatch")

        return artifact