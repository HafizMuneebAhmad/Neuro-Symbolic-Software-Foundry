from foundry.schemas.agent_task import AgentRole, AgentTask, TaskStatus
from foundry.schemas.artifact_revision import ArtifactRevision
from foundry.schemas.code_artifact import ModuleCodeArtifact
from foundry.schemas.repair_loop import RepairAttempt


class ArtifactLineageTracker:
    @staticmethod
    def record(
        repair_task: AgentTask,
        revised_artifact: ModuleCodeArtifact,
        previous: ArtifactRevision | None = None,
    ) -> ArtifactRevision:
        if repair_task.assigned_to != AgentRole.CODER or repair_task.status != TaskStatus.COMPLETED:
            raise ValueError("Lineage requires a completed coder task")

        context = repair_task.input_data.get("repair_context")
        if not isinstance(context, dict):
            raise ValueError("Coder task is missing its repair context")

        parent = ModuleCodeArtifact.model_validate(context.get("parent_artifact"))
        attempt = RepairAttempt.model_validate(context.get("attempt"))

        if repair_task.parent_task_id != parent.task_id:
            raise ValueError("Repair task does not reference the parent coder task")
        if attempt.parent_artifact_id != parent.artifact_id:
            raise ValueError("Repair attempt does not reference the parent artifact")
        if revised_artifact.task_id != repair_task.task_id:
            raise ValueError("Revised artifact belongs to a different repair task")
        if not (
            parent.module_name
            == revised_artifact.module_name
            == repair_task.input_data.get("module_name")
        ):
            raise ValueError("A repair revision must preserve the module name")

        expected_attempt = 1
        if previous is not None:
            if (
                previous.artifact_id != parent.artifact_id
                or previous.task_id != parent.task_id
                or previous.module_name != parent.module_name
            ):
                raise ValueError("Parent artifact does not match the previous revision")
            expected_attempt = previous.attempt_number + 1

        if attempt.attempt_number != expected_attempt:
            raise ValueError(f"Expected repair attempt {expected_attempt}")

        return ArtifactRevision(
            module_name=parent.module_name,
            attempt_number=attempt.attempt_number,
            parent_task_id=parent.task_id,
            task_id=repair_task.task_id,
            parent_artifact_id=parent.artifact_id,
            artifact_id=revised_artifact.artifact_id,
        )