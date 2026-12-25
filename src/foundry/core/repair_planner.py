from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.agents.code_file_validator import CodeFileValidator
from foundry.agents.coder_repair_task_factory import CoderRepairTaskFactory
from foundry.agents.dependency_context_resolver import DependencyContextResolver
from foundry.core.repair_attempt_policy import RepairAttemptPolicy
from foundry.core.repair_progress_detector import RepairProgressDetector
from foundry.graph.state import FoundryState
from foundry.schemas.agent_task import AgentTask
from foundry.schemas.code_artifact import ModuleCodeArtifact
from foundry.schemas.repair_loop import RepairAttempt, RepairFeedback


class RepairPlanner:
    @staticmethod
    def create(
        state: FoundryState, feedback: list[RepairFeedback], policy: RepairAttemptPolicy
    ) -> AgentTask:
        if not policy.allows_repair(state["tasks"]):
            raise ValueError("Repair attempt budget exhausted")

        artifacts = CodeArtifactCollector.collect(state)
        CodeArtifactCollector.assemble(artifacts)
        owners = {
            CodeFileValidator.normalize_path(file.file_path): (artifact, file.file_path)
            for artifact in artifacts
            for file in artifact.files
        }
        by_module: dict[str, list[RepairFeedback]] = {}
        for item in feedback:
            path = (
                CodeFileValidator.normalize_path(item.file_path)
                if item.file_path
                else None
            )
            if path not in owners:
                raise ValueError(
                    "Repair feedback does not identify a current project file"
                )
            artifact, raw_path = owners[path]
            if (
                item.artifact_id is not None
                and item.artifact_id != artifact.artifact_id
            ):
                raise ValueError("Repair feedback belongs to another revision")
            by_module.setdefault(artifact.module_name, []).append(
                item.model_copy(
                    update={"artifact_id": artifact.artifact_id, "file_path": raw_path}
                )
            )

        # Change one module in dependency order, then verify the full project again.
        for artifact in artifacts:
            items = by_module.get(artifact.module_name)
            if not items:
                continue
            parent = state["tasks"][str(artifact.task_id)]
            number = 1
            if "repair_context" in parent.input_data:
                context = parent.input_data["repair_context"]
                previous = RepairAttempt.model_validate(context["attempt"])
                reason = RepairProgressDetector.detect(
                    ModuleCodeArtifact.model_validate(context["parent_artifact"]),
                    artifact,
                    previous,
                    items,
                )
                if reason:
                    raise ValueError(f"Repair stopped: {reason}")
                number = previous.attempt_number + 1

            attempt = RepairAttempt(
                attempt_number=number,
                parent_artifact_id=artifact.artifact_id,
                feedback=items,
            )
            task = CoderRepairTaskFactory.create(parent, artifact, attempt)
            dependencies = DependencyContextResolver.resolve(
                state, artifact.module_name
            )
            task.input_data["dependency_artifacts"] = [
                a.model_dump(mode="json") for a in dependencies
            ]
            task.dependencies = [
                state["formal_specification"].task_id,
                *[a.task_id for a in dependencies],
            ]
            return task

        raise ValueError("No actionable repair feedback")
