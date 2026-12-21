from asyncio import to_thread
from time import perf_counter

from foundry.agents.base_agent import BaseAgent
from foundry.agents.security_audit_input_validator import (
    SecurityAuditInputValidator,
)
from foundry.agents.security_audit_report_builder import (
    SecurityAuditReportBuilder,
)
from foundry.agents.security_scanning_engine import SecurityScanningEngine
from foundry.schemas.agent_result import AgentResult, AgentResultStatus
from foundry.schemas.agent_task import AgentRole, AgentTask


class SecurityAuditorAgent(BaseAgent):
    def __init__(self, engine: SecurityScanningEngine | None = None) -> None:
        self.engine = engine if engine is not None else SecurityScanningEngine()

    @property
    def role(self) -> AgentRole:
        return AgentRole.SECURITY_AUDITOR

    async def execute(self, task: AgentTask) -> AgentResult:
        started_at = perf_counter()
        self.validate_task(task)
        inputs = SecurityAuditInputValidator.validate(task)

        files_scanned, findings = await to_thread(
            self.engine.scan,
            inputs.code_artifacts,
        )

        report = SecurityAuditReportBuilder.build(
            task_id=task.task_id,
            verification_report_id=inputs.verification_report.report_id,
            files_scanned=files_scanned,
            findings=findings,
        )

        return AgentResult(
            task_id=task.task_id,
            agent=self.role,
            status=AgentResultStatus.SUCCESS,
            output_data={"security_audit_report": report.model_dump(mode="json")},
            execution_time_ms=(perf_counter() - started_at) * 1000,
        )