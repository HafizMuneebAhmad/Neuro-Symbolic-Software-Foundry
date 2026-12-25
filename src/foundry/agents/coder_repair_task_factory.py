from copy import deepcopy

from foundry.schemas.agent_task import AgentRole, AgentTask, TaskStatus
from foundry.schemas.code_artifact import ModuleCodeArtifact
from foundry.schemas.repair_loop import RepairAttempt


class CoderRepairTaskFactory:
    @staticmethod
    def create(
        parent_task: AgentTask,
        artifact: ModuleCodeArtifact,
        attempt: RepairAttempt,
    ) -> AgentTask:
        if parent_task.assigned_to != AgentRole.CODER or parent_task.status != TaskStatus.COMPLETED:
            raise ValueError("Repair requires a completed coder task")

        if artifact.task_id != parent_task.task_id:
            raise ValueError("Artifact belongs to a different coder task")

        if artifact.module_name != parent_task.input_data["module_name"]:
            raise ValueError("Artifact module does not match the coder task")

        if attempt.parent_artifact_id != artifact.artifact_id:
            raise ValueError("Repair attempt targets a different artifact")

        file_paths = {file.file_path for file in artifact.files}
        for item in attempt.feedback:
            if item.artifact_id is not None and item.artifact_id != artifact.artifact_id:
                raise ValueError("Feedback belongs to a different artifact")
            if item.file_path is not None and item.file_path not in file_paths:
                raise ValueError(f"Feedback file is outside the target artifact: {item.file_path}")

        input_data = deepcopy(parent_task.input_data)
        input_data["repair_context"] = {
            "parent_artifact": artifact.model_dump(mode="json"),
            "attempt": attempt.model_dump(mode="json"),
        }

        return AgentTask(
            assigned_to=AgentRole.CODER,
            parent_task_id=parent_task.task_id,
            description=f"Repair module {artifact.module_name}, attempt {attempt.attempt_number}.",
            dependencies=list(parent_task.dependencies),
            input_data=input_data,
        )