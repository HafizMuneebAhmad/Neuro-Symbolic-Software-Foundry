from uuid import UUID

from foundry.graph.state import FoundryState
from foundry.graph.state_transaction import StateTransaction
from foundry.schemas.sandbox_execution import SandboxExecutionReport


class SandboxReportSynchronizer:
    @staticmethod
    def synchronize(
        state: FoundryState,
        report: SandboxExecutionReport,
        *,
        expected_task_id: UUID,
    ) -> FoundryState:
        validated_report = SandboxExecutionReport.model_validate(
            report.model_dump()
        )

        if validated_report.task_id != expected_task_id:
            raise ValueError("Sandbox report task ID mismatch")

        return StateTransaction.apply(
            state,
            {
                "sandbox_reports": {
                    str(expected_task_id): validated_report,
                },
            },
        )