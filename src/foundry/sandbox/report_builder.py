from collections.abc import Mapping
from uuid import UUID

from foundry.schemas.sandbox_execution import (
    SandboxExecutionReport,
    SandboxExecutionResult,
    SandboxReportCheck,
)


class SandboxReportBuilder:
    @staticmethod
    def build(
        task_id: UUID,
        results: Mapping[SandboxReportCheck, SandboxExecutionResult],
    ) -> SandboxExecutionReport:
        return SandboxExecutionReport(
            task_id=task_id,
            checks={
                check: result.model_copy(deep=True)
                for check, result in results.items()
            },
        )