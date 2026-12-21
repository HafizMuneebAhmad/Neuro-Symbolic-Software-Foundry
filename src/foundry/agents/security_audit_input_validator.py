from pydantic import Field

from foundry.agents.verifier_agent import VerifierAgent
from foundry.schemas.base import FoundryBaseModel
from foundry.schemas.agent_task import AgentRole, AgentTask
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema
from foundry.schemas.formal_specification import FormalSpecification
from foundry.schemas.code_artifact import ModuleCodeArtifact
from foundry.schemas.verification_report import (
    VerificationReport,
    VerificationStatus,
)


class SecurityAuditInput(FoundryBaseModel):
    requirement: RequirementInput
    architecture: ArchitectureSchema
    formal_specification: FormalSpecification
    code_artifacts: list[ModuleCodeArtifact] = Field(min_length=1)
    verification_report: VerificationReport


class SecurityAuditInputValidator:

    @classmethod
    def validate(cls, task: AgentTask) -> SecurityAuditInput:
        if task.assigned_to != AgentRole.SECURITY_AUDITOR:
            raise ValueError("Invalid security auditor role.")

        inputs = SecurityAuditInput.model_validate(task.input_data)

        cls.validate_report(task, inputs.verification_report)
        cls.validate_artifacts(inputs)

        return inputs

    @staticmethod
    def validate_report(
        task: AgentTask,
        report: VerificationReport,
    ) -> None:

        if task.dependencies != [report.task_id]:
            raise ValueError("Verifier dependency mismatch.")

        if report.verifier != AgentRole.VERIFIER:
            raise ValueError("Invalid verifier identity.")

        if report.status != VerificationStatus.PROVEN:
            raise ValueError("Verification must be proven.")

        if (
            report.properties_checked == 0
            or report.properties_checked != report.properties_passed
        ):
            raise ValueError("Incomplete property verification.")

    @staticmethod
    def validate_artifacts(inputs: SecurityAuditInput) -> None:
        artifacts = inputs.code_artifacts

        artifact_ids = {item.artifact_id for item in artifacts}
        task_ids = {item.task_id for item in artifacts}

        if len(artifact_ids) != len(artifacts):
            raise ValueError("Duplicate artifact IDs.")

        if len(task_ids) != len(artifacts):
            raise ValueError("Duplicate coder task IDs.")

        VerifierAgent.validate_artifacts(
            inputs.requirement,
            inputs.architecture,
            artifacts,
        )