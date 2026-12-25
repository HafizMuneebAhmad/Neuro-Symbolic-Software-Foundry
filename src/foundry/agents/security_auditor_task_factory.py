from copy import deepcopy

from foundry.agents.code_artifact_collector import CodeArtifactCollector

from foundry.graph.state import FoundryState
from foundry.graph.state_validator import FoundryStateValidator
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.graph.verification_report_synchronizer import (
    VerificationReportStateSynchronizer,
)
from foundry.schemas.agent_task import (
    AgentRole,
    AgentTask,
    TaskStatus,
)
from foundry.schemas.verification_report import (
    VerificationReport,
    VerificationStatus,
)


class SecurityAuditorTaskFactory:

    @classmethod
    def create(cls, state: FoundryState) -> AgentTask:
        cls.validate_state(state)

        verifier_task = cls.resolve_verifier_task(state)
        if any(
            task.assigned_to == AgentRole.SECURITY_AUDITOR
            and verifier_task.task_id in task.dependencies
            for task in state["tasks"].values()
        ):
            raise ValueError("Security auditor task already exists.")
        report = cls.resolve_verification_report(
            state,
            verifier_task,
        )

        VerificationReportStateSynchronizer.validate_task_payload(
            state,
            verifier_task,
        )

        return AgentTask(
            assigned_to=AgentRole.SECURITY_AUDITOR,
            description="Perform security audit on verified code.",
            dependencies=[verifier_task.task_id],
            input_data={
                "requirement": deepcopy(
                    verifier_task.input_data["requirement"]
                ),
                "architecture": deepcopy(
                    verifier_task.input_data["architecture"]
                ),
                "formal_specification": deepcopy(
                    verifier_task.input_data["formal_specification"]
                ),
                "code_artifacts": deepcopy(
                    verifier_task.input_data["code_artifacts"]
                ),
                "verification_report": report.model_dump(
                    mode="json"
                ),
            },
        )

    @staticmethod
    def validate_state(state: FoundryState) -> None:
        FoundryStateValidator.validate(state)

        if state["current_stage"] != WorkflowStage.SECURITY_AUDIT:
            raise ValueError("Security audit stage required.")

        if state["workflow_status"] != WorkflowStatus.RUNNING:
            raise ValueError("Running workflow required.")

        for task in state["tasks"].values():
            if task.status != TaskStatus.COMPLETED:
                raise ValueError("All previous tasks must be completed.")

    @staticmethod
    def resolve_verifier_task(state: FoundryState) -> AgentTask:
        snapshot = [a.model_dump(mode="json") for a in CodeArtifactCollector.collect(state)]
        tasks = [
            task
            for task in state["tasks"].values()
            if task.assigned_to == AgentRole.VERIFIER
            and task.input_data.get("code_artifacts") == snapshot
        ]

        if len(tasks) != 1:
            raise ValueError("Exactly one verifier task required.")

        return tasks[0]

    @staticmethod
    def resolve_verification_report(
        state: FoundryState,
        verifier_task: AgentTask,
    ) -> VerificationReport:

        reports = [
            report
            for report in state["verification_reports"].values()
            if report.task_id == verifier_task.task_id
        ]

        if len(reports) != 1:
            raise ValueError("Exactly one matching report required.")

        report = reports[0]

        if report.verifier != AgentRole.VERIFIER:
            raise ValueError("Invalid verifier identity.")

        if report.status != VerificationStatus.PROVEN:
            raise ValueError("Proven verification report required.")

        result = VerificationReportStateSynchronizer.resolve_result(
            state,
            verifier_task.task_id,
        )

        if result.output_data.get(
            "verification_report"
        ) != report.model_dump(mode="json"):
            raise ValueError("Verification report payload mismatch.")

        return report