from foundry.graph.state import FoundryState
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.code_artifact import ModuleCodeArtifact


from foundry.core.artifact_lineage_tracker import ArtifactLineageTracker
from foundry.agents.repaired_artifact_validator import RepairedArtifactValidator
from foundry.schemas.agent_task import AgentTask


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

        roots = [task for task in tasks if "repair_context" not in task.input_data]
        if len(roots) != 1:
            raise ValueError(
                f"Expected exactly one coder task for: {module_name}"
            )

        task = roots[0]
        artifact = DependencyContextResolver._read_result(state, task, module_name)
        if len(tasks) == 1:
            return artifact

        module = next(m for m in state["architecture"].modules if m.name == module_name)
        children = {}
        for child in tasks:
            if child is task:
                continue
            if child.parent_task_id in children:
                raise ValueError(f"Ambiguous repair lineage for: {module_name}")
            children[child.parent_task_id] = child

        previous = None
        seen = {artifact.artifact_id}
        while task.task_id in children:
            task = children.pop(task.task_id)
            context = task.input_data["repair_context"]
            if context["parent_artifact"] != artifact.model_dump(mode="json"):
                raise ValueError("Repair parent differs from its stored artifact")
            artifact = DependencyContextResolver._read_result(state, task, module_name)
            if artifact.artifact_id in seen:
                raise ValueError("Repeated artifact ID in repair lineage")
            seen.add(artifact.artifact_id)
            previous = ArtifactLineageTracker.record(task, artifact, previous)
            RepairedArtifactValidator.validate(
                previous, artifact, module, state["requirement"].target_language
            )

        if children:
            raise ValueError(f"Disconnected repair lineage for: {module_name}")
        return artifact

    @staticmethod
    def _read_result(state: FoundryState, task: AgentTask, module_name: str) -> ModuleCodeArtifact:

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