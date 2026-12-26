from datetime import datetime
from uuid import UUID, uuid5

from foundry.core.counterexample_feedback_builder import CounterexampleFeedbackBuilder
from foundry.graph.workflow import WorkflowStage
from foundry.memory.short_term import ShortTermBuildMemory
from foundry.schemas.agent_task import AgentRole, AgentTask
from foundry.schemas.memory_record import MemoryRecord
from foundry.schemas.repair_loop import RepairAttempt
from foundry.schemas.verification_property import VerificationPlan
from foundry.schemas.verification_report import VerificationReport


class MemoryEventRecorder:
    def __init__(self, memory: ShortTermBuildMemory) -> None:
        self._memory = memory

    def record_failure(
        self,
        *,
        request_id: UUID,
        event_id: UUID,
        occurred_at: datetime,
        stage: WorkflowStage,
        reason: str,
        task_id: UUID | None = None,
    ) -> None:
        self._memory.add(
            MemoryRecord(
                record_id=uuid5(event_id, "failure"),
                request_id=request_id,
                stage=stage,
                kind="failure",
                summary=reason,
                task_id=task_id,
                created_at=occurred_at,
            )
        )

    def record_counterexamples(
        self,
        request_id: UUID,
        report: VerificationReport,
        plan: VerificationPlan,
    ) -> None:
        feedback = CounterexampleFeedbackBuilder.build(report, plan)

        for index, item in enumerate(feedback):
            self._memory.add(
                MemoryRecord(
                    record_id=uuid5(report.report_id, f"counterexample/{index}"),
                    request_id=request_id,
                    stage=WorkflowStage.VERIFICATION,
                    kind="counterexample",
                    summary=f"{item.file_path} [{item.check_name}] {item.message}",
                    task_id=report.task_id,
                    artifact_id=item.artifact_id,
                    created_at=report.created_at,
                )
            )

    def record_repair(self, request_id: UUID, task: AgentTask) -> None:
        context = task.input_data.get("repair_context")
        if task.assigned_to != AgentRole.CODER or not isinstance(context, dict):
            raise ValueError("Expected a coder repair task")

        attempt = RepairAttempt.model_validate(context.get("attempt"))

        self._memory.add(
            MemoryRecord(
                record_id=uuid5(task.task_id, "repair"),
                request_id=request_id,
                stage=WorkflowStage.CODING,
                kind="repair",
                summary=task.description,
                task_id=task.task_id,
                artifact_id=attempt.parent_artifact_id,
                created_at=task.created_at,
            )
        )